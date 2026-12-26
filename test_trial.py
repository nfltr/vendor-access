#!/usr/bin/env python3
"""Runs a guide: every bash block, in order, as written, at a terminal.

usage: python3 test_trial.py [TRIAL.md | DEMO.md]   (default: TRIAL.md; docker
        with compose; runs in a copy of this directory, wherever it is)

A bash block without a known tag fails the test, so no command of the guide
goes unrun. The tags: setup, customer, vendor, cleanup (exit 0 expected),
"vendor open" (a session left open; the next customer block must end it),
"vendor refused" (must fail). Setup is at most 1 command; the visit, from there
to the clean-up, at most 10 typed lines, answers at prompts included. A text
block is what the command before it prints, … standing for anything; a "text
open" block, what the open session's terminal shows once it ended. <invite>,
<request> and <grant> are taken from the output, as a reader pastes them.
Before the clean-up the machines are restarted and must come back as they were.
VENDOR_ACCESS_BIN=DIR runs DIR's Linux nfltr and nfltr-relay instead of the
installer's. The compose project has a name of the test's own, so that a trial
you have running is never touched.
"""
import json
import os
import pty
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GUIDE = sys.argv[1] if len(sys.argv) > 1 else "TRIAL.md"
LIMIT = 600  # seconds from the first command to the end of the visit
SETUP, VISIT = 1, 10  # typed lines, at most
CUT = 30     # seconds: a revoke ends an open session within this
STEP = 420   # seconds: one command (the first downloads nfltr)
TAGS = {"setup", "cleanup", "customer", "vendor", "vendor open", "vendor refused"}
FOUND = {  # placeholder: how the guide's own output shows it
    "invite": r"^nfltr access request (\S+)\s*$",
    "request": r"^request (r-[\w-]+): site-1/console",
    "org": r"site-1/console of organisation (o-[a-z2-7]+)",
    "grant": r"approved: grant ([0-9a-f]+),",
}
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def fail(msg):
    print(f"FAIL: {GUIDE}: " + msg, file=sys.stderr)
    sys.exit(1)


def blocks(text):
    """(tag, body, line number) of each fenced block."""
    out, tag, body, start = [], None, [], 0
    for n, line in enumerate(text.split("\n"), 1):
        if tag is None and line.startswith("```"):
            tag, body, start = line[3:].strip(), [], n
        elif line == "```":
            out.append((tag, "\n".join(body), start))
            tag = None
        elif tag is not None:
            body.append(line)
    if tag is not None:
        fail(f"line {start}: the block does not end")
    return out


class Terminal:
    """One command line at a terminal of its own."""

    def __init__(self, cmd):
        self.out, self.read, self.typed = "", 0, 1  # typed: this line, and each answer
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.chdir(HERE)
            os.execvp("bash", ["bash", "-e", "-o", "pipefail", "-c", cmd])
        self.status = None

    def type(self, line):
        self.typed += 1
        os.write(self.fd, (line + "\n").encode())

    def step(self, wait):
        """Read for up to wait seconds, answering prompts; False once it ended."""
        if self.status is not None:
            return False
        if select.select([self.fd], [], [], wait)[0]:
            try:
                data = os.read(self.fd, 65536)
            except OSError:  # Linux: the terminal's other end closed
                data = b""
            if not data:
                self.status = os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])
                os.close(self.fd)
                return False
            self.out += ANSI.sub("", data.decode(errors="replace")).replace("\r", "")
            if re.search(r"\[y/N\] $", self.out[self.read:]):
                self.read = len(self.out)
                self.type("y")
        return True

    def until(self, done, seconds):
        end = time.time() + seconds
        while time.time() < end and not done():
            if not self.step(0.2):
                break
        return done()

    def kill(self):
        if self.status is None:
            os.kill(self.pid, signal.SIGKILL)
            os.waitpid(self.pid, 0)
            self.status = -9


def expect(want, got, line):
    for w in want.split("\n"):
        if not re.search(".*?".join(re.escape(p) for p in w.strip().split("…")), got):
            fail(f"line {line}: the output does not show: {w.strip()}\n--- it printed:\n{got}")


