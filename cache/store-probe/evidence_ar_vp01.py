"""Throwaway runner: prints the AR-VP-01 measurements as JSON for docs/evidence/step-1b."""

import json
import sqlite3
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO")
from tests.unit.store import ar_vp01_lab as lab  # noqa: E402

BASE = Path("C:/Users/NSDAA/CRYPTO/.cache/store-probe")
MODES = ["PASSIVE", "FULL", "RESTART", "TRUNCATE"]
out: dict[str, object] = {"sqlite_version": sqlite3.sqlite_version}


def short(state: lab.FileState) -> dict[str, object]:
    return {
        "main_sha256": state.main_sha256[:16],
        "main_size": state.main_size,
        "wal_sha256": None if state.wal_sha256 is None else state.wal_sha256[:16],
        "wal_size": state.wal_size,
    }


def fresh(name: str):
    directory = Path(tempfile.mkdtemp(prefix=name, dir=BASE))
    return lab.make_wal_database(directory)


# 1. sequential matrix on mode=ro handles
rows = []
for query_only in (True, False):
    for mode in MODES:
        database, writer = fresh("seq")
        reader = lab.open_read_only(database, query_only=query_only)
        t0 = time.perf_counter()
        result = lab.attempt("ro", reader, database, f"PRAGMA wal_checkpoint({mode})")
        seconds = time.perf_counter() - t0
        still = reader.execute("SELECT count(*) FROM t").fetchone()
        reader.close()
        writer.execute("INSERT INTO t (v) VALUES ('after')").close()
        w_ck = writer.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
        writer.close()
        rows.append(
            {
                "handle": "mode=ro" + (" + query_only" if query_only else ""),
                "mode": mode,
                "outcome": result.outcome,
                "seconds": round(seconds, 2),
                "main_changed": result.main_changed,
                "wal_changed": result.wal_changed,
                "reader_still_reads": still[0],
                "writer_passive_checkpoint_after": list(w_ck),
                "before": short(result.before),
            }
        )
out["ro_matrix_sequential"] = rows

# 2. contrast: rw + query_only
contrast = []
for mode in MODES:
    database, writer = fresh("rwq")
    handle = lab.open_read_write_query_only(database)
    t0 = time.perf_counter()
    result = lab.attempt("rw+query_only", handle, database, f"PRAGMA wal_checkpoint({mode})")
    seconds = time.perf_counter() - t0
    handle.close()
    writer.close()
    contrast.append(
        {
            "mode": mode,
            "outcome": result.outcome,
            "seconds": round(seconds, 3),
            "main_changed": result.main_changed,
            "wal_changed": result.wal_changed,
            "before": short(result.before),
            "after": short(result.after),
        }
    )
out["rw_query_only_contrast"] = contrast

# 3. 8 handles at once
database, writer = fresh("par")
before = lab.file_state(database)
jobs = [(m, qo) for qo in (True, False) for m in MODES]
results: list[tuple[tuple[str, bool], str, float]] = []
lock = threading.Lock()


def worker(job: tuple[str, bool]) -> None:
    mode, qo = job
    conn = lab.open_read_only(database, query_only=qo)
    t0 = time.perf_counter()
    outcome = lab.describe_outcome(conn, f"PRAGMA wal_checkpoint({mode})")
    seconds = time.perf_counter() - t0
    conn.close()
    with lock:
        results.append((job, outcome, round(seconds, 2)))


threads = [threading.Thread(target=worker, args=(job,)) for job in jobs]
for t in threads:
    t.start()
for t in threads:
    t.join()
after = lab.file_state(database)
writer.close()
out["ro_parallel_8"] = {
    "files_unchanged": before == after,
    "results": sorted([[list(j), o, s] for j, o, s in results]),
}

# 4. concurrent: failed ro checkpoint in a thread while the writer commits
database, writer = fresh("conc")
reader = lab.open_read_only(database, query_only=True)
window: dict[str, float] = {}


