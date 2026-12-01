#!/bin/sh
# Run after every container start (the AUTOSTART entrypoint calls it): starts the tape recorder,
# the five xv workers and the public-market supervisors, each unless it already runs.
# restart_tape_recorder.py reuses it after retiring the tape owner. The history tools (mirror,
# venues, public history, reconcile and the daily rolling-years step) are supervised by
# start-public-market.sh against the history disk; nothing here starts a writer of /data/archive.
# "Already runs" is read from the flock each process holds for its life, never from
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
# Each owns its lock, day files, gzip, summaries and log.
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
# Public streams, ratios, history tools and reconciliation have independent owners.
if [ -f /data/recorder/start-public-market.sh ]; then
  sh /data/recorder/start-public-market.sh || echo "public-market startup FAILED; see /data/recorder/public-market-run/startup.log"
fi
