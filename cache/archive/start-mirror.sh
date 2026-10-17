#!/usr/bin/env bash
# Start the archive mirror for a stage in the background (one instance; see mirror.py). Nothing starts
# while a mirror process holds /data/archive/.lock (checked through the lock itself: a pgrep -f pattern
# can match the shell that runs it).
set -eu
STAGE="${1:-1}"
PY=/data/recorder/venv/bin/python
mkdir -p /data/archive
cd /data/archive
# exit 0 when a running process holds the flock on the file (a missing file is not held)
if "$PY" -I -c 'import fcntl, sys
try:
    f = open(sys.argv[1], "rb")
    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    sys.exit(0)
except OSError:
    pass
sys.exit(1)' /data/archive/.lock; then
  echo "a mirror process already runs (it holds /data/archive/.lock); stage $STAGE not started"
  exit 0
fi
nohup setsid "$PY" -I /data/archive/mirror.py fetch "$STAGE" >> /data/archive/mirror.out 2>&1 < /dev/null &
echo "mirror stage $STAGE started (pid $!)"
