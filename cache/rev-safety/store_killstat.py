"""Statistics: how often is the writer lock still refused right after a killed holder is reaped?"""
import shutil
import subprocess
import sys
import time
from pathlib import Path

from trader.store import Store, StoreError, DatabaseSettings, SynchronousMode
from trader_domain.clock import SystemClock

PY = sys.executable
CHILD = r"C:\Users\NSDAA\CRYPTO\.cache\rev-safety\store_child.py"
ROOT = Path(r"C:\Users\NSDAA\CRYPTO\.cache\rev-safety\killstat")
if ROOT.exists():
    shutil.rmtree(ROOT)
ROOT.mkdir(parents=True)


def one(mode, i, how):
    d = ROOT / f"{mode}-{how}-{i}"
    d.mkdir()
    db, go, rel = d / "core.db", d / "go", d / "release"
    p = subprocess.Popen([PY, "-I", CHILD, mode, str(db), str(go), str(rel)],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    go.write_text("go", encoding="utf-8")
    p.stdout.readline()
    if mode == "txn-kill":
        p.stdout.readline()
    if how == "kill":
        p.kill()
    else:
        subprocess.run(["taskkill", "/F", "/PID", str(p.pid)], capture_output=True)
    p.wait()
    refused_immediately = 0
    attempts = 0
    t0 = time.perf_counter()
    st = Store(SystemClock())
    while True:
        attempts += 1
        try:
            st.open_writer(DatabaseSettings(path=db, synchronous=SynchronousMode.FULL))
            break
        except StoreError:
            refused_immediately += 1
            if time.perf_counter() - t0 > 30:
                break
    dt = (time.perf_counter() - t0) * 1000
    st.close()
    return refused_immediately, dt


for mode in ("hold", "txn-kill"):
    for how in ("kill", "taskkill"):
        fails = 0
        worst = 0.0
        n = int(sys.argv[1])
        for i in range(n):
            r, dt = one(mode, i, how)
            fails += 1 if r else 0
            worst = max(worst, dt)
        print(f"{mode:9s} {how:9s}: first attempt refused in {fails}/{n}; worst time to acquire {worst:.0f} ms", flush=True)
