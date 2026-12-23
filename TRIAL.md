# Try it: a vendor reaches one service in your network, on your terms

You play both sides on one Linux machine with docker: the **customer**, who
runs the relay and shares one service, and the **vendor**, whose engineer
needs it for half an hour. Nothing is published to your network and nothing
leaves it: the machines are containers on two docker networks without a route
out, and only your relay is on both.

The commands took half a minute on a Linux machine that had docker and nothing
of ours (v2.1.123, image build included); the rest is your reading and typing.

You need docker with the compose plugin, internet access while the image is
built, and a copy of this directory. Run every command in it. Where a command
holds `<invite>`, `<request>` or `<grant>`, paste what an earlier command
printed. `test_trial.py` runs the commands below, as they are written here.

## 1. Start the relay and the machines

```bash host
docker build --no-cache --build-arg NFLTR_VERSION -t vendor-access-trial .
docker compose up -d --wait
docker compose exec -T admin nfltr version
```

```text
nfltr v…
```

The image holds the latest release, from the installer anyone uses
(`NFLTR_VERSION` in your environment pins another).

Four containers: `relay`; the customer's `admin` and `site-1`; the vendor's
`vendor`. `site-1` runs a small maintenance console on its own loopback
address, `127.0.0.1:7001`. The vendor's network does not reach it.

## 2. Customer: your organisation, and the service

The relay makes a single-use code for its first machine; `admin` joins with
it. The code goes through a pipe and is never shown.

```bash customer
docker compose exec -T relay nfltr-relay machines code --data-dir relay --code-file relay/admin-enrol-code | docker compose exec -T admin nfltr join --code-file -
```

Make your organisation. Its root key stays on `admin`. Choose a passphrase of
at least 12 characters: it is asked twice here, and once more in the last
step of this section. (On a Mac the root can live in
the Secure Enclave instead, and each root signature asks for Touch ID.)

```bash customer
docker compose exec admin nfltr org init --groups site --recovery-out recovery.key
```

Add `site-1`, and let it share the one service its file names:

```bash customer
docker compose exec -T admin nfltr machines add site-1 --group site | docker compose exec -T site-1 nfltr join --code-file -
docker compose exec site-1 nfltr daemon install -c site-1.yaml
docker compose exec site-1 cat site-1.yaml
```

```text
  console: { tcp: 7001, e2ee: true }
```

Invite the vendor to ask for it. The invite grants nothing by itself: you
approve each request.

```bash customer
docker compose exec admin nfltr access invite site-1/console
```

```text
It grants nothing: …
```

## 3. Vendor: log in, and ask

The customer, who runs the relay, gives the vendor's first machine a code of
its own. The vendor makes its own organisation, with its own passphrase:
neither side holds a key of the other.

```bash vendor
docker compose exec -T relay nfltr-relay machines code --data-dir relay --name vendor | docker compose exec -T vendor nfltr join --code-file -
docker compose exec vendor nfltr org init --groups support --recovery-out recovery.key
```

Ask for 30 minutes with the invite from step 2:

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
request r-…: person:owner@o-….internal of organisation o-… asks for machine:site-1/console for 30m0s (TICKET-4821), …
```

Approve it: answer `y`.

```bash customer
docker compose exec admin nfltr access approve <request>
```

```text
request r-… approved: grant …
```

## 5. Vendor: reach the service

```bash vendor
echo status | docker compose exec -T vendor nfltr pipe site-1/console
```

```text
site-1 maintenance console
pump-controller: FAULT (stale config)
```

That is the vendor inside one service of the customer's network, with no VPN
and no inbound port at `site-1`. The session is end to end encrypted between
`vendor` and `site-1`; the relay carries ciphertext.

## 6. Customer: revoke while the vendor is connected

In a second terminal, the vendor opens a session and leaves it open. Type
`status` and see the answer:

```bash vendor open
docker compose exec vendor nfltr pipe site-1/console
```

In the first terminal, revoke the grant (step 4 printed its number):

```bash customer
docker compose exec admin nfltr access revoke <grant>
```

The session in the second terminal ends at once. A new one is refused, and
the refusal names the vendor's next step, asking again:

```bash vendor refused
echo status | docker compose exec -T vendor nfltr pipe site-1/console
```

```text
refused: no grant in force …; if site-1/console is your customer's, ask for it: nfltr access request site-1/console --org o-… --reason WHY …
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
record at most every 30 seconds, so the last line can take that long to show.

## Clean up

```bash host
docker compose down -v --rmi all
```

## From here to two real networks

- **The relay** goes on a machine both sides can reach, on one TCP port
  (8444). [Run your own relay](https://relay.nfltr.xyz/docs/guides/own-relay)
  has its user, its service, its certificate and its firewall rule.
- **Each machine** installs `nfltr` itself and dials out to the relay. Send
  its code the way you send any secret; a code works once.
- **Your own service** goes in `site-1.yaml` in place of the console: the TCP
  port it listens on at `127.0.0.1`.
- **The service manager** here is a stand-in (`service-manager.sh`), because a
  container has none. On a real machine `nfltr org init` and
  `nfltr daemon install` install a systemd unit or a launchd job.
- What is not there yet is in the [README](README.md#not-yet).
