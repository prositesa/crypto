#!/bin/sh
# Public-data and history startup. Parent start-recorder.sh calls this as trader (uid1000).
# No arguments requests all twelve independent supervisors and returns immediately.
# "run MODE" is the foreground form; invoke it in a new session (setsid).
# "restart archive|liquidations" finds and retires only that owned worker; its supervisor reloads it.
# "reload MODE..." replaces the owned supervisor of each listed MODE (a running supervisor keeps
# its old script text, so a deployed argv change reaches it only this way) or starts one when
# none runs. The listed modes are handled at once (LIVE-DESIGN 12): every check before any
# signal, one SIGTERM to every listed supervisor together, one stop wait for all, then every
# start, so the whole reload stays near the stop wait plus 10 seconds. When an old supervisor
# outlasts the stop wait, no kill is sent: one replacement waits for its launcher lock and takes
# over when it exits, and the reload reports itself incomplete. It reports success only for the
# supervisors it started itself. A retired mode is stopped and never started again.
# Live trades run as one worker per venue (live-binance, live-bybit, live-okx); the combined
# "live" is retired. Its recorder lock and the venue workers' locks refuse each other, so a venue
# worker never writes beside it: a venue supervisor started while live still stops retries its
# worker until live has exited.
# History modes (HISTORY-ON-USB-20261127, HISTORY-FULL-ON-USB-20261127,
# HISTORY-ROLLING-YEARS-20261127): mirror, venues, archive and reconcile run their tools with the
# history config and this run directory; roll runs one history_move.py rolling-years step a day.
# History data lives only under the config root on the USB disk; this script writes only its
# locks and logs in the run directory and starts no writer of the retired /data/archive.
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
CONFIG=$RECORDER/history.json
# The live settings file every venue worker re-reads (LIVE-DESIGN 6); CONFIG stays the history one.
LIVE_CONFIG=$RECORDER/live.json
SELF=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)/$(basename -- "$0")
CONFLICT=75
MAX_BACKOFF=30
# One rolling-years step a day: the next step starts this many seconds after the previous ended.
ROLL_INTERVAL=${PUBLIC_MARKET_ROLL_INTERVAL_S:-86400}
# How long one reload waits for the old supervisor, which stops its worker first, to exit.
STOP_WAIT=${PUBLIC_MARKET_STOP_WAIT_S:-60}
# Exit status of the stop check when the old supervisor outlasted STOP_WAIT (the helper's too).
STILL_STOPPING=3
# Set only by reload_mode for the replacement that waits for a stopping supervisor; removed from
# the environment here, so no worker, start candidate or helper ever inherits it.
TAKEOVER=${PUBLIC_MARKET_TAKEOVER:-}
unset PUBLIC_MARKET_TAKEOVER
MODES='live-binance live-bybit live-okx ratios history archive reconcile deribit liquidations mirror venues roll'
USAGE='usage: start-public-market.sh [start | run MODE | restart archive|liquidations | reload MODE...]'

fail() { printf 'public-market startup: %s\n' "$*" >&2; exit 1; }

known_mode() {
    case $1 in
        live-binance|live-bybit|live-okx|ratios|history|archive|reconcile|deribit|liquidations) return 0 ;;
        mirror|venues|roll) return 0 ;;
    esac
    return 1
}

# Retired modes: reload stops a running one and never starts it; start and run refuse them.
retired_mode() {
    case $1 in
        live) return 0 ;;
    esac
    return 1
}

# The venue workers, which hold a shared recorder lock that the retired combined live refuses.
venue_mode() {
    case $1 in
        live-binance|live-bybit|live-okx) return 0 ;;
    esac
    return 1
}

[ "$(id -u)" = 1000 ] || fail 'must run as trader uid1000; parent owns privilege drop'
for tool in flock setsid nohup env sleep; do
    command -v "$tool" >/dev/null 2>&1 || fail "required existing system tool unavailable: $tool"
