"""Actual isolated SQLite/filesystem controls for the new FN27 leaf; UNRUN pending Linux.

SQLiteFixtureOwner is a test adapter for the explicitly missing Store hook, not evidence that
the original Store has granted VACUUM INTO or detached-copy support. Its source is mode=ro;
copy checks use the original ReaderConnection and its real read-only authorizer. Separate tests
prove the original reader still refuses VACUUM INTO and missing hooks create no files.
"""

from __future__ import annotations

import errno
import os
import signal
import sqlite3
import stat
import sys
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING, Any

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.scaffold.test_hypothesis import run_bounded
from tests.unit.store.support import local_disk_mounts
from trader.store import ReadOnlyViolationError, Store, WriterLockHeldError
from trader.store.authorizer import read_only_authorizer
from trader.store.connection import ReaderConnection
from trader.store.database_file import DatabaseFile, resolve_database_file, sqlite_sidecar_paths
from trader.store.migrate import SchemaFact, migrate
from trader.store.settings import DatabaseSettings, core_database_settings
from trader.store.snapshots import (
    Directory,
    DurabilityFailure,
    MissingSnapshotHookError,
    SnapshotBudget,
    SnapshotCancelledError,
    SnapshotDeadlineError,
    SnapshotDurabilityError,
    SnapshotError,
    SnapshotSQLiteOwner,
    SnapshotTarget,
    create_snapshot,
    restore_snapshot,
    verify_snapshot,
)
from trader.store.writer_lock import WriterLock
from trader_domain.backup_model import SnapshotKind, SnapshotMarkerError, marker_name, snapshot_name
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

_CREATED_MS = 1_794_443_400_123


class SQLiteFixtureOwner:
    """Real SQLite implementation solely for isolated hook-boundary tests."""

    def __init__(self, *, kill_during_copy: bool = False, damage_schema: bool = False) -> None:
        self.kill_during_copy = kill_during_copy
        self.damage_schema = damage_schema

    def vacuum_into(
        self,
        source: DatabaseFile,
        target: SnapshotTarget,
        check: Callable[[], None],
        *,
        durability: DurabilityFailure,
    ) -> None:
        check()
        raw = sqlite3.connect(source.path.as_uri() + "?mode=ro", uri=True, autocommit=True)
        try:
            raw.execute("PRAGMA synchronous=FULL").close()

            def progress() -> int:
                check()
                if self.kill_during_copy:
                    os.kill(os.getpid(), signal.SIGKILL)
                return 0

            raw.set_progress_handler(progress, 1)
            raw.execute("VACUUM main INTO ?", (str(target.path),)).close()
            raw.set_progress_handler(None, 0)
        except BaseException as error:
            _poison_storage(error, durability)
            raise
        finally:
            raw.close()
        if self.damage_schema:
            copy = sqlite3.connect(target.path, autocommit=True)
            try:
                copy.execute("DROP TABLE schema_migrations").close()
            finally:
                copy.close()
        check()

    def open_copy(self, database: DatabaseFile, settings: DatabaseSettings) -> ReaderConnection:
        raw = sqlite3.connect(
            database.path.as_uri() + "?mode=ro&immutable=1", uri=True, autocommit=True
        )
        try:
            raw.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)  # noqa: FBT003
            raw.setconfig(sqlite3.SQLITE_DBCONFIG_TRUSTED_SCHEMA, False)  # noqa: FBT003
            raw.execute("PRAGMA query_only=ON").close()
            raw.execute("PRAGMA foreign_keys=ON").close()
            raw.set_authorizer(read_only_authorizer)
            return ReaderConnection(settings, raw)
        except BaseException:
            raw.close()
            raise

    def retire_for_restore(
        self,
        database: DatabaseFile,
        lock: WriterLock,
        check: Callable[[], None],
        *,
        durability: DurabilityFailure,
    ) -> None:
        try:
            check()
            assert lock.verify_still_held()
            sidecars = any(path.exists() for path in sqlite_sidecar_paths(database.path))
        except BaseException as error:
            _poison_storage(error, durability)
            raise
        if sidecars:
            raise MissingSnapshotHookError("fixture requires the original Store already closed")

    def release_restore_lock(self, lock: WriterLock, *, durability_failed: bool) -> None:
        if durability_failed:
            raise MissingSnapshotHookError(
                "non-mutating original WriterLock release still required"
            )
        lock.release()


