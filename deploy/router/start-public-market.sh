#!/bin/sh
# Public-data startup only. Parent start-recorder.sh calls this as trader (uid1000).
# No arguments requests all six independent supervisors and returns immediately.
# "run MODE" is the foreground form; invoke it in a new session (setsid).
# "restart archive" retires only the owned history worker; its supervisor reloads it.
# Runtime path overrides support relocated data volumes and isolated Linux tests.
set -uf
umask 077
PATH=/usr/local/bin:/usr/bin:/bin
export PATH

RECORDER=${PUBLIC_MARKET_RECORDER_DIR:-/data/recorder}
DATA=${PUBLIC_MARKET_DATA_DIR:-/data}
RUN=${PUBLIC_MARKET_RUN_DIR:-"$RECORDER/public-market-run"}
PY=${PUBLIC_MARKET_PYTHON:-"$RECORDER/venv/bin/python"}
INVENTORY=$RECORDER/market-symbols.json
SELF=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)/$(basename -- "$0")
CONFLICT=75
MAX_BACKOFF=30

fail() { printf 'public-market startup: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 1000 ] || fail 'must run as trader uid1000; parent owns privilege drop'
for tool in flock setsid nohup env sleep; do
    command -v "$tool" >/dev/null 2>&1 || fail "required existing system tool unavailable: $tool"
done

[ ! -L "$RUN" ] || fail 'run directory is a symlink'
mkdir -p -- "$RUN" || fail 'cannot create private run directory'
chmod 700 -- "$RUN" || fail 'cannot protect run directory'

private_file() {
    [ ! -L "$1" ] || fail "private file is a symlink: $1"
    if [ -e "$1" ] && [ ! -f "$1" ]; then
        fail "private file is not regular: $1"
    fi
    : >>"$1" || fail "cannot open private file: $1"
    chmod 600 -- "$1" || fail "cannot protect private file: $1"
}

own_session() {
    # Actual OS process ownership, before sending a signal to our process group.
    # /proc/stat fields after the comm are state, parent, process-group, session.
    IFS= read -r proc_stat </proc/$$/stat || fail 'cannot read own process session'
    proc_fields=${proc_stat##*) }
    set -- $proc_fields
    [ "$3" = "$$" ] && [ "$4" = "$$" ] || fail 'run MODE requires an owned setsid session'
}

restart_archive() {
    private_file "$RUN/archive.restart.lock"
    "$PY" -I -c '
import contextlib, fcntl, os, select, signal, stat, sys
from pathlib import Path

recorder, data, run, script = map(Path, sys.argv[1:])
launcher = run / "archive.launcher.lock"
history = data / "archive/manifests/public-history/history.lock"

def holds(pid, path):
    target = path.stat()
    if not stat.S_ISREG(target.st_mode):
        raise RuntimeError("archive ownership lock is not a regular file")
    for descriptor in (Path("/proc") / str(pid) / "fd").iterdir():
        try:
            opened = descriptor.stat()
            if (opened.st_dev, opened.st_ino) != (target.st_dev, target.st_ino):
                continue
            info = (descriptor.parent.parent / "fdinfo" / descriptor.name).read_text(encoding="utf-8")
            for line in info.splitlines():
                fields = line.split()
                # FLOCK belongs to this open file description. The external flock
                # helper can leave owner PID 0 after exit, including in PID namespaces.
                if (len(fields) >= 6 and fields[0] == "lock:"
                        and fields[2:5] == ["FLOCK", "ADVISORY", "WRITE"]):
                    return True
        except (FileNotFoundError, ProcessLookupError):
            continue
    return False

def owners(path, matches):
    if not path.exists():
        return []
    found = []
    for process in Path("/proc").iterdir():
        if not process.name.isdecimal():
            continue
        try:
            if process.stat().st_uid != os.getuid():
                continue
            candidate = int(process.name)
            args = command(candidate)
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
        # Unrelated same-UID helpers may be nondumpable. Only inspect descriptors
        # after the actual closed runtime command identifies a candidate.
        if matches(args) and holds(candidate, path):
            found.append(candidate)
    return found

def command(pid):
    return (Path("/proc") / str(pid) / "cmdline").read_bytes().split(b"\0")[:-1]

def alive(descriptor):
    return not select.select([descriptor], [], [], 0)[0]

def restart():
    with (run / "archive.restart.lock").open("a", encoding="utf-8") as request:
        try:
            fcntl.flock(request, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("public-market archive restart already requested")
            return
        parent_args = [b"/bin/sh", os.fsencode(script), b"run", b"archive"]
        parent_owners = owners(launcher, lambda args: args == parent_args)
        if len(parent_owners) != 1:
            raise RuntimeError("one active archive supervisor is required")
        parent = parent_owners[0]
        with contextlib.ExitStack() as bound:
            parent_fd = os.pidfd_open(parent)
            bound.callback(os.close, parent_fd)
            if (command(parent) != parent_args
                    or os.getsid(parent) != parent or os.getpgid(parent) != parent
                    or not holds(parent, launcher) or not alive(parent_fd)):
                raise RuntimeError("archive supervisor ownership changed")
            expected = [b"-I", os.fsencode(recorder / "public_market_history.py"), b"loop",
                        b"--root", os.fsencode(data / "archive"), b"--inventory",
                        os.fsencode(recorder / "market-symbols.json"), b"--initial-plan",
                        os.fsencode(recorder / "aggTrades-seed-plan.json")]
            worker_owners = owners(history, lambda args: args[1:] == expected)
            if not worker_owners:
                # Absence from readable proc metadata is not proof the lock is free.
                if history.exists():
                    with history.open("rb") as probe:
                        try:
                            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        except BlockingIOError as error:
                            raise RuntimeError("history lock held outside the owned supervisor session") from error
                if not alive(parent_fd) or not holds(parent, launcher):
                    raise RuntimeError("archive supervisor ownership changed")
                print("public-market archive supervisor is between workers; next launch reloads source")
                return
            if len(worker_owners) != 1:
                raise RuntimeError("one owned archive worker is required")
            worker = worker_owners[0]
            worker_fd = os.pidfd_open(worker)
            bound.callback(os.close, worker_fd)
            args = command(worker)
            fields = (Path("/proc") / str(worker) / "stat").read_text(encoding="utf-8").rsplit(") ", 1)[1].split()
            if (args[1:] != expected or fields[1:4] != [str(parent)] * 3
                    or not holds(worker, history) or not holds(parent, launcher)
                    or not alive(parent_fd) or not alive(worker_fd)):
                raise RuntimeError("archive worker is outside the owned supervisor session")
            signal.pidfd_send_signal(worker_fd, signal.SIGTERM)
            if not select.select([worker_fd], [], [], 60)[0]:
                raise RuntimeError("archive worker did not retire within 60 seconds; no forced kill")
            print("public-market archive worker retired; supervisor reloads source")

try:
    restart()
except (OSError, ValueError, RuntimeError) as error:
    print("public-market archive restart refused: " + str(error), file=sys.stderr)
    raise SystemExit(1) from None
' "$RECORDER" "$DATA" "$RUN" "$SELF"
}

case ${1:-start} in
    start)
        [ "$#" -le 1 ] || fail 'usage: start-public-market.sh [start | run MODE]'
        private_file "$RUN/startup.log"
        for mode in live ratios history archive reconcile deribit; do
            # Each launcher takes its own kernel flock before creating a worker.
            # Concurrent starts can request candidates; only one per mode admits.
            nohup setsid env --default-signal=INT,QUIT,TERM /bin/sh "$SELF" run "$mode" \
                >>"$RUN/startup.log" 2>&1 </dev/null &
            printf 'public-market startup requested: %s pid=%s\n' "$mode" "$!"
        done
        exit 0
        ;;
    restart)
        [ "$#" = 2 ] && [ "$2" = archive ] || fail 'restart supports only archive'
        restart_archive
        exit "$?"
        ;;
    run)
        [ "$#" = 2 ] || fail 'run requires one closed-set mode'
        mode=$2
        case $mode in live|ratios|history|archive|reconcile|deribit) ;; *) fail "unknown mode: $mode" ;; esac
        ;;
    *) fail 'usage: start-public-market.sh [start | run MODE]' ;;
