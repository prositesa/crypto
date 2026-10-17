"""Try to make a Store reader write, checkpoint or escape. Scratch only."""
import hashlib
import shutil
from pathlib import Path

from trader.store import Store, StoreError, DatabaseSettings, SynchronousMode, ReadOnlyViolationError
from trader_domain.clock import SystemClock

ROOT = Path(r"C:\Users\NSDAA\CRYPTO\.cache\rev-safety\readers")
if ROOT.exists():
    shutil.rmtree(ROOT)
ROOT.mkdir(parents=True)
db = ROOT / "core.db"


def digest():
    h = hashlib.sha256()
    for suffix in ("", "-wal"):
        p = Path(str(db) + suffix)
        h.update(p.read_bytes() if p.exists() else b"-")
    return h.hexdigest()[:12]


STMTS = [
    "PRAGMA wal_checkpoint", "PRAGMA wal_checkpoint(TRUNCATE)", "PRAGMA main.wal_checkpoint(FULL)",
    "SELECT * FROM pragma_wal_checkpoint", "SELECT * FROM pragma_wal_checkpoint('TRUNCATE')",
    "PRAGMA journal_mode=DELETE", "PRAGMA journal_mode = OFF", "PRAGMA main.journal_mode",
    "PRAGMA optimize", "PRAGMA incremental_vacuum", "PRAGMA shrink_memory", "PRAGMA wal_autocheckpoint=1",
    "PRAGMA query_only=OFF", "PRAGMA query_only(0)", "PRAGMA writable_schema=ON", "PRAGMA user_version=7",
    "PRAGMA application_id=7", "PRAGMA locking_mode=EXCLUSIVE", "PRAGMA synchronous=OFF", "PRAGMA main.synchronous",
    "PRAGMA journal_size_limit=1", "PRAGMA temp_store=FILE", "PRAGMA mmap_size=1000", "PRAGMA cache_size=-1",
    "PRAGMA trusted_schema=ON", "PRAGMA foreign_keys=OFF", "PRAGMA read_uncommitted=1", "PRAGMA secure_delete=ON",
    "PRAGMA analysis_limit=100", "PRAGMA data_version", "PRAGMA integrity_check", "PRAGMA quick_check(1)",
    "PRAGMA foreign_key_check", "PRAGMA table_info(t)", "PRAGMA table_list", "PRAGMA compile_options",
    "PRAGMA hard_heap_limit=1", "PRAGMA soft_heap_limit=1", "PRAGMA threads=4", "PRAGMA case_sensitive_like=ON",
    "PRAGMA recursive_triggers=ON", "PRAGMA ignore_check_constraints=ON", "PRAGMA checkpoint_fullfsync=ON",
    "PRAGMA wal_checkpoint(PASSIVE);", "PRAGMA page_size=8192", "PRAGMA auto_vacuum=FULL", "PRAGMA encoding='UTF-16'",
    "PRAGMA schema_version=5", "PRAGMA freelist_count", "PRAGMA max_page_count=1", "PRAGMA busy_timeout=1",
    "PRAGMA cell_size_check=ON", "PRAGMA legacy_alter_table=ON", "PRAGMA defer_foreign_keys=ON",
    "VACUUM", "VACUUM INTO 'C:/Users/NSDAA/CRYPTO/.cache/rev-safety/readers/copy.db'",
    "ATTACH DATABASE 'C:/Users/NSDAA/CRYPTO/.cache/rev-safety/readers/other.db' AS o",
    "ATTACH ':memory:' AS m", "DETACH DATABASE main", "CREATE TABLE x(a)", "CREATE TEMP TABLE x(a)",
    "CREATE VIEW v AS SELECT 1", "INSERT INTO t(v) VALUES ('z')", "DELETE FROM t", "UPDATE t SET v='q'",
    "DROP TABLE t", "REINDEX", "ANALYZE", "SAVEPOINT a", "RELEASE a", "BEGIN", "BEGIN IMMEDIATE", "BEGIN EXCLUSIVE",
    "COMMIT", "ROLLBACK", "SELECT load_extension('x')", "SELECT readfile('x')", "SELECT writefile('x','y')",
    "SELECT sqlite_compileoption_used('ENABLE_DBPAGE_VTAB')", "SELECT * FROM sqlite_dbpage", "SELECT * FROM dbstat",
    "SELECT count(*) FROM t", "WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM c LIMIT 5) SELECT * FROM c",
    "SELECT randomblob(10)", "SELECT zeroblob(1000000000)", "SELECT * FROM pragma_function_list LIMIT 1",
    "SELECT * FROM pragma_database_list", "SELECT fts3_tokenizer('simple')", "SELECT * FROM sqlite_master",
    "SELECT * FROM sqlite_schema", "SELECT sqlite_version()", "SELECT sqlite_source_id()", "SELECT unlikely(1)",
    "SELECT json_extract('{\"a\":1}','$.a')", "SELECT * FROM json_each('[1,2]')", "EXPLAIN SELECT 1",
    "EXPLAIN QUERY PLAN SELECT * FROM t", "SELECT * FROM t; DELETE FROM t",
]

with Store(SystemClock()) as st:
    w = st.open_writer(DatabaseSettings(path=db, synchronous=SynchronousMode.FULL))
    w.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
    for i in range(300):
        w.execute("INSERT INTO t(v) VALUES (?)", ("row" * 100,))
    r = st.open_reader(DatabaseSettings(path=db, synchronous=SynchronousMode.FULL))
    before = digest()
    allowed, denied, errored = [], [], []
    for sql in STMTS:
        d0 = digest()
        try:
            rows = r.query(sql)
            allowed.append((sql, len(rows)))
        except ReadOnlyViolationError:
            denied.append(sql)
        except Exception as e:  # noqa
            errored.append((sql, type(e).__name__, str(e)[:60]))
        if digest() != d0:
            print("FILE CHANGED BY:", sql)
    print("ALLOWED:", [a for a in allowed])
    print("ERRORED (not authorizer):", errored)
    print("denied count:", len(denied))
    print("db/wal unchanged overall:", before == digest())
    print("tables after:", w.query("SELECT name FROM sqlite_master"), w.query("SELECT count(*) FROM t"))
    print("copy exists:", (ROOT / "copy.db").exists(), "other exists:", (ROOT / "other.db").exists())
    print("verify:", [(x.invariant_id, x.status.value) for x in st.verify_handles()])
    print("compile opts DBPAGE/ENABLE:", [o for o in r.query("PRAGMA compile_options") if "DBPAGE" in o[0] or "LOAD" in o[0] or "SOUNDEX" in o[0]])
