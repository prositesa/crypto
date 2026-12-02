"""Real original-Store market recovery controls, UNRUN until Linux qualification."""

from __future__ import annotations

import errno
import os
from typing import TYPE_CHECKING

import pytest

from tests.unit.store.support import local_disk_mounts
from tests.unit.store.test_snapshots import (
    SyncThenCloseFault,
    _budget,
    _hook_sync_close,
    _leaves,
    _poison_storage,
    _release_fixture_lock_without_record,
)
from trader.store import Store, WriterLockHeldError
from trader.store.database_file import DatabaseFile, sqlite_sidecar_paths
from trader.store.market_recovery import (
    MissingMarketRecoveryHookError,
    recover_market,
)
from trader.store.migrate import SchemaFact, migrate
from trader.store.settings import DatabaseSettings, SynchronousMode, market_database_settings
from trader.store.snapshots import (
    DurabilityFailure,
    SnapshotBudget,
    SnapshotCancelledError,
    SnapshotDeadlineError,
    SnapshotDurabilityError,
    SnapshotError,
)
from trader.store.writer_lock import WriterLock
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader.store.connection import ReaderConnection

_NOW_MS = 1_794_443_400_123


class OriginalMarketFixtureOwner:
    """Uses the actual Store reader and migration/writer implementations on isolated fixtures."""

    def __init__(self, clock: ManualClock) -> None:
        self.clock = clock
        self.stores: list[Store] = []

    def open_reader(self, settings: DatabaseSettings) -> ReaderConnection:
        store = Store(self.clock, mounts=local_disk_mounts(settings.path.parent))
        self.stores.append(store)
        return store.open_reader(settings)

    def retire_for_rebuild(
        self,
        database: DatabaseFile,
        lock: WriterLock,
        budget: SnapshotBudget,
        *,
        durability: DurabilityFailure,
    ) -> None:
        try:
            budget.check()
            for store in self.stores:
                store.close()
            sidecars = any(path.exists() for path in sqlite_sidecar_paths(database.path))
            assert lock.verify_still_held()
        except BaseException as error:
            _poison_storage(error, durability)
            raise
        if sidecars:
            raise MissingMarketRecoveryHookError("unretired real fixture sidecars")

    def build_staging(
        self,
        settings: DatabaseSettings,
        budget: SnapshotBudget,
        *,
        durability: DurabilityFailure,
    ) -> SchemaFact:
        budget.check()
        # As in the existing MarketSchemaOwner: FULL provisioning retires before NORMAL use.
        full = DatabaseSettings(
            path=settings.path,
            synchronous=SynchronousMode.FULL,
            busy_timeout_ms=settings.busy_timeout_ms,
            wal_autocheckpoint_pages=settings.wal_autocheckpoint_pages,
        )
        with Store(self.clock, mounts=local_disk_mounts(settings.path.parent)) as store:
            try:
                writer = store.open_writer(full)
                fact = migrate(writer, self.clock)
                checked = writer.query("PRAGMA quick_check") == [("ok",)]
            except BaseException as error:
                _poison_storage(error, durability)
                raise
            if not checked:
                raise SnapshotError("original fixture rebuild quick_check failed")
            return fact

    def release_rebuild_lock(self, lock: WriterLock, *, durability_failed: bool) -> None:
        if durability_failed:
            raise MissingMarketRecoveryHookError(
                "original non-mutating lock release still required"
            )
        lock.release()

    def close(self) -> None:
        for store in self.stores:
            store.close()


def test_bad_real_market_file_is_preserved_before_original_store_rebuild(tmp_path: Path) -> None:
    tmp_path.chmod(0o700)
    settings = market_database_settings(tmp_path)
    damaged = b"this is an actual corrupt isolated cache file"
    settings.path.write_bytes(damaged)
    settings.path.chmod(0o600)
    clock = ManualClock(_NOW_MS * 1_000_000)
    owner = OriginalMarketFixtureOwner(clock)
    try:
        result = recover_market(
            settings=settings,
            owner_uid=os.getuid(),
            now_utc_ms=_NOW_MS,
            budget=_budget(clock),
            owner=owner,
        )
        assert result.rebuilt
        assert result.quarantined is not None
        assert result.quarantined.read_bytes() == damaged
        assert not list(tmp_path.glob(".market.db.corrupt-*.rebuild"))
        assert result.schema is not None
        assert result.schema.database_name == "market.db"
        with owner.open_reader(settings) as reader:
            assert reader.query("PRAGMA quick_check") == [("ok",)]
            count = reader.query("SELECT count(*) FROM schema_migrations")[0][0]
            assert type(count) is int
            assert count > 0
    finally:
        owner.close()


