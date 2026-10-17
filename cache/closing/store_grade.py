"""Store grade on whichever interpreter runs this (throwaway, .cache). Uses the project Store on a temp directory."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "C:/Users/NSDAA/CRYPTO/src")
from trader.store import ReadOnlyViolationError, Store, WriterLockHeldError, core_database_settings  # noqa: E402
from trader_domain.clock import SystemClock  # noqa: E402

out: dict[str, object] = {"executable": sys.executable, "sqlite_version": sqlite3.sqlite_version}
with tempfile.TemporaryDirectory() as tmp:
    settings = core_database_settings(Path(tmp))
    with Store(SystemClock()) as store:
        writer = store.open_writer(settings)
        writer.execute("CREATE TABLE t (k INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        writer.execute("INSERT INTO t (v) VALUES (?)", ("a",))
        reader = store.open_reader(settings)
        out["reader_rows"] = len(reader.query("SELECT k, v FROM t"))
        grade = store.grade()
        out["grade"] = str(grade.grade)
        out["invariants"] = {i.invariant_id: str(i.status) for i in grade.invariants}
        for attr in ("label", "reason", "fixed_release"):
            if hasattr(grade, attr):
                out[attr] = str(getattr(grade, attr))
        try:
            with Store(SystemClock()) as second:
                second.open_writer(settings)
            out["second_writer"] = "ALLOWED (wrong)"
        except WriterLockHeldError:
            out["second_writer"] = "REFUSED (WriterLockHeldError)"
        try:
            reader.query("PRAGMA wal_checkpoint(TRUNCATE)")
            out["reader_checkpoint"] = "ALLOWED (wrong)"
        except ReadOnlyViolationError:
            out["reader_checkpoint"] = "REFUSED (ReadOnlyViolationError)"
print(json.dumps(out, indent=2))
