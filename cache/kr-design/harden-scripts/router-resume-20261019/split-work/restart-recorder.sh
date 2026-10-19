#!/bin/sh
# Restart tape_recorder.py and five xv workers: --venue binance|bybit|okx and
# --worker kraken-btc-eth|kraken-other (kr-design PLAN.md LA-KR7). Stop legacy Kraken too during migration.
# Run by `scripts/sync_state.py deploy` as the restart of the recorder group (sh <this file>), or by hand.
# Idempotent; it never deletes a data file and never uses pgrep/pkill:
#  1. finds the running processes by their locks: every process whose /proc/<pid>/fd entries link to
#     exactly /data/tape/.lock or /data/tape/.xv-<venue>.lock while that lock is held. The pid line each
#     lock file holds must be one of them, and each one must be the expected program (/proc/<pid>/cmdline
#     names tape_recorder.py, xv_tops.py --venue <venue>, or xv_tops.py --worker <partition>).
#     Split workers hold a shared legacy Kraken gate and independently validated exclusive own pid locks.
#     Otherwise it REFUSES and stops nothing (exit 2);
#  2. sends each of them SIGTERM and waits until held() reports every lock free (at most RESTART_WAIT_S,
#     default 15 s; still held: exit 1, nothing started). Each stream writes its gap rows;
#  3. runs start-recorder.sh and requires "recorder started" plus the five "xv tops recorder started
#     (<venue>)" lines; "already running" or "FAILED to start" for any of them is a failure (the lines of
#     the archive mirror and of start-venues.sh, which start-recorder.sh also runs, are not judged here);
#  4. if the start failed: stops what it started, puts back each <file>.sync-prev of the group (this script,
#     start-recorder.sh, tape_recorder.py, xv_tops.py) that the deploy wrote in the last
#     RESTART_PREV_MAX_AGE_S (default 1800 s; an older one belongs to an earlier deploy and stays), starts
#     again with the old files and exits 1, so the deploy reports "restart failed" (an alarm for the lead).
PY=/data/recorder/venv/bin/python
DIR=/data/recorder
TAPE=/data/tape
START="$DIR/start-recorder.sh"
XV_VENUES="binance bybit okx kraken-btc-eth kraken-other"
STOP_VENUES="binance bybit okx kraken kraken-btc-eth kraken-other"
WAIT_S="${RESTART_WAIT_S:-15}"
PREV_MAX_AGE_S="${RESTART_PREV_MAX_AGE_S:-1800}"

say() { echo "restart-recorder: $*"; }
verdict() {  # the last line, on stderr too: the deploy reports the last line of stderr
  say "$1"
  echo "restart-recorder: $1" >&2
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

is_prog() {  # exit 0 when pid $1 runs program $2 with the words $3 right after it (full path, or name in its cwd)
  line=" $(tr '\000' ' ' < "/proc/$1/cmdline" 2>/dev/null) "
  want="$2${3:+ $3}"
  case "$line" in *" $want "*) return 0 ;; esac
  if [ "$(readlink "/proc/$1/cwd" 2>/dev/null)" = "$(cd "$(dirname "$2")" 2>/dev/null && pwd -P)" ]; then
    name=$(basename "$2")${3:+ $3}
    case "$line" in *" $name "*|*" ./$name "*) return 0 ;; esac
  fi
  return 1
}

tape_dir() {  # the tape folder by its resolved path (what /proc/<pid>/fd links to)
  if [ -d "$TAPE" ]; then (cd "$TAPE" && pwd -P); else echo "$TAPE"; fi
}

