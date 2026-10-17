import sqlite3, tempfile, os
d = tempfile.mkdtemp(prefix="exp5-", dir=r"C:\Users\NSDAA\CRYPTO\.cache\fix-store")
conn = sqlite3.connect(os.path.join(d, "a.db"), autocommit=True)
conn.execute("PRAGMA journal_mode=wal").close()
conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT) STRICT").close()
seen = []
def auth(action, a1, a2, db, src):
    seen.append((action, a1, a2, db, src))
    return sqlite3.SQLITE_OK
conn.set_authorizer(auth)
for sql in ("VACUUM", "VACUUM main", "ANALYZE", "REINDEX", "PRAGMA incremental_vacuum", "PRAGMA wal_checkpoint"):
    seen.clear()
    try:
        conn.execute(sql).fetchall(); res = "ok"
    except Exception as e:
        res = f"{type(e).__name__}: {e}"
    print(sql, "->", res, [s for s in seen if s[0] not in (sqlite3.SQLITE_READ, sqlite3.SQLITE_SELECT)])
