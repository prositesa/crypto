import os
import tempfile
from pathlib import Path

from trader.store import Store, core_database_settings, market_database_settings
from trader_domain.clock import ManualClock

clock = ManualClock(1_767_225_600 * 1_000_000_000)
with tempfile.TemporaryDirectory(dir="C:/Users/NSDAA/CRYPTO/.cache/store-probe") as d:
    data = Path(d)
    with Store(clock) as store:
        w = store.open_writer(core_database_settings(data))
        w2 = store.open_writer(market_database_settings(data))
        w.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        with w.transaction():
            w.execute("INSERT INTO t (v) VALUES (?)", ("a",))
            w.execute("INSERT INTO t (v) VALUES (?)", ("b",))
        r = store.open_reader(core_database_settings(data))
        print(r.query("SELECT id, v FROM t ORDER BY id"))
        try:
            r.query("INSERT INTO t (v) VALUES ('x')")
        except Exception as e:
            print(type(e).__name__, e)
        try:
            r.query("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception as e:
            print(type(e).__name__, e)
        rec = store.grade()
        print(rec.grade, rec.label, rec.version)
        for inv in rec.invariants:
            print(" ", inv.invariant_id, inv.status.value, inv.evidence[:90])
        print(w.checkpoint())
        print(sorted(os.listdir(data)))
    print(sorted(os.listdir(data)))
