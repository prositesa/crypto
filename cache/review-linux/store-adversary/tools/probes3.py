"""Third round of Store adversary probes (review of Linux port L2/L3). Runs as uid 1000 (no
privilege), network none. Usage: python -B probes3.py BASE NAME..."""

import json
import os
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, "/src/src")

from trader.store import Store, StoreError, core_database_settings, market_database_settings  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402

BASE = Path(sys.argv[1])
CLOCK = ManualClock(1_791_504_000 * 10**9)


def report(name: str, **values: object) -> None:
    print("PROBE", name, json.dumps(values, default=str, sort_keys=True), flush=True)


def attempt(func):  # noqa: ANN001, ANN201
    try:
        return ("OK", func())
    except StoreError as exc:
        return ("REFUSED", f"{exc.refusal.value}: {exc.message[:300]}")
    except Exception as exc:  # noqa: BLE001
        return ("ERROR", f"{type(exc).__name__}: {exc}"[:300])


# P11: a symbolic link planted on the -wal name sends the WAL to a memory file system.
def p11() -> None:
    d = BASE / "p11"
    d.mkdir()
    target = Path("/dev/shm") / f"p11-wal-{os.getpid()}"
    (d / "core.db-wal").symlink_to(target)
    store = Store(CLOCK)
    opened = attempt(lambda: store.open_writer(core_database_settings(d, wal_autocheckpoint_pages=1_000_000)))
    if opened[0] == "OK":
        writer = opened[1]
        writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
        for i in range(20):
            writer.execute("INSERT INTO t (v) VALUES (?)", (f"committed-{i}",))
        state = {
            "volume": [a.model_dump() for a in store.volume_assessments],
            "handles": [i.status.value for i in store.verify_handles()],
            "wal_is_link": (d / "core.db-wal").is_symlink(),
            "tmpfs_wal_bytes": target.stat().st_size if target.exists() else None,
            "main_file_bytes": (d / "core.db").stat().st_size,
        }
    else:
        state = {"open": opened}
    attempt(store.close)
    report("P11-symlinked-wal", **state)


# P12: one -wal file shared by two databases through a hard link planted before they open.
def p12() -> None:
    d = BASE / "p12"
    d.mkdir()
    (d / "market.db-wal").write_bytes(b"")
    os.link(d / "market.db-wal", d / "core.db-wal")
    store = Store(CLOCK)
    core = attempt(lambda: store.open_writer(core_database_settings(d, wal_autocheckpoint_pages=1_000_000)))
    market = attempt(lambda: store.open_writer(market_database_settings(d, wal_autocheckpoint_pages=1_000_000)))
    errors = []
    if core[0] == "OK" and market[0] == "OK":
        for name, writer in (("core", core[1]), ("market", market[1])):
            try:
                writer.execute(f"CREATE TABLE {name}_t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT")
                for i in range(5):
                    writer.execute(f"INSERT INTO {name}_t (v) VALUES (?)", (f"{name}-{i}",))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{name}: {type(exc).__name__}: {exc}")
    handles = [i.status.value for i in store.verify_handles()]
    closed = attempt(store.close)
    after = {}
    for name in ("core", "market"):
        after[name] = attempt(lambda name=name: sqlite3.connect(d / f"{name}.db").execute(
            "SELECT name FROM sqlite_schema").fetchall())
    report("P12-shared-wal-hard-link", core_open=core[0], market_open=market[0], write_errors=errors,
           handles=handles, close=closed, schema_after=after,
           wal_nlink=(d / "core.db-wal").stat().st_nlink if (d / "core.db-wal").exists() else None)


PROBES = {"p11": p11, "p12": p12}

if __name__ == "__main__":
    BASE.mkdir(parents=True, exist_ok=True)
    print("uid", os.getuid(), "sqlite", sqlite3.sqlite_version, flush=True)
    for name in sys.argv[2:]:
        try:
            PROBES[name]()
        except Exception as exc:  # noqa: BLE001
            import traceback

            print("PROBE", name, "CRASHED", type(exc).__name__, exc, flush=True)
            traceback.print_exc()
