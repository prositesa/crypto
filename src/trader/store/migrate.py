"""E4 numbered per-file migrations and observed checksummed schema facts.

A missing/unknown database never becomes version zero. Bootstrap zero is only a
local migration branch after observing a genuinely empty, correctly named file.
Only the existing Store writer executes DDL, in one FULL BEGIN IMMEDIATE per
script. Application history is not LIVE/risk authority.
"""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from enum import StrEnum
from importlib.resources import files
from typing import TYPE_CHECKING, Final

from trader.store.connection import ReaderConnection, Row, WriterConnection
from trader.store.settings import DatabaseSettings, SynchronousMode
from trader_domain.risk_records import canonical_json

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader_domain.clock import Clock

FULL_CODE: Final = 2
_MIGRATIONS: Final = {
    "core.db": (
        (1, "0001_core.sql"),
        (3, "0003_risk_publication.sql"),
        (4, "0004_dispatch_order_guards.sql"),
        (5, "0005_order_machine.sql"),
    ),
    "paper.db": ((2, "0002_paper.sql"),),
    "market.db": ((5, "0005_market.sql"),),
}
_SQL_OBJECTS: Final = (
    "SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE name NOT L"
    "IKE 'sqlite_%' ORDER BY type,name"
)


class MigrationError(ValueError):
    """Missing, newer, modified or incomplete schemas are refused."""


class SchemaKind(StrEnum):
    CORE = "core.db"
    PAPER = "paper.db"
    MARKET = "market.db"


@dataclass(frozen=True, slots=True)
class SchemaFact:
    database_name: str
    version: int
    migration_name: str
    checksum: str
    schema_sha256: str
    observed_utc_ns: int


@dataclass(frozen=True, slots=True)
class Migration:
    version: int
    name: str
    text: str
    checksum: str


def paper_database_settings(data_dir: Path, *, busy_timeout_ms: int) -> DatabaseSettings:
    """E4's new file uses the same Store path/volume/locking rules, synchronous FULL."""
    return DatabaseSettings(
        path=data_dir / SchemaKind.PAPER.value,
        synchronous=SynchronousMode.FULL,
        busy_timeout_ms=busy_timeout_ms,
    )


def migrations(kind: SchemaKind) -> tuple[Migration, ...]:
    if type(kind) is not SchemaKind:
        raise MigrationError("MIGRATION_KIND_REFUSED")
    result = []
    for version, name in _MIGRATIONS[kind.value]:
        data = files("trader.store").joinpath("migrations", name).read_bytes()
        result.append(
            Migration(version, name, data.decode("utf-8"), hashlib.sha256(data).hexdigest())
        )
    return tuple(result)


def migration(kind: SchemaKind) -> Migration:
    return migrations(kind)[-1]


def statements(text: str) -> tuple[str, ...]:
    result: list[str] = []
    pending = ""
    for character in text:
        pending += character
        if character == ";" and sqlite3.complete_statement(pending):
            result.append(pending.strip())
            pending = ""
    if pending.strip():
        raise MigrationError("MIGRATION_INCOMPLETE_SQL")
    if not result:
        raise MigrationError("MIGRATION_EMPTY_SQL")
    return tuple(result)


def schema_digest(handle: WriterConnection | ReaderConnection) -> str:
    return hashlib.sha256(canonical_json(handle.query(_SQL_OBJECTS)).encode("ascii")).hexdigest()


def _file_kind(handle: WriterConnection | ReaderConnection) -> SchemaKind | None:
    try:
        return SchemaKind(handle.settings.path.name)
    except ValueError:
        return None


def _check_history(rows: list[Row], registered: tuple[Migration, ...]) -> Migration:
    if not rows or len(rows) > len(registered):
        raise MigrationError("MIGRATION_LEDGER_GAP_OR_NEWER")
    for row, item in zip(rows, registered, strict=False):
        version, name, checksum, _ = row
        if type(version) is not int or version > registered[-1].version:
            raise MigrationError("SCHEMA_NEWER_THAN_SUPPORTED")
        if (version, name, checksum) != (item.version, item.name, item.checksum):
            raise MigrationError("MIGRATION_CHECKSUM_OR_IDENTITY_MISMATCH")
    return registered[len(rows) - 1]


