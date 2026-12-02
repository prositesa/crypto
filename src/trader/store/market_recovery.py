"""FN27 bounded market-cache check/quarantine/rebuild using the original Store owner.

This is a startup leaf, before any market reader/writer is exposed. It adds no SQLite opener,
schema or writer. The original owner supplies its ordinary ReaderConnection, joins all handles
before quarantine, retires sidecars through its checkpoint/close path, and provisions the new
staging market.db through its existing migration/writer implementation. Missing integration is
reported before any quarantine, never replaced by a permission flag or a second cache writer.
"""

from __future__ import annotations

import fcntl
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from trader.store.constants import MARKET_DB_FILENAME
from trader.store.database_file import DatabaseFile, resolve_database_file, sqlite_sidecar_paths
from trader.store.errors import StoreError
from trader.store.market_schema import MarketStagingWorkRetainedError
from trader.store.settings import DatabaseSettings
from trader.store.snapshots import (
    Directory,
    DurabilityFailure,
    DurableIO,
    SnapshotBudget,
    SnapshotError,
    _cleanup_after,
    _copy_file,
    _finish_cleanup,
    _managed,
    _new_file,
    _opened,
)
from trader.store.writer_lock import WriterLock, lock_path_for
from trader_domain.backup_model import market_corrupt_name

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from trader.store.connection import ReaderConnection
    from trader.store.migrate import SchemaFact


class MissingMarketRecoveryHookError(SnapshotError):
    pass


