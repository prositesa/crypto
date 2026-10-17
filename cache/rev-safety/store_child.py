"""Child process of the reviewer probes: open the writer, report, hold, optionally write."""
import os
import sys
from pathlib import Path

from trader.store import Store, StoreError, DatabaseSettings, SynchronousMode
from trader_domain.clock import SystemClock

mode, db, go, release = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
while not go.exists():
    pass
store = Store(SystemClock())
try:
    w = store.open_writer(DatabaseSettings(path=db, synchronous=SynchronousMode.FULL))
except StoreError as e:
    print("REFUSED", type(e).__name__, flush=True)
    sys.exit(0)
print("ACQUIRED", os.getpid(), "unclean" if w.previous_exit_unclean else "clean", flush=True)
if mode == "txn-kill":
    w.execute("CREATE TABLE IF NOT EXISTS t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
    w.execute("INSERT INTO t(v) VALUES ('committed')")
    conn = w._connection()
    conn.execute("BEGIN IMMEDIATE")
    for i in range(5000):
        conn.execute("INSERT INTO t(v) VALUES (?)", ("uncommitted-" + "x" * 200,))
    print("MIDTXN", flush=True)
while not release.exists():
    pass
store.close()
print("CLOSED", flush=True)