esac

own_session
private_file "$RUN/$mode.launcher.lock"
exec 9>>"$RUN/$mode.launcher.lock"
lock_status=0
flock -n -E "$CONFLICT" 9 || lock_status=$?
if [ "$lock_status" = "$CONFLICT" ]; then
    printf 'public-market supervisor already running: %s\n' "$mode"
    exit 0
fi
[ "$lock_status" = 0 ] || fail "launcher lock refused ($lock_status): $mode"
private_file "$RUN/$mode.log"
exec >>"$RUN/$mode.log" 2>&1

stopping=0
child=
stop_group() {
    stopping=1
    trap '' INT TERM
    # own_session proved this group belongs exclusively to this launcher. The
    # worker and any ordinary children receive TERM; do not guess PID ownership.
    kill -s TERM 0 2>/dev/null || :
}
trap stop_group INT TERM

launch_worker() {
    # A TERM can arrive after the parent's loop condition but before this fork.
    # In that case this child inherits stopping=1 and must not exec a new worker.
    [ "$stopping" = 0 ] || return 0
    if [ "$mode" = reconcile ]; then
        exec "$PY" -I "$RECORDER/public_market_reconcile.py" loop \
            --live-root "$DATA/tape/public-market" --archive-root "$DATA/archive" \
            --output-root "$DATA/tape/public-market" --inventory "$INVENTORY"
    elif [ "$mode" = deribit ]; then
        exec "$PY" -I "$RECORDER/public_deribit_recorder.py" --root "$DATA/tape/public-market"
    elif [ "$mode" = archive ]; then
        exec "$PY" -I "$RECORDER/public_market_history.py" loop --root "$DATA/archive" \
            --inventory "$INVENTORY" --initial-plan "$RECORDER/aggTrades-seed-plan.json"
    else
        exec "$PY" -I "$RECORDER/public_market_recorder.py" "$mode" --root "$DATA/tape/public-market" \
            --inventory "$INVENTORY"
    fi
}

retry_pause() {
    [ "$stopping" = 0 ] || return 0
    exec sleep "$backoff"
}

backoff=1
while [ "$stopping" = 0 ]; do
    printf 'public-market worker starting: %s\n' "$mode"
    launch_worker 9>&- &
    child=$!
    worker_status=0
    wait "$child" || worker_status=$?
    if [ "$stopping" != 0 ]; then
        wait "$child" 2>/dev/null || :
        break
    fi
    printf 'public-market worker exited: %s status=%s retry_seconds=%s\n' \
        "$mode" "$worker_status" "$backoff"
    # Relative, interruptible pacing; no wall-clock reads or startup-success timer.
    retry_pause 9>&- &
    child=$!
    wait "$child" 2>/dev/null || :
    if [ "$stopping" != 0 ]; then
        wait "$child" 2>/dev/null || :
        break
    fi
    if [ "$worker_status" = 0 ]; then
        backoff=1
    elif [ "$backoff" -lt "$MAX_BACKOFF" ]; then
        backoff=$((backoff * 2))
        [ "$backoff" -le "$MAX_BACKOFF" ] || backoff=$MAX_BACKOFF
    fi
done
printf 'public-market supervisor stopped: %s\n' "$mode"
exit 0