done
positive_seconds() {
    case $2 in
        ''|*[!0-9]*) fail "$1 must be a whole number of seconds: $2" ;;
    esac
    [ "$2" -gt 0 ] || fail "$1 must be positive"
}
positive_seconds 'roll interval' "$ROLL_INTERVAL"
positive_seconds 'stop wait' "$STOP_WAIT"
case $TAKEOVER in
    ''|1) ;;
    *) fail "takeover flag must be empty or 1: $TAKEOVER" ;;
esac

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

# Exit 0 when private_file would accept $1 (absent, or a regular file that is no symlink); it
# creates nothing, so a reload can check a lock it may need later before any signal.
private_candidate() {
    [ ! -L "$1" ] || return 1
    [ ! -e "$1" ] || [ -f "$1" ]
}

# private_candidate, and an existing file is also appendable by this shell, as private_file
# needs; it creates nothing either.
private_appendable() {
    private_candidate "$1" || return 1
    [ ! -e "$1" ] || [ -w "$1" ]
}

# private_file with a status instead of an exit, for the start loop of a reload: one mode's
# failure must not end the shell before the later, already signalled modes are started. The
# subshell keeps a redirection error of the special builtin from ending this shell.
private_file_status() {
    private_candidate "$1" || return 1
    (: >>"$1") 2>/dev/null || return 1
    chmod 600 -- "$1" 2>/dev/null
}