def isolated():
    """What the guide says of the networks: the vendor finds the relay, not
    site-1, and no container has a way out."""
    dial = "import socket,sys; socket.create_connection((sys.argv[1], int(sys.argv[2])), 5)"
    for who, host, port, want in (("vendor", "relay", "8444", True), ("admin", "relay", "8444", True), ("vendor", "site-1", "7001", False),
                                  ("vendor", "1.1.1.1", "443", False), ("admin", "1.1.1.1", "443", False)):
        got = subprocess.run(["docker", "compose", "exec", "-T", who, "python3", "-c", dial, host, port], cwd=HERE, capture_output=True).returncode == 0
        if got != want:
            fail(f"the networks: {who} {'reaches' if got else 'does not reach'} {host}:{port}")
    print("    " + subprocess.run(["docker", "compose", "exec", "-T", "admin", "nfltr", "version"], cwd=HERE, capture_output=True, text=True).stdout.split("\n")[0])
    print("    [the vendor's network reaches the relay, not site-1; neither the vendor nor admin has a way out]", flush=True)


def listed(text):
    """The commands "What the setup ran" lists are the ones setup.sh runs."""
    with open(os.path.join(HERE, "setup.sh"), encoding="utf-8") as f:
        script = f.read().replace("--groups $1", "--groups site")
    part = text.split("## What the setup ran\n")[1].split("\n## ")[0]
    for cmd in re.findall(r"`(nfltr[^`]* [^`]*)`", part):
        if cmd.replace("--groups support", "--groups site") not in script:
            fail(f"'What the setup ran' lists a command setup.sh does not run: {cmd}")


def restarted(refused):
    """The machines come back after a stop: the setup command returns, and
    site-1 still answers the vendor, with the same refusal."""
    for cmd in (["stop", "-t", "1"], ["up", "-d", "--wait"]):
        got = subprocess.run(["docker", "compose"] + cmd, cwd=HERE, capture_output=True, text=True)
        if got.returncode:
            fail(f"docker compose {cmd[0]} after the visit: {got.stderr}")
    end = time.time() + 60
    while True:
        t = Terminal(refused)
        t.until(lambda: t.status is not None, 60)
        if "revoked the grant" in t.out and "nfltr access request site-1/console --org" in t.out:
            break
        if time.time() > end:
            fail(f"after a restart site-1 does not answer the vendor:\n{t.out}")
        time.sleep(1)
    print("    [the machines came back after a restart]", flush=True)


def refusals():
    """A setup that was interrupted or failed says so, and how to start over."""
    for before, want in (("touch started", "was interrupted"), ("true", "failed")):
        got = subprocess.run(["docker", "run", "--rm", "--network", "none", "-w", "/root", "-v", HERE + ":/trial:ro,z", "python:3-slim", "sh", "-c", before + "; exec /trial/setup.sh vendor"],
                             capture_output=True, text=True)
        if got.returncode == 0 or f"the setup of vendor {want}; start over: docker compose down -v, then docker compose up -d --wait" not in got.stderr:
            fail(f"setup.sh does not say that it {want} and how to start over: exit {got.returncode}\n{got.stderr}")
    print("    [a setup that was interrupted or failed names the way to start over]", flush=True)


