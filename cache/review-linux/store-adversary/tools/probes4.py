"""Fourth round (review of Linux port L2/L3): the maintenance-tool route (WriterLock without a Store)
has no volume check. uid 1000, network none. Usage: python -B probes4.py"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "/src/src")

from trader.store import Store, StoreError, WriterLock, core_database_settings  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402

CLOCK = ManualClock(1)
d = Path("/dev/shm") / f"p13-{os.getpid()}"
d.mkdir()
result = {}
try:
    Store(CLOCK).open_writer(core_database_settings(d))
    result["store_open_writer"] = "opened"
except StoreError as exc:
    result["store_open_writer"] = f"REFUSED {exc.refusal.value}"
lock = WriterLock(d / "core.db", CLOCK)
try:
    lock.acquire()
    result["writer_lock_acquire"] = f"acquired; held={lock.verify_still_held()}"
    lock.release()
except StoreError as exc:
    result["writer_lock_acquire"] = f"REFUSED {exc.refusal.value}"
result["files"] = sorted(p.name for p in d.iterdir())
print("PROBE P13-writer-lock-on-tmpfs", json.dumps(result, sort_keys=True), flush=True)