def attempt_in_thread() -> None:
    conn = lab.open_read_only(database, query_only=True)
    window["start"] = time.perf_counter()
    window["outcome"] = lab.describe_outcome(conn, "PRAGMA wal_checkpoint(TRUNCATE)")  # type: ignore[assignment]
    window["end"] = time.perf_counter()
    conn.close()


thread = threading.Thread(target=attempt_in_thread)
thread.start()
commit_times = []
errors = 0
while thread.is_alive():
    t0 = time.perf_counter()
    try:
        writer.execute("INSERT INTO t (v) VALUES ('during')").close()
    except sqlite3.Error:
        errors += 1
    commit_times.append((t0, time.perf_counter()))
thread.join()
overlapping = [c for c in commit_times if window.get("start", 0) <= c[0] <= window.get("end", 0)]
slowest = max((b - a) for a, b in commit_times) if commit_times else None
out["concurrent_failed_ro_checkpoint"] = {
    "attempt_outcome": window.get("outcome"),
    "attempt_seconds": round(window["end"] - window["start"], 2),
    "writer_commits_total": len(commit_times),
    "writer_commits_inside_window": len(overlapping),
    "writer_errors": errors,
    "slowest_commit_ms": None if slowest is None else round(slowest * 1000, 2),
}
reader.close()
writer.close()

# 5. snapshot / reads while the writer commits
database, writer = fresh("snap")
reader = lab.open_read_only(database, query_only=True)
seen = []
for step in range(5):
    writer.execute("INSERT INTO t (v) VALUES ('c')").close()
    seen.append(reader.execute("SELECT count(*) FROM t").fetchone()[0])
reader.execute("BEGIN").close()
snap_before = reader.execute("SELECT count(*) FROM t").fetchone()[0]
for _ in range(3):
    writer.execute("INSERT INTO t (v) VALUES ('d')").close()
snap_during = reader.execute("SELECT count(*) FROM t").fetchone()[0]
ck = writer.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone()
reader.execute("COMMIT").close()
snap_after = reader.execute("SELECT count(*) FROM t").fetchone()[0]
out["reads_while_writer_commits"] = {
    "counts_after_each_commit": seen,
    "snapshot_before": snap_before,
    "snapshot_during_3_commits": snap_during,
    "writer_passive_checkpoint_with_snapshot_open(busy,log,checkpointed)": list(ck),
    "after_snapshot_commit": snap_after,
}
reader.close()
writer.close()

# 6. last read-only handle after a writer that left the WAL behind
directory = Path(tempfile.mkdtemp(prefix="left", dir=BASE))
database, writer = lab.make_wal_database(directory)
writer.setconfig(sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, True)
writer.close()
before = lab.file_state(database)
reader = lab.open_read_only(database, query_only=True)
n = reader.execute("SELECT count(*) FROM t").fetchone()[0]
reader.close()
after = lab.file_state(database)
out["last_read_only_handle_keeps_wal"] = {
    "rows_read": n,
    "before": short(before),
    "after": short(after),
    "identical": before == after,
    "shm_exists_after": database.with_name(database.name + "-shm").exists(),
}

# 7. VACUUM INTO / backup from a read-only handle (SW-3)
database, writer = fresh("bk")
facts = {}
for label, qo in (("mode=ro", False), ("mode=ro + query_only", True)):
    handle = lab.open_read_only(database, query_only=qo)
    target = database.with_name("vac-" + str(qo) + ".db")
    try:
        handle.execute(f"VACUUM INTO '{target.as_posix()}'").close()
        vac = "ok"
    except sqlite3.Error as exc:
        vac = f"{exc.sqlite_errorname}: {exc}"
    copy_path = database.with_name("bk-" + str(qo) + ".db")
    dest = sqlite3.connect(copy_path)
    try:
        handle.backup(dest)
        bk = "ok, rows=" + str(dest.execute("SELECT count(*) FROM t").fetchone()[0])
    except sqlite3.Error as exc:
        bk = f"{exc.sqlite_errorname}: {exc}"
    dest.close()
    handle.close()
    facts[label] = {"VACUUM INTO": vac, "Connection.backup()": bk}
writer.close()
out["sw3_backup_sources"] = facts

print(json.dumps(out, indent=1))
