import hashlib, os, sqlite3, tempfile, pathlib

def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()[:16]

def mk():
    d = pathlib.Path(tempfile.mkdtemp(dir="."))
    db = d / "t.db"
    w = sqlite3.connect(db, autocommit=True)
    w.execute("pragma journal_mode=wal")
    w.execute("pragma wal_autocheckpoint=0")
    w.execute("create table t(id integer primary key, v text) strict")
    for i in range(50):
        w.execute("insert into t(v) values (?)", ("x"*100,))
    return db, w

def attempt(label, conn, db, sql):
    before = (sha(db), os.path.getsize(str(db)+"-wal"))
    try:
        res = conn.execute(sql).fetchall()
    except sqlite3.Error as e:
        res = f"{type(e).__name__}:{e} [{e.sqlite_errorname}/{e.sqlite_errorcode}]"
    after = (sha(db), os.path.getsize(str(db)+"-wal"))
    print(f"{label:34s} {sql:34s} -> {res}  main_changed={before[0]!=after[0]} wal {before[1]}->{after[1]}")

for label in ("A rw + query_only", "B mode=ro", "C mode=ro + query_only", "D immutable? skip"):
    if label.startswith("D"): continue
    db, w = mk()
    if label.startswith("A"):
        c = sqlite3.connect(db, autocommit=True)
        c.execute("pragma query_only=on")
    else:
        c = sqlite3.connect(db.resolve().as_uri()+"?mode=ro", uri=True, autocommit=True)
        if "query_only" in label: c.execute("pragma query_only=on")
    print("==", label)
    for sql in ("pragma wal_checkpoint(PASSIVE)","pragma wal_checkpoint(FULL)","pragma wal_checkpoint(RESTART)","pragma wal_checkpoint(TRUNCATE)","pragma journal_mode=delete","insert into t(v) values('q')"):
        attempt(label, c, db, sql)
    print("reads", c.execute("select count(*) from t").fetchone())
    c.close(); 
    print("after reader close: main", sha(db), "wal", os.path.getsize(str(db)+"-wal"))
    w.close()
    print("after writer close:", sorted(os.listdir(db.parent)))
