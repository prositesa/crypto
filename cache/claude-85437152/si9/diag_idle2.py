import os
import platform
import signal
import subprocess
import sys
import time

root = os.getcwd()
code = (
    "import os, sys, signal\n"
    f"sys.path[:0] = [{root + '/src'!r}, {root!r}]\n"
    "from deploy.router import supervisor_image as image\n"
    "sys.stdout.write('ready\\n')\n"
    "sys.stdout.flush()\n"
    "result = image._workshop_idle()\n"
    "mask = signal.pthread_sigmask(signal.SIG_BLOCK, ())\n"
    "sys.stdout.write('returned %r mask %r\\n' % (result, sorted(int(s) for s in mask)))\n"
)
keys = ("State", "SigBlk")
print("machine", platform.machine(), "kernel", platform.release())
child = subprocess.Popen([sys.executable, "-I", "-B", "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
print("ready line", child.stdout.readline())
for i in range(3):
    time.sleep(0.2)
    status = open(f"/proc/{child.pid}/status", encoding="utf-8").read()
    print(i, [line for line in status.splitlines() if line.startswith(keys)])
    for name in ("syscall", "wchan"):
        try:
            print("  ", name, open(f"/proc/{child.pid}/{name}", encoding="utf-8").read().split()[:1])
        except OSError as error:
            print("  ", name, "error", error)
child.send_signal(signal.SIGTERM)
out, err = child.communicate(timeout=10)
print("rc", child.returncode, "out", out, "err", err[-3000:])
