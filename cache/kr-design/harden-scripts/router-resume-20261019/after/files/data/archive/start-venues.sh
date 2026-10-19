#!/bin/sh
# Start the Bybit/OKX/Kraken history mirror (venues.py) in the background:
#  - a fetch of every ENABLED venue whose manifests/<venue>.complete is missing (the first download, or
#    one a restart cut off: it resumes and skips what is already verified), unless a venues process
#    already holds <ROOT>/.venues.lock (a running fetch or sync does the same work);
#  - the daily sync loop (16:00 UTC), unless it already runs (it holds <ROOT>/.venues-loop.lock).
# Enabled venues: <ROOT>/venues.enabled (names separated by commas, spaces or lines); OKX only when the
# file is missing (Bybit waits for the user's decision about its terms; Kraken runs only when named).
# "Already runs" is read from the flock each process holds for its life, never from pgrep -f (a pattern
# can match the shell that runs it). Separate from the Binance mirror's locks (.lock, .loop.lock).
# Paths: VENUES_ROOT (default /data/archive), VENUES_PY (default /data/recorder/venv/bin/python),
# VENUES_APP (default: venues.py next to this script).
ROOT="${VENUES_ROOT:-/data/archive}"
PY="${VENUES_PY:-/data/recorder/venv/bin/python}"
HERE=$(cd "$(dirname "$0")" && pwd) || exit 1
APP="${VENUES_APP:-$HERE/venues.py}"
VENUES_ROOT="$ROOT"
export VENUES_ROOT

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

if [ ! -f "$APP" ]; then
  echo "venues: $APP not found; nothing started"
  exit 1
fi
mkdir -p "$ROOT" || exit 1

if [ -f "$ROOT/venues.enabled" ]; then
  ENABLED=""
  for name in $(sed 's/,/ /g' "$ROOT/venues.enabled" | tr -d '\r'); do
    case "$name" in bybit|okx|kraken) ENABLED="$ENABLED $name" ;; esac
  done
else
  ENABLED="okx"
fi

missing=""
for venue in $ENABLED; do
  [ -f "$ROOT/manifests/$venue.complete" ] || missing="$missing $venue"
done
if [ -n "$missing" ]; then
  if held "$ROOT/.venues.lock"; then
    echo "venues: a fetch or sync already runs (it holds $ROOT/.venues.lock); fetch$missing not started"
  else
    # $missing is a list of plain venue names (bybit, okx, kraken): split on purpose
    nohup setsid "$PY" -I "$APP" fetch $missing >> "$ROOT/venues.out" 2>&1 < /dev/null &
    echo "venues: fetch$missing started (pid $!)"
  fi
fi
if held "$ROOT/.venues-loop.lock"; then
  echo "venues: sync loop already running"
else
  nohup setsid "$PY" -I "$APP" loop >> "$ROOT/venues.out" 2>&1 < /dev/null &
  echo "venues: sync loop started (pid $!)"
fi
