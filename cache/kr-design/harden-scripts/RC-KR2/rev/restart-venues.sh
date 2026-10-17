#!/bin/sh
# Restart the venues archive (venues.py) so that freshly deployed files take effect (kr-design PLAN.md
# LA-KR6). Run by `scripts/sync_state.py deploy` as the restart of the venues group (sh <this file>), or by
# hand. Idempotent; it never deletes a data file and never uses pgrep/pkill:
#  1. finds the running venues processes by their locks: every process whose /proc/<pid>/fd entries link
#     to exactly <ROOT>/.venues.lock or <ROOT>/.venues-loop.lock while that lock is held. The pid line
#     each lock file holds (RC-KR2) must be one of them, and each one must be this venues.py (its
#     /proc/<pid>/cmdline names $APP). Otherwise it REFUSES and stops nothing (exit 2);
#  2. sends each of them SIGTERM and waits until held() reports both locks free (at most RESTART_WAIT_S,
#     default 30 s; still held: exit 1, nothing started). The Bybit/OKX/Kraken fetch resumes from its
#     manifests and ledgers;
#  3. runs start-venues.sh and requires its "started" lines: "venues: sync loop started" and, when an
#     enabled venue has no manifests/<venue>.complete, a "venues: fetch ... started" line naming every
#     such venue (kraken on its first deploy); "already running" or "already runs" is a failure; within
#     RESTART_VERIFY_S (default 10 s) the pid on the pid line of .venues-loop.lock must have that file open
#     (read through /proc, never with held(), whose short flock could make a starting loop exit);
#  4. if the start failed: stops what it started, puts back each <file>.sync-prev of the group (this
#     script, start-venues.sh, <ROOT>/venues.enabled, venues.py) that the deploy wrote in the last
#     RESTART_PREV_MAX_AGE_S (default 1800 s; an older one belongs to an earlier deploy and stays), starts
#     again with the old files and exits 1, so the deploy reports "restart failed" (an alarm for the lead).
# Paths as in start-venues.sh: VENUES_ROOT (default /data/archive), VENUES_PY (default
# /data/recorder/venv/bin/python), VENUES_APP (default: venues.py next to this script).
ROOT="${VENUES_ROOT:-/data/archive}"
PY="${VENUES_PY:-/data/recorder/venv/bin/python}"
HERE=$(cd "$(dirname "$0")" && pwd) || exit 1
APP="${VENUES_APP:-$HERE/venues.py}"
START="$HERE/start-venues.sh"
WAIT_S="${RESTART_WAIT_S:-30}"
VERIFY_S="${RESTART_VERIFY_S:-10}"
PREV_MAX_AGE_S="${RESTART_PREV_MAX_AGE_S:-1800}"
VENUES_ROOT="$ROOT"
export VENUES_ROOT

say() { echo "restart-venues: $*"; }
verdict() {  # the last line, on stderr too: the deploy reports the last line of stderr
  say "$1"
  echo "restart-venues: $1" >&2
}

held() {  # exit 0 when a running process holds the flock on file $1 (a missing file is not held)
  "$PY" -I -c 'import fcntl, sys
try:
    f = open(sys.argv[1], "rb")
    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    sys.exit(0)
except OSError:
    pass
sys.exit(1)' "$1"
}