own_session() {
    # Actual OS process ownership, before sending a signal to our process group.
    # /proc/stat fields after the comm are state, parent, process-group, session.
    IFS= read -r proc_stat </proc/$$/stat || fail 'cannot read own process session'
    proc_fields=${proc_stat##*) }
    set -- $proc_fields
    [ "$3" = "$$" ] && [ "$4" = "$$" ] || fail 'run MODE requires an owned setsid session'
}

# PID-free ownership checks of restart and reload, one mode per call. Arguments:
# ACTION MODE RECORDER DATA RUN CONFIG SCRIPT STOP_WAIT [STARTED_PID]
# Actions: restart; check (every refusal of stop, no signal); stop; retire (stop a waiting
# replacement, then the supervisor, never started again); started and waiting (the supervisor or
# replacement a reload started).
SUPERVISION='
import contextlib, fcntl, os, select, signal, stat, sys
from pathlib import Path

action, mode = sys.argv[1:3]
recorder, data, run, config, script = map(Path, sys.argv[3:8])
stop_wait = int(sys.argv[8])
launcher = run / f"{mode}.launcher.lock"
# Held by the one replacement that waits for the launcher lock of a stopping supervisor.
takeover = run / f"{mode}.takeover.lock"
# STILL_STOPPING of the script: the old supervisor outlasted stop_wait.
STILL_STOPPING = 3
# The exact supervisor command start and reload launch for this mode.
supervisor = [b"/bin/sh", os.fsencode(script), b"run", os.fsencode(mode)]

def say(descriptor, text):
    # One unbuffered write whose failure is ignored. The deploy ssh client can die during the
    # stop wait and sshd then closes these pipes: print raises BrokenPipeError there, and a
    # stream whose flush fails turns any exit status into 120 at interpreter shutdown.
    with contextlib.suppress(OSError):
        os.write(descriptor, text.encode("utf-8", "backslashreplace") + b"\n")

def leave(descriptor, text, status):
    # The script starts a supervisor or a replacement on the exit status of stop alone, so no
    # status depends on the output: os._exit skips the shutdown flush.
    say(descriptor, text)
    os._exit(status)

def worker_identity():
    # The exact worker argv launch_worker execs for this mode and the lock it holds for its life.
    if mode == "archive":
        return run / "archive.worker.lock", [
            b"-I", os.fsencode(recorder / "public_market_history.py"), b"loop",
            b"--config", os.fsencode(config), b"--run-dir", os.fsencode(run)]
    return data / "tape/public-market/.liquidations.lock", [
        b"-I", os.fsencode(recorder / "public_liquidation_recorder.py"),
        b"--root", os.fsencode(data / "tape/public-market")]

def holds(pid, path):
    target = path.stat()
    if not stat.S_ISREG(target.st_mode):
        raise RuntimeError(f"{mode} ownership lock is not a regular file")
    for descriptor in (Path("/proc") / str(pid) / "fd").iterdir():
        try:
            opened = descriptor.stat()
            if (opened.st_dev, opened.st_ino) != (target.st_dev, target.st_ino):
                continue
            info = (descriptor.parent.parent / "fdinfo" / descriptor.name).read_text(encoding="utf-8")
            for line in info.splitlines():
                fields = line.split()
                # FLOCK belongs to the open description, including creator PID0.
                if (len(fields) >= 6 and fields[0] == "lock:"
                        and fields[2:5] == ["FLOCK", "ADVISORY", "WRITE"]):
                    return True
        except (FileNotFoundError, ProcessLookupError):
            continue
    return False

def command(pid):
    return (Path("/proc") / str(pid) / "cmdline").read_bytes().split(b"\0")[:-1]

def alive(descriptor):
    return not select.select([descriptor], [], [], 0)[0]

def own_uid(pid):
    return (Path("/proc") / str(pid)).stat().st_uid == os.getuid()

def candidate(expected):
    # Every process of this uid running exactly the worker argv; more than one is ambiguous.
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            if entry.stat().st_uid == os.getuid() and command(entry.name)[1:] == expected:
                found.append(int(entry.name))
        except (FileNotFoundError, ProcessLookupError):
            continue
    if len(found) != 1:
        raise RuntimeError(f"exactly one running {mode} worker required, found {len(found)}")
    return found[0]

def restart():
    resource, expected = worker_identity()
    with (run / f"{mode}.restart.lock").open("a", encoding="utf-8") as request:
        try:
            fcntl.flock(request, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            say(1, f"public-market {mode} restart already requested")
            return
        with contextlib.ExitStack() as bound:
            worker = candidate(expected)
            # The descriptor pins this process; every check below must still hold for it.
            worker_fd = os.pidfd_open(worker)
            bound.callback(os.close, worker_fd)
            process = Path("/proc") / str(worker)
            fields = (process / "stat").read_text(encoding="utf-8").rsplit(") ", 1)[1].split()
            parent = int(fields[1])
            parent_fd = os.pidfd_open(parent)
            bound.callback(os.close, parent_fd)
            if (process.stat().st_uid != os.getuid() or not own_uid(parent)
                    or command(worker)[1:] != expected
                    or command(parent) != supervisor
                    or fields[1:4] != [str(parent)] * 3
                    or os.getsid(parent) != parent or os.getpgid(parent) != parent
                    or not holds(worker, resource) or not holds(parent, launcher)
                    or not alive(parent_fd) or not alive(worker_fd)):
                raise RuntimeError(f"{mode} worker is outside the owned supervisor session or not ready")
            signal.pidfd_send_signal(worker_fd, signal.SIGTERM)
            if not select.select([worker_fd], [], [], 60)[0]:
                raise RuntimeError(f"{mode} worker did not retire within60seconds; no forced kill")
            say(1, f"public-market {mode} worker retired; supervisor reloads source")

def owns(pid, lock):
    # A session leader of this uid running exactly the supervisor command that holds the flock
    # on lock. A forked subshell of a supervisor (launch_worker, retry_pause) or of a waiting
    # replacement keeps its command line and, until its redirect applies, the locked descriptor,
    # but it never leads a session.
    return (own_uid(pid) and command(pid) == supervisor and os.getsid(pid) == pid
            and holds(pid, lock))

def holders(lock):
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            if owns(int(entry.name), lock):
                found.append(int(entry.name))
        except (FileNotFoundError, ProcessLookupError):
            continue
    return found

def supervisors():
    # A starting duplicate that lost the launcher flock is not one; nor is a waiting replacement.
    return holders(launcher)

def launcher_free():
    # A probe flock for an instant; closing the probe releases it before any start.
    with launcher.open("a", encoding="utf-8") as probe:
        try:
            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
    return True

def owned_supervisor():
    # The one owned supervisor of this mode, or None when none runs and its launcher is free.
    found = supervisors()
    if not found:
        if launcher_free():
            return None
        # A supervisor may have taken the flock between the scan and the probe.
        found = supervisors()
        if not found:
            raise RuntimeError(f"{mode} launcher lock is held outside an owned supervisor")
    if len(found) != 1:
        raise RuntimeError(f"exactly one {mode} supervisor required, found {len(found)}")
    return found[0]

def verify(parent, parent_fd):
    # The descriptor pins this process; every check must still hold for it.
    if (not owns(parent, launcher) or os.getpgid(parent) != parent
            or not alive(parent_fd)):
        raise RuntimeError(f"{mode} supervisor is outside its owned session or not ready")

def check():
    # Every refusal of stop and no signal: a reload checks all its modes before it signals one.
    parent = owned_supervisor()
    if parent is not None:
        with contextlib.ExitStack() as bound:
            parent_fd = os.pidfd_open(parent)
            bound.callback(os.close, parent_fd)
            verify(parent, parent_fd)

def stop(retired):
    # Exit 0: the script starts a supervisor (never for a retired mode); STILL_STOPPING: one
    # waiting replacement (none for a retired mode); any other status: nothing. After the
    # SIGTERM only 0 or STILL_STOPPING can follow, written through leave, or the mode would
    # have no supervisor once the old one exits.
    parent = owned_supervisor()
    if parent is None:
        if retired:
            leave(1, f"public-market {mode} is retired and not running; nothing to start", 0)
        leave(1, f"public-market {mode} supervisor not running; starting one", 0)
    with contextlib.ExitStack() as bound:
        parent_fd = os.pidfd_open(parent)
        bound.callback(os.close, parent_fd)
        verify(parent, parent_fd)
        # Its stop_group sends TERM to the worker group and waits for the worker.
        signal.pidfd_send_signal(parent_fd, signal.SIGTERM)
        if select.select([parent_fd], [], [], stop_wait)[0]:
            if retired:
                leave(1, f"public-market {mode} supervisor stopped; {mode} is retired and "
                      "not started again", 0)
            leave(1, f"public-market {mode} supervisor stopped", 0)
        # It keeps stopping (TERM is ignored once it began); the script starts a replacement
        # that waits for its launcher lock instead of leaving the mode without a supervisor.
        if retired:
            leave(2, f"public-market {mode} supervisor did not stop within {stop_wait} seconds; "
                  f"no forced kill; {mode} is retired, so no replacement starts; "
                  f"run reload {mode} again to confirm", STILL_STOPPING)
        leave(2, f"public-market {mode} supervisor did not stop within {stop_wait} seconds; "
              "no forced kill", STILL_STOPPING)

def retire():
    # A replacement an earlier reload left waiting for the launcher lock (old script text, where
    # the mode was still known) would start the retired mode again once the stopping supervisor
    # exits. Each one, verified like a supervisor, is stopped before the supervisor is signalled.
    for waiting in holders(takeover):
        with contextlib.ExitStack() as bound:
            waiting_fd = os.pidfd_open(waiting)
            bound.callback(os.close, waiting_fd)
            if (not owns(waiting, takeover) or os.getpgid(waiting) != waiting
                    or not alive(waiting_fd)):
                raise RuntimeError(f"{mode} waiting replacement is outside its owned session "
                                   "or not ready")
            # Its group is the replacement and its flock wait for the launcher lock; the pinned
            # leader, alive at the check above, keeps the group id from naming another group.
            with contextlib.suppress(ProcessLookupError):
                os.killpg(waiting, signal.SIGTERM)
            if not select.select([waiting_fd], [], [], stop_wait)[0]:
                leave(2, f"public-market {mode} waiting replacement pid={waiting} did not stop "
                      f"within {stop_wait} seconds; no forced kill; run reload {mode} again",
                      STILL_STOPPING)
            say(1, f"public-market {mode} waiting replacement pid={waiting} stopped; {mode} is "
                "retired and not started again")
    stop(True)

def started(started_pid):
    # Success is the supervisor this reload started holding the launcher lock: only it surely
    # runs the deployed script text. A replacement an earlier reload left waiting (it waits
    # behind a start candidate that won the lock when the stopping supervisor exited) wakes
    # first when the old supervisor stops, and its text may be older.
    try:
        started_fd = os.pidfd_open(started_pid)
    except ProcessLookupError:
        started_fd = -1
    try:
        # 200 ticks of 50 ms bound the wait for the started supervisor to take the launcher
        # lock to 10 seconds without reading a clock; each tick blocks on the started process.
        for _ in range(200):
            if started_fd < 0 or not alive(started_fd):
                break
            with contextlib.suppress(FileNotFoundError, ProcessLookupError):
                if owns(started_pid, launcher) and alive(started_fd):
                    leave(1, f"public-market {mode} supervisor running: pid={started_pid}", 0)
            select.select([started_fd], [], [], 0.05)
        else:
            raise RuntimeError(f"no {mode} supervisor took its launcher lock within 10 seconds")
    finally:
        if started_fd >= 0:
            os.close(started_fd)
    # The started supervisor exited: it found the launcher lock held, or it failed.
    for pid in supervisors():
        leave(2, f"public-market {mode} reload incomplete: supervisor pid={pid} took the "
              f"launcher lock before the started pid={started_pid} and may run older script "
              "text (for example a replacement an earlier reload left waiting); "
              f"run reload {mode} again", 1)
    raise RuntimeError(f"{mode} supervisor pid={started_pid} exited without its launcher lock; "
                       "see startup.log")

def incomplete(who):
    leave(2, f"public-market {mode} reload incomplete: the old supervisor is still stopping; "
          f"{who} for its launcher lock and takes over when it exits (no forced kill); "
          f"run reload {mode} again to confirm", 1)

def waiting(started_pid):
    # The replacement started after a stop timeout: it has taken over already (the old
    # supervisor exited meanwhile) or it waits; either way the mode keeps a supervisor.
    try:
        started_fd = os.pidfd_open(started_pid)
    except ProcessLookupError:
        started_fd = -1
    try:
        # The same bound as started(): 200 ticks of 50 ms, each blocking on the started process.
        for _ in range(200):
            if started_fd < 0 or not alive(started_fd):
                break
            with contextlib.suppress(FileNotFoundError, ProcessLookupError):
                if owns(started_pid, launcher) and alive(started_fd):
                    leave(1, f"public-market {mode} supervisor running: pid={started_pid}", 0)
                if owns(started_pid, takeover) and alive(started_fd):
                    incomplete(f"replacement pid={started_pid} waits")
            select.select([started_fd], [], [], 0.05)
        else:
            raise RuntimeError(f"no {mode} replacement took its takeover lock within 10 seconds")
    finally:
        if started_fd >= 0:
            os.close(started_fd)
    # The replacement exited: an earlier replacement already waits, or it failed.
    for pid in holders(takeover):
        incomplete(f"an earlier replacement pid={pid} already waits")
    raise RuntimeError(f"{mode} replacement pid={started_pid} exited without waiting; "
                       "see startup.log")

label = "restart" if action == "restart" else "reload"
try:
    if action == "restart":
        restart()
    elif action == "check":
        check()
    elif action == "stop":
        stop(False)
    elif action == "retire":
        retire()
    elif action == "started":
        started(int(sys.argv[9]))
    elif action == "waiting":
        waiting(int(sys.argv[9]))
    else:
        raise ValueError(f"unknown supervision action: {action}")
except (OSError, ValueError, RuntimeError, IndexError) as error:
    leave(2, f"public-market {mode} {label} refused: " + str(error), 1)
'

supervision() {
    action=$1
    target=$2
    shift 2
    "$PY" -I -c "$SUPERVISION" "$action" "$target" "$RECORDER" "$DATA" "$RUN" "$CONFIG" "$SELF" \
        "$STOP_WAIT" "$@"
}

restart_worker() {
    private_file "$RUN/$1.restart.lock"
    supervision restart "$1"
}

# The reload lock of every listed mode, held for the reloading shell. Arguments:
# RUN SHELL_PID MODE... Exit 0 once every lock is held; 1, refused, when another reload holds
# one. A forked child keeps the locks until that shell exits: no descriptor of the shell holds
# one, so no helper, replacement or worker can inherit it, and the reload needs no fd per mode.
RELOAD_LOCKS='
import contextlib, fcntl, os, select, sys
from pathlib import Path

run, shell, modes = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3:]

def refuse(text):
    with contextlib.suppress(OSError):
        os.write(2, text.encode("utf-8", "backslashreplace") + b"\n")
    os._exit(1)

try:
    # The reloading shell waits for this process, so its pid names it while it runs.
    watched = os.pidfd_open(shell)
    held = []
    for mode in modes:
        held.append(os.open(run / f"{mode}.reload.lock",
                            os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW))
        try:
            fcntl.flock(held[-1], fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            refuse(f"public-market {mode} reload refused: another reload of this mode is running")
    holder = os.fork()
except OSError as error:
    refuse(f"public-market reload refused: reload locks unavailable: {error}")
if holder:
    os._exit(0)
# The holder closes the output of the caller at once and keeps the locks until the shell exits.
quiet = os.open(os.devnull, os.O_RDWR)
for descriptor in (0, 1, 2):
    os.dup2(quiet, descriptor)
os.close(quiet)
select.select([watched], [], [])
os._exit(0)
'

reload_modes() {
    # Each argument is a known or retired mode, listed once (checked by the dispatch).
    private_file "$RUN/startup.log"
    for listed in "$@"; do
        private_file "$RUN/$listed.launcher.lock"
        private_file "$RUN/$listed.reload.lock"
        # A takeover lock is created only when its replacement starts, after the signals, and
        # retiring a mode reads its takeover lock (a waiting replacement holds it); a path
        # private_file would refuse refuses the whole reload now, before any signal.
        private_candidate "$RUN/$listed.takeover.lock" ||
            fail "private file is a symlink or not regular: $RUN/$listed.takeover.lock"
        # The supervisor a reload starts, or its waiting replacement, opens the mode's log only
        # after the signals (private_file, then exec >>); a log it would refuse would leave the
        # signalled mode unsupervised, so it refuses the whole reload now, before any signal.
        retired_mode "$listed" || private_appendable "$RUN/$listed.log" ||
            fail "private file is a symlink, not regular or not appendable: $RUN/$listed.log"
    done
    # One reload of a mode at a time: another reload of any listed mode refuses this one whole.
    "$PY" -I -c "$RELOAD_LOCKS" "$RUN" "$$" "$@" || return 1
    # Every check before any signal: one foreign launcher-lock holder refuses the whole reload.
    pending=
    for listed in "$@"; do
        supervision check "$listed" &
        pending="$pending $!"
    done
    refused=0
    for job in $pending; do
        wait "$job" || refused=1
    done
    [ "$refused" = 0 ] || return 1
    # One SIGTERM to every listed supervisor at once; each helper waits at most STOP_WAIT, so the
    # stops together take one stop wait, not one per mode.
    pending=
    for listed in "$@"; do
        if retired_mode "$listed"; then
            supervision retire "$listed" &
        else
            supervision stop "$listed" &
        fi
        pending="$pending $listed=$!"
    done
    stops=
    retiring=0
    for job in $pending; do
        stop_status=0
        wait "${job#*=}" || stop_status=$?
        stops="$stops ${job%%=*}=$stop_status"
        if retired_mode "${job%%=*}" && [ "$stop_status" != 0 ]; then
            retiring=1
        fi
    done
    # Every start comes before this shell's first write: when the deploy's ssh client has died,
    # a write to its closed pipe can end the shell, and no listed mode may then lack its start.
    # A venue mode starts even while a listed retired live is still stopping: its worker is
    # refused by the live lock and retried by its supervisor (at most MAX_BACKOFF apart) until
    # live exits, so no venue worker writes beside live and none is left unsupervised.
    result=0
    launched=
    unprepared=
    for job in $stops; do
        listed=${job%%=*}
        stop_status=${job#*=}
        if retired_mode "$listed"; then
            [ "$stop_status" = 0 ] || result=1
        elif [ "$stop_status" = "$STILL_STOPPING" ]; then
            # No kill: one replacement in its own session waits, without a timer, for the
            # launcher lock and takes over when the old supervisor exits, so the mode never
            # stays without a supervisor. The reload still exits nonzero: the new text is not
            # running yet.
            if ! private_file_status "$RUN/$listed.takeover.lock"; then
                unprepared="$unprepared $listed"
                result=1
                continue
            fi
            nohup setsid env --default-signal=INT,QUIT,TERM PUBLIC_MARKET_TAKEOVER=1 \
                /bin/sh "$SELF" run "$listed" >>"$RUN/startup.log" 2>&1 </dev/null &
            launched="$launched $listed=waiting=$!"
        elif [ "$stop_status" = 0 ]; then
            nohup setsid env --default-signal=INT,QUIT,TERM /bin/sh "$SELF" run "$listed" \
                >>"$RUN/startup.log" 2>&1 </dev/null &
            launched="$launched $listed=started=$!"
        else
            result=1
        fi
    done
    for job in $launched; do
        outcome=${job#*=}
        if [ "${outcome%%=*}" = waiting ]; then
            printf 'public-market reload replacement requested: %s pid=%s\n' "${job%%=*}" \
                "${outcome#*=}"
        else
            printf 'public-market reload requested: %s pid=%s\n' "${job%%=*}" "${outcome#*=}"
        fi
    done
    for listed in $unprepared; do
        printf '%s %s %s\n' "public-market $listed reload incomplete: cannot prepare its" \
            "takeover lock; the old supervisor still stops and no replacement waits;" \
            "run reload $listed again" >&2
    done
    if [ "$retiring" = 1 ]; then
        for listed in "$@"; do
            venue_mode "$listed" || continue
            printf '%s %s %s\n' "public-market $listed: the retired live has not stopped and" \
                "still holds the lock its worker needs; its supervisor retries the worker" \
                "until live exits" >&2
        done
    fi
    # Each started supervisor or replacement is confirmed at once, at most 10 seconds for all.
    pending=
    for job in $launched; do
        outcome=${job#*=}
        supervision "${outcome%%=*}" "${job%%=*}" "${outcome#*=}" &
        pending="$pending $!"
    done
    for job in $pending; do
        wait "$job" || result=1
    done
    return "$result"
}

case ${1:-start} in
    start)
        [ "$#" -le 1 ] || fail "$USAGE"
        private_file "$RUN/startup.log"
        for mode in $MODES; do
            # Each launcher takes its own kernel flock before creating a worker.
            # Concurrent starts can request candidates; only one per mode admits.
            nohup setsid env --default-signal=INT,QUIT,TERM /bin/sh "$SELF" run "$mode" \
                >>"$RUN/startup.log" 2>&1 </dev/null &
            printf 'public-market startup requested: %s pid=%s\n' "$mode" "$!"
        done
        exit 0
        ;;
    restart)
        [ "$#" = 2 ] || fail 'usage: start-public-market.sh restart archive|liquidations'
        case $2 in archive|liquidations) ;; *) fail 'restart supports only archive|liquidations' ;; esac
        restart_worker "$2"
        exit "$?"
        ;;
    reload)
        [ "$#" -ge 2 ] || fail 'usage: start-public-market.sh reload MODE...'
        shift
        seen=' '
        # Every listed mode is checked before any file, lock or signal.
        for listed in "$@"; do
            known_mode "$listed" || retired_mode "$listed" || fail "unknown mode: $listed"
            case $seen in
                *" $listed "*) fail "mode listed twice: $listed" ;;
            esac
            seen="$seen$listed "
        done
        reload_modes "$@"
        exit "$?"
        ;;
    run)
        [ "$#" = 2 ] || fail 'run requires one closed-set mode'
        mode=$2
        retired_mode "$mode" && fail "retired mode: $mode (reload stops it; nothing starts it)"
        known_mode "$mode" || fail "unknown mode: $mode"
        ;;
    *) fail "$USAGE" ;;