def run():
    with open(os.path.join(HERE, GUIDE), encoding="utf-8") as f:
        text = f.read()
    guide = blocks(text)
    if GUIDE == "TRIAL.md":
        listed(text)
    if [t for t, _, _ in guide].count("bash vendor refused") != 1:
        fail("no step shows the refusal after the revoke")
    seen, opened, last, ended_text, start = {}, None, "", None, time.time()
    reached = cut = ready = visit = refused = None
    typed = {"setup": 0, "visit": 0, "cleanup": 0}
    for tag, body, line in guide:
        if tag == "text open":
            if ended_text is None:
                fail(f"line {line}: no open session ended before this")
            expect(body, ended_text, line)
            continue
        if tag == "text":
            # site-1 sends its record at most every 30 s: ask the log again until it shows
            end = time.time() + 45
            while "access log" in prev and "revoked" not in last and time.time() < end:
                time.sleep(2)
                t = Terminal(prev)
                t.until(lambda: t.status is not None, STEP)
                last = t.out
                if "revoked" in last:
                    print("    " + last.strip().replace("\n", "\n    "), flush=True)
            expect(body, last, line)
            if reached is None and "pump-controller" in body:
                reached = time.time() - start
            continue
        if not tag.startswith("bash ") or tag[5:] not in TAGS:
            fail(f"line {line}: a block tagged '{tag}': every command here is run by this test (tags: bash {', '.join(sorted(TAGS))})")
        tag = tag[5:]
        if "\n" in body or re.search(r"[;&]", body):
            fail(f"line {line}: one command a block, so that they can be counted")
        if tag == "cleanup":
            visit = time.time() - start
            restarted(refused)
        for name in re.findall(r"<(\w+)>", body):
            if name not in seen:
                fail(f"line {line}: no command printed <{name}> before this")
            body = body.replace(f"<{name}>", seen[name])
        print(f"\n[{tag}, {time.time() - start:.0f} s] {body}", flush=True)
        t, prev = Terminal(body), body
        if tag == "vendor open":
            t.until(lambda: "maintenance console" in t.out, 60)
            t.type("status")
            if not t.until(lambda: "pump-controller: " in t.out, 60):
                fail(f"line {line}: the session did not open:\n{t.out}")
            opened, last = t, t.out
            print("    " + last.strip().replace("\n", "\n    "), flush=True)
            typed["visit"] += t.typed
            continue
        t.until(lambda: t.status is not None, STEP)
        ended = time.time()
        last = t.out
        # an invite asks its organisation to approve: not a secret, but long
        print("    " + "\n    ".join(l[:400] for l in last.strip().split("\n")), flush=True)
        if t.status is None:
            t.kill()
            fail(f"line {line}: still running after {STEP} s")
        if (t.status == 0) == (tag == "vendor refused"):
            fail(f"line {line}: exit {t.status}")
        typed[tag if tag in typed else "visit"] += t.typed
        if tag == "setup":
            ready = time.time() - start
            isolated()
        elif tag == "vendor refused":
            refused = body
        for name, pattern in FOUND.items():
            m = re.search(pattern, last, re.M)
            if m:
                seen.setdefault(name, m.group(1))
        if opened and tag == "customer":
            if not opened.until(lambda: opened.status is not None, CUT):
                fail(f"line {line}: the vendor's open session outlived the revoke by {CUT} s")
            cut = time.time() - ended
            print(f"    [the vendor's open session ended, exit {opened.status}, {cut:.1f} s after the revoke returned]\n    " + opened.out.strip().replace("\n", "\n    "), flush=True)
            if opened.status == 0:
                fail(f"line {line}: the vendor's open session ended with exit 0")
            opened, ended_text = None, opened.out
    if GUIDE == "TRIAL.md":
        refusals()
    if None in (ready, reached, cut, visit):
        fail("the guide did not set up, reach the service, revoke it and clean up")
    if typed["setup"] > SETUP or typed["visit"] > VISIT:
        fail(f"{typed['setup']} typed lines of setup and {typed['visit']} of the visit, more than {SETUP} and {VISIT}")
    if visit > LIMIT:
        fail(f"the visit ended after {visit:.0f} s, more than {LIMIT} s")
    print(f"\nPASS: {GUIDE}: setup {typed['setup']} command, {ready:.0f} s; the visit {typed['visit']} typed lines, answers included, {visit - ready:.0f} s; "
          f"the vendor reached the service {reached:.0f} s after the first command; the revoke ended the open session in {cut:.1f} s")


def own_binaries(bins, where):
    """An override file: the volume of the binaries is the directory bins."""
    path = os.path.join(where, "bins.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"volumes": {"nfltr": {"driver_opts": {"type": "none", "o": "bind", "device": os.path.abspath(bins)}}}}, f)
    os.environ["COMPOSE_FILE"] = os.path.join(HERE, "compose.yaml") + os.pathsep + path


def main():
    # its own compose project: the test never touches a trial you have running
    os.environ["COMPOSE_PROJECT_NAME"] = f"vendor-access-test-{os.getpid()}"
    where = tempfile.mkdtemp()
    if os.environ.get("VENDOR_ACCESS_BIN"):
        own_binaries(os.environ["VENDOR_ACCESS_BIN"], where)
    try:
        run()
    except SystemExit:
        subprocess.run(["docker", "compose", "logs", "--no-color", "--tail", "40"], cwd=HERE)
        raise
    finally:
        subprocess.run(["docker", "compose", "down", "-v", "-t", "1"], cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.rmtree(where)


main()
