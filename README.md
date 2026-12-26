# vendor-access: a vendor fixes a customer's machine, on the customer's terms

Your product runs on a machine at your customer's site, and something on
it needs your engineer. This example runs that visit from start to end,
on one computer, with the released `nfltr`:

1. Two organisations, each with its own root key: the customer's and the
   vendor's. Neither holds a key of the other.
2. The customer's machine `site-1` shares one service, `site-1/console`,
   a maintenance console that listens on `127.0.0.1` only. Every machine
   dials out to the relay.
3. The vendor's engineer asks for 30 minutes on that one service. The
   customer sees who asks, for what, for how long and why, and approves.
4. The engineer's session reaches the console and nothing else.
5. The customer revokes while a session is open: the session ends.
6. A second grant is left alone: it ends at its time, and the open
   session with it.
7. The customer's own machines keep the record of every session.

## Try it: one command, then the visit

On a Linux machine with docker, in a copy of this directory:

```bash
docker compose up -d --wait
```

That is the whole setup: your own relay, the customer's organisation with its
service, and the vendor's organisation. Then follow [TRIAL.md](TRIAL.md) from
step 2 and type the visit yourself, both sides of it, in eight commands: the
vendor asks, you approve with `y` at the terminal, the vendor's engineer uses
the service, and you revoke while they are connected.

To show the visit to other people, [DEMO.md](DEMO.md) has the same commands with
what to say at each step, and what to do when one fails.

## Watch it run

One script plays the whole visit, without docker:

```bash
curl -fsSL https://nfltr.xyz/install.sh | sh -s -- --with relay   # nfltr and nfltr-relay, v2.1.126 or newer
./demo.sh
```

It takes about a minute and needs bash, python3, perl and `script(1)`.
The relay is your own: `nfltr-relay serve` on this computer's loopback
address, started and stopped by the script. Each of the four machines
(`customer-root`, `site-1`, `vendor-root`, `eng-1`) is a directory with
its own `HOME` and nfltr config inside one temp directory, which the
script deletes when it ends; your own nfltr config is never read. Codes
go from one process to the next through a pipe and are never printed. The
root passphrases are random, typed by the script at the prompts and never
printed.

[`transcript.txt`](transcript.txt) is one run, and
[`demo.cast`](demo.cast) the recording of the same run, on v2.1.123
(`asciinema play demo.cast`, asciinema 2 or newer).

### On nfltr.xyz

The same script runs against the hosted relay. Each organisation needs
its own nfltr.xyz account (the relay keeps one organisation per account).
Take four codes with Fleet > Add machine: `customer-root` and `site-1`
in the customer's account, `vendor-root` and `eng-1` in the vendor's.
Save each in its own file in a directory only you can read, named
`customer-root.code`, `site-1.code`, `vendor-root.code` and `eng-1.code`,
then:

```bash
VENDOR_ACCESS_RELAY=hosted VENDOR_ACCESS_CODES=<that directory> ./demo.sh
```

The four machines stay in the two accounts afterwards: remove them in
each dashboard. The test below runs the own-relay mode only.

## What each line marked ok checks

The script exits 1 unless every check holds.

- With no grant, the engineer's session is refused.
- The customer sees the request: the vendor's organisation, the service, the
  duration, the reason.
- On the customer's grant, the engineer's session reaches the service.
- The customer's record names the time, the service, the machine, the grant,
  its approver, the vendor's organisation and how the session ended.
- The customer's revoke ends the open session within 30 s. A new one is
  refused, and the refusal names the engineer's next step: the
  `nfltr access request` command that asks the customer again.
- A grant's end ends the open session within 30 s of it; a new one is refused.

## The commands, by who types them

The customer's root, once per service: who may approve requests for it.
A grant signed by anyone else is refused by `site-1` itself.

```bash
nfltr access approvers site-1/console owner@<customer's organisation id>.internal
```

The customer gives the vendor its organisation id (`nfltr org status --json`).
The vendor's engineer asks:

```bash
nfltr access request site-1/console --org <customer's organisation id> --for 30m --reason TICKET-4821
```

The customer's approver looks, approves, and can end it at any time:

