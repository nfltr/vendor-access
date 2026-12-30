# Try it: a vendor reaches one service in your network, on your terms

You play both sides on one Linux machine with docker: the **customer**, who
runs the relay and shares one service, and the **vendor**, whose engineer
needs it for half an hour. One command sets both organisations up; the visit
is eight more. No port is published to your network. The machines are
containers on two docker networks, one a side, and only your relay is on both;
the customer's and the vendor's machines have no route out.

You need docker with the compose plugin, internet access for the setup,
and a copy of this directory:
`git clone https://github.com/nfltr/vendor-access.git`, then
`cd vendor-access`. Allow ten minutes: the setup takes a minute or two, the
visit a few more. An approval lasts a day at most, whatever the vendor asks for.

Run every command in that directory. Where a command
holds `<invite>`, `<request>` or `<grant>`, paste what an earlier command
printed. `test_trial.py` runs the commands below, as they are written here.

## 1. Set up both organisations

```bash setup
docker compose up -d --wait
```

It downloads the latest nfltr release (`NFLTR_VERSION` in your environment
pins another), runs it in `python:3-slim` containers, and returns when four machines are ready:

- `relay`: your own relay. Its container downloads nfltr for all four.
- `admin`: the customer's administrator. It holds the root key of the
  customer's organisation, and it approves.
- `site-1`: the customer's machine with the service, a small maintenance
  console on its own loopback address, `127.0.0.1:7001`. The vendor's network
  does not reach it.
- `vendor`: the vendor's engineer, in the vendor's own organisation with its
  own root key. Neither side holds a key of the other.

[What it ran](#what-the-setup-ran) is listed below. If it fails,
`docker compose logs` says why; clean up (the last command here) and start
again.

## 2. Customer: invite the vendor

The setup made an invite for the one service. It grants nothing by itself: you
approve each request.

```bash customer
docker compose exec admin cat invite
```

```text
nfltr access request …
```

The last word is the invite. A customer would mail it.

## 3. Vendor: ask

Ask for 30 minutes:

```bash vendor
docker compose exec vendor nfltr access request <invite> --for 30m --reason TICKET-4821
```

```text
request r-…: site-1/console of organisation o-… for 30m0s; …
```

## 4. Customer: see who asks, and approve

```bash customer
docker compose exec admin nfltr access grants
```

```text
request r-…: organisation o-…, which this machine has no name for (claims: "person:owner@o-….internal") asks for machine:site-1/console for 30m0s (reason claimed: "TICKET-4821"), …
```

The first `o-…` is the id of the organisation that asks. "claims" and "reason
claimed" are the vendor's own words. On a real network, compare the id with the
one the vendor gave you by phone or in the contract; `nfltr org status` on the
vendor's machine prints it on its first line.

Approve it: answer `y`. The command says once more that no name on this machine
vouches for that organisation, which is right for a first visit. To give it a
name of your own for the next visits, add `--vendor-name acme`.

```bash customer
docker compose exec admin nfltr access approve <request>
```

```text
no name on this machine vouches for organisation o-…: check its id with the people you expect, …
request r-… approved: grant …
```

## 5. Vendor: use the service

In a second terminal, open a session to the customer's organisation (step 3
printed its id: `<org>`), type `status`, and leave it open:

```bash vendor open
docker compose exec vendor nfltr pipe --org <org> site-1/console
```

```text
site-1 maintenance console
pump-controller: FAULT (stale config)
```

That is the vendor inside one service of the customer's network, with no VPN
and no inbound port at `site-1`. The session is end to end encrypted between
`vendor` and `site-1`; the relay carries ciphertext.

## 6. Customer: revoke while the vendor is connected

In the first terminal, revoke the grant (step 4 printed its number):

```bash customer
docker compose exec admin nfltr access revoke <grant>
```

The session in the second terminal ends at once. A new one is refused, and
the refusal names the vendor's next step, asking again:

```bash vendor refused
docker compose exec vendor nfltr pipe --org <org> site-1/console
```

```text
… revoked the grant at …; run nfltr access request site-1/console --org o-… --reason WHY to ask again
```

## 7. Customer: the record

```bash customer
docker compose exec admin nfltr access log
```

```text
site-1/console  owner@o-….internal (vendor) …  by grant r-… by owner@o-….internal … revoked relayed
```

Every session: when, which service, from which machine, under which grant,
who approved it, the bytes each way, and how it ended. `site-1` sends its
record at most every 30 seconds. Until then the session still shows as `open`:
run the command again and it says `revoked`.

## Clean up

```bash cleanup
docker compose down -v
```

That removes the four machines, their keys and the downloaded nfltr. The
`python:3-slim` image stays.

Until then the four machines stay as they are: after a restart of the
computer, `docker compose up -d --wait` starts them again with the same
organisations and record.

## What the setup ran

[`setup.sh`](setup.sh) types these for you, once:

1. On the relay, the installer (`curl -fsSL https://nfltr.xyz/install.sh`), then
   a single-use code for the first machine of each side:
   `nfltr-relay machines code`. Codes go from machine to machine in a docker
   volume and are not printed.
2. On `admin`, `nfltr join --code-file -` with that code, then
   `nfltr org init --groups site --recovery-out recovery.key`: the customer's
   organisation.
3. On `admin`, `nfltr machines add site-1 --group site`; on `site-1`,
   `nfltr join --code-file -` with the code that printed, then
   `nfltr daemon install -c /trial/site-1.yaml`, which shares the one service
   [`site-1.yaml`](site-1.yaml) names.
4. On `admin`, `nfltr access invite site-1/console --for 720h`: the invite.
   It names the customer's owner as the one who approves.
5. On `vendor`, `nfltr join --code-file -`, then
   `nfltr org init --groups support --recovery-out recovery.key`: the vendor's
   organisation.

`nfltr org init` asks for a passphrase that guards the root key. The setup
makes a random one and leaves it in the file `passphrase` on `admin` and on
`vendor`. That is for a trial only.

## From here to two real networks

- **The relay** goes on a machine both sides can reach, on one TCP port
  (8444). [Run your own relay](https://relay.nfltr.xyz/docs/guides/own-relay)
  has its user, its service, its certificate and its firewall rule.
- **Each machine** installs `nfltr` itself and dials out to the relay. Send
  its code the way you send any secret; a code works once.
- **The passphrase** of each root is yours to choose, and to type at the
  prompt. On a Mac the root can live in the Secure Enclave instead, and each
  root signature asks for Touch ID. Move `recovery.key` offline.
- **Your own service** goes in `site-1.yaml` in place of the console: the TCP
  port it listens on at `127.0.0.1`.
- **The service manager** here is a stand-in (`service-manager.sh`), because a
  container has none. On a real machine `nfltr org init` and
  `nfltr daemon install` install a systemd unit or a launchd job.
- What is not there yet is in the [README](README.md#not-yet).
