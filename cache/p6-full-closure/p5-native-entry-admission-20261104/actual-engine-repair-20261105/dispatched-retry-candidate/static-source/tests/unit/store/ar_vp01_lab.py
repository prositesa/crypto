"""Measurements of AR-VP-01 (ARCHITECTURE.md AR-RV-07, README.md Phase 1 exit key ``ar_vp01_pass``).

AR-VP-01 asks: does a ``mode=ro`` plus ``query_only`` connection on a WAL database stay unable to
checkpoint or to change the main file (hash before and after a ``wal_checkpoint`` attempt), and
does it still read while the writer commits (the read-only conditions of sqlite.org ``wal.html``
section 5)? sqlite.org names a "writable" connection for checkpoints (section 3.2) and says no
more, so SW-2 rests on these measurements.

The functions here do the measuring with plain ``sqlite3`` (no Store code), so that the result is
about SQLite and not about our wrapper. ``test_ar_vp01.py`` asserts on them; the recorded run is
docs/evidence/step-1b/ar-vp-experiments.md.
"""

import hashlib
import sqlite3
from dataclasses import dataclass
from pathlib import Path

ROWS = 200
PAYLOAD = "x" * 100
# Large enough that the writer never checkpoints by itself: every frame stays in the WAL.
NO_AUTOCHECKPOINT = 0


@dataclass(frozen=True)
class FileState:
    """Hash and size of the main database file and of its WAL."""

    main_sha256: str
    main_size: int
    wal_sha256: str | None
    wal_size: int | None


@dataclass(frozen=True)
class Attempt:
    """One statement tried on a handle, with the file state before and after."""

    handle: str
    sql: str
    outcome: str
    before: FileState
    after: FileState

    @property
    def main_changed(self) -> bool:
        """True when the main database file's bytes changed."""
        return self.before.main_sha256 != self.after.main_sha256

    @property
    def wal_changed(self) -> bool:
        """True when the WAL's bytes (or existence) changed."""
        return (self.before.wal_sha256, self.before.wal_size) != (
            self.after.wal_sha256,
            self.after.wal_size,
        )


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_state(database: Path) -> FileState:
    """Hash and size of ``database`` and of ``database-wal`` (None when there is no WAL)."""
    wal = database.with_name(database.name + "-wal")
    return FileState(
        main_sha256=_digest(database),
        main_size=database.stat().st_size,
        wal_sha256=_digest(wal) if wal.exists() else None,
        wal_size=wal.stat().st_size if wal.exists() else None,
    )


def make_wal_database(directory: Path, *, rows: int = ROWS) -> tuple[Path, sqlite3.Connection]:
    """A WAL database whose committed rows still live in the WAL; the writer stays open."""
    database = directory / "ar-vp01.db"
    writer = sqlite3.connect(database, autocommit=True)
    writer.execute("PRAGMA journal_mode=WAL").close()
    writer.execute(f"PRAGMA wal_autocheckpoint={NO_AUTOCHECKPOINT}").close()
    writer.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT NOT NULL) STRICT").close()
    writer.execute("BEGIN").close()  # one commit: one fsync, not one per row
    writer.executemany("INSERT INTO t (v) VALUES (?)", [(PAYLOAD,)] * rows).close()
    writer.execute("COMMIT").close()
    return database, writer


def read_only_uri(database: Path) -> str:
    """``file:///...?mode=ro``, the form the Store and dash use."""
    return database.resolve().as_uri() + "?mode=ro"


def open_read_only(database: Path, *, query_only: bool) -> sqlite3.Connection:
    """A raw ``mode=ro`` connection, optionally with ``PRAGMA query_only=ON``."""
    conn = sqlite3.connect(read_only_uri(database), uri=True, autocommit=True)
    if query_only:
        conn.execute("PRAGMA query_only=ON").close()
    return conn


def open_read_write_query_only(database: Path) -> sqlite3.Connection:
    """A read-write connection with ``query_only=ON``: the variant AR-VP-01 rules out."""
    conn = sqlite3.connect(database, autocommit=True)
    conn.execute("PRAGMA query_only=ON").close()
    return conn


def describe_outcome(conn: sqlite3.Connection, sql: str) -> str:
    """Run ``sql`` and describe the result rows or the SQLite error."""
    try:
        rows = conn.execute(sql).fetchall()
    except sqlite3.Error as exc:
        return f"{type(exc).__name__} {exc.sqlite_errorname} ({exc})"
    return f"rows={[tuple(row) for row in rows]}"


def attempt(handle: str, conn: sqlite3.Connection, database: Path, sql: str) -> Attempt:
    """Run ``sql`` on ``conn`` and describe what happened to the files."""
    before = file_state(database)
    outcome = describe_outcome(conn, sql)
    return Attempt(handle, sql, outcome, before, file_state(database))
