"""Real original-Store copy/read hooks and kernel release; Linux controls remain UNRUN."""

from __future__ import annotations

import asyncio
import errno
import hashlib
import os
import sqlite3
from contextlib import contextmanager
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.support import local_disk_mounts
from trader.store import ReadOnlyViolationError, Store
from trader.store import connection as connection_module
from trader.store.authorizer import SnapshotVacuumAuthorizer
from trader.store.connection import ReaderConnection
from trader.store.database_file import DatabaseFile, resolve_database_file, sqlite_sidecar_paths
from trader.store.errors import StatementRefusedError, StoreError, StoreRefusal
from trader.store.market_recovery import MissingMarketRecoveryHookError
from trader.store.migrate import SchemaFact, migrate
from trader.store.settings import DatabaseSettings, core_database_settings
from trader.store.snapshot_owner import SQLiteSnapshotOwner
from trader.store.snapshots import (
    Directory,
    DurabilityFailure,
    DurableIO,
    MissingSnapshotHookError,
    SnapshotBudget,
    SnapshotDurabilityError,
    SnapshotTarget,
    create_snapshot,
    verify_snapshot,
)
from trader.store.writer_lock import WriterLock
from trader_domain.backup_model import SnapshotKind
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path
    from sqlite3 import _Parameters

_CREATED_MS = 1_794_443_400_123


@pytest.fixture
def source(tmp_path: Path) -> Iterator[tuple[Store, DatabaseSettings, SchemaFact, ManualClock]]:
    state = tmp_path / "state"
    state.mkdir(mode=0o700)
    clock = ManualClock(_CREATED_MS * NS_PER_MS)
    settings = core_database_settings(state)
    with Store(clock, mounts=local_disk_mounts(state)) as store:
        schema = migrate(store.open_writer(settings), clock)
        yield store, settings, schema, clock


def budget(clock: ManualClock) -> SnapshotBudget:
    return SnapshotBudget(
        clock, clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS, Event()
    )


def _settings(settings: DatabaseSettings, path: Path) -> DatabaseSettings:
    return DatabaseSettings(
        path=path,
        synchronous=settings.synchronous,
        busy_timeout_ms=settings.busy_timeout_ms,
        wal_autocheckpoint_pages=settings.wal_autocheckpoint_pages,
    )


def _capture(descriptors: tuple[int, ...]) -> tuple[tuple[int, str], ...]:
    return tuple(
        (os.fstat(fd).st_size, hashlib.sha256(os.pread(fd, os.fstat(fd).st_size, 0)).hexdigest())
        for fd in descriptors
    )


@contextmanager
def _target(path: Path) -> Iterator[SnapshotTarget]:
    path.mkdir(mode=0o700)
    with Directory(path, os.getuid()) as directory:
        fd = os.open(
            "copy.pending",
            os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o644,
            dir_fd=directory.fd,
        )
        try:
            info = os.fstat(fd)
            yield SnapshotTarget(directory, "copy.pending", fd, (info.st_dev, info.st_ino))
        finally:
            os.close(fd)


def test_real_owner_creates_a_checked_copy_without_mutating_original_db_or_wal(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock], tmp_path: Path
) -> None:
    store, settings, schema, clock = source
    owner = SQLiteSnapshotOwner(store, settings)
    # Keep every external source-file description until AFTER the SQLite writer closes:
    # closing another FD of its file while it runs would drop SQLite POSIX locks.
    descriptors: list[int] = []
    try:
        descriptors.extend(
            os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            for path in (settings.path, sqlite_sidecar_paths(settings.path)[0])
        )
        before = _capture(tuple(descriptors))
        destination = tmp_path / "daily"
        destination.mkdir(mode=0o700)
        result = create_snapshot(
            source=resolve_database_file(settings.path, create=False),
            settings=settings,
            directory=destination,
            owner_uid=os.getuid(),
            kind=SnapshotKind.DAILY,
            created_utc_ms=_CREATED_MS,
            expected_schema=schema,
            budget=budget(clock),
            sqlite_owner=owner,
        )
        assert _capture(tuple(descriptors)) == before
        with Directory(destination, os.getuid()) as directory:
            marker = verify_snapshot(
                directory=directory,
                name=result.path.name,
                settings=settings,
                expected_schema=schema,
                budget=budget(clock),
                sqlite_owner=owner,
            )
        assert marker.daily_check is not None
        assert marker.daily_check.schema_version == schema.version
        assert marker.daily_check.row_counts["schema_migrations"] > 0
    finally:
        store.close()
        for fd in descriptors:
            os.close(fd)


