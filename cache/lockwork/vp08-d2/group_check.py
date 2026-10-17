"""Import check of one process group inside its own venv (throwaway, .cache).

Usage: python -I group_check.py <group>
Reads only the project source; opens a database only for the core group (a temp dir).
"""

import importlib
import json
import sys
import tempfile

SRC = "C:/Users/NSDAA/CRYPTO/src"
sys.path.insert(0, SRC)

GROUPS: dict[str, dict[str, list[str]]] = {
    "shim": {
        # The project's own shim modules are checked BEFORE mcp is imported: AR-B-01-NOCRED says
        # trader_shim and trader_domain load no credential or database library. mcp's own closure
        # (httpx2, pyjwt[crypto] -> cryptography, pywin32) is reported separately (finding S1).
        "import": ["trader_shim", "trader_domain"],
        "absent": ["trader", "sqlalchemy", "alembic", "numpy", "fastapi", "websockets", "pytest",
                   "hypothesis", "cryptography", "win32cred", "httpx2", "sqlite3"],
        "then_import": ["mcp"],
    },
    "harness": {
        "import": ["trader_harness", "trader_domain", "httpx2", "pywintypes"],
        "absent": ["trader", "sqlalchemy", "alembic", "numpy", "sqlite3", "cryptography"],
    },
    "ctl": {
        "import": ["trader_ctl", "trader_domain"],
        "absent": ["trader", "sqlalchemy", "alembic", "numpy", "sqlite3", "cryptography", "httpx2"],
    },
    "lab": {
        "import": ["trader_lab", "trader_domain", "numpy"],
        "absent": ["trader", "sqlalchemy", "alembic", "sqlite3", "cryptography", "httpx2"],
    },
    "dash": {
        "import": ["trader_dash", "trader_domain", "fastapi", "starlette", "uvicorn", "sqlalchemy"],
        "absent": ["trader", "cryptography", "win32cred", "numpy"],
    },
    "core": {
        "import": ["trader", "trader.config", "trader.store", "trader_domain", "sqlalchemy",
                   "alembic", "httpx2", "websockets", "cryptography", "win32cred"],
        "absent": ["trader_shim", "trader_harness", "trader_ctl", "trader_dash", "trader_lab",
                   "numpy", "fastapi"],
    },
}

group = sys.argv[1]
spec = GROUPS[group]
result: dict[str, object] = {"group": group, "python": sys.version.split()[0], "imported": [], "failed": []}
for name in spec["import"]:
    try:
        importlib.import_module(name)
        result["imported"].append(name)  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001
        result["failed"].append(f"{name}: {type(exc).__name__}: {exc}")  # type: ignore[attr-defined]
loaded_forbidden = sorted(m for m in spec["absent"] if m in sys.modules)
result["loaded_but_must_be_absent"] = loaded_forbidden
for name in spec.get("then_import", []):
    try:
        importlib.import_module(name)
        result["imported"].append(name)  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001
        result["failed"].append(f"{name}: {type(exc).__name__}: {exc}")  # type: ignore[attr-defined]
if spec.get("then_import"):
    result["loaded_by_then_import"] = sorted(m for m in spec["absent"] if m in sys.modules)

if group == "core":
    # Release-like smoke of the Store inside the minimal core environment: no pytest, no mypy.
    from pathlib import Path

    from trader.store import (
        ReadOnlyViolationError,
        Store,
        WriterLockHeldError,
        core_database_settings,
    )
    from trader_domain.clock import SystemClock

    smoke: dict[str, object] = {}
    with tempfile.TemporaryDirectory() as tmp:
        settings = core_database_settings(Path(tmp))
        with Store(SystemClock()) as store:
            writer = store.open_writer(settings)
            writer.execute("CREATE TABLE t (k INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
            writer.execute("INSERT INTO t (v) VALUES (?)", ("a",))
            reader = store.open_reader(settings)
            smoke["reader_rows"] = len(reader.query("SELECT k, v FROM t"))
            grade = store.grade()
            smoke["grade"] = str(grade.grade)
            smoke["invariants"] = {i.invariant_id: str(i.status) for i in grade.invariants}
            try:
                with Store(SystemClock()) as second:
                    second.open_writer(settings)
                smoke["second_writer"] = "ACCEPTED (BAD)"
            except WriterLockHeldError:
                smoke["second_writer"] = "REFUSED (WriterLockHeldError)"
            try:
                reader.query("PRAGMA wal_checkpoint(TRUNCATE)")
                smoke["reader_checkpoint"] = "ACCEPTED (BAD)"
            except ReadOnlyViolationError:
                smoke["reader_checkpoint"] = "REFUSED (ReadOnlyViolationError)"
            except Exception as exc:  # noqa: BLE001
                smoke["reader_checkpoint"] = f"REFUSED by {type(exc).__name__}"
    result["store_smoke"] = smoke
    from trader.config import default_registry

    result["registry_keys"] = len(default_registry().keys)

print(json.dumps(result, indent=2, default=str))
sys.exit(1 if result["failed"] or loaded_forbidden else 0)
