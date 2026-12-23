#!/bin/sh
# service-manager.sh: a stand-in for systemctl, loginctl and launchctl, under
# whose names it is installed. nfltr org init and nfltr daemon install run
# the machine's `nfltr up -c FILE` as its service (a systemd unit or a
# launchd job). The machines of demo.sh and of the trial (TRIAL.md) have no
# service manager of their own, so this runs the same command as a
# background process. It does not start it again after an exit or a restart.
dir="$(dirname "${NFLTR_CONFIG:?}")"
[ "$1" = --user ] && shift
stop() { [ -s "${dir}/daemon.pid" ] && kill "$(cat "${dir}/daemon.pid")" 2>/dev/null; }
runs() { kill -0 "$(cat "${dir}/daemon.pid" 2>/dev/null)" 2>/dev/null; }
case "$(basename "$0"):$1" in
launchctl:bootstrap | launchctl:kickstart | systemctl:restart)
	stop
	# the file the installed unit names (nfltr daemon install -c), else daemon.yaml
	file="$(sed -n 's/^ExecStart=.*"-c" "\([^"]*\)".*/\1/p' "${HOME}/.config/systemd/user/${2:-none}" 2>/dev/null)"
	# in a session of its own before this returns: closing the terminal does not end it
	perl -MPOSIX -e '
		my ($log, @cmd) = @ARGV;
		pipe(my $r, my $w) or die;
		defined(my $pid = fork) or die;
		if (!$pid) {
			POSIX::setsid();
			open(STDIN, "<", "/dev/null"); open(STDERR, ">>", $log); open(STDOUT, ">&", \*STDERR);
			exec @cmd or exit 127;
		}
		close $w; <$r>; print "$pid\n";' "${dir}/daemon.log" nfltr up -c "${file:-${dir}/daemon.yaml}" >"${dir}/daemon.pid" ;;
launchctl:bootout | systemctl:disable) stop; rm -f "${dir}/daemon.pid" ;;
launchctl:print) runs && echo "state = running" ;;
systemctl:is-active) runs && echo active ;;
esac
