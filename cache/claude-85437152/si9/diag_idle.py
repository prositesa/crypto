import os
import subprocess
import sys
import time

root = os.getcwd()
code = (
    "import os, sys\n"
    f"sys.path[:0] = [{root + '/src'!r}, {root!r}]\n"
    "from deploy.router import supervisor_image as image\n"
    "sys.stdout.write('ready\\n')\n"
    "sys.stdout.flush()\n"
    "result = image._workshop_idle()\n"
    "sys.stdout.write('returned %r\\n' % result)\n"
)
keys = ("State", "SigBlk", "SigIgn", "SigCgt", "Threads", "SigPnd", "ShdPnd")
print("parent", [line for line in open("/proc/self/status", encoding="utf-8").read().splitlines() if line.startswith(keys)])
child = subprocess.Popen([sys.executable, "-I", "-B", "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
print("ready line", child.stdout.readline())
for i in range(5):
    time.sleep(0.2)
    try:
        status = open(f"/proc/{child.pid}/status", encoding="utf-8").read()
        print(i, [line for line in status.splitlines() if line.startswith(keys)])
    except OSError as error:
        print(i, "status error", error)
    print("poll", child.poll())
child.kill()
out, err = child.communicate(timeout=10)
print("rc", child.returncode, "out", out, "err", err[-3000:])
print("python", sys.executable, sys.version)
