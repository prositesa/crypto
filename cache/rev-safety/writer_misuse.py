"""Can code that holds the Store's writer escape the single-writer rules? Scratch only."""
import shutil
import sqlite3
from pathlib import Path

from trader.store import Store, StoreError, DatabaseSettings, SynchronousMode
from trader_domain.clock import SystemClock

ROOT = Path(r"C:\Users\NSDAA\CRYPTO\.cache\rev-safety\wm")
if ROOT.exists():
    shutil.rmtree(ROOT)
ROOT.mkdir(parents=True)
db = ROOT / "core.db"
other = ROOT / "other.db"

with Store(SystemClock()) as st:
    w = st.open_writer(DatabaseSettings(path=db, synchronous=SynchronousMode.FULL))
    w.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
    # 1. ATTACH a second database read-write through the writer connection, bypassing the lock
    try:
        w.execute(f"ATTACH DATABASE '{other.as_posix()}' AS o")
        w.execute("CREATE TABLE o.x (a)")
        print("ATTACH accepted; other.db exists:", other.exists(), "lock file for other.db:", (ROOT / "other.db.writer-lock").exists())
    except Exception as e:
        print("ATTACH refused:", type(e).__name__, e)
    # 2. switch the journal mode away from WAL
    try:
        r = w.query("PRAGMA journal_mode=DELETE")
        print("journal_mode switch ->", r)
        print("verify after switch:", [(x.invariant_id, x.status.value) for x in st.verify_handles()])
        print("grade after switch:", st.grade().grade.value, st.latest_grade.reasons[:2])
    except Exception as e:
        print("journal switch err:", type(e).__name__, e)
    # 3. ReaderConnection with the wrong-arity statement
    try:
        r2 = st.open_reader(DatabaseSettings(path=db, synchronous=SynchronousMode.FULL))
    except StoreError as e:
        print("reader refused (db not WAL any more):", e.refusal.value)
        r2 = None
    # restore
    w.query("PRAGMA journal_mode=WAL")
    r2 = st.open_reader(DatabaseSettings(path=db, synchronous=SynchronousMode.FULL))
    for sql, params in (("SELECT ?", ()), ("SELECT 1; SELECT 2", ()), ("SELEC 1", ())):
        try:
            r2.query(sql, params)
        except Exception as e:
            print(f"reader.query({sql!r}) ->", type(e).__name__, str(e)[:80])
    # 4. the writer's raw connection is reachable
    print("raw connection type via private accessor:", type(w._connection()).__name__)
    # 5. writer can checkpoint from execute (allowed: it is the writer)
    print("checkpoint via execute:", w.query("PRAGMA wal_checkpoint(TRUNCATE)"))
