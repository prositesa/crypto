import hashlib, os, sqlite3, tempfile, pathlib

def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()[:16] if os.path.exists(p) else None

d = pathlib.Path(tempfile.mkdtemp(dir="."))
db = d / "t.db"
w = sqlite3.connect(db, autocommit=True)
print("jm", w.execute("pragma journal_mode=wal").fetchone())
w.execute("pragma wal_autocheckpoint=0")
w.execute("pragma synchronous=full")
w.execute("create table t(id integer primary key, v text) strict")
for i in range(50):
    w.execute("insert into t(v) values (?)", ("x"*100,))
print("main", db.stat().st_size, sha(db), "wal", os.path.getsize(str(db)+"-wal"))
uri = db.resolve().as_uri() + "?mode=ro"
print(uri)
r = sqlite3.connect(uri, uri=True, autocommit=True)
r.execute("pragma query_only=on")
print("ro count", r.execute("select count(*) from t").fetchone())
for mode in ("PASSIVE","FULL","RESTART","TRUNCATE"):
    try:
        res = r.execute(f"pragma wal_checkpoint({mode})").fetchall()
    except Exception as e:
        res = repr(e)
    print(mode, res, "main", sha(db), "wal", os.path.getsize(str(db)+"-wal"))
try:
    r.execute("insert into t(v) values ('y')")
except Exception as e:
    print("insert", repr(e))
try:
    print(r.execute("pragma journal_mode=delete").fetchall())
except Exception as e:
    print("jm=delete", repr(e))
# writer commits more while reader open
w.execute("insert into t(v) values ('z')")
print("ro sees", r.execute("select count(*) from t").fetchone())
r.close()
print("after ro close main", sha(db), "wal", os.path.getsize(str(db)+"-wal"), os.path.exists(str(db)+"-shm"))
print("w ckpt", w.execute("pragma wal_checkpoint(TRUNCATE)").fetchall(), sha(db), os.path.getsize(str(db)+"-wal"))
w.close()
print(sorted(os.listdir(d)))