esac

own_session
private_file "$RUN/$mode.launcher.lock"
exec 9>>"$RUN/$mode.launcher.lock"
lock_status=0
if [ "$TAKEOVER" = 1 ]; then
    # Started by a reload whose old supervisor outlasted the stop wait. One replacement per
    # mode waits, without a timer or a kill, for the launcher lock and takes over at its exit.
    private_file "$RUN/$mode.takeover.lock"
    exec 7>>"$RUN/$mode.takeover.lock"
    flock -n -E "$CONFLICT" 7 || lock_status=$?
    if [ "$lock_status" = "$CONFLICT" ]; then
        printf 'public-market replacement already waiting: %s\n' "$mode"
        exit 0
    fi
    [ "$lock_status" = 0 ] || fail "takeover lock refused ($lock_status): $mode"
    printf 'public-market replacement waiting for the launcher lock: %s\n' "$mode"
    flock 9 || fail "launcher lock wait refused: $mode"
    exec 7>&-
else
    flock -n -E "$CONFLICT" 9 || lock_status=$?
    if [ "$lock_status" = "$CONFLICT" ]; then
        printf 'public-market supervisor already running: %s\n' "$mode"
        exit 0
    fi
    [ "$lock_status" = 0 ] || fail "launcher lock refused ($lock_status): $mode"