stop_all() {  # exit 0 when no lock is held any more; exit 2 refused (nothing stopped); exit 1 timeout
  real=$(tape_dir)
  LOCKS="$real/.lock"
  for v in $STOP_VENUES; do LOCKS="$LOCKS $real/.xv-$v.lock"; done
  PIDS=""
  for lock in $LOCKS; do
    held "$lock" || continue
    case "$lock" in
      */.lock) prog="$DIR/tape_recorder.py"; words="" ;;
      *) v=${lock##*/.xv-}; v=${v%.lock}; prog="$DIR/xv_tops.py"
         case "$v" in kraken-*) words="--worker $v" ;; *) words="--venue $v" ;; esac ;;
    esac
    hs=$(holders "$lock")
    if [ -z "$hs" ]; then
      say "REFUSED: $lock is held but no process with it open is visible in /proc; nothing stopped"
      return 2
    fi
    # The legacy Kraken lock is an EX pid lock for the old process OR an SH gate for new workers.
    # A shared gate never rewrites its stale pid line. Every recognized new holder must separately
    # own its own pid lock; any unknown holder or mixed old/new set refuses before any SIGTERM.
    old_gate=""; new_gate=""
    if [ "$lock" = "$real/.xv-kraken.lock" ]; then
      for p in $hs; do
        if is_prog "$p" "$DIR/xv_tops.py" "--venue kraken"; then
          old_gate=1
        else
          own=""
          for worker in kraken-btc-eth kraken-other; do
            if is_prog "$p" "$DIR/xv_tops.py" "--worker $worker"; then own="$real/.xv-$worker.lock"; break; fi
          done
          own_pid=""
          [ -z "$own" ] || own_pid=$(head -n 1 "$own" 2>/dev/null | tr -cd '0-9')
          if [ -z "$own" ] || [ "$own_pid" != "$p" ] || ! held "$own"; then
            say "REFUSED: shared Kraken gate holder $p has no matching worker pid lock; nothing stopped"
            return 2
          fi
          case " $(holders "$own") " in
            *" $p "*) new_gate=1 ;;
            *) say "REFUSED: shared Kraken gate holder $p does not own $own; nothing stopped"; return 2 ;;
          esac
        fi
      done
      if [ -n "$old_gate" ] && [ -n "$new_gate" ]; then
        say "REFUSED: legacy and split Kraken holders mixed; nothing stopped"; return 2
      fi
    fi
    pid=""
    [ -n "$new_gate" ] || pid=$(head -n 1 "$lock" 2>/dev/null | tr -cd '0-9')
    if [ -n "$pid" ]; then
      case " $hs " in
        *" $pid "*) ;;
        *) say "REFUSED: $lock names pid $pid, which does not hold it (held by:$hs); nothing stopped"; return 2 ;;
      esac
    fi
    for p in $hs; do
      if [ -z "$new_gate" ] && ! is_prog "$p" "$prog" "$words"; then
        say "REFUSED: pid $p holds $lock but is not $prog${words:+ $words} ($(tr '\000' ' ' < "/proc/$p/cmdline" 2>/dev/null)); nothing stopped"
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

start_checked() {  # run start-recorder.sh, print its lines, exit 0 only when every expected line is there
  started=$(sh "$START" 2>&1)
  code=$?
  printf '%s\n' "$started"
  bad=0
  if [ "$code" -ne 0 ]; then say "start-recorder.sh exited $code"; bad=1; fi
  if printf '%s\n' "$started" | grep -q -e '^recorder already running' -e '^recorder FAILED' -e '^xv tops recorder already running' -e '^xv tops recorder FAILED'; then
    say "the recorder or an xv tops process was already running or failed to start"
    bad=1
  fi
  if ! printf '%s\n' "$started" | grep -q -x 'recorder started'; then
    say "no 'recorder started' line"
    bad=1
  fi
  for v in $XV_VENUES; do
    if ! printf '%s\n' "$started" | grep -q -x -F "xv tops recorder started ($v)"; then
      say "no 'xv tops recorder started ($v)' line"
      bad=1
    fi
  done
  return $bad
}

put_back() {  # move this deploy's <file>.sync-prev back over <file>; nothing is deleted
  now=$(date +%s)
  # Preserve the generic four-file rollback for future tape-only changes. The lead verifies
  # unrelated prior .sync-prev ages before this split deployment; the existing age bound applies.
  for f in "$DIR/restart-recorder.sh" "$START" "$DIR/tape_recorder.py" "$DIR/xv_tops.py"; do
    [ -f "$f.sync-prev" ] || continue
    age=$((now - $(stat -c %Z "$f.sync-prev")))
    if [ "$age" -le "$PREV_MAX_AGE_S" ]; then
      if mv -f "$f.sync-prev" "$f"; then say "put back $f"; else say "could not put back $f"; fi
    else
      say "kept $f: its .sync-prev is ${age} s old, from an earlier deploy"
    fi
  done
}

if [ ! -f "$START" ] || [ ! -f "$DIR/tape_recorder.py" ] || [ ! -f "$DIR/xv_tops.py" ] || [ ! -x "$PY" ]; then
  verdict "REFUSED: $START, $DIR/tape_recorder.py, $DIR/xv_tops.py or $PY is missing; nothing stopped"
  exit 2
fi

stop_all
case $? in
  0) ;;
  2) verdict "REFUSED: a lock's holder is not the expected recorder process; nothing stopped, nothing started"; exit 2 ;;
  *) verdict "FAILED: the recorder locks did not come free; nothing started"; exit 1 ;;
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
