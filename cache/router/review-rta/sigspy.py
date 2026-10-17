# logs every catchable signal it receives to /tmp/sigspy-<name>.log, lives 20 s
import os, signal, sys, time
name = sys.argv[1]
log = open(f"/tmp/sigspy-{name}.log", "a", buffering=1)
log.write(f"start pid={os.getpid()} sid={os.getsid(0)} pgid={os.getpgid(0)}\n")
def h(n, f):
    log.write(f"got {signal.Signals(n).name} at {time.monotonic():.1f}\n")
for s in signal.valid_signals():
    if s not in (signal.SIGKILL, signal.SIGSTOP, signal.SIGCHLD):
        try: signal.signal(s, h)
        except (OSError, ValueError): pass
end = time.monotonic() + 20
while time.monotonic() < end:
    time.sleep(0.2)
log.write("normal end\n")
