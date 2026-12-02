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
import sys
from threading import Event
from typing import TYPE_CHECKING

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
    MissingSnapshotHookError,
    SnapshotBudget,
    SnapshotCancelledError,
    SnapshotDurabilityError,
    SnapshotError,
    SnapshotSQLiteOwner,
    SnapshotTarget,
    create_snapshot,
    restore_snapshot,
    verify_snapshot,
)
from trader_domain.backup_model import SnapshotKind, SnapshotMarkerError, marker_name, snapshot_name
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from trader.store.writer_lock import WriterLock

_CREATED_MS = 1_794_443_400_123


class SQLiteFixtureOwner:
    """Real SQLite implementation solely for isolated hook-boundary tests."""

    def __init__(self, *, kill_during_copy: bool = False, damage_schema: bool = False) -> None:
        self.kill_during_copy = kill_during_copy
        self.damage_schema = damage_schema

    def vacuum_into(
        self, source: DatabaseFile, target: SnapshotTarget, check: Callable[[], None]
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
        self, database: DatabaseFile, lock: WriterLock, check: Callable[[], None]
    ) -> None:
        check()
        assert lock.verify_still_held()
        if any(path.exists() for path in sqlite_sidecar_paths(database.path)):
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
            self, source: DatabaseFile, target: SnapshotTarget, check: Callable[[], None]
        ) -> None:
            assert source.path.exists()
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
