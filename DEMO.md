# Show it to someone: a vendor visits, on the customer's terms

A vendor's engineer gets into one service at a customer, for a limited time,
and is put out again. What to type and what to say, in ten minutes. The
commands take less than a minute together; the rest is you talking.

`test_trial.py` types the commands below as they are written here, and checks
that the screen shows the text under each one.

You need a computer with docker (with the compose plugin) and internet.

**The evening before, with internet.** Get a copy
(`git clone https://github.com/nfltr/vendor-access && cd vendor-access`) and
start the machines. It takes about a minute, nearly all of it downloads:

```bash setup
docker compose up -d --wait
```

Go through the whole visit once, on the computer you will use. Then make the
terminal's text large and open two terminals side by side, both in this
directory: the lines are long.

To carry the computer there, run `docker compose stop`. On the day,
`docker compose up -d --wait` in the same directory takes about 5 seconds and
downloads nothing. **Do not run `docker compose down -v` before the demo:** it
deletes the downloads too.

**Leave no request unanswered when you practise.** The customer holds at most
two open requests of one organisation and refuses the third.
`docker compose exec admin nfltr access grants` lists them: approve each one,
then revoke its grant.

Left terminal: the **customer**. Right terminal: the **vendor**.

## 1. The situation

Say: "This customer has a machine with a maintenance console. The console
listens only on the machine itself. No port is open to the outside. The
vendor's engineer needs it for half an hour. These are two separate
organisations. Each holds its own key, and neither holds a key of the other."

## 2. The customer invites

Left:

```bash customer
docker compose exec admin cat invite
```

```text
nfltr access request nfltr-invite:…
```

Say: "The customer sends this line to the vendor. It opens nothing. It only
lets the vendor ask."

## 3. The vendor asks

Right (`<invite>` is the last word of that line, about 500 characters):

```bash vendor
docker compose exec vendor nfltr access request <invite> --for 30m --reason TICKET-4821
```

```text
request r-…: site-1/console of organisation o-… for 30m0s; …; once approved, reach it with: nfltr pipe --org o-… site-1/console
```

The safest way to type it: copy the whole line of step 2. Type
`docker compose exec vendor` and a space, paste, then type
` --for 30m --reason TICKET-4821`.

Say: "Thirty minutes, this one service, and a reason." Leave this output on the
screen: it shows the request's number (`r-…`), and its last words are the
command of step 5 with the customer's id in it (`o-…`, `<org>` below).

## 4. The customer looks and approves

Left:

```bash customer
docker compose exec admin nfltr access grants
```

```text
request r-…: organisation o-… asks for machine:site-1/console for 30m0s (reason claimed: "TICKET-4821"), …
```

```bash customer
docker compose exec admin nfltr access approve <request> --vendor-name acme
```

```text
approve: acme (the name you are giving organisation o-…) uses machine:site-1/console for 30m0s (reason claimed: "TICKET-4821")
Approve? [y/N] y
request r-… approved: grant …, acme (…) may use machine:site-1/console until …
```

Answer `y`.

Say: "The customer sees which organisation asks, for what, for how long, and the
reason given. The reason and the person's name are the vendor's own words, so
nfltr marks them as claimed. What it does check is the organisation's id. The
customer compares that id with the one in the contract, and gives it a name."

## 5. The vendor works

Right. `<org>` is the customer's id, from step 3; the id that step 4 shows is
the vendor's own and does not work here:

```bash vendor open
docker compose exec vendor nfltr pipe --org <org> site-1/console
```

Type `status`, and leave the session open:

```text
site-1 maintenance console
pump-controller: FAULT (stale config)
```

Say: "The engineer is in that one service and nowhere else. There is no VPN. The
traffic is encrypted between the two machines, and the relay in the middle
cannot read it."

## 6. The customer ends it

Left (`<grant>` is the number that step 4 printed after "approved: grant"):

```bash customer
docker compose exec admin nfltr access revoke <grant>
```

Point at the right terminal. The session has ended, and says why:

```text open
session ended: the organisation serving it revoked this access; to ask again: nfltr access request site-1/console --org o-… --reason WHY
```

Then, on the right, try again:

```bash vendor refused
docker compose exec vendor nfltr pipe --org <org> site-1/console
```

```text
this machine holds no grant of organisation o-… revoked the grant at …; run nfltr access request site-1/console --org o-… --reason WHY to ask again
```

Say: "It is over, with the session open. The engineer is told why, and how to ask
again." (Here, on one computer, the open session ends about a second after you
press Enter. Do not promise that for every network.)

## 7. The record

Left:

```bash customer
docker compose exec admin nfltr access log
```

Right after the revoke the line still ends in `open`. Talk for up to 30 seconds
and run the command again: it then says `revoked`.

```text
site-1/console  owner@o-….internal (vendor) …  by grant r-… by owner@o-….internal … revoked relayed
```

Say: "The customer keeps the record: when, which service, which organisation, who
approved, and how it ended." The record names the vendor by its organisation's
id, not by `acme`.

**Afterwards**, this removes everything:

```bash cleanup
docker compose down -v
```

## If a step fails

| You see | Do |
|---|---|
| The setup ends with `Error` or `exited (…)` | `docker compose down -v`, then `docker compose up -d --wait`. It needs internet; `docker compose logs` says what failed. Have a second computer already set up. |
| "waiting on approver" | Step 4 is missing: approve the request. |
| "not approved: nothing was signed" | You did not answer `y`. Run the approve again. |
| "no machine of your account … is named site-1" | `<org>` is the vendor's own id, or `--org` is missing. The message ends with the right command: type it after `docker compose exec vendor`. |
| "holds no grant" before you revoked | Check that the name is `site-1/console`, and `<org>` the id from step 3. |
| "has 2 requests open here" | `docker compose exec admin nfltr access grants` lists them: approve each one, revoke its grant, and ask again. |
| "names this machine's own organisation: drop it" | You typed the vendor's command for `admin`. Type `vendor` in its place. |
| You lost a number | `docker compose exec admin nfltr access grants` lists the requests and grants. `revoke` takes the request's number too. |
| You want to show it again | Start again at step 3, same commands. The same invite works for 30 days. Step 4 then shows "acme" at once, because the customer has named that organisation. |
| Nothing works | Play the recording: `asciinema play demo.cast` (install asciinema the day before). It is another script of an older version, so the commands and some words differ. |