holders() {  # the pids whose open files include exactly the file $1 (an absolute, resolved path)
  found=""
  for fd in /proc/[0-9]*/fd/*; do
    [ "$(readlink "$fd" 2>/dev/null)" = "$1" ] || continue
    p=${fd#/proc/}
    p=${p%%/*}
    case " $found " in *" $p "*) ;; *) found="$found $p" ;; esac
  done
  echo $found
}

is_app() {  # exit 0 when pid $1 runs $APP (its full path, or its name with the process's cwd in its folder)
  line=" $(tr '\000' ' ' < "/proc/$1/cmdline" 2>/dev/null) "
  case "$line" in *" $APP "*) return 0 ;; esac
  if [ "$(readlink "/proc/$1/cwd" 2>/dev/null)" = "$(cd "$(dirname "$APP")" 2>/dev/null && pwd -P)" ]; then
    name=$(basename "$APP")
    case "$line" in *" $name "*|*" ./$name "*) return 0 ;; esac
  fi
  return 1
}

locks() {  # the two lock files, by their resolved path (what /proc/<pid>/fd links to)
  if [ -d "$ROOT" ]; then
    real=$(cd "$ROOT" && pwd -P) || return 1
  else
    real="$ROOT"
  fi
  echo "$real/.venues.lock $real/.venues-loop.lock"
}

stop_all() {  # exit 0 when no lock is held any more; exit 2 refused (nothing stopped); exit 1 timeout
  LOCKS=$(locks) || return 2
  PIDS=""
  for lock in $LOCKS; do
    held "$lock" || continue
    hs=$(holders "$lock")
    if [ -z "$hs" ]; then
      say "REFUSED: $lock is held but no process with it open is visible in /proc; nothing stopped"
      return 2
    fi
    pid=$(head -n 1 "$lock" 2>/dev/null | tr -cd '0-9')
    if [ -n "$pid" ]; then
      case " $hs " in
        *" $pid "*) ;;
        *) say "REFUSED: $lock names pid $pid, which does not hold it (held by:$hs); nothing stopped"; return 2 ;;
      esac
    fi
    for p in $hs; do
      if ! is_app "$p"; then
        say "REFUSED: pid $p holds $lock but is not $APP ($(tr '\000' ' ' < "/proc/$p/cmdline" 2>/dev/null)); nothing stopped"
        return 2
      fi
      case " $PIDS " in *" $p "*) ;; *) PIDS="$PIDS $p" ;; esac
    done
  done
  for p in $PIDS; do
    say "SIGTERM to pid $p"
    kill -TERM "$p" 2>/dev/null
  done
  n=0
  while :; do
    busy=""
    for lock in $LOCKS; do
      if held "$lock"; then busy="$busy $lock"; fi
    done
    [ -z "$busy" ] && return 0
    if [ "$n" -ge "$WAIT_S" ]; then
      say "still held after ${WAIT_S} s:$busy"
      return 1
    fi
    sleep 1
    n=$((n + 1))
  done
}

runs() {  # exit 0 when the pid on the pid line of lock $1 has that file open. Read WITHOUT taking the lock:
  # held() takes it for an instant, and a loop starting in that instant would find it taken and exit.
  pid=$(head -n 1 "$1" 2>/dev/null | tr -cd '0-9')
  [ -n "$pid" ] || return 1
  case " $(holders "$1") " in *" $pid "*) return 0 ;; esac
  return 1
}

missing_venues() {  # the enabled venues without manifests/<venue>.complete, as start-venues.sh reads them
  if [ -f "$ROOT/venues.enabled" ]; then
    enabled=""
    for name in $(sed 's/,/ /g' "$ROOT/venues.enabled" | tr -d '\r'); do
      case "$name" in bybit|okx|kraken) enabled="$enabled $name" ;; esac
    done
  else
    enabled="okx"
  fi
  out=""
  for venue in $enabled; do
    [ -f "$ROOT/manifests/$venue.complete" ] || out="$out $venue"
  done
  echo $out
}

start_checked() {  # run start-venues.sh, print its lines, exit 0 only when every expected line is there
  expect=$(missing_venues)
  started=$(sh "$START" 2>&1)
  code=$?
  printf '%s\n' "$started"
  bad=0
  if [ "$code" -ne 0 ]; then say "start-venues.sh exited $code"; bad=1; fi
  if printf '%s\n' "$started" | grep -q 'already run'; then
    say "a part was already running after the stop"
    bad=1
  fi
  if ! printf '%s\n' "$started" | grep -q '^venues: sync loop started'; then
    say "no 'venues: sync loop started' line"
    bad=1
  fi
  if [ -n "$expect" ]; then
    fetch=$(printf '%s\n' "$started" | grep '^venues: fetch .* started' | head -n 1)
    for venue in $expect; do
      case "$fetch " in
        *" $venue "*) ;;
        *) say "no 'venues: fetch ... started' line naming $venue"; bad=1 ;;
      esac
    done
  fi
  [ "$bad" -eq 0 ] || return 1
  n=0
  loop_lock="$(cd "$ROOT" && pwd -P)/.venues-loop.lock"
  until runs "$loop_lock"; do
    if [ "$n" -ge "$VERIFY_S" ]; then
      say "the sync loop did not take $loop_lock within ${VERIFY_S} s (see $ROOT/venues.out)"
      return 1
    fi
    sleep 1
    n=$((n + 1))
  done
  return 0
}

put_back() {  # move this deploy's <file>.sync-prev back over <file>; nothing is deleted
  now=$(date +%s)
  for f in "$HERE/restart-venues.sh" "$START" "$ROOT/venues.enabled" "$APP"; do
    [ -f "$f.sync-prev" ] || continue
    age=$((now - $(stat -c %Z "$f.sync-prev")))
    if [ "$age" -le "$PREV_MAX_AGE_S" ]; then
      if mv -f "$f.sync-prev" "$f"; then say "put back $f"; else say "could not put back $f"; fi
    else
      say "kept $f: its .sync-prev is ${age} s old, from an earlier deploy"
    fi
  done
}

if [ ! -f "$START" ] || [ ! -f "$APP" ] || [ ! -x "$PY" ]; then
  verdict "REFUSED: $START, $APP or $PY is missing; nothing stopped"
  exit 2
fi

stop_all
case $? in
  0) ;;
  2) verdict "REFUSED: a lock's holder is not the expected venues process; nothing stopped, nothing started"; exit 2 ;;
  *) verdict "FAILED: the venues locks did not come free; nothing started"; exit 1 ;;
esac

if start_checked; then
  verdict "restarted"
  exit 0
fi

say "the start failed; stopping what it started and putting back the previous files"
stop_all
case $? in
  0) ;;
  2) verdict "FAILED and REFUSED to stop what the failed start left; files not put back"; exit 1 ;;
  *) verdict "FAILED and the locks did not come free; files not put back"; exit 1 ;;
esac
put_back
sh "$START" 2>&1
verdict "restart FAILED; started again with the previous files (an alarm for the lead)"
exit 1
