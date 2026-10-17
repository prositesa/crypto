import subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.unit.store.support import start_child
from trader.store import WriterLock, WriterLockHeldError
from trader_domain.clock import SystemClock

with tempfile.TemporaryDirectory(dir="C:/Users/NSDAA/CRYPTO/.cache/store-probe") as tmp:
    data = Path(tmp)
    child = start_child("hold", data)
    try:
        child.read_ready()
        lock = WriterLock(data / "core.db", SystemClock())
        t0 = time.perf_counter()
        try:
            lock.acquire(wait_for_dead_holder=True)
            print("ACQUIRED (unexpected)")
        except WriterLockHeldError as exc:
            print("refused after %.2f s: %s" % (time.perf_counter() - t0, type(exc).__name__))
    finally:
        child.release()
        child.dispose()
