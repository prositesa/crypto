import os, sqlite3, tempfile, pathlib, hashlib
d = pathlib.Path(tempfile.mkdtemp(dir="."))
db = d / "t.db"
w = sqlite3.connect(db, autocommit=True)
w.execute("pragma journal_mode=wal"); w.execute("pragma wal_autocheckpoint=0")
w.execute("create table t(id integer primary key, v text) strict")
for i in range(100): w.execute("insert into t(v) values (?)", ("x"*50,))
uri = db.resolve().as_uri() + "?mode=ro"
for label, qo in (("ro", False), ("ro+query_only", True)):
    r = sqlite3.connect(uri, uri=True, autocommit=True)
    if qo: r.execute("pragma query_only=on")
    out = d / f"vac_{label}.db"
    try:
        r.execute(f"VACUUM INTO '{out.as_posix()}'")
        print(label, "VACUUM INTO ok", out.exists(), sqlite3.connect(out).execute("select count(*) from t").fetchone())
    except sqlite3.Error as e:
        print(label, "VACUUM INTO failed:", type(e).__name__, e, getattr(e,'sqlite_errorname',None))
    out2 = d / f"bk_{label}.db"
    dst = sqlite3.connect(out2)
    try:
        r.backup(dst)
        print(label, "backup() ok", dst.execute("select count(*) from t").fetchone())
    except sqlite3.Error as e:
        print(label, "backup() failed:", type(e).__name__, e)
    dst.close()
    r.close()
w.close()
