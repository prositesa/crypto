# Throwaway: does RLIMIT_DATA count glibc thread stacks (8 MiB default each)? No network.
import resource, threading, sys, time, ssl, http.server, socketserver
lim = int(sys.argv[1]) * 1024 * 1024
resource.setrlimit(resource.RLIMIT_DATA, (lim, lim))
def vm():
    for l in open('/proc/self/status'):
        if l.startswith(('VmData', 'VmRSS', 'VmStk')): print(' ', l.strip())
print("RLIMIT_DATA MiB", sys.argv[1], "RLIMIT_STACK", resource.getrlimit(resource.RLIMIT_STACK))
vm()
ev = threading.Event(); n = 0
try:
    while n < 64:
        t = threading.Thread(target=ev.wait, daemon=True); t.start(); n += 1
except Exception as e:
    print("thread", n + 1, "failed:", type(e).__name__, e)
print("threads started:", n); vm(); ev.set()