fi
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
        # The history root comes from the config; outputs stay on the tape. Reconcile reads no
        # symbol list: coverage comes from the history plan (LIVE-DESIGN 9.1).
        exec "$PY" -I "$RECORDER/public_market_reconcile.py" loop --config "$CONFIG" \
            --run-dir "$RUN" --live-root "$DATA/tape/public-market" \
            --output-root "$DATA/tape/public-market" --live-config "$LIVE_CONFIG"
    elif [ "$mode" = deribit ]; then
        exec "$PY" -I "$RECORDER/public_deribit_recorder.py" --root "$DATA/tape/public-market"
    elif [ "$mode" = liquidations ]; then
        exec "$PY" -I "$RECORDER/public_liquidation_recorder.py" --root "$DATA/tape/public-market"
    elif [ "$mode" = archive ]; then
        exec "$PY" -I "$RECORDER/public_market_history.py" loop --config "$CONFIG" --run-dir "$RUN"
    elif [ "$mode" = mirror ] || [ "$mode" = venues ]; then
        exec "$PY" -I "$RECORDER/$mode.py" loop --config "$CONFIG" --run-dir "$RUN"
    elif [ "$mode" = roll ]; then
        exec "$PY" -I "$RECORDER/history_move.py" --config "$CONFIG" roll
    elif [ "$mode" = live-binance ]; then
        # One worker per venue (LIVE-DESIGN 2, 12). The pinned Binance state still reads the
        # pinned inventory; passing it keeps the relocated recorder directory in force.
        exec "$PY" -I "$RECORDER/public_market_recorder.py" live --venue binance \
            --root "$DATA/tape/public-market" --config "$LIVE_CONFIG" --inventory "$INVENTORY"
    elif [ "$mode" = live-bybit ] || [ "$mode" = live-okx ]; then
        exec "$PY" -I "$RECORDER/public_market_recorder.py" live --venue "${mode#live-}" \
            --root "$DATA/tape/public-market" --config "$LIVE_CONFIG"
    else
        # ratios and history never read the pinned inventory.
        exec "$PY" -I "$RECORDER/public_market_recorder.py" "$mode" --root "$DATA/tape/public-market"
    fi
}

retry_pause() {
    [ "$stopping" = 0 ] || return 0
    exec sleep "$pause"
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
    if [ "$mode" = roll ]; then
        # history_move.py roll is one step: every exit, a real failure (status 1, already in the
        # history ledger) included, waits the daily interval. Other modes never depend on it.
        pause=$ROLL_INTERVAL
        printf 'public-market roll step ended: status=%s next_step_seconds=%s\n' \
            "$worker_status" "$pause"
    else
        pause=$backoff
        printf 'public-market worker exited: %s status=%s retry_seconds=%s\n' \
            "$mode" "$worker_status" "$backoff"
    fi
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
