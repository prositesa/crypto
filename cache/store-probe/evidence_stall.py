"""Does a failed checkpoint attempt on a read-only handle disturb a concurrently committing writer?

Throwaway runner for docs/evidence/step-1b/ar-vp-experiments.md. Five repetitions; after each, the
writer's rows are counted against the commits that returned success and PRAGMA integrity_check
runs on the result.
"""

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
runs = []
for repetition in range(5):
    directory = Path(tempfile.mkdtemp(prefix="stall", dir=BASE))
    database, writer = lab.make_wal_database(directory)
    window: dict[str, object] = {}

    def attempt_in_thread() -> None:
        conn = lab.open_read_only(database, query_only=True)
        window["start"] = time.perf_counter()
        window["outcome"] = lab.describe_outcome(conn, "PRAGMA wal_checkpoint(TRUNCATE)")
        window["end"] = time.perf_counter()
        conn.close()

    thread = threading.Thread(target=attempt_in_thread)
    thread.start()
    commits = []
    ok = 0
    errors = []
    while thread.is_alive():
        t0 = time.perf_counter()
        try:
            writer.execute("INSERT INTO t (v) VALUES ('during')").close()
            ok += 1
        except sqlite3.Error as exc:
            errors.append(f"{exc.sqlite_errorname}: {exc}")
        commits.append((t0, time.perf_counter()))
    thread.join()
    start, end = window["start"], window["end"]
    inside = [c for c in commits if start <= c[0] <= end]
    durations = sorted((b - a) * 1000 for a, b in commits)
    rows = writer.execute("SELECT count(*) FROM t").fetchone()[0]
    integrity = writer.execute("PRAGMA integrity_check").fetchall()
    writer.close()
    runs.append(
        {
            "attempt_outcome": window["outcome"],
            "attempt_seconds": round(end - start, 2),
            "commits_ok": ok,
            "commit_errors": errors,
            "rows_expected": lab.ROWS + ok,
            "rows_found": rows,
            "integrity_check": [tuple(r) for r in integrity],
            "commits_inside_attempt_window": len(inside),
            "median_commit_ms": round(durations[len(durations) // 2], 3),
            "max_commit_ms": round(durations[-1], 1),
            "commits_slower_than_100ms": sum(1 for d in durations if d > 100),
        }
    )
print(json.dumps({"sqlite_version": sqlite3.sqlite_version, "runs": runs}, indent=1))
