"""Closed SQLite copy/read hooks on the original Store and original owner callbacks.

No financial writer, generic SQL executor, permission flag or second recovery owner
is introduced. Runtime reader/job retirement and market provisioning stay explicit
original-owner callbacks; absent callbacks refuse before filesystem publication.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Protocol

from trader.store.connection import ReaderConnection
from trader.store.constants import CORE_DB_FILENAME, MARKET_DB_FILENAME
from trader.store.database_file import DatabaseFile, sqlite_sidecar_paths
from trader.store.snapshots import (
    MissingMarketRecoveryHookError,
    MissingSnapshotHookError,
    OriginalSnapshotFailureOwner,
    SnapshotDurabilityError,
    SnapshotError,
    _durability_fault,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.migrate import SchemaFact
    from trader.store.settings import DatabaseSettings
    from trader.store.snapshots import DurabilityFailure, SnapshotBudget, SnapshotTarget
    from trader.store.store import Store
    from trader.store.writer_lock import WriterLock


class OriginalSnapshotRetirement(Protocol):
    """The actual runtime owner must poison at a failed sync before its own cleanup."""

    def __call__(
        self,
        database: DatabaseFile,
        lock: WriterLock,
        check: Callable[[], None],
        /,
        *,
        durability: DurabilityFailure,
    ) -> None: ...


class OriginalMarketBuild(Protocol):
    """The original market provisioner, with the same irreversible failure context."""

    def __call__(
        self,
        settings: DatabaseSettings,
        budget: SnapshotBudget,
        /,
        *,
        durability: DurabilityFailure,
    ) -> SchemaFact: ...


class SQLiteSnapshotOwner:
    """Actual copy/read adapter; original runtime retirement is never inferred from DATA."""

    def __init__(
        self,
        store: Store,
        settings: DatabaseSettings,
        *,
        retire_original: OriginalSnapshotRetirement | None = None,
        build_market_original: OriginalMarketBuild | None = None,
        failure_owner: OriginalSnapshotFailureOwner | None = None,
    ) -> None:
        self._store, self._settings = store, settings
        self._failure_owner = failure_owner
        self._retire_original = retire_original
        self._build_market_original = build_market_original
        self._durability_failed = False

    def _mutable_operation(self, durability: DurabilityFailure) -> None:
        self._durability_failed |= durability.failed
        if self._durability_failed:
            durability.poison()
            raise SnapshotDurabilityError("snapshot owner stopped after a durability failure")

    def _failure(self, error: BaseException, durability: DurabilityFailure) -> None:
        if self._failure_owner is not None:
            self._failure_owner.record_existing_core_failure(error)
        if _durability_fault(error):
            durability.poison()
        self._durability_failed |= durability.failed

    def vacuum_into(
        self,
        source: DatabaseFile,
        target: SnapshotTarget,
        check: Callable[[], None],
        *,
        durability: DurabilityFailure,
    ) -> None:
        self._mutable_operation(durability)
        if source.path != self._settings.path or source.path.name != CORE_DB_FILENAME:
            raise SnapshotError("snapshot source differs from the original Store settings")
        try:
            if self._failure_owner is None:
                ReaderConnection.vacuum_snapshot(
                    source, self._settings, target, check, durability=durability
                )
            else:
                ReaderConnection.vacuum_snapshot(
                    source,
                    self._settings,
                    target,
                    check,
                    durability=durability,
                    failure_owner=self._failure_owner,
                )
            self._mutable_operation(durability)
        except BaseException as error:
            self._failure(error, durability)
            raise

    def open_copy(self, database: DatabaseFile, settings: DatabaseSettings) -> ReaderConnection:
        if self._failure_owner is None:
            return ReaderConnection.open_snapshot_copy(database, settings)
        return ReaderConnection.open_snapshot_copy(
            database, settings, failure_owner=self._failure_owner
        )

    def open_reader(self, settings: DatabaseSettings) -> ReaderConnection:
        """Market recovery uses the original Store's ordinary strict-WAL reader."""
        if settings != self._settings:
            raise SnapshotError("market reader differs from the original Store settings")
        return self._store.open_reader(settings)

    def _retire(
        self,
        database: DatabaseFile,
        lock: WriterLock,
        check: Callable[[], None],
        *,
        durability: DurabilityFailure,
    ) -> None:
        self._mutable_operation(durability)
        if self._retire_original is None:
            raise MissingSnapshotHookError(
                "original runtime reader/job retirement callback is missing"
            )
        check()
        if database.path != self._settings.path or lock.database is None:
            raise SnapshotError("retirement differs from the original database owner")
        if lock.database.key != database.key or not lock.verify_still_held():
            raise SnapshotError("retirement has no current original kernel exclusion")
        try:
            self._retire_original(database, lock, check, durability=durability)
            self._mutable_operation(durability)
        except BaseException as error:
            self._failure(error, durability)
            raise
        check()
        if not self._store.closed:
            raise MissingSnapshotHookError("original Store still has unretired handles")
        if database.problems() or any(
            os.path.lexists(path) for path in sqlite_sidecar_paths(database.path)
        ):
            raise MissingSnapshotHookError("original Store has not retired its SQLite sidecars")
        if not lock.verify_still_held():
            raise SnapshotError("retirement lost original kernel exclusion")

    def retire_for_restore(
        self,
        database: DatabaseFile,
        lock: WriterLock,
        check: Callable[[], None],
        *,
        durability: DurabilityFailure,
    ) -> None:
        self._retire(database, lock, check, durability=durability)

    def release_restore_lock(self, lock: WriterLock, *, durability_failed: bool) -> None:
        self._durability_failed |= durability_failed
        if self._durability_failed:
            lock.release_after_durability_failure()
        else:
            lock.release()

    def retire_for_rebuild(
        self,
        database: DatabaseFile,
        lock: WriterLock,
        budget: SnapshotBudget,
        *,
        durability: DurabilityFailure,
    ) -> None:
        try:
            self._retire(database, lock, budget.check, durability=durability)
        except MissingSnapshotHookError as error:
            raise MissingMarketRecoveryHookError(str(error)) from error

    def build_staging(
        self,
        settings: DatabaseSettings,
        budget: SnapshotBudget,
        *,
        durability: DurabilityFailure,
    ) -> SchemaFact:
        self._mutable_operation(durability)
        if self._build_market_original is None:
            raise MissingMarketRecoveryHookError("original market provisioning callback is missing")
        if (
            self._settings.path.name != MARKET_DB_FILENAME
            or settings.path.name != MARKET_DB_FILENAME
            or settings.path.parent.parent != self._settings.path.parent
        ):
            raise SnapshotError("market staging is outside its original database owner")
        budget.check()
        try:
            result = self._build_market_original(settings, budget, durability=durability)
            self._mutable_operation(durability)
        except BaseException as error:
            self._failure(error, durability)
            raise
        budget.check()
        return result

    def release_rebuild_lock(self, lock: WriterLock, *, durability_failed: bool) -> None:
        self.release_restore_lock(lock, durability_failed=durability_failed)
