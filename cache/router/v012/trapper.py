# Like ../regress/trapper.py, but it records EVERY stop signal it gets: /data/got-<name>-<SIG>
# for each of SIGTERM, SIGINT and SIGHUP, and exits 0.3 s after the first one. The 0.1.1 helper
# exited on the first signal, so in tmux the server's SIGHUP (tmux hangs up its panes when it
# gets SIGTERM) could win the race against PID 1's own SIGTERM and hide it.
import os, signal, sys, time
name = sys.argv[1]
first = []
def handler(signum, frame):
    with open(f"/data/got-{name}-{signal.Signals(signum).name}", "w") as f:
        f.write("x"); f.flush(); os.fsync(f.fileno())
    if not first:
        first.append(time.monotonic())
for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
    signal.signal(s, handler)
open(f"/data/started-{name}", "w").close()
while True:
    if first and time.monotonic() - first[0] >= 0.3:
        os._exit(0)
    time.sleep(0.05)
