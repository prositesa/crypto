# ignores SIGTERM, SIGINT and SIGHUP: only SIGKILL ends it
import signal, time
for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
    signal.signal(s, signal.SIG_IGN)
open("/data/started-ignorer", "w").close()
while True:
    time.sleep(30)