def test_expired_deadline_does_not_classify_corruption_or_change_market(tmp_path: Path) -> None:
    settings = market_database_settings(tmp_path)
    settings.path.write_bytes(b"damaged")
    settings.path.chmod(0o600)
    clock = ManualClock(_NOW_MS * 1_000_000)
    budget = _budget(clock)
    clock.advance_ns(budget.deadline_ns)
    owner = OriginalMarketFixtureOwner(clock)
    with pytest.raises(SnapshotDeadlineError):
        recover_market(
            settings=settings,
            owner_uid=os.getuid(),
            now_utc_ms=_NOW_MS,
            budget=budget,
            owner=owner,
        )
    assert settings.path.read_bytes() == b"damaged"
    assert not list(tmp_path.glob("market.db.corrupt-*"))


def test_existing_original_writer_excludes_market_replacement(tmp_path: Path) -> None:
    settings = market_database_settings(tmp_path)
    clock = ManualClock(_NOW_MS * 1_000_000)
    lock = WriterLock(settings.path, clock)
    lock.acquire()
    settings.path.write_bytes(b"damaged")
    owner = OriginalMarketFixtureOwner(clock)
    try:
        with pytest.raises(WriterLockHeldError):
            recover_market(
                settings=settings,
                owner_uid=os.getuid(),
                now_utc_ms=_NOW_MS,
                budget=_budget(clock),
                owner=owner,
            )
        assert settings.path.read_bytes() == b"damaged"
    finally:
        lock.release()
        owner.close()


def test_missing_original_market_hook_creates_no_database_or_quarantine(tmp_path: Path) -> None:
    settings = market_database_settings(tmp_path)
    clock = ManualClock(_NOW_MS * 1_000_000)
    with pytest.raises(MissingMarketRecoveryHookError, match="original Store"):
        recover_market(
            settings=settings,
            owner_uid=os.getuid(),
            now_utc_ms=_NOW_MS,
            budget=_budget(clock),
            owner=None,
        )
    assert list(tmp_path.iterdir()) == []


def test_cancel_after_actual_staging_build_retires_only_owned_staging(tmp_path: Path) -> None:
    settings = market_database_settings(tmp_path)
    settings.path.write_bytes(b"actual bad cache")
    settings.path.chmod(0o600)
    clock = ManualClock(_NOW_MS * 1_000_000)
    budget = _budget(clock)

    class CancelOwner(OriginalMarketFixtureOwner):
        def build_staging(
            self,
            settings: DatabaseSettings,
            budget: SnapshotBudget,
            *,
            durability: DurabilityFailure,
        ) -> SchemaFact:
            super().build_staging(settings, budget, durability=durability)
            budget.cancellation.set()
            budget.check()
            raise AssertionError("cancel was ignored")

    owner = CancelOwner(clock)
    try:
        with pytest.raises(SnapshotCancelledError):
            recover_market(
                settings=settings,
                owner_uid=os.getuid(),
                now_utc_ms=_NOW_MS,
                budget=budget,
                owner=owner,
            )
        assert settings.path.read_bytes() == b"actual bad cache"
        assert not list(tmp_path.glob(".market.db.corrupt-*.rebuild"))
        assert not list(tmp_path.glob("market.db.corrupt-*"))
    finally:
        owner.close()