def test_original_readers_and_writers_keep_their_existing_sql_denials(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock], tmp_path: Path
) -> None:
    store, settings, _, clock = source
    target = tmp_path / "forbidden.db"
    with store.open_reader(settings) as reader:
        with pytest.raises(ReadOnlyViolationError):
            reader.query("VACUUM main INTO ?", (str(target),))
        with pytest.raises(ReadOnlyViolationError):
            reader.query("ATTACH DATABASE ? AS other", (str(target),))
        with pytest.raises(ReadOnlyViolationError):
            reader.query("CREATE TABLE forbidden (id INTEGER)")
        assert reader.pragma_problems() == []
    maintenance_path = tmp_path / "maintenance"
    maintenance_path.mkdir(mode=0o700)
    with Store(clock, mounts=local_disk_mounts(maintenance_path)) as maintenance:
        writer = maintenance.open_writer(core_database_settings(maintenance_path))
        with pytest.raises(StatementRefusedError):
            writer.execute("ATTACH DATABASE ? AS other", (str(target),))
    # The new copy-specific opener explicitly refuses the original database name.
    owner = SQLiteSnapshotOwner(store, settings)
    with pytest.raises(StoreError) as refused:
        owner.open_copy(resolve_database_file(settings.path, create=False), settings)
    assert refused.value.refusal is StoreRefusal.INVALID_ARGUMENT
    assert not target.exists()


def test_one_operation_authorizer_has_only_one_exact_target_and_no_main_or_temp_writes() -> None:
    policy = SnapshotVacuumAuthorizer("/private/one-output.db")
    assert (
        policy(sqlite3.SQLITE_ATTACH, "/private/other.db", None, None, None) == sqlite3.SQLITE_DENY
    )
    assert (
        policy(sqlite3.SQLITE_ATTACH, "/private/one-output.db", None, None, None)
        == sqlite3.SQLITE_OK
    )
    for database in ("main", "temp"):
        assert policy(sqlite3.SQLITE_INSERT, "records", None, database, None) == sqlite3.SQLITE_DENY
    assert (
        policy(sqlite3.SQLITE_FUNCTION, None, "load_extension", None, None) == sqlite3.SQLITE_DENY
    )
    assert (
        policy(sqlite3.SQLITE_ATTACH, "/private/one-output.db", None, None, None)
        == sqlite3.SQLITE_DENY
    )


def test_nonempty_and_replaced_targets_are_refused_without_overwriting_other_files(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock], tmp_path: Path
) -> None:
    store, settings, _, _ = source
    owner = SQLiteSnapshotOwner(store, settings)
    original = resolve_database_file(settings.path, create=False)
    with _target(tmp_path / "target") as target:
        os.write(target.fd, b"existing incomplete output")
        with pytest.raises(StoreError) as refused:
            owner.vacuum_into(original, target, lambda: None, durability=DurabilityFailure())
        assert refused.value.refusal is StoreRefusal.INVALID_ARGUMENT
        assert os.pread(target.fd, 64, 0) == b"existing incomplete output"
        target.path.rename(target.path.with_name("retained-incomplete"))
        target.path.write_bytes(b"replacement must stay unchanged")
        with pytest.raises(ValueError, match="identity changed"):
            owner.vacuum_into(original, target, lambda: None, durability=DurabilityFailure())
        assert target.path.read_bytes() == b"replacement must stay unchanged"


@pytest.mark.parametrize("mode", ["delete", "wal"])
def test_detached_copy_reader_reuses_readonly_authorizer_without_weakening_original_wal_open(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock], tmp_path: Path, mode: str
) -> None:
    store, settings, _, clock = source
    owner = SQLiteSnapshotOwner(store, settings)
    with _target(tmp_path / "copy") as target:
        owner.vacuum_into(
            resolve_database_file(settings.path, create=False),
            target,
            lambda: None,
            durability=DurabilityFailure(),
        )
        copied = _settings(settings, target.path)
        if mode == "wal":
            # A copy-only fixture conversion through the actual original Store.
            with Store(clock, mounts=local_disk_mounts(target.path.parent)) as maintenance:
                maintenance.open_writer(copied)
        database = resolve_database_file(target.path, create=False)
        with owner.open_copy(database, copied) as reader:
            assert reader.query("PRAGMA journal_mode") == [(mode,)]
            assert reader.query("PRAGMA query_only") == [(1,)]
            assert reader.query("PRAGMA quick_check") == [("ok",)]
            assert reader.pragma_problems() == []
            with pytest.raises(ReadOnlyViolationError):
                reader.query("CREATE TABLE forbidden (id INTEGER)")
        if mode == "delete":
            with pytest.raises(StoreError) as refused:
                ReaderConnection.open(copied)
            assert refused.value.refusal is StoreRefusal.PRAGMA_MISMATCH


