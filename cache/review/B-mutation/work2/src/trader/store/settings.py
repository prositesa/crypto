"""Per-file settings of a database that the Store opens.

The values come from GLOSSARY.md 1.10 (files, ``synchronous``), research/runtime.md 9.2
(``runtime.db.busy_timeout_ms``, ``runtime.db.wal_autocheckpoint_pages``) and
ARCHITECTURE.md section 8 (``core.db`` FULL, ``market.db`` NORMAL). The configuration schema
(``trader.config``) owns the key names and calls the constructors with its validated values;
this module imports nothing from it.
"""

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator

from trader.store.constants import (
    CORE_DB_FILENAME,
    DEFAULT_BUSY_TIMEOUT_MS,
    DEFAULT_WAL_AUTOCHECKPOINT_PAGES,
    MARKET_DB_FILENAME,
)
from trader.store.database_file import database_name_problem, path_length_problem


class SynchronousMode(StrEnum):
    """``PRAGMA synchronous`` values the Store may use.

    OFF is deliberately absent (research/runtime.md DB-02, DB-03: it can corrupt on an OS crash
    or power loss). EXTRA is absent because it equals FULL in WAL (DB-02).
    """

    NORMAL = "NORMAL"
    FULL = "FULL"


class DatabaseSettings(BaseModel):
    """Everything the Store needs to open one database file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: Path = Field(description="Absolute path of the database file on a local fixed disk.")
    synchronous: SynchronousMode
    busy_timeout_ms: int = Field(default=DEFAULT_BUSY_TIMEOUT_MS, gt=0)
    wal_autocheckpoint_pages: int = Field(default=DEFAULT_WAL_AUTOCHECKPOINT_PAGES, gt=0)

    @field_validator("path")
    @classmethod
    def _path_is_usable(cls, value: Path) -> Path:
        """Refuse relative paths, SQLite pseudo names, paths too long for the sidecars and file
        names that are a second spelling of another file (trailing dot or space, ``:`` streams,
        8.3 short names, device names; SW-1: one file, one name, one lock)."""
        if not value.is_absolute():
            raise ValueError("database path must be absolute")
        if value.name in {"", ".", ".."}:
            raise ValueError("database path must name a file")
        problem = database_name_problem(value.name) or path_length_problem(value)
        if problem is not None:
            raise ValueError(problem)
        return value


def core_database_settings(
    data_dir: Path,
    *,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    wal_autocheckpoint_pages: int = DEFAULT_WAL_AUTOCHECKPOINT_PAGES,
) -> DatabaseSettings:
    """Settings of ``core.db``: durable, ``synchronous=FULL`` (GL 1.10, DB-02)."""
    return DatabaseSettings(
        path=data_dir / CORE_DB_FILENAME,
        synchronous=SynchronousMode.FULL,
        busy_timeout_ms=busy_timeout_ms,
        wal_autocheckpoint_pages=wal_autocheckpoint_pages,
    )


def market_database_settings(
    data_dir: Path,
    *,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    wal_autocheckpoint_pages: int = DEFAULT_WAL_AUTOCHECKPOINT_PAGES,
) -> DatabaseSettings:
    """Settings of ``market.db``: ``synchronous=NORMAL`` (GL 1.10, AR-S-14, AR-S-15)."""
    return DatabaseSettings(
        path=data_dir / MARKET_DB_FILENAME,
        synchronous=SynchronousMode.NORMAL,
        busy_timeout_ms=busy_timeout_ms,
        wal_autocheckpoint_pages=wal_autocheckpoint_pages,
    )