```bash
nfltr access grants
nfltr access approve <request>
nfltr access revoke <grant>
nfltr access log
```

The engineer uses the service while the grant lasts:

```bash
nfltr pipe site-1/console --org <customer's organisation id>
nfltr forward site-1/console --org <customer's organisation id> --listen 127.0.0.1:7000
```

`site-1` serves it with [`nfltr up`](https://nfltr.xyz/docs/cli#nfltr-up):

```yaml
agent: site-1
services:
  console: { tcp: 7001, e2ee: true }
```

## An agent on the customer's machine

A service can also be a program that `nfltr up` starts for each session
(`exec:`), for example a shell or a coding agent the engineer drives.
Such a program runs as the user of `nfltr up` and can read that user's
files, the machine's nfltr key among them. Run it as a separate
user instead: that user cannot read the key, and the session is admitted
and recorded as before.

```yaml
services:
  agent: { exec: [sudo, -n, -u, nfltr-agent, --, /usr/local/bin/nfltr, exec-guard, /usr/local/bin/your-agent], e2ee: true }
```

The user and its one sudoers line need root on `site-1`, so `demo.sh`
does not run this part. The separate user still has whatever the
operating system gives any local user.

## Not yet

nfltr is in beta. What an organisation may ask for and will not find today:

- **An audit connector for your SIEM.** `nfltr org audit-sink set` exports the
  session records as JSON lines to a file or an https URL. There is no
  connector for a SIEM product, and we have tested none.
- **Billing for an organisation.** No invoice and no seat management: the
  beta is free until further notice, and prices are not set.
- **Your company's single sign-on at nfltr.xyz.** The hosted dashboard signs
  in with Google only. (Your own organisation can admit people through your
  OIDC provider: `nfltr org sso add`.)
- **Touch ID for each approval.** On a Mac, Touch ID can guard the
  organisation's root key. `nfltr access approve` itself asks `y` at the
  terminal and signs with the approver's machine key.
- **High availability for your own relay.** It is one process on one machine;
  machines connect again by themselves when it is back.

## What this example does not show

- **One computer, one relay.** Both organisations' machines run on this
  computer and use one relay, each organisation in its own relay account
  (the relay keeps one organisation per account, and `nfltr org init`
  refuses a second in an account): the vendor's root signs up with
  `nfltr-relay machines code` and no `--account`, and its engineer joins
  that account.
- **The record is of sessions.** It names who, when, which service, the
  grant, its approver, the bytes each way and how the session ended. It
  does not hold what was typed or done inside a session.
  A machine sends it to the root at most every 30 s, so a session
  shows in `nfltr access log` up to 30 s after it opens or ends.
- **A revoke takes the time the serving machine needs to learn of it.**
  The script measures it and fails above 30 s. A relay that withholds the
  revocation delays it; the
  [organisations guide](https://nfltr.xyz/docs/guides/organisations)
  gives those bounds.
- **No service is installed by `demo.sh`.** `nfltr org init` normally keeps the
  organisation's issuer running as the machine's service. So that nothing
  is installed on your computer, the script gives its four machines a
  stand-in service manager that runs the same command as a background
  process.

## Test

`./test.sh` installs the latest release, runs `demo.sh`, and fails if the demo
fails, prints a code or a key, leaves a process or a file behind, or makes
other checks than `transcript.txt` shows. Then it runs every command of
[TRIAL.md](TRIAL.md) and of [DEMO.md](DEMO.md) as written (docker with compose), and fails if the setup
takes more than 1 command or the visit more than 10 typed lines. `./test.sh demo` and
`./test.sh trial` run one of the two. To record `demo.cast` and
`transcript.txt` again:

```bash
asciinema rec --overwrite -f asciicast-v2 -c './demo.sh | tee transcript.txt' demo.cast
```

More: [Your software in your customers' networks](https://nfltr.xyz/docs/guides/your-software-in-customer-networks),
[your own relay](https://relay.nfltr.xyz/docs/guides/own-relay).

## License

[Apache-2.0](LICENSE), copyright 2026 nfltr. It covers this directory; the
`nfltr` and `nfltr-relay` it installs are released separately.
