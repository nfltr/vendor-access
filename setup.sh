#!/usr/bin/env bash
# setup.sh relay [VERSION] | admin | site-1 | vendor: what a machine of the trial runs
# (compose.yaml). Its first start sets it up with the commands you would type
# on a real one; a later start only starts its services again.
set -euo pipefail
umask 077
cd "${HOME}"
mkdir -p .config/nfltr
rm -f ready .config/nfltr/daemon.pid
for f in systemctl loginctl; do ln -sf /trial/service-manager.sh "/usr/local/bin/${f}"; done

again="start over: docker compose down -v, then docker compose up -d --wait"
if [[ -e started && ! -e done ]]; then
	echo "setup.sh: the setup of $1 was interrupted; ${again}" >&2
	exit 1
fi
failed="setup.sh: the setup of $1 failed; ${again}"
trap 'echo "${failed}" >&2' EXIT # not reached when it worked: exec is the last line
touch started

wait_for() { until [[ -s "$1" ]]; do sleep 0.2; done; }
# put FILE: stdin into FILE, which appears only when it is complete
put() { cat >"$1.part" && [[ -s "$1.part" ]] && mv "$1.part" "$1"; }
# typed N CMD: CMD at a terminal, the root's passphrase typed N times
typed() { for _ in $(seq "$1"); do cat passphrase; done | script -qec "$2" /dev/null | tr -d '\r'; }
# organisation GROUP: this machine makes its own and keeps the root. The
# passphrase is random and stays in ./passphrase: for a trial only.
organisation() {
	python3 -c 'import secrets; print(secrets.token_urlsafe(18))' >passphrase
	typed 2 "nfltr org init --groups $1 --recovery-out recovery.key"
	until nfltr org status >/dev/null 2>&1; do sleep 0.2; done
}

# install VERSION: the released nfltr and nfltr-relay (default: the latest)
# for the four machines, from the installer anyone uses
install() {
	apt-get update -qq
	apt-get install -y -qq --no-install-recommends ca-certificates curl openssh-client >/dev/null
	curl -fsSL https://nfltr.xyz/install.sh | NFLTR_INSTALL_DIR=/opt/nfltr NFLTR_VERSION="$1" sh -s -- --with relay
	chmod -R a+rX /opt/nfltr
}

relay() {
	wait_for relay/admin-enrol-code
	wait_for relay/ports.json
	nfltr-relay machines code --data-dir relay --code-file relay/admin-enrol-code | put codes-customer/admin
	nfltr-relay machines code --data-dir relay --name vendor | put codes-vendor/vendor
}
admin() {
	nfltr join --code-file - <codes-customer/admin
	organisation site
	nfltr machines add site-1 --group site | put codes-customer/site-1
	wait_for codes-customer/site-1.serves
	typed 1 "nfltr access invite site-1/console --for 720h" | tee /dev/stderr | grep -o 'nfltr access request [^ ]*' | put invite
}
site-1() {
	wait_for codes-customer/site-1
	nfltr join --code-file - <codes-customer/site-1
	nfltr daemon install -c /trial/site-1.yaml
	echo yes | put codes-customer/site-1.serves
}
vendor() {
	nfltr join --code-file - <codes-vendor/vendor
	organisation support
}

case "$1" in
relay)
	if [[ -e done ]]; then touch ready; else
		command -v nfltr-relay >/dev/null || install "${2:-}"
		rm -f codes-customer/* codes-vendor/* # an earlier trial's, before another machine starts
		(
			trap '[[ -e done ]] || echo "${failed}" >&2' EXIT
			relay
			touch done ready
		) &
	fi
	exec nfltr-relay serve --data-dir relay --tls-self-signed --tls-name relay
	;;
site-1) python3 /trial/console.py console.port 7001 & ;;
esac
if [[ -e done ]]; then systemctl --user restart nfltr.service; else "$1"; fi
touch done ready
exec sleep infinity