def observe_schema(handle: WriterConnection | ReaderConnection, clock: Clock) -> SchemaFact | None:
    if type(handle) not in {WriterConnection, ReaderConnection}:
        raise MigrationError("STORE_HANDLE_REQUIRED")
    kind = _file_kind(handle)
    if kind is None:
        return None
    tables = handle.query(
        "SELECT name FROM sqlite_schema WHERE type='table' AND name='schema_migrations'"
    )
    if not tables:
        return None
    registered = migrations(kind)
    rows = handle.query(
        "SELECT version,name,checksum,schema_sha256 FROM schema_migrations ORDER BY version"
    )
    selected = _check_history(rows, registered)
    schema_hash = rows[-1][3]
    if schema_hash != schema_digest(handle):
        raise MigrationError("SCHEMA_DEFINITION_CHANGED")
    for row in handle.query("PRAGMA table_list"):
        if row[1] in {"sqlite_schema", "sqlite_temp_schema"}:
            continue
        if row[2] == "table" and row[5] != 1:
            raise MigrationError("SCHEMA_NOT_STRICT")
    if handle.query("PRAGMA foreign_key_check"):
        raise MigrationError("SCHEMA_FOREIGN_KEY_FAILURE")
    observed = clock.now_utc_ns()
    if type(observed) is not int or observed < 0:
        raise MigrationError("SCHEMA_CLOCK_REFUSED")
    return SchemaFact(
        kind.value, selected.version, selected.name, selected.checksum, str(schema_hash), observed
    )


def require_full(writer: WriterConnection) -> None:
    if writer.settings.synchronous is not SynchronousMode.FULL:
        raise MigrationError("FULL_WRITER_REQUIRED")
    if writer.query("PRAGMA synchronous") != [(FULL_CODE,)] or writer.pragma_problems():
        raise MigrationError("FULL_WRITER_PRAGMAS_REFUSED")
    if not writer.lock_still_held() or writer.file_problems():
        raise MigrationError("WRITER_IDENTITY_REFUSED")


def _migration_check(check: Callable[[], None] | None) -> None:
    if check is not None:
        check()


def _apply_migration(
    writer: WriterConnection,
    clock: Clock,
    item: Migration,
    check: Callable[[], None] | None,
) -> None:
    _migration_check(check)
    with writer.transaction():
        for statement in statements(item.text):
            _migration_check(check)
            writer.execute(statement)
        _migration_check(check)
        if writer.query("PRAGMA foreign_key_check"):
            raise MigrationError("MIGRATION_FOREIGN_KEY_FAILURE")
        applied = clock.now_utc_ns()
        if type(applied) is not int or applied < 0:
            raise MigrationError("MIGRATION_CLOCK_REFUSED")
        digest = schema_digest(writer)
        _migration_check(check)
        writer.execute(
            (
                "INSERT INTO schema_migrations(version,name,checksum,schema_sha256"
                ",applied_utc_ns) VALUES(?,?,?,?,?)"
            ),
            (item.version, item.name, item.checksum, digest, applied),
        )
        _migration_check(check)  # Fresh immediately before the original transaction's COMMIT.


def migrate(
    writer: WriterConnection, clock: Clock, *, check: Callable[[], None] | None = None
) -> SchemaFact:
    _migration_check(check)
    require_full(writer)
    kind = _file_kind(writer)
    if kind is None:
        raise MigrationError("NO_MIGRATION_FOR_DATABASE")
    present = observe_schema(writer, clock)
    if present is None and writer.query(
        "SELECT name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
    ):
        raise MigrationError("UNVERSIONED_NONEMPTY_DATABASE")
    for item in migrations(kind):
        if present is not None and item.version <= present.version:
            continue
        _apply_migration(writer, clock, item, check)
        _migration_check(check)
        present = observe_schema(writer, clock)
    if present is None:
        raise MigrationError("MIGRATION_DID_NOT_PUBLISH")
    _migration_check(check)
    return present
