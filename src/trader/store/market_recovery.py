"""FN27 bounded market-cache check/quarantine/rebuild using the original Store owner.

This is a startup leaf, before any market reader/writer is exposed. It adds no SQLite opener,
schema or writer. The original owner supplies its ordinary ReaderConnection, joins all handles
before quarantine, retires sidecars through its checkpoint/close path, and provisions the new
staging market.db through its existing migration/writer implementation. Missing integration is
reported before any quarantine, never replaced by a permission flag or a second cache writer.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader.store.constants import MARKET_DB_FILENAME
from trader.store.database_file import DatabaseFile, resolve_database_file, sqlite_sidecar_paths
from trader.store.errors import StoreError
from trader.store.settings import DatabaseSettings
from trader.store.snapshots import (
    Directory,
    DurableIO,
    SnapshotBudget,
    SnapshotDurabilityError,
    SnapshotError,
    _copy_file,
    _new_file,
    _opened,
)
from trader.store.writer_lock import WriterLock
from trader_domain.backup_model import market_corrupt_name

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import ReaderConnection
    from trader.store.migrate import SchemaFact


class MissingMarketRecoveryHookError(SnapshotError):
    pass


class MarketRecoveryOwner(Protocol):
    """Bound to the original current Store/runtime; every handle closes before return."""

    def open_reader(self, settings: DatabaseSettings) -> ReaderConnection: ...

    def retire_for_rebuild(
        self, database: DatabaseFile, lock: WriterLock, budget: SnapshotBudget
    ) -> None:
        """Join original readers/jobs; retire sidecars without discarding any uncheckpointed WAL."""
        ...

    def build_staging(self, settings: DatabaseSettings, budget: SnapshotBudget) -> SchemaFact:
        """Provision via the original FULL Store, check schema/quick_check, close all handles.

        The returned fact belongs to this actual settings.path; no sidecar or writer remains.
        """
        ...

    def release_rebuild_lock(self, lock: WriterLock, *, durability_failed: bool) -> None:
        """Original non-mutating kernel release on failed-fsync paths; normal release otherwise."""
        ...


@dataclass(frozen=True, slots=True)
class MarketRecoveryResult:
    rebuilt: bool
    quarantined: Path | None
    schema: SchemaFact | None


def _corrupt(error: sqlite3.DatabaseError) -> bool:
    code = getattr(error, "sqlite_errorcode", None)
    return type(code) is int and code & 0xFF in {sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB}


def _quick_check(
    owner: MarketRecoveryOwner, settings: DatabaseSettings, budget: SnapshotBudget
) -> bool:
    budget.check()
    try:
        with owner.open_reader(settings) as reader, reader.snapshot(budget.check):
            return reader.query("PRAGMA quick_check") == [("ok",)]
    except sqlite3.DatabaseError as error:
        if not _corrupt(error):
            raise
        return False
    except StoreError as error:
        cause = error.__cause__
        if not isinstance(cause, sqlite3.DatabaseError) or not _corrupt(cause):
            raise
        return False


def recover_market(
    *,
    settings: DatabaseSettings,
    owner_uid: int,
    now_utc_ms: int,
    budget: SnapshotBudget,
    owner: MarketRecoveryOwner | None,
) -> MarketRecoveryResult:
    """Check the actual cache; quarantine bad main only after original sidecars are retired.

    Deadline/cancellation, permissions, contention and non-corruption I/O errors never become
    evidence of corruption and never trigger a rebuild. The original writer lock excludes any
    concurrent market writer. A missing sidecar-retirement hook leaves every original byte in
    place. Startup must invoke this leaf before publishing cache freshness to consumers.
    """
    if owner is None:
        raise MissingMarketRecoveryHookError("original Store market reader/rebuild hook is missing")
    if settings.path.name != MARKET_DB_FILENAME:
        raise SnapshotError("market recovery accepts only the original market.db")
    original = resolve_database_file(settings.path, create=False)
    if _quick_check(owner, settings, budget):
        if original.problems():
            raise SnapshotError("market identity changed during quick_check")
        return MarketRecoveryResult(rebuilt=False, quarantined=None, schema=None)
    quarantine = market_corrupt_name(now_utc_ms)
    staging_name = "." + quarantine + ".rebuild"
    with Directory(settings.path.parent, owner_uid) as parent:
        if os.path.lexists(parent.path / quarantine) or os.path.lexists(parent.path / staging_name):
            raise FileExistsError("market quarantine/staging path already exists")
        lock = WriterLock(settings.path, budget.clock)
        lock.acquire(create_database=False)
        durability_failed = False
        try:
            if (
                lock.database is None
                or lock.database.key != original.key
                or not lock.verify_still_held()
            ):
                raise SnapshotError("market kernel exclusion no longer owns the observed cache")
            owner.retire_for_rebuild(original, lock, budget)
            if original.problems() or any(
                os.path.lexists(path) for path in sqlite_sidecar_paths(original.path)
            ):
                raise MissingMarketRecoveryHookError(
                    "original market owner must retire its sidecars first"
                )
            budget.check()
            os.mkdir(staging_name, mode=0o700, dir_fd=parent.fd)
            staging = parent.path / staging_name
            rebuilt_settings = DatabaseSettings(
                path=staging / MARKET_DB_FILENAME,
                synchronous=settings.synchronous,
                busy_timeout_ms=settings.busy_timeout_ms,
                wal_autocheckpoint_pages=settings.wal_autocheckpoint_pages,
            )
            schema = owner.build_staging(rebuilt_settings, budget)
            candidate = resolve_database_file(rebuilt_settings.path, create=False)
            if schema.database_name != MARKET_DB_FILENAME or candidate.problems():
                raise SnapshotError("rebuilt market cache failed its original Store checks")
            if any(os.path.lexists(path) for path in sqlite_sidecar_paths(candidate.path)):
                raise MissingMarketRecoveryHookError(
                    "rebuilt market owner did not close/retire its sidecars"
                )
            with Directory(staging, owner_uid) as prepared:
                _publish_market(parent, prepared, original, quarantine, lock, budget)
            return MarketRecoveryResult(
                rebuilt=True, quarantined=parent.path / quarantine, schema=schema
            )
        except SnapshotDurabilityError:
            durability_failed = True
            raise
        finally:
            owner.release_rebuild_lock(lock, durability_failed=durability_failed)


def _publish_market(
    parent: Directory,
    prepared: Directory,
    original: DatabaseFile,
    quarantine: str,
    lock: WriterLock,
    budget: SnapshotBudget,
) -> None:
    """All old sidecars are absent; preserve the bad file before installing the checked cache."""
    budget.check()
    parent.check()
    prepared.check()
    if original.problems() or not lock.verify_still_held():
        raise SnapshotError("market exclusion changed before publication")
    io = DurableIO()
    # Preserve exact corrupt bytes before replacement. Copying to the quarantine name first,
    # instead of removing main first, avoids a crash prefix with no market.db. It is never a
    # financial writer and never discards a WAL: original sidecars were already retired.
    io.sync(prepared.fd)
    with _opened(parent, original.path.name) as current, _new_file(parent, quarantine, io) as old:
        if current.key != original.key:
            raise SnapshotError("market database changed before quarantine")
        _copy_file(current, old, budget)
        io.sync(old.fd)
    io.sync(parent.fd)
    budget.check()
    parent.check()
    prepared.check()
    if not lock.verify_still_held():
        raise SnapshotError("market exclusion changed after quarantine")
    io.mutation()
    os.replace(MARKET_DB_FILENAME, original.path.name, src_dir_fd=prepared.fd, dst_dir_fd=parent.fd)
    io.sync(parent.fd)