def _budget(clock: ManualClock) -> SnapshotBudget:
    return SnapshotBudget(
        clock, clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS, Event()
    )


def _leaves(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return [leaf for part in error.exceptions for leaf in _leaves(part)]
    return [error]


def _poison_storage(error: BaseException, durability: DurabilityFailure) -> None:
    code = getattr(error, "sqlite_errorcode", None)
    if (isinstance(error, OSError) and error.errno in {errno.EIO, errno.ENOSPC, errno.EDQUOT}) or (
        type(code) is int and code & 0xFF in {sqlite3.SQLITE_IOERR, sqlite3.SQLITE_FULL}
    ):
        durability.poison()


def _hook_sync_close(path: Path, durability: DurabilityFailure) -> None:
    """An owned hook FD, not the borrowed target FD; poison before its own error grouping."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    except BaseException as primary:
        _poison_storage(primary, durability)
        try:
            os.close(fd)
        except BaseException as cleanup:  # noqa: BLE001 - re-raise both actual I/O and close failures
            _poison_storage(cleanup, durability)
            raise BaseExceptionGroup(
                "hook sync and actual close failed", [primary, cleanup]
            ) from None
        raise
    else:
        try:
            os.close(fd)
        except BaseException as error:
            _poison_storage(error, durability)
            raise


def _release_fixture_lock_without_record(lock: WriterLock) -> None:
    """Fixture-only physical FD retirement; the missing production public hook is not claimed."""
    fd = lock._fd  # Actual fixture kernel lease; no production hook is implied.
    lock._fd = None  # Retire once without touching the diagnostic record.
    if fd is not None:
        os.close(fd)


class SyncThenCloseFault:
    """Inject one real sync error plus actual-close-then-report error; trace later mutations."""

    def __init__(self, patch: pytest.MonkeyPatch, target: Callable[[str], bool]) -> None:
        self.failed_fd: int | None = None
        self.close_reported = False
        self.after_failure: list[str] = []
        sync, close = os.fsync, os.close

        def fail_sync(fd: int) -> None:
            if self.failed_fd is None and target(str(Path(f"/proc/self/fd/{fd}").readlink())):
                self.failed_fd = fd
                raise OSError(errno.EIO, "primary snapshot sync EIO")
            if self.failed_fd is not None:
                self.after_failure.append("fsync")
            sync(fd)

        def close_then_report(fd: int) -> None:
            close(fd)
            if fd == self.failed_fd and not self.close_reported:
                self.close_reported = True
                raise OSError(errno.EIO, "secondary actual-close EIO")

        def trace(name: str, action: Callable[..., Any]) -> Callable[..., Any]:
            def call(*args: Any, **kwargs: Any) -> Any:
                if self.failed_fd is not None:
                    self.after_failure.append(name)
                return action(*args, **kwargs)

            return call

        for name in ("write", "ftruncate", "link", "unlink", "replace", "mkdir", "rmdir"):
            patch.setattr(os, name, trace(name, getattr(os, name)))
        patch.setattr(os, "fsync", fail_sync)
        patch.setattr(os, "close", close_then_report)


def _source(path: Path) -> tuple[Store, DatabaseSettings, SchemaFact, ManualClock]:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    clock = ManualClock(_CREATED_MS * NS_PER_MS)
    settings = core_database_settings(path)
    store = Store(clock, mounts=local_disk_mounts(path))
    try:
        writer = store.open_writer(settings)
        schema = migrate(writer, clock)
    except BaseException:
        store.close()
        raise
    return store, settings, schema, clock


@pytest.fixture
def source(tmp_path: Path) -> Iterator[tuple[Store, DatabaseSettings, SchemaFact, ManualClock]]:
    current = _source(tmp_path / "state")
    try:
        yield current
    finally:
        current[0].close()


def _create(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    destination: Path,
    *,
    owner: SnapshotSQLiteOwner | None = None,
    kind: SnapshotKind = SnapshotKind.DAILY,
) -> Path:
    _, settings, schema, clock = source
    destination.mkdir(mode=0o700)
    return create_snapshot(
        source=resolve_database_file(settings.path, create=False),
        settings=settings,
        directory=destination,
        owner_uid=os.getuid(),
        kind=kind,
        created_utc_ms=_CREATED_MS,
        expected_schema=schema,
        budget=_budget(clock),
        sqlite_owner=SQLiteFixtureOwner() if owner is None else owner,
    ).path


def test_actual_vacuum_copy_has_complete_digest_and_daily_full_table_census(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
) -> None:
    path = _create(source, tmp_path / "daily")
    _, settings, schema, clock = source
    with Directory(path.parent, os.getuid()) as directory:
        marker = verify_snapshot(
            directory=directory,
            name=path.name,
            settings=settings,
            expected_schema=schema,
            budget=_budget(clock),
            sqlite_owner=SQLiteFixtureOwner(),
        )
    assert marker.daily_check is not None
    assert marker.daily_check.schema_version == schema.version
    assert "schema_migrations" in marker.daily_check.row_counts
    assert marker.daily_check.row_counts["schema_migrations"] > 0
    assert (path.parent / marker_name(path.name)).is_file()


def test_original_reader_still_refuses_vacuum_into(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
) -> None:
    store, settings, _, _ = source
    with store.open_reader(settings) as reader, pytest.raises(ReadOnlyViolationError):
        reader.query("VACUUM main INTO ?", (str(tmp_path / "forbidden.db"),))
    assert not (tmp_path / "forbidden.db").exists()


def test_missing_copy_hook_refuses_before_creating_a_file(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
) -> None:
    _, settings, schema, clock = source
    destination = tmp_path / "daily"
    destination.mkdir(mode=0o700)
    with pytest.raises(MissingSnapshotHookError, match="VACUUM INTO"):
        create_snapshot(
            source=resolve_database_file(settings.path, create=False),
            settings=settings,
            directory=destination,
            owner_uid=os.getuid(),
            kind=SnapshotKind.DAILY,
            created_utc_ms=_CREATED_MS,
            expected_schema=schema,
            budget=_budget(clock),
            sqlite_owner=None,
        )
    assert list(destination.iterdir()) == []


def test_daily_schema_damage_cannot_publish_complete(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
) -> None:
    destination = tmp_path / "daily"
    with pytest.raises((SnapshotError, sqlite3.DatabaseError), match=r"schema_migrations|schema"):
        _create(source, destination, owner=SQLiteFixtureOwner(damage_schema=True))
    assert not (destination / marker_name(snapshot_name(SnapshotKind.DAILY, _CREATED_MS))).exists()
    assert list(destination.iterdir()) == []


def test_changed_snapshot_hash_refuses_restore_before_touching_original(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
) -> None:
    path = _create(source, tmp_path / "daily")
    with path.open("ab") as changed:
        changed.write(b"changed")
    store, settings, schema, clock = source
    store.close()
    before = settings.path.read_bytes()
    with pytest.raises(SnapshotError, match="COMPLETE marker"):
        restore_snapshot(
            directory=path.parent,
            name=path.name,
            settings=settings,
            expected_schema=schema,
            owner_uid=os.getuid(),
            budget=_budget(clock),
            sqlite_owner=SQLiteFixtureOwner(),
        )
    assert settings.path.read_bytes() == before


def test_a_truncated_real_marker_never_becomes_restore_permission(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock], tmp_path: Path
) -> None:
    path = _create(source, tmp_path / "daily")
    marker_path = path.parent / marker_name(path.name)
    marker_path.write_bytes(marker_path.read_bytes()[:-1])
    store, settings, schema, clock = source
    store.close()
    before = settings.path.read_bytes()
    with pytest.raises(SnapshotMarkerError, match="strict JSON"):
        restore_snapshot(
            directory=path.parent,
            name=path.name,
            settings=settings,
            expected_schema=schema,
            owner_uid=os.getuid(),
            budget=_budget(clock),
            sqlite_owner=SQLiteFixtureOwner(),
        )
    assert settings.path.read_bytes() == before


def test_restore_is_refused_by_the_actual_original_writer_lock(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
) -> None:
    path = _create(source, tmp_path / "daily")
    _, settings, schema, clock = source
    with pytest.raises(WriterLockHeldError):
        restore_snapshot(
            directory=path.parent,
            name=path.name,
            settings=settings,
            expected_schema=schema,
            owner_uid=os.getuid(),
            budget=_budget(clock),
            sqlite_owner=SQLiteFixtureOwner(),
        )


def test_closed_core_restore_preserves_actual_prior_database_and_snapshot(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
) -> None:
    path = _create(source, tmp_path / "daily")
    store, settings, schema, clock = source
    store.close()
    prior_bytes, snapshot_bytes = settings.path.read_bytes(), path.read_bytes()
    prior = restore_snapshot(
        directory=path.parent,
        name=path.name,
        settings=settings,
        expected_schema=schema,
        owner_uid=os.getuid(),
        budget=_budget(clock),
        sqlite_owner=SQLiteFixtureOwner(),
    )
    assert prior.read_bytes() == prior_bytes
    assert settings.path.read_bytes() == snapshot_bytes
    assert path.read_bytes() == snapshot_bytes
    assert not any(path.exists() for path in sqlite_sidecar_paths(settings.path))


def test_symlink_directory_is_refused_without_copy_or_marker(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
) -> None:
    actual, alias = tmp_path / "actual", tmp_path / "alias"
    actual.mkdir(mode=0o700)
    alias.symlink_to(actual, target_is_directory=True)
    _, settings, schema, clock = source
    with pytest.raises(SnapshotError, match="canonical"):
        create_snapshot(
            source=resolve_database_file(settings.path, create=False),
            settings=settings,
            directory=alias,
            owner_uid=os.getuid(),
            kind=SnapshotKind.DAILY,
            created_utc_ms=_CREATED_MS,
            expected_schema=schema,
            budget=_budget(clock),
            sqlite_owner=SQLiteFixtureOwner(),
        )
    assert list(actual.iterdir()) == []


def test_a_directory_owned_by_another_uid_is_refused_before_content_access(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock], tmp_path: Path
) -> None:
    destination = tmp_path / "daily"
    destination.mkdir(mode=0o700)
    _, settings, schema, clock = source
    with pytest.raises(SnapshotError, match="ownership"):
        create_snapshot(
            source=resolve_database_file(settings.path, create=False),
            settings=settings,
            directory=destination,
            owner_uid=os.getuid() + 1,
            kind=SnapshotKind.DAILY,
            created_utc_ms=_CREATED_MS,
            expected_schema=schema,
            budget=_budget(clock),
            sqlite_owner=SQLiteFixtureOwner(),
        )
    assert list(destination.iterdir()) == []


def test_failed_fsync_never_publishes_complete_or_retries_sync(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []

    def fail(fd: int) -> None:
        calls.append(fd)
        raise OSError(errno.EIO, "injected owned snapshot fsync failure")

    destination = tmp_path / "daily"
    with monkeypatch.context() as patch:
        patch.setattr("trader.store.snapshots.os.fsync", fail)
        with pytest.raises(SnapshotDurabilityError):
            _create(source, destination)
    assert len(calls) == 1
    assert not (destination / marker_name(snapshot_name(SnapshotKind.DAILY, _CREATED_MS))).exists()
    assert len(list(destination.iterdir())) == 1  # exact incomplete inode retained after EIO


def test_cancelled_copy_closes_and_removes_only_its_unpublished_file(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
) -> None:
    _, settings, schema, clock = source
    budget = _budget(clock)

    class CancelOwner(SQLiteFixtureOwner):
        def vacuum_into(
            self,
            source: DatabaseFile,
            target: SnapshotTarget,
            check: Callable[[], None],
            *,
            durability: DurabilityFailure,
        ) -> None:
            assert source.path.exists()
            assert not durability.failed
            os.write(target.fd, b"partial")
            budget.cancellation.set()
            check()

    destination = tmp_path / "daily"
    destination.mkdir(mode=0o700)
    with pytest.raises(SnapshotCancelledError):
        create_snapshot(
            source=resolve_database_file(settings.path, create=False),
            settings=settings,
            directory=destination,
            owner_uid=os.getuid(),
            kind=SnapshotKind.DAILY,
            created_utc_ms=_CREATED_MS,
            expected_schema=schema,
            budget=budget,
            sqlite_owner=CancelOwner(),
        )
    assert list(destination.iterdir()) == []


def test_real_sigkill_during_sqlite_copy_never_produces_complete(tmp_path: Path) -> None:
    child = """
import os, sys
from pathlib import Path
from tests.unit.store.test_snapshots import _source, _create, SQLiteFixtureOwner
base = Path(sys.argv[1])
source = _source(base / 'state')
_create(source, base / 'daily', owner=SQLiteFixtureOwner(kill_during_copy=True))
raise RuntimeError('SIGKILL control did not execute')
"""
    compile(child, "fn27-kill-child", "exec")
    result = run_bounded(
        [sys.executable, "-c", child, str(tmp_path)],
        cwd=None,
        env=None,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == -signal.SIGKILL
    destination = tmp_path / "daily"
    assert not (destination / marker_name(snapshot_name(SnapshotKind.DAILY, _CREATED_MS))).exists()
    assert len(list(destination.iterdir())) == 1


def test_actual_0600_source_and_umask_077_outputs_remain_usable(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock], tmp_path: Path
) -> None:
    _, settings, schema, clock = source
    settings.path.chmod(0o600)
    previous = os.umask(0o077)
    try:
        path = _create(source, tmp_path / "private-daily")
    finally:
        os.umask(previous)
    assert stat.S_IMODE(settings.path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE((path.parent / marker_name(path.name)).stat().st_mode) == 0o600
    with Directory(path.parent, os.getuid()) as directory:
        assert (
            verify_snapshot(
                directory=directory,
                name=path.name,
                settings=settings,
                expected_schema=schema,
                budget=_budget(clock),
                sqlite_owner=SQLiteFixtureOwner(),
            ).name
            == path.name
        )


def test_restore_sync_and_actual_close_errors_keep_poison_and_release_the_real_lock(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = _create(source, tmp_path / "daily")
    store, settings, schema, clock = source
    store.close()
    before = settings.path.read_bytes()

    class RecordingOwner(SQLiteFixtureOwner):
        def __init__(self) -> None:
            super().__init__()
            self.flags: list[bool] = []

        def release_restore_lock(self, lock: WriterLock, *, durability_failed: bool) -> None:
            self.flags.append(durability_failed)
            _release_fixture_lock_without_record(lock)
            assert not lock.held

    owner = RecordingOwner()
    with monkeypatch.context() as patch:
        trace = SyncThenCloseFault(patch, lambda name: ".core.restore-" in name)
        with pytest.raises(BaseExceptionGroup) as refused:
            restore_snapshot(
                directory=path.parent,
                name=path.name,
                settings=settings,
                expected_schema=schema,
                owner_uid=os.getuid(),
                budget=_budget(clock),
                sqlite_owner=owner,
            )
    errors = _leaves(refused.value)
    assert any(isinstance(error, SnapshotDurabilityError) for error in errors)
    assert any("secondary actual-close EIO" in str(error) for error in errors)
    assert owner.flags == [True]
    assert trace.close_reported
    assert trace.after_failure == []
    assert settings.path.read_bytes() == before
    assert trace.failed_fd is not None
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as retired:
        os.fstat(trace.failed_fd)
    assert retired.value.errno == errno.EBADF


def test_reader_body_and_actual_reader_close_errors_are_both_visible(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = _create(source, tmp_path / "daily")
    _, settings, schema, clock = source
    original_query, original_close = ReaderConnection.query, ReaderConnection.close
    closed: list[ReaderConnection] = []

    def fail_query(reader: ReaderConnection, sql: str, params: Any = ()) -> Any:
        if sql == "PRAGMA quick_check":
            raise SnapshotError("primary copy read failure")
        return original_query(reader, sql, params)

    def close_then_error(reader: ReaderConnection) -> None:
        original_close(reader)
        closed.append(reader)
        raise OSError(errno.EIO, "secondary reader close EIO")

    with Directory(path.parent, os.getuid()) as directory, monkeypatch.context() as patch:
        patch.setattr(ReaderConnection, "query", fail_query)
        patch.setattr(ReaderConnection, "close", close_then_error)
        with pytest.raises(BaseExceptionGroup) as refused:
            verify_snapshot(
                directory=directory,
                name=path.name,
                settings=settings,
                expected_schema=schema,
                budget=_budget(clock),
                sqlite_owner=SQLiteFixtureOwner(),
            )
    assert any("primary copy read failure" in str(error) for error in _leaves(refused.value))
    assert any("secondary reader close EIO" in str(error) for error in _leaves(refused.value))
    assert len(closed) == 1
    assert closed[0].closed


def test_directory_body_and_actual_close_errors_preserve_both_and_close_once(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory = Directory(tmp_path, os.getuid())
    descriptor, close = directory.fd, os.close
    calls: list[int] = []

    def close_then_error(fd: int) -> None:
        close(fd)
        calls.append(fd)
        raise OSError(errno.EIO, "directory close EIO")

    with monkeypatch.context() as patch:
        patch.setattr(os, "close", close_then_error)
        with pytest.raises(BaseExceptionGroup) as refused, directory:
            raise SnapshotError("primary directory body failure")
        directory.close()
    assert calls == [descriptor]
    assert len(_leaves(refused.value)) == 2
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as retired:
        os.fstat(descriptor)
    assert retired.value.errno == errno.EBADF


@pytest.mark.parametrize("cancel", [False, True], ids=["deadline", "cancel"])
def test_final_restore_lock_recheck_cannot_extend_or_ignore_the_original_budget(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    cancel: bool,
) -> None:
    path = _create(source, tmp_path / "daily")
    store, settings, schema, clock = source
    store.close()
    before = settings.path.read_bytes()
    budget = _budget(clock)
    deadline = budget.deadline_ns
    verify = WriterLock.verify_still_held
    prior = settings.path.parent / (".core.before-" + path.name)

    def expire_at_final_check(lock: WriterLock) -> bool:
        result = verify(lock)
        if prior.exists():
            if cancel:
                budget.cancellation.set()
            else:
                clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
        return result

    with monkeypatch.context() as patch:
        patch.setattr(WriterLock, "verify_still_held", expire_at_final_check)
        with pytest.raises(SnapshotCancelledError if cancel else SnapshotDeadlineError):
            restore_snapshot(
                directory=path.parent,
                name=path.name,
                settings=settings,
                expected_schema=schema,
                owner_uid=os.getuid(),
                budget=budget,
                sqlite_owner=SQLiteFixtureOwner(),
            )
    assert budget.deadline_ns == deadline
    assert settings.path.read_bytes() == before
    assert prior.read_bytes() == before
    assert not (settings.path.parent / (".core.restore-" + path.name)).exists()


def test_copy_sync_followed_by_an_expiring_final_identity_check_does_not_publish(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, _, _, clock = source
    sync, check = os.fsync, SnapshotTarget.check
    synced: set[int] = set()
    expired = False

    def record_sync(fd: int) -> None:
        sync(fd)
        if str(Path(f"/proc/self/fd/{fd}").readlink()).endswith(".pending"):
            synced.add(fd)

    def expire_after_identity(target: SnapshotTarget) -> os.stat_result:
        nonlocal expired
        result = check(target)
        if target.fd in synced and not expired:
            expired = True
            clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
        return result

    destination = tmp_path / "daily"
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", record_sync)
        patch.setattr(SnapshotTarget, "check", expire_after_identity)
        with pytest.raises(SnapshotDeadlineError):
            _create(source, destination)
    assert expired
    assert list(destination.iterdir()) == []


@pytest.mark.parametrize("phase", ["database", "marker"])
def test_pending_path_swap_inside_actual_link_never_publishes_a_mismatched_complete(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    phase: str,
) -> None:
    destination = tmp_path / "daily"
    link, check = os.link, SnapshotTarget.check
    name = snapshot_name(SnapshotKind.DAILY, _CREATED_MS)
    final = name if phase == "database" else marker_name(name)
    seen: set[int] = set()

    def remember(target: SnapshotTarget) -> os.stat_result:
        seen.add(target.fd)
        return check(target)

    def swap_then_link(src: str, dst: str, **kwargs: Any) -> None:
        if dst == final:
            directory_fd = kwargs["src_dir_fd"]
            os.rename(src, "held-original-A", src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
            fd = os.open(src, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory_fd)
            try:
                os.write(fd, b"unexpected B")
            finally:
                os.close(fd)
        link(src, dst, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(os, "link", swap_then_link)
        patch.setattr(SnapshotTarget, "check", remember)
        with pytest.raises(BaseExceptionGroup) as refused:
            _create(source, destination)
    assert any("held owned inode" in str(error) for error in _leaves(refused.value))
    assert (destination / final).read_bytes() == b"unexpected B"
    pending = "." + name + (".pending" if phase == "database" else ".marker-pending")
    assert (destination / pending).read_bytes() == b"unexpected B"
    assert (destination / "held-original-A").exists()
    _, settings, schema, clock = source
    with (
        Directory(destination, os.getuid()) as directory,
        pytest.raises(FileNotFoundError if phase == "database" else SnapshotError),
    ):
        verify_snapshot(
            directory=directory,
            name=name,
            settings=settings,
            expected_schema=schema,
            budget=_budget(clock),
            sqlite_owner=SQLiteFixtureOwner(),
        )
    for descriptor in seen:
        with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as retired:
            os.fstat(descriptor)
        assert retired.value.errno == errno.EBADF


def test_storage_latch_has_only_a_readonly_one_way_failure_api() -> None:
    durability = DurabilityFailure()
    assert bool(durability.failed) is False
    durability.poison()
    durability.poison()
    assert bool(durability.failed) is True
    with pytest.raises(AttributeError):
        durability.failed = False  # type: ignore[misc]
    assert bool(durability.failed) is True


def test_vacuum_hook_sync_close_group_poisons_before_leaf_pending_cleanup(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FaultOwner(SQLiteFixtureOwner):
        latch: DurabilityFailure | None = None

        def vacuum_into(
            self,
            source: DatabaseFile,
            target: SnapshotTarget,
            check: Callable[[], None],
            *,
            durability: DurabilityFailure,
        ) -> None:
            super().vacuum_into(source, target, check, durability=durability)
            self.latch = durability
            _hook_sync_close(target.path, durability)

    owner = FaultOwner()
    destination = tmp_path / "daily-hook"
    with monkeypatch.context() as patch:
        trace = SyncThenCloseFault(patch, lambda name: name.endswith(".pending"))
        with pytest.raises(BaseExceptionGroup) as refused:
            _create(source, destination, owner=owner)
    assert owner.latch is not None
    assert owner.latch.failed
    assert any("primary snapshot sync EIO" in str(error) for error in _leaves(refused.value))
    assert any("secondary actual-close EIO" in str(error) for error in _leaves(refused.value))
    assert trace.after_failure == []
    assert len(list(destination.iterdir())) == 1
    assert not (destination / marker_name(snapshot_name(SnapshotKind.DAILY, _CREATED_MS))).exists()
    assert trace.failed_fd is not None
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as retired:
        os.fstat(trace.failed_fd)
    assert retired.value.errno == errno.EBADF


def test_restore_retirement_hook_group_cannot_lose_failure_or_mutate_old_database(
    source: tuple[Store, DatabaseSettings, SchemaFact, ManualClock],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = _create(source, tmp_path / "daily-retire-hook")
    store, settings, schema, clock = source
    store.close()
    original_bytes = settings.path.read_bytes()

    class FaultOwner(SQLiteFixtureOwner):
        def __init__(self) -> None:
            super().__init__()
            self.latch: DurabilityFailure | None = None
            self.flags: list[bool] = []

        def retire_for_restore(
            self,
            database: DatabaseFile,
            lock: WriterLock,
            check: Callable[[], None],
            *,
            durability: DurabilityFailure,
        ) -> None:
            super().retire_for_restore(database, lock, check, durability=durability)
            self.latch = durability
            _hook_sync_close(database.path, durability)

        def release_restore_lock(self, lock: WriterLock, *, durability_failed: bool) -> None:
            self.flags.append(durability_failed)
            _release_fixture_lock_without_record(lock)
            assert not lock.held

    owner = FaultOwner()
    with monkeypatch.context() as patch:
        trace = SyncThenCloseFault(patch, lambda name: name == str(settings.path))
        with pytest.raises(BaseExceptionGroup) as refused:
            restore_snapshot(
                directory=path.parent,
                name=path.name,
                settings=settings,
                expected_schema=schema,
                owner_uid=os.getuid(),
                budget=_budget(clock),
                sqlite_owner=owner,
            )
    assert owner.latch is not None
    assert owner.latch.failed
    assert owner.flags == [True]
    assert trace.after_failure == []
    assert settings.path.read_bytes() == original_bytes
    assert not list(settings.path.parent.glob(".core.restore-*"))
    assert any("primary snapshot sync EIO" in str(error) for error in _leaves(refused.value))
    assert any("secondary actual-close EIO" in str(error) for error in _leaves(refused.value))
    assert trace.failed_fd is not None
    with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as retired:
        os.fstat(trace.failed_fd)
    assert retired.value.errno == errno.EBADF
