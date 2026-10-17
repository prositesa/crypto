"""Throwaway runner: the recorded VP-07 measurement for docs/evidence/step-1b/vp07-sqlite.md."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from trader.store import Store, collect_runtime_facts, core_database_settings, market_database_settings
from trader_domain.clock import SystemClock

COMMAND = "import sqlite3; print(sqlite3.sqlite_version)"
literal = {}
for label, exe in (("project venv", sys.executable), ("system Python", "C:/Python314/python.exe")):
    done = subprocess.run([exe, "-I", "-c", COMMAND], capture_output=True, text=True, encoding="utf-8", check=True)
    literal[label] = done.stdout.strip()

facts = collect_runtime_facts()

base = Path("C:/Users/NSDAA/CRYPTO/.cache/store-probe")
with tempfile.TemporaryDirectory(dir=base, prefix="vp07-") as tmp:
    data = Path(tmp)
    with Store(SystemClock()) as store:
        core = store.open_writer(core_database_settings(data))
        store.open_writer(market_database_settings(data))
        store.open_reader(core_database_settings(data))
        record = store.grade()
        pragmas = {
            name: core.query(f"PRAGMA {name}")[0][0]
            for name in ("journal_mode", "synchronous", "foreign_keys", "busy_timeout", "wal_autocheckpoint", "trusted_schema")
        }

print(json.dumps({"literal_vp07_command": literal, "runtime_facts": facts.model_dump(mode="json"), "grade_record": record.to_audit_payload(), "core_db_pragmas": pragmas}, indent=1))
