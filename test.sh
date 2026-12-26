#!/usr/bin/env bash
# test.sh: everything this directory says it does, from this directory alone.
#   test.sh demo    demo.sh against the released nfltr and nfltr-relay
#                   (install.sh; NFLTR_VERSION pins one; VENDOR_ACCESS_BIN=DIR
#                   uses DIR's binaries instead), your own relay on loopback:
#                   it exits 0, prints no code or key, leaves no process and
#                   no file behind, and makes the checks transcript.txt shows
#   test.sh trial   every command of TRIAL.md and DEMO.md, as written
#                   (test_trial.py; VENDOR_ACCESS_BIN as above, Linux binaries)
#   test.sh         both
# Needs curl, python3, perl and script(1); trial: docker with compose.
set -euo pipefail
cd "$(dirname "$0")"
fail() { echo "FAIL: $*" >&2; exit 1; }

demo() {
	local bin="${VENDOR_ACCESS_BIN:-}"
	W="$(mktemp -d "${TMPDIR:-/tmp}/vendor-access-test.XXXXXX")" && W="$(cd "${W}" && pwd -P)"
	trap 'rm -rf "${W:?}"' EXIT
	if [[ -z "${bin}" ]]; then
		bin="${W}/bin"
		mkdir -p "${W}/home" "${W}/dl"
		curl -fsSL "${NFLTR_INSTALL_URL:-https://nfltr.xyz/install.sh}" |
			HOME="${W}/home" TMPDIR="${W}/dl" NFLTR_INSTALL_DIR="${bin}" sh -s -- --with relay >"${W}/install.log" 2>&1 || fail "nfltr install.sh: $(tail -2 "${W}/install.log")"
	fi
	mkdir "${W}/tmp"
	PATH="${bin}:${PATH}" TMPDIR="${W}/tmp" bash ./demo.sh >"${W}/out.txt" 2>&1 || { cat "${W}/out.txt"; fail "demo.sh"; }
	cat "${W}/out.txt"
	! grep -n -E 'nfltr-join-v1\.|enr_[A-Za-z0-9]|PRIVATE KEY|[Pp]assphrase: *[^ ]' "${W}/out.txt" || fail "the demo printed a code, a key or a passphrase"
	[[ -z "$(ls -A "${W}/tmp")" ]] || fail "the demo left files behind: $(ls -A "${W}/tmp")"
	sleep 1
	! pgrep -fl "${W}/tmp/" || fail "the demo left a process behind"
	# the checks, without what differs between runs (ids, times)
	checks() { grep -E '^(== |   ok: )' "$1" | sed -E 's/o-[a-z2-7]{26}/o-…/g; s/[0-9]+(\.[0-9]+)? s /N s /g'; }
	diff <(checks transcript.txt) <(checks "${W}/out.txt") || fail "transcript.txt differs from this run: record it again (README.md)"
	echo "PASS: demo.sh"
}

trial() {
	local guide
	for guide in TRIAL.md DEMO.md; do python3 test_trial.py "${guide}" || return 1; done
}

case "${1:-all}" in
demo) demo ;;
trial) trial ;;
all)
	demo
	trial
	;;
*) fail "usage: test.sh [demo | trial]" ;;
esac
