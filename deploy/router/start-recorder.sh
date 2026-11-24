#!/bin/sh
# Run after every container start (the router's start-trader-vps script calls it): starts the tape
# recorder, resumes an unfinished archive stage 1 at once, and starts the archive sync loop, each unless
# it already runs. "Already runs" is read from the flock each process holds for its life, never from
# pgrep -f (a pattern can match the shell that runs it).
PY=/data/recorder/venv/bin/python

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

if held /data/tape/.lock; then
  echo "recorder already running"
else
  cd /data/recorder || exit 1
  nohup setsid "$PY" -I /data/recorder/tape_recorder.py >/dev/null 2>&1 < /dev/null &
  sleep 2
  if held /data/tape/.lock; then echo "recorder started"; else echo "recorder FAILED to start; see /data/tape/recorder.log"; fi
fi
# Five xv workers: three venues and the disjoint Kraken BTC/ETH and other-eleven partitions.
# Each owns its lock, day files, gzip, summaries and log. Kraken workers share a read-only legacy gate.
if [ -f /data/recorder/xv_tops.py ]; then
  for v in binance bybit okx kraken-btc-eth kraken-other; do
    if held "/data/tape/.xv-$v.lock"; then
      echo "xv tops recorder already running ($v)"
    else
      cd /data/recorder || exit 1
      case "$v" in kraken-*) option=--worker ;; *) option=--venue ;; esac
      nohup setsid "$PY" -I /data/recorder/xv_tops.py "$option" "$v" >/dev/null 2>&1 < /dev/null &
      sleep 2
      if held "/data/tape/.xv-$v.lock"; then echo "xv tops recorder started ($v)"; else echo "xv tops recorder FAILED to start ($v); see /data/tape/xv/$v.log"; fi
    fi
  done
fi
# archive mirror: an unfinished stage 1 resumes now from its existing manifest (no re-listing); the
# nightly sync loop (15:30 UTC) re-lists only completed stages
if [ -f /data/archive/mirror.py ]; then
  if [ ! -f /data/archive/manifests/stage1.complete ]; then
    if held /data/archive/.lock; then
      echo "archive fetch already running"
    else
      nohup setsid "$PY" -I /data/archive/mirror.py fetch 1 >> /data/archive/mirror.out 2>&1 < /dev/null &
      echo "archive stage 1 fetch started (pid $!)"
    fi
  fi
  if held /data/archive/.loop.lock; then
    echo "archive sync loop already running"
  else
    nohup setsid "$PY" -I /data/archive/mirror.py loop >> /data/archive/mirror.out 2>&1 < /dev/null &
    echo "archive sync loop started"
  fi
fi
# Bybit/OKX history mirror (venues.py): enabled venues from /data/archive/venues.enabled, OKX only without it
if [ -f /data/archive/start-venues.sh ]; then
  sh /data/archive/start-venues.sh
fi

# Public streams, ratios, nightly archives and reconciliation have independent owners.
if [ -f /data/recorder/start-public-market.sh ]; then
  sh /data/recorder/start-public-market.sh || echo "public-market startup FAILED; see /data/recorder/public-market-run/startup.log"
fi
