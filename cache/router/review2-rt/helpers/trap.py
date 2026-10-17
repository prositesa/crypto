#!/usr/bin/env python3
# review2-rt helper: rt-trap.py TAG [trap|ignore]. Writes /data/started-TAG, then
# /data/got-SIGNAME-TAG for each of TERM, INT, QUIT, HUP it receives. "trap" exits on TERM;
# "ignore" sets SIGTERM to SIG_IGN (and records nothing for it) and never exits by itself.
import os
import signal
import sys
import time

tag = sys.argv[1]
mode = sys.argv[2] if len(sys.argv) > 2 else "trap"
out = "/data" if os.access("/data", os.W_OK) else "/tmp"


def rec(name):
    with open(f"{out}/{name}-{tag}", "w") as f:
        f.write(f"{os.getpid()} {os.getuid()} {time.time():.2f}\n")


def handler(sig, _frame):
    rec("got-" + signal.Signals(sig).name)
    if mode == "trap" and sig == signal.SIGTERM:
        sys.exit(0)


for s in (signal.SIGTERM, signal.SIGINT, signal.SIGQUIT, signal.SIGHUP):
    signal.signal(s, handler)
if mode == "ignore":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
rec("started")
while True:
    time.sleep(0.5)