class MarketRecoveryOwner(Protocol):
    """Bound to the original current Store/runtime; every handle closes before return."""

    def open_reader(self, settings: DatabaseSettings) -> ReaderConnection: ...

    def retire_for_rebuild(
        self,
        database: DatabaseFile,
        lock: WriterLock,
        budget: SnapshotBudget,
        *,
        durability: DurabilityFailure,
    ) -> None:
        """Join readers/jobs and retire sidecars; poison actual storage failure before cleanup."""
        ...

    def build_staging(
        self,
        settings: DatabaseSettings,
        budget: SnapshotBudget,
        *,
        durability: DurabilityFailure,
    ) -> SchemaFact:
        """Provision via the original FULL Store, check schema/quick_check, close all handles.

        The returned fact belongs to this actual settings.path; no sidecar or writer remains.
        Poison durability at an actual failed fsync/IOERR/FULL before cleanup/grouping.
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
        with (
            _managed(owner.open_reader(settings)) as reader,
            _managed(reader.snapshot(budget.check)),
        ):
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
    io = DurableIO()
    with Directory(settings.path.parent, owner_uid) as parent:
        if os.path.lexists(parent.path / quarantine) or os.path.lexists(parent.path / staging_name):
            raise FileExistsError("market quarantine/staging path already exists")
        lock = WriterLock(settings.path, budget.clock)
        lock.acquire(create_database=False)
        with _cleanup_after(lambda: owner.release_rebuild_lock(lock, durability_failed=io.failed)):
            if (
                lock.database is None
                or lock.database.key != original.key
                or not lock.verify_still_held()
            ):
                raise SnapshotError("market kernel exclusion no longer owns the observed cache")
            owner.retire_for_rebuild(original, lock, budget, durability=io)
            if original.problems() or any(
                os.path.lexists(path) for path in sqlite_sidecar_paths(original.path)
            ):
                raise MissingMarketRecoveryHookError(
                    "original market owner must retire its sidecars first"
                )
            budget.check()
            with _staging_directory(parent, staging_name, owner_uid, io, budget) as prepared:
                rebuilt_settings = DatabaseSettings(
                    path=prepared.path / MARKET_DB_FILENAME,
                    synchronous=settings.synchronous,
                    busy_timeout_ms=settings.busy_timeout_ms,
                    wal_autocheckpoint_pages=settings.wal_autocheckpoint_pages,
                )
                schema = owner.build_staging(rebuilt_settings, budget, durability=io)
                candidate = resolve_database_file(rebuilt_settings.path, create=False)
                if schema.database_name != MARKET_DB_FILENAME or candidate.problems():
                    raise SnapshotError("rebuilt market cache failed its original Store checks")
                if any(os.path.lexists(path) for path in sqlite_sidecar_paths(candidate.path)):
                    raise MissingMarketRecoveryHookError(
                        "rebuilt market owner did not close/retire its sidecars"
                    )
                _publish_market(parent, prepared, original, quarantine, lock, budget, io)
            return MarketRecoveryResult(
                rebuilt=True, quarantined=parent.path / quarantine, schema=schema
            )


@contextmanager
def _staging_directory(
    parent: Directory, name: str, owner_uid: int, io: DurableIO, budget: SnapshotBudget
) -> Iterator[Directory]:
    parent.check()
    budget.check()
    io.mutation()
    os.mkdir(name, mode=0o700, dir_fd=parent.fd)
    created = os.stat(name, dir_fd=parent.fd, follow_symlinks=False)
    expected = (created.st_dev, created.st_ino)
    try:
        prepared = Directory(parent.path / name, owner_uid)
    except BaseException as error:
        _finish_cleanup(error, lambda: _remove_empty_staging(parent, name, expected, io))
        raise
    try:
        yield prepared
    except BaseException as error:
        if io.failed:
            error.add_note("retained owned staging after failed fsync: " + str(prepared.path))
        primary = error
        _finish_cleanup(error, lambda: _retire_failed_staging(parent, name, prepared, io, primary))
        raise
    else:
        _retire_staging(parent, name, prepared, io)


def _staging_error_tree(error: BaseException) -> Iterator[BaseException]:
    """Explicit propagation only; implicit handling context can point to stale custody."""
    pending = [error]
    visited: set[int] = set()
    while pending:
        current = pending.pop()
        if id(current) in visited:
            continue
        visited.add(id(current))
        yield current
        if isinstance(current, BaseExceptionGroup):
            pending.extend(reversed(current.exceptions))
        if current.__cause__ is not None:
            pending.append(current.__cause__)


def _retire_failed_staging(
    parent: Directory,
    name: str,
    prepared: Directory,
    io: DurableIO,
    primary: BaseException,
) -> None:
    """Observe actual original jobs before touching any staging file on a failed build."""
    prior = tuple(_staging_error_tree(primary))
    seen = {id(error) for error in prior}
    owners: set[int] = set()
    errors: list[BaseException] = []
    retained = False
    for error in prior:
        if not isinstance(error, MarketStagingWorkRetainedError) or id(error.owner) in owners:
            continue
        owners.add(id(error.owner))
        if error.settings.path != prepared.path / MARKET_DB_FILENAME:
            retained = True
            primary.add_note("retained staging: original job names a different staging path")
            continue
        try:
            # The original operation observes completion/handles without waiting,
            # closing a live Store, renewing a deadline or retrying provisioning.
            error.owner.retire_staging()
        except BaseException as observed:  # noqa: BLE001 -- Keep every original observation error until the leaf FD closes.
            if id(observed) not in seen:
                seen.add(id(observed))
                errors.append(observed)
            try:
                completed_failure = (
                    error.future.done()
                    and not error.future.cancelled()
                    and error.future.exception() is observed
                )
            except BaseException as observation_error:  # noqa: BLE001 -- No actual completion proof; preserve this error too.
                errors.append(observation_error)
                completed_failure = False
            # The original retire_staging contract re-raises an actual completed
            # operation error only AFTER checking that Store/writer custody is gone.
            # Completion alone, a typed retained debt or an unknown error cannot
            # substitute for that original observation.
            if not completed_failure or any(
                isinstance(item, MarketStagingWorkRetainedError)
                for item in _staging_error_tree(observed)
            ):
                retained = True
    if retained:
        primary.add_note(
            "retained owned staging under original job/handle custody: " + str(prepared.path)
        )
    try:
        if retained:
            prepared.close()  # Only the leaf's directory FD; every original handle stays owned.
        else:
            _retire_staging(parent, name, prepared, io)
    except BaseException as cleanup:  # noqa: BLE001 -- FD retirement never hides the primary or observed job failure.
        errors.append(cleanup)
    if errors:
        raise BaseExceptionGroup("market staging observation/cleanup failures", errors)


def _remove_empty_staging(
    parent: Directory, name: str, expected: tuple[int, int], io: DurableIO
) -> None:
    if io.failed:
        return
    parent.check()
    current = os.stat(name, dir_fd=parent.fd, follow_symlinks=False)
    if (current.st_dev, current.st_ino) != expected:
        raise SnapshotError("staging cleanup refused a changed directory identity")
    io.mutation()
    os.rmdir(name, dir_fd=parent.fd)  # refuses any foreign/nested content; never recursive
    io.sync(parent.fd)


def _retire_staging(parent: Directory, name: str, prepared: Directory, io: DurableIO) -> None:
    errors: list[BaseException] = []
    if not io.failed:
        try:
            _retire_staging_files(prepared, io)
        except BaseException as error:  # noqa: BLE001 - collect every cleanup error and raise below
            errors.append(error)
    try:
        prepared.close()
    except BaseException as error:  # noqa: BLE001 - keep close failure alongside earlier cleanup errors
        errors.append(error)
    if not io.failed:
        try:
            _remove_empty_staging(parent, name, prepared.key, io)
        except BaseException as error:  # noqa: BLE001 - preserve all independent cleanup failures
            errors.append(error)
    if errors:
        errors[0].add_note("staging cleanup path: " + str(prepared.path))
        raise BaseExceptionGroup("market staging cleanup failed", errors)


def _retire_staging_files(prepared: Directory, io: DurableIO) -> None:
    """Only this private build's regular owned DB/sidecars/lock, after its owner retired."""
    prepared.check()
    path = prepared.path / MARKET_DB_FILENAME
    names = [MARKET_DB_FILENAME, *(sidecar.name for sidecar in sqlite_sidecar_paths(path))]
    lock_name = lock_path_for(path).name
    if os.path.lexists(prepared.path / lock_name):
        with _opened(prepared, lock_name) as held:
            fcntl.flock(held.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _unlink_staging_files(prepared, names, io)
            held.check()
            io.mutation()
            os.unlink(lock_name, dir_fd=prepared.fd)
    else:
        _unlink_staging_files(prepared, names, io)
    io.sync(prepared.fd)


def _unlink_staging_files(prepared: Directory, names: list[str], io: DurableIO) -> None:
    errors: list[BaseException] = []
    for name in names:
        if io.failed:
            break
        try:
            os.stat(name, dir_fd=prepared.fd, follow_symlinks=False)
        except FileNotFoundError:
            continue
        try:
            with _opened(prepared, name) as target:
                target.check()
                io.mutation()
                os.unlink(name, dir_fd=prepared.fd)
        except BaseException as error:  # noqa: BLE001 - retire other owned FDs, then raise the group
            errors.append(error)
    if errors:
        raise BaseExceptionGroup("owned market staging files could not retire", errors)


def _publish_market(
    parent: Directory,
    prepared: Directory,
    original: DatabaseFile,
    quarantine: str,
    lock: WriterLock,
    budget: SnapshotBudget,
    io: DurableIO,
) -> None:
    """All old sidecars are absent; preserve the bad file before installing the checked cache."""
    budget.check()
    parent.check()
    prepared.check()
    if original.problems() or not lock.verify_still_held():
        raise SnapshotError("market exclusion changed before publication")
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
    budget.check()
    io.mutation()
    os.replace(MARKET_DB_FILENAME, original.path.name, src_dir_fd=prepared.fd, dst_dir_fd=parent.fd)
    io.sync(parent.fd)