@pytest.mark.parametrize("cancelled", [False, True])
def test_sqlite_progress_retains_original_callback_error_and_closes_actual_connection(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cancelled: bool,
) -> None:
    store, settings, _, _ = source
    owner = SQLiteSnapshotOwner(store, settings)
    opened: list[sqlite3.Connection] = []
    native = connection_module._connect_read_only

    def capture(
        value: DatabaseSettings, *, detached_copy: DatabaseFile | None = None
    ) -> sqlite3.Connection:
        conn = native(value, detached_copy=detached_copy)
        opened.append(conn)
        return conn

    monkeypatch.setattr(connection_module, "_connect_read_only", capture)
    failure = (
        asyncio.CancelledError("real callback cancellation")
        if cancelled
        else ValueError("callback failed")
    )

    def check() -> None:
        if opened and opened[0].in_transaction:
            raise failure

    with _target(tmp_path / "cancel") as target:
        with pytest.raises(type(failure)) as raised:
            owner.vacuum_into(
                resolve_database_file(settings.path, create=False),
                target,
                check,
                durability=DurabilityFailure(),
            )
        assert raised.value is failure
        assert opened
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            opened[0].execute("SELECT 1")


@pytest.mark.parametrize("code", [sqlite3.SQLITE_IOERR, sqlite3.SQLITE_FULL])
def test_callback_cancellation_and_distinct_sqlite_failure_survive_actual_close_failure(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    code: int,
) -> None:
    store, settings, _, _ = source
    owner = SQLiteSnapshotOwner(store, settings)
    durability = DurabilityFailure()
    opened: list[sqlite3.Connection] = []
    interrupted: list[sqlite3.Error] = []
    closed_after_poison: list[bool] = []
    cancellation = asyncio.CancelledError("original progress cancellation")
    sql_failure = sqlite3.OperationalError("distinct SQLite storage failure")
    sql_failure.sqlite_errorcode = code
    cleanup_failure = OSError(errno.EIO, "reported failure after actual connection close")

    class FaultConnection(sqlite3.Connection):
        def execute(self, sql: str, parameters: _Parameters = (), /) -> sqlite3.Cursor:
            try:
                return super().execute(sql, parameters)
            except sqlite3.Error as error:
                if sql != "VACUUM main INTO ?":
                    raise
                # The real SQLite progress handler recorded the cancellation first.
                interrupted.append(error)
                raise sql_failure from None

        def close(self) -> None:
            closed_after_poison.append(durability.failed)
            super().close()
            raise cleanup_failure

    def capture(
        value: DatabaseSettings, *, detached_copy: DatabaseFile | None = None
    ) -> sqlite3.Connection:
        assert detached_copy is None
        conn = sqlite3.connect(
            value.path.as_uri() + "?mode=ro", uri=True, autocommit=True, factory=FaultConnection
        )
        opened.append(conn)
        return conn

    monkeypatch.setattr(connection_module, "_connect_read_only", capture)

    def check() -> None:
        if opened and opened[0].in_transaction:
            raise cancellation

    with _target(tmp_path / "combined-errors") as target:
        with pytest.raises(BaseExceptionGroup) as raised:
            owner.vacuum_into(
                resolve_database_file(settings.path, create=False),
                target,
                check,
                durability=durability,
            )
        assert interrupted
        assert all(error.sqlite_errorcode == sqlite3.SQLITE_INTERRUPT for error in interrupted)
        assert durability.failed
        assert closed_after_poison == [True]
        operation = raised.value.exceptions[0]
        assert isinstance(operation, BaseExceptionGroup)
        assert operation.exceptions == (cancellation, sql_failure)
        assert raised.value.exceptions[1] is cleanup_failure
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            opened[0].execute("SELECT 1")
        retained = os.pread(target.fd, os.fstat(target.fd).st_size, 0)
        with monkeypatch.context() as fault:

            def forbidden(*_args: object, **_kwargs: object) -> None:
                pytest.fail("a poisoned owner must not mutate or sync another copy attempt")

            fault.setattr(os, "write", forbidden)
            fault.setattr(os, "ftruncate", forbidden)
            fault.setattr(os, "fsync", forbidden)
            with pytest.raises(SnapshotDurabilityError):
                owner.vacuum_into(
                    resolve_database_file(settings.path, create=False),
                    target,
                    lambda: None,
                    durability=DurabilityFailure(),
                )
        assert len(opened) == 1
        assert os.pread(target.fd, os.fstat(target.fd).st_size, 0) == retained


