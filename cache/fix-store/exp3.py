import sqlite3, tempfile, os
d = tempfile.mkdtemp(prefix="exp3-", dir=r"C:\Users\NSDAA\CRYPTO\.cache\fix-store")
conn = sqlite3.connect(os.path.join(d, "a.db"), autocommit=True)
conn.execute("PRAGMA journal_mode=wal").close()
conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT) STRICT").close()
conn.execute("INSERT INTO t (v) VALUES ('x')").close()
for target in (os.path.join(d, "v.db"), os.path.join(d, "v2.db").replace("\\", "/")):
    try:
        conn.execute(f"VACUUM INTO '{target}'").close()
        print("vacuum into ok", os.path.exists(target))
    except Exception as e:
        print("vacuum into failed", type(e).__name__, e)
def auth(action, a1, a2, db, src):
    if action == sqlite3.SQLITE_ATTACH:
        print("ATTACH seen", a1)
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK
conn.set_authorizer(auth)
for sql in (f"VACUUM INTO '{os.path.join(d, 'v3.db')}'", f"ATTACH '{os.path.join(d, 'o.db')}' AS o"):
    try:
        conn.execute(sql).close(); print("ok", sql[:20])
    except Exception as e:
        print("failed", sql[:20], type(e).__name__, e, getattr(e, "sqlite_errorcode", None))
