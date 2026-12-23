#!/usr/bin/env python3
"""Runs TRIAL.md: every bash block, in order, as written, at a terminal.

usage: python3 test_trial.py        (docker with compose; runs in a copy of
                                     this directory, wherever it is)

A bash block without a known tag fails the test, so no command of the guide
goes unrun. The tags: host, customer, vendor (exit 0 expected), "vendor open"
(a session left open; the next customer block must end it), "vendor refused"
(must fail). A text block is what the command before it prints, … standing for
anything. <invite>, <request> and <grant> are taken from the output, as a
reader pastes them; passphrases are random and typed at the prompts. The one
change: vendor-access-trial, the image and compose project, gets a name of the
test's own, so that a trial you have running is never touched.
"""
import os
import pty
import re
import secrets
import select
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LIMIT = 600  # seconds from the first command to the vendor's answer
CUT = 30     # seconds: a revoke ends an open session within this
STEP = 420   # seconds: one command (the first builds the image)
TAGS = {"host", "customer", "vendor", "vendor open", "vendor refused"}
FOUND = {  # placeholder: how the guide's own output shows it
    "invite": r"nfltr access request (\S+)\s*\n\s*\nIt grants nothing",
    "request": r"^request (r-[\w-]+): site-1/console",
    "grant": r"approved: grant ([0-9a-f]+),",
}
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def fail(msg):
    print("FAIL: TRIAL.md: " + msg, file=sys.stderr)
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

    def __init__(self, cmd, passphrase):
        self.out, self.typed, self.passphrase = "", 0, passphrase
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.chdir(HERE)
            os.execvp("bash", ["bash", "-e", "-o", "pipefail", "-c", cmd])
        self.status = None

    def type(self, line):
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
            if self.passphrase:
                self.out = self.out.replace(self.passphrase, "")
            tail = self.out[self.typed:]
            if re.search(r"(passphrase[^\n]*|again): $", tail, re.I):
                self.typed = len(self.out)
                self.type(self.passphrase)
            elif re.search(r"\[y/N\] $", tail):
                self.typed = len(self.out)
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
    """What section 1 says of the networks: the vendor finds the relay, not
    site-1, and no container has a way out."""
    dial = "import socket,sys; socket.create_connection((sys.argv[1], int(sys.argv[2])), 5)"
    for who, host, port, want in (("vendor", "relay", "8444", True), ("admin", "relay", "8444", True), ("vendor", "site-1", "7001", False),
                                  ("vendor", "1.1.1.1", "443", False), ("admin", "1.1.1.1", "443", False)):
        got = subprocess.run(["docker", "compose", "exec", "-T", who, "python3", "-c", dial, host, port], cwd=HERE, capture_output=True).returncode == 0
        if got != want:
            fail(f"section 1: {who} {'reaches' if got else 'does not reach'} {host}:{port}")
    print("    [the vendor's network reaches the relay, not site-1; neither network has a way out]", flush=True)


def run():
    with open(os.path.join(HERE, "TRIAL.md"), encoding="utf-8") as f:
        guide = blocks(f.read())
    if [t for t, _, _ in guide].count("bash vendor refused") != 1:
        fail("no step shows the refusal after the revoke")
    keys = {"customer": secrets.token_urlsafe(18), "vendor": secrets.token_urlsafe(18), "host": ""}
    seen, opened, last, start, reached, cut = {}, None, "", time.time(), None, None
    for i, (tag, body, line) in enumerate(guide):
        if tag == "text":
            # site-1 sends its record at most every 30 s: ask the log again until it shows
            end = time.time() + 45
            while "access log" in prev and "revoked" not in last and time.time() < end:
                time.sleep(2)
                t = Terminal(prev, "")
                t.until(lambda: t.status is not None, STEP)
                last = t.out
                if "revoked" in last:
                    print("    " + last.strip().replace("\n", "\n    "), flush=True)
            expect(body, last, line)
            if reached is None and "pump-controller" in body:
                reached = time.time() - start
                isolated()
            continue
        if not tag.startswith("bash ") or tag[5:] not in TAGS:
            fail(f"line {line}: a block tagged '{tag}': every command here is run by this test (tags: bash {', '.join(sorted(TAGS))})")
        tag = tag[5:]
        for name in re.findall(r"<(\w+)>", body):
            if name not in seen:
                fail(f"line {line}: no command printed <{name}> before this")
            body = body.replace(f"<{name}>", seen[name])
        body = body.replace("vendor-access-trial", os.environ["COMPOSE_PROJECT_NAME"])
        print(f"\n[{tag}, {time.time() - start:.0f} s] {body}", flush=True)
        t, prev = Terminal(body, keys[tag.split()[0]]), body
        if tag == "vendor open":
            t.until(lambda: "maintenance console" in t.out, 60)
            t.type("status")
            if not t.until(lambda: "pump-controller: " in t.out, 60):
                fail(f"line {line}: the session did not open:\n{t.out}")
            opened = t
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
            opened = None
    if reached is None or cut is None:
        fail("the guide did not reach the service and revoke it")
    if reached > LIMIT:
        fail(f"the vendor reached the service after {reached:.0f} s, more than {LIMIT} s")
    print(f"\nPASS: TRIAL.md: the vendor reached the service {reached:.0f} s after the first command; the revoke ended the open session in {cut:.1f} s; all of it {time.time() - start:.0f} s")


def main():
    # its own compose project: the test never touches a trial you have running
    os.environ["COMPOSE_PROJECT_NAME"] = f"vendor-access-test-{os.getpid()}"
    try:
        run()
    except SystemExit:
        subprocess.run(["docker", "compose", "logs", "--no-color", "--tail", "40"], cwd=HERE)
        raise
    finally:
        subprocess.run(["docker", "compose", "down", "-v", "--rmi", "all", "-t", "1"], cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


main()
