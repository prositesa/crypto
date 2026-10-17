import sqlite3, tempfile, pathlib, time, os, sys
sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.unit.store.ar_vp01_lab import make_wal_database, open_read_only
d = pathlib.Path(tempfile.mkdtemp(dir="."))
t0 = time.perf_counter(); db, w = make_wal_database(d); print("setup %.3fs" % (time.perf_counter()-t0))
for qo in (True, False):
    r = open_read_only(db, query_only=qo)
    for mode in ("PASSIVE", "TRUNCATE"):
        t0 = time.perf_counter()
        try: r.execute(f"pragma wal_checkpoint({mode})").fetchall()
        except sqlite3.Error as e: res = e.sqlite_errorname
        else: res = "ok"
        print("ro query_only=%s %s -> %s in %.3fs" % (qo, mode, res, time.perf_counter()-t0))
    r.close()
t0 = time.perf_counter(); w.close(); print("writer close %.3fs" % (time.perf_counter()-t0))
