# writes /data/got-<name>-<SIG> when SIGTERM, SIGINT or SIGHUP arrives, then exits
import os, signal, sys, time
name = sys.argv[1]
def handler(signum, frame):
    with open(f"/data/got-{name}-{signal.Signals(signum).name}", "w") as f:
        f.write("x"); f.flush(); os.fsync(f.fileno())
    os._exit(0)
for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
    signal.signal(s, handler)
open(f"/data/started-{name}", "w").close()
while True:
    time.sleep(30)