def test_failed_sync_poison_is_visible_before_sqlite_cleanup_and_lock_release_is_nonmutating(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, settings, _, clock = source
    owner = SQLiteSnapshotOwner(store, settings)
    durability = DurableIO()
    opened: list[sqlite3.Connection] = []
    closed_after_poison: list[bool] = []
    cleanup_error = OSError(errno.EIO, "close reported failure after actual retirement")

    class ObservedConnection(sqlite3.Connection):
        def close(self) -> None:
            closed_after_poison.append(durability.failed)
            super().close()
            raise cleanup_error

    def capture(
        value: DatabaseSettings, *, detached_copy: DatabaseFile | None = None
    ) -> sqlite3.Connection:
        assert detached_copy is None
        conn = sqlite3.connect(
            value.path.as_uri() + "?mode=ro", uri=True, autocommit=True, factory=ObservedConnection
        )
        opened.append(conn)
        return conn

    monkeypatch.setattr(connection_module, "_connect_read_only", capture)

    def failed_sync(_fd: int) -> None:
        raise OSError(errno.EIO, "actual injected fsync failure")

    with _target(tmp_path / "poison") as target:

        def check() -> None:
            if opened and opened[0].in_transaction:
                durability.sync(target.fd)

        with monkeypatch.context() as fault:
            fault.setattr(os, "fsync", failed_sync)
            with pytest.raises(BaseExceptionGroup) as raised:
                owner.vacuum_into(
                    resolve_database_file(settings.path, create=False),
                    target,
                    check,
                    durability=durability,
                )
        assert durability.failed
        assert closed_after_poison == [True]
        assert isinstance(raised.value.exceptions[0], SnapshotDurabilityError)
        assert raised.value.exceptions[1] is cleanup_error
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            opened[0].execute("SELECT 1")
        with pytest.raises(SnapshotDurabilityError):
            owner.vacuum_into(
                resolve_database_file(settings.path, create=False),
                target,
                lambda: None,
                durability=DurabilityFailure(),
            )
    store.close()
    lock = WriterLock(settings.path, clock)
    lock.acquire(create_database=False)
    before = lock.path.read_bytes()
    with monkeypatch.context() as fault:

        def forbidden(*_args: object, **_kwargs: object) -> None:
            pytest.fail("failed-sync kernel release must not mutate diagnostic bytes")

        fault.setattr(os, "ftruncate", forbidden)
        fault.setattr(os, "write", forbidden)
        fault.setattr(os, "fsync", forbidden)
        owner.release_restore_lock(lock, durability_failed=False)
    assert not lock.held
    assert lock.path.read_bytes() == before
    later = WriterLock(settings.path, clock)
    later.acquire(create_database=False)
    later.release()


def test_missing_original_retirement_and_market_provisioning_never_become_success(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
) -> None:
    store, settings, _, clock = source
    store.close()
    owner = SQLiteSnapshotOwner(store, settings)
    database = resolve_database_file(settings.path, create=False)
    lock = WriterLock(settings.path, clock)
    lock.acquire(create_database=False)
    try:
        with pytest.raises(MissingSnapshotHookError, match="retirement callback"):
            owner.retire_for_restore(database, lock, lambda: None, durability=DurabilityFailure())
        with pytest.raises(MissingMarketRecoveryHookError, match="retirement callback"):
            owner.retire_for_rebuild(database, lock, budget(clock), durability=DurabilityFailure())
        with pytest.raises(MissingMarketRecoveryHookError, match="provisioning callback"):
            owner.build_staging(settings, budget(clock), durability=DurabilityFailure())
        assert lock.verify_still_held()
    finally:
        owner.release_restore_lock(lock, durability_failed=False)


def test_original_retirement_callback_receives_the_same_failure_context(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
) -> None:
    store, settings, _, clock = source
    store.close()
    durability = DurabilityFailure()
    seen: list[DurabilityFailure] = []

    def retire(
        _database: DatabaseFile,
        _lock: WriterLock,
        check: Callable[[], None],
        *,
        durability: DurabilityFailure,
    ) -> None:
        check()
        seen.append(durability)
        store.close()

    owner = SQLiteSnapshotOwner(store, settings, retire_original=retire)
    lock = WriterLock(settings.path, clock)
    lock.acquire(create_database=False)
    try:
        owner.retire_for_restore(
            resolve_database_file(settings.path, create=False),
            lock,
            lambda: None,
            durability=durability,
        )
        assert seen == [durability]
    finally:
        owner.release_restore_lock(lock, durability_failed=durability.failed)
