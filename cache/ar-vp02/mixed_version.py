"""Extra measurement for the adoption analysis: two processes on different SQLite releases share one WAL file.

A writer process holds a WAL database open (rows only in the -wal file, no checkpoint on close);
a reader process on the OTHER release opens it mode=ro and reads, then the writer commits more
and the reader sees them. Both directions. Files live under .cache/ar-vp02/work/mixed.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

PRIVATE = r"C:\Users\NSDAA\CRYPTO\.cache\private-runtime\python.exe"
SYSTEM = r"C:\Python314\python.exe"
WORK = Path(r"C:\Users\NSDAA\CRYPTO\.cache\ar-vp02\work\mixed")

WRITER = r"""
import sqlite3, sys
db = sys.argv[1]
c = sqlite3.connect(db, autocommit=True)
c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA wal_autocheckpoint=0")
c.execute("CREATE TABLE IF NOT EXISTS t (id INTEGER PRIMARY KEY, v TEXT)")
for i in range(100): c.execute("INSERT INTO t (v) VALUES (?)", ("a",))
print("READY", sqlite3.sqlite_version, flush=True)
sys.stdin.readline()
for i in range(50): c.execute("INSERT INTO t (v) VALUES (?)", ("b",))
print("MORE", flush=True)
sys.stdin.readline()
c.close()
"""

READER = r"""
import sqlite3, sys, pathlib
db = pathlib.Path(sys.argv[1])
r = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True, autocommit=True)
r.execute("PRAGMA query_only=ON")
print(sqlite3.sqlite_version, r.execute("SELECT count(*) FROM t").fetchone()[0], r.execute("PRAGMA integrity_check").fetchone()[0], flush=True)
r.close()
"""


def run(writer_exe: str, reader_exe: str, name: str) -> dict[str, object]:
    db = WORK / f"{name}.db"
    w = subprocess.Popen(
        [writer_exe, "-I", "-c", WRITER, str(db)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
    )
    assert w.stdin is not None and w.stdout is not None
    ready = w.stdout.readline().strip()
    first = subprocess.run([reader_exe, "-I", "-c", READER, str(db)], capture_output=True, text=True, encoding="utf-8")
    w.stdin.write("go\n"); w.stdin.flush()
    more = w.stdout.readline().strip()
    second = subprocess.run([reader_exe, "-I", "-c", READER, str(db)], capture_output=True, text=True, encoding="utf-8")
    w.stdin.write("end\n"); w.stdin.flush()
    w.wait(timeout=30)
    return {
        "writer": ready, "reader_after_100": first.stdout.strip() or first.stderr.strip()[-200:],
        "writer_more": more, "reader_after_150": second.stdout.strip() or second.stderr.strip()[-200:],
    }


if WORK.exists():
    shutil.rmtree(WORK)
WORK.mkdir(parents=True)
out = {
    "writer private 3.53.4 -> reader system 3.50.4": run(PRIVATE, SYSTEM, "a"),
    "writer system 3.50.4 -> reader private 3.53.4": run(SYSTEM, PRIVATE, "b"),
}
print(json.dumps(out, indent=1))
sys.exit(0)