def test_staging_cleanup_preserves_unexpected_nested_work_and_reports_why(tmp_path: Path) -> None:
    settings = market_database_settings(tmp_path)
    settings.path.write_bytes(b"actual old cache")
    settings.path.chmod(0o600)
    clock = ManualClock(_NOW_MS * 1_000_000)
    budget = _budget(clock)

    class ForeignOwner(OriginalMarketFixtureOwner):
        foreign: Path | None = None

        def build_staging(
            self,
            settings: DatabaseSettings,
            budget: SnapshotBudget,
            *,
            durability: DurabilityFailure,
        ) -> SchemaFact:
            super().build_staging(settings, budget, durability=durability)
            nested = settings.path.parent / "foreign-work"
            nested.mkdir()
            self.foreign = nested / "keep"
            self.foreign.write_bytes(b"foreign bytes")
            budget.cancellation.set()
            budget.check()
            raise AssertionError("cancel was ignored")

    owner = ForeignOwner(clock)
    try:
        with pytest.raises(BaseExceptionGroup) as refused:
            recover_market(
                settings=settings,
                owner_uid=os.getuid(),
                now_utc_ms=_NOW_MS,
                budget=budget,
                owner=owner,
            )
        assert any(isinstance(error, SnapshotCancelledError) for error in _leaves(refused.value))
        assert owner.foreign is not None
        assert owner.foreign.read_bytes() == b"foreign bytes"
        assert not (owner.foreign.parent.parent / "market.db").exists()
        assert settings.path.read_bytes() == b"actual old cache"
    finally:
        owner.close()


def _notes(error: BaseException) -> list[str]:
    result = list(getattr(error, "__notes__", ()))
    if isinstance(error, BaseExceptionGroup):
        for part in error.exceptions:
            result.extend(_notes(part))
    return result


