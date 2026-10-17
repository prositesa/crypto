import sqlite3, tempfile, os
d = tempfile.mkdtemp(prefix="exp2-", dir=r"C:\Users\NSDAA\CRYPTO\.cache\fix-store")
conn = sqlite3.connect(os.path.join(d, "a.db"), autocommit=True)
conn.execute("PRAGMA journal_mode=wal").close()
conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT) STRICT").close()
seen = []
def auth(action, a1, a2, db, src):
    seen.append((action, a1, a2, db, src))
    return sqlite3.SQLITE_OK
conn.set_authorizer(auth)
def show(sql):
    seen.clear()
    try:
        conn.execute(sql).fetchall()
        res = "ok"
    except Exception as e:
        res = f"{type(e).__name__}: {e}"
    print(f"{sql!r:60} -> {res}\n   {[s for s in seen if s[0] in (sqlite3.SQLITE_PRAGMA, sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_FUNCTION)]}")
for sql in [
    "PRAGMA journal_mode", "PRAGMA journal_mode=WAL", "PRAGMA main.journal_mode = delete",
    "PRAGMA synchronous", "PRAGMA synchronous=0", "PRAGMA wal_checkpoint", "PRAGMA wal_checkpoint(TRUNCATE)",
    "PRAGMA main.wal_checkpoint(PASSIVE)", "PRAGMA query_only=1", "PRAGMA wal_autocheckpoint=5",
    "PRAGMA locking_mode=EXCLUSIVE",
    f"ATTACH DATABASE '{d}/o.db' AS o", "DETACH DATABASE o", "SELECT * FROM pragma_journal_mode",
    "SELECT * FROM pragma_synchronous", "SELECT * FROM pragma_wal_checkpoint",
    "SELECT * FROM pragma_wal_autocheckpoint", f"VACUUM INTO '{d}/v.db'", "SELECT load_extension('x')",
    "SELECT LOAD_EXTENSION('x')", "PRAGMA foreign_keys=OFF", "PRAGMA optimize",
]:
    show(sql)
