"""Concurrent starts and killed-writer probes. Scratch only."""
import shutil
import subprocess
import sys
import time
from pathlib import Path

from trader.store import Store, StoreError, DatabaseSettings, SynchronousMode
from trader_domain.clock import SystemClock

PY = sys.executable
CHILD = r"C:\Users\NSDAA\CRYPTO\.cache\rev-safety\store_child.py"
ROOT = Path(r"C:\Users\NSDAA\CRYPTO\.cache\rev-safety\race")
if ROOT.exists():
    shutil.rmtree(ROOT)
ROOT.mkdir(parents=True)


def spawn(mode, db, go, release):
    return subprocess.Popen([PY, "-I", CHILD, mode, str(db), str(go), str(release)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")


def race(rounds=12, n=8):
    bad = 0
    for r in range(rounds):
        d = ROOT / f"r{r}"
        d.mkdir()
        db, go, rel = d / "core.db", d / "go", d / "release"
        procs = [spawn("hold", db, go, rel) for _ in range(n)]
        time.sleep(1.5)  # let interpreters boot (scratch script, not project code)
        go.write_text("go", encoding="utf-8")
        outs = []
        # wait for all to print their first line
        for p in procs:
            outs.append(p.stdout.readline().strip())
        rel.write_text("r", encoding="utf-8")
        for p in procs:
            p.wait(timeout=60)
        acquired = sum(o.startswith("ACQUIRED") for o in outs)
        refused = sum(o.startswith("REFUSED") for o in outs)
        other = n - acquired - refused
        if acquired != 1 or other:
            bad += 1
        print(f"round {r}: acquired={acquired} refused={refused} other={other}", [o[:60] for o in outs if not o.startswith(("ACQ", "REF"))])
    print("bad rounds:", bad)


def kill_test(kind):
    d = ROOT / f"kill-{kind}"
    d.mkdir()
    db, go, rel = d / "core.db", d / "go", d / "release"
    p = spawn("txn-kill", db, go, rel)
    time.sleep(1.5)
    go.write_text("go", encoding="utf-8")
    first = p.stdout.readline().strip()
    mid = p.stdout.readline().strip()
    t0 = time.perf_counter()
    if kind == "kill":
        p.kill()
    else:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    p.wait()
    t_dead = time.perf_counter()
    with Store(SystemClock()) as st:
        try:
            w = st.open_writer(DatabaseSettings(path=db, synchronous=SynchronousMode.FULL))
            t_open = time.perf_counter()
            rows = w.query("SELECT count(*) FROM t")
            ic = w.query("PRAGMA integrity_check")
            print(f"{kind}: first={first!r} mid={mid!r} reopen OK after {(t_open - t_dead) * 1000:.0f} ms; "
                  f"unclean={w.previous_exit_unclean} holder={w.lock_acquisition.previous_holder} rows={rows} integrity={ic} grade={st.latest_grade.grade.value}")
        except StoreError as e:
            print(f"{kind}: REOPEN REFUSED right after kill: {type(e).__name__}: {str(e)[:160]}")
            # retry with wait
            try:
                w = st.open_writer(DatabaseSettings(path=db, synchronous=SynchronousMode.FULL), wait_for_dead_holder=True)
                print("   with wait_for_dead_holder: OK")
            except StoreError as e2:
                print("   with wait_for_dead_holder: STILL REFUSED", str(e2)[:100])


if __name__ == "__main__":
    which = sys.argv[1]
    if which == "race":
        race(int(sys.argv[2]), int(sys.argv[3]))
    else:
        for _ in range(int(sys.argv[2])):
            kill_test(which)
            shutil.rmtree(ROOT / f"kill-{which}")