def test_market_sync_plus_actual_close_failure_keeps_poison_and_reports_staging(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = market_database_settings(tmp_path)
    damaged = b"actual damaged market cache"
    settings.path.write_bytes(damaged)
    settings.path.chmod(0o600)
    clock = ManualClock(_NOW_MS * 1_000_000)

    class RecordingOwner(OriginalMarketFixtureOwner):
        def __init__(self, clock: ManualClock) -> None:
            super().__init__(clock)
            self.flags: list[bool] = []

        def release_rebuild_lock(self, lock: WriterLock, *, durability_failed: bool) -> None:
            self.flags.append(durability_failed)
            _release_fixture_lock_without_record(lock)
            assert not lock.held

    owner = RecordingOwner(clock)
    try:
        with monkeypatch.context() as patch:
            trace = SyncThenCloseFault(
                patch, lambda name: name.endswith("/market.db.corrupt-20261112T003000.123Z")
            )
            with pytest.raises(BaseExceptionGroup) as refused:
                recover_market(
                    settings=settings,
                    owner_uid=os.getuid(),
                    now_utc_ms=_NOW_MS,
                    budget=_budget(clock),
                    owner=owner,
                )
        assert any(isinstance(error, SnapshotDurabilityError) for error in _leaves(refused.value))
        assert any("secondary actual-close EIO" in str(error) for error in _leaves(refused.value))
        assert owner.flags == [True]
        assert trace.after_failure == []
        assert settings.path.read_bytes() == damaged
        assert len(list(tmp_path.glob(".market.db.corrupt-*.rebuild"))) == 1
        assert any("retained owned staging" in note for note in _notes(refused.value))
        assert trace.failed_fd is not None
        with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as retired:
            os.fstat(trace.failed_fd)
        assert retired.value.errno == errno.EBADF
    finally:
        owner.close()


def test_cancel_inside_final_market_kernel_check_preserves_old_cache_and_quarantine(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = market_database_settings(tmp_path)
    damaged = b"actual bad old cache"
    settings.path.write_bytes(damaged)
    settings.path.chmod(0o600)
    clock = ManualClock(_NOW_MS * 1_000_000)
    budget = _budget(clock)
    deadline = budget.deadline_ns
    verify = WriterLock.verify_still_held
    quarantine = tmp_path / "market.db.corrupt-20261112T003000.123Z"

    def cancel_at_final_check(lock: WriterLock) -> bool:
        result = verify(lock)
        if quarantine.exists():
            budget.cancellation.set()
        return result

    owner = OriginalMarketFixtureOwner(clock)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(WriterLock, "verify_still_held", cancel_at_final_check)
            with pytest.raises(SnapshotCancelledError):
                recover_market(
                    settings=settings,
                    owner_uid=os.getuid(),
                    now_utc_ms=_NOW_MS,
                    budget=budget,
                    owner=owner,
                )
        assert budget.deadline_ns == deadline
        assert settings.path.read_bytes() == damaged
        assert quarantine.read_bytes() == damaged
        assert not list(tmp_path.glob(".market.db.corrupt-*.rebuild"))
    finally:
        owner.close()


@pytest.mark.parametrize("boundary", ["retire", "build"])
@pytest.mark.parametrize("also_cancel", [False, True], ids=["storage-only", "storage-and-cancel"])
def test_market_mutating_hooks_share_the_poison_before_their_own_cleanup_group(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
    also_cancel: bool,
) -> None:
    settings = market_database_settings(tmp_path)
    original_bytes = b"actual old cache for hooked I/O failure"
    settings.path.write_bytes(original_bytes)
    settings.path.chmod(0o600)
    clock = ManualClock(_NOW_MS * 1_000_000)
    budget = _budget(clock)

    class FaultOwner(OriginalMarketFixtureOwner):
        def __init__(self, clock: ManualClock) -> None:
            super().__init__(clock)
            self.latches: list[DurabilityFailure] = []
            self.flags: list[bool] = []

        def retire_for_rebuild(
            self,
            database: DatabaseFile,
            lock: WriterLock,
            budget: SnapshotBudget,
            *,
            durability: DurabilityFailure,
        ) -> None:
            super().retire_for_rebuild(database, lock, budget, durability=durability)
            self.latches.append(durability)
            if boundary == "retire":
                try:
                    _hook_sync_close(database.path, durability)
                finally:
                    if also_cancel:
                        budget.cancellation.set()

        def build_staging(
            self,
            settings: DatabaseSettings,
            budget: SnapshotBudget,
            *,
            durability: DurabilityFailure,
        ) -> SchemaFact:
            fact = super().build_staging(settings, budget, durability=durability)
            self.latches.append(durability)
            if boundary == "build":
                try:
                    _hook_sync_close(settings.path, durability)
                finally:
                    if also_cancel:
                        budget.cancellation.set()
            return fact

        def release_rebuild_lock(self, lock: WriterLock, *, durability_failed: bool) -> None:
            self.flags.append(durability_failed)
            _release_fixture_lock_without_record(lock)
            assert not lock.held

    owner = FaultOwner(clock)
    try:
        with monkeypatch.context() as patch:
            trace = SyncThenCloseFault(
                patch,
                lambda name: (
                    name == str(settings.path)
                    if boundary == "retire"
                    else name.endswith(".rebuild/market.db")
                ),
            )
            with pytest.raises(BaseExceptionGroup) as refused:
                recover_market(
                    settings=settings,
                    owner_uid=os.getuid(),
                    now_utc_ms=_NOW_MS,
                    budget=budget,
                    owner=owner,
                )
        assert owner.flags == [True]
        assert all(latch is owner.latches[0] for latch in owner.latches)
        assert owner.latches[0].failed
        assert trace.after_failure == []
        assert settings.path.read_bytes() == original_bytes
        assert not list(tmp_path.glob("market.db.corrupt-*"))
        staging = list(tmp_path.glob(".market.db.corrupt-*.rebuild"))
        if boundary == "retire":
            assert staging == []
        else:
            assert len(staging) == 1
            assert (staging[0] / "market.db").is_file()
            assert any("retained owned staging" in note for note in _notes(refused.value))
        assert any("primary snapshot sync EIO" in str(error) for error in _leaves(refused.value))
        assert any("secondary actual-close EIO" in str(error) for error in _leaves(refused.value))
        assert budget.cancellation.is_set() is also_cancel
        assert trace.failed_fd is not None
        with pytest.raises(OSError, match=os.strerror(errno.EBADF)) as retired:
            os.fstat(trace.failed_fd)
        assert retired.value.errno == errno.EBADF
    finally:
        owner.close()
