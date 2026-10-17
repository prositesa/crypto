"""Throwaway runner (git-ignored .cache): AR-VP-02 measurements on the private runtime.

Run with the interpreter of the venv built on the private runtime:
    .cache/venv-private/Scripts/python.exe -I .cache/ar-vp02/evidence_ar_vp02.py
Writes JSON to stdout. Uses no network. Touches only .cache/ar-vp02/work.
"""

import hashlib
import json
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from sqlalchemy import create_engine, text

from trader.store import (
    CheckpointMode,
    ReadOnlyViolationError,
    Store,
    WriterLockHeldError,
    collect_runtime_facts,
    core_database_settings,
    market_database_settings,
)
from trader_domain.clock import SystemClock

PROJECT = Path("C:/Users/NSDAA/CRYPTO")
WORK = PROJECT / ".cache" / "ar-vp02" / "work"
COMMAND = "import sqlite3; print(sqlite3.sqlite_version)"
INTERPRETERS = {
    "private venv (.cache/venv-private)": str(PROJECT / ".cache/venv-private/Scripts/python.exe"),
    "private runtime base (.cache/private-runtime)": str(
        PROJECT / ".cache/private-runtime/python.exe"
    ),
    "project venv (.venv)": str(PROJECT / ".venv/Scripts/python.exe"),
    "system Python (C:/Python314)": "C:/Python314/python.exe",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def main() -> None:
    result: dict[str, object] = {}
    result["executable"] = sys.executable
    result["sqlite_version"] = sqlite3.sqlite_version

    literal = {}
    for label, exe in INTERPRETERS.items():
        done = subprocess.run(
            [exe, "-I", "-c", COMMAND],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        literal[label] = done.stdout.strip()
    result["literal_vp07_command"] = literal

    facts = collect_runtime_facts()
    result["runtime_facts"] = facts.model_dump(mode="json")

    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)

    # --- a real Store: two writers, one reader, grade, refusals -------------------------------
    data = WORK / "store"
    data.mkdir()
    store_out: dict[str, object] = {}
    with Store(SystemClock()) as store:
        core = store.open_writer(core_database_settings(data))
        store.open_writer(market_database_settings(data))
        reader = store.open_reader(core_database_settings(data))
        record = store.grade()
        store_out["grade_record"] = record.to_audit_payload()
        store_out["core_pragmas"] = {
            n: core.query(f"PRAGMA {n}")[0][0]
            for n in (
                "journal_mode",
                "synchronous",
                "foreign_keys",
                "busy_timeout",
                "wal_autocheckpoint",
                "trusted_schema",
            )
        }
        core.execute("CREATE TABLE probe (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        core.executemany("INSERT INTO probe (v) VALUES (?)", [(f"row-{i}",) for i in range(200)])
        store_out["reader_sees_rows"] = reader.query("SELECT count(*) FROM probe")[0][0]
        store_out["reader_checkpoint_probe_refused"] = reader.checkpoint_is_refused()
        try:
            reader.query("PRAGMA wal_checkpoint(TRUNCATE)")
            store_out["reader_checkpoint_error"] = None
        except ReadOnlyViolationError as exc:
            store_out["reader_checkpoint_error"] = type(exc).__name__
        with Store(SystemClock()) as second:
            try:
                second.open_writer(core_database_settings(data))
                store_out["second_writer"] = "OPENED (defect)"
            except WriterLockHeldError as exc:
                store_out["second_writer"] = f"refused: {type(exc).__name__}"
        ck = core.checkpoint(CheckpointMode.PASSIVE)
        store_out["writer_passive_checkpoint"] = ck.model_dump(mode="json")
        store_out["verify_handles"] = [
            (r.invariant_id, str(r.status)) for r in store.verify_handles()
        ]
    result["store"] = store_out

    # --- raw engine facts (no Store code): WAL, STRICT, JSON, FTS5, math ------------------------
    raw = WORK / "raw.db"
    c = sqlite3.connect(raw, autocommit=True)
    eng: dict[str, object] = {}
    eng["journal_mode"] = c.execute("PRAGMA journal_mode=WAL").fetchone()[0]
    c.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, n INTEGER NOT NULL) STRICT")
    try:
        c.execute("INSERT INTO t (n) VALUES ('not a number')")
        eng["strict_rejects_wrong_type"] = False
    except sqlite3.Error as exc:
        eng["strict_rejects_wrong_type"] = (
            f"{type(exc).__name__} code {getattr(exc, 'sqlite_errorcode', None)}"
        )
    eng["enable_load_extension_attr"] = hasattr(c, "enable_load_extension")
    eng["json_ok"] = c.execute("SELECT json_extract('[1,2,3]', '$[1]')").fetchone()[0]
    c.execute("CREATE VIRTUAL TABLE f USING fts5(body)")
    c.execute("INSERT INTO f (body) VALUES ('hello private runtime')")
    eng["fts5_match"] = c.execute("SELECT count(*) FROM f WHERE f MATCH 'runtime'").fetchone()[0]
    eng["math_ok"] = c.execute("SELECT round(sqrt(2.0), 6)").fetchone()[0]
    c.close()
    result["raw_engine"] = eng

    # --- AR-VP-01 raw numbers on this engine ----------------------------------------------------
    vp1 = WORK / "vp01.db"
    w = sqlite3.connect(vp1, autocommit=True)
    w.execute("PRAGMA journal_mode=WAL")
    w.execute("PRAGMA wal_autocheckpoint=0")
    w.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
    w.execute("BEGIN")
    for _ in range(200):
        w.execute("INSERT INTO t (v) VALUES (?)", ("x" * 100,))
    w.execute("COMMIT")
    wal = Path(str(vp1) + "-wal")
    before = (vp1.stat().st_size, wal.stat().st_size, sha(vp1), sha(wal))
    ro = sqlite3.connect(f"{vp1.as_uri()}?mode=ro", uri=True, autocommit=True)
    ro.execute("PRAGMA query_only=ON")
    t0 = time.perf_counter()
    try:
        out = ro.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
        err = f"returned {out}"
    except sqlite3.Error as exc:
        err = f"{type(exc).__name__}: {exc} (code {getattr(exc, 'sqlite_errorcode', None)})"
    dt = time.perf_counter() - t0
    after = (vp1.stat().st_size, wal.stat().st_size, sha(vp1), sha(wal))
    rows = ro.execute("SELECT count(*) FROM t").fetchone()[0]
    ro.close()
    rw = sqlite3.connect(vp1, autocommit=True)
    rw.execute("PRAGMA query_only=ON")
    rw_out = rw.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
    after_rw = (vp1.stat().st_size, wal.stat().st_size if wal.exists() else 0)
    rw.close()
    w.close()
    result["ar_vp01_raw"] = {
        "ro_query_only_checkpoint": {
            "outcome": err,
            "seconds": round(dt, 2),
            "files_before": before,
            "files_after": after,
            "unchanged": before == after,
            "reader_rows_after": rows,
        },
        "rw_query_only_checkpoint_truncate": {
            "result": rw_out,
            "main_and_wal_size_after": after_rw,
        },
    }

    # --- SQLAlchemy Core smoke through the stdlib driver ----------------------------------------
    sa_db = WORK / "sa.db"
    engine = create_engine(f"sqlite:///{sa_db.as_posix()}")
    with engine.begin() as cx:
        cx.execute(text("PRAGMA journal_mode=WAL"))
        cx.execute(text("CREATE TABLE s (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT"))
        cx.execute(text("INSERT INTO s (v) VALUES (:v)"), [{"v": "a"}, {"v": "b"}])
    with engine.connect() as cx:
        rows_sa = cx.execute(text("SELECT v FROM s ORDER BY id")).scalars().all()
        mode = cx.execute(text("PRAGMA journal_mode")).scalar_one()
    result["sqlalchemy_core"] = {
        "dialect": engine.dialect.name,
        "driver": engine.dialect.driver,
        "dbapi_sqlite_version": engine.dialect.dbapi.sqlite_version,  # type: ignore[union-attr]
        "rows": rows_sa,
        "journal_mode": mode,
    }
    engine.dispose()
    print(json.dumps(result, indent=1, default=str))


main()
