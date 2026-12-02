"""Real original-Store market recovery controls, UNRUN until Linux qualification."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

from tests.unit.store.support import local_disk_mounts
from tests.unit.store.test_snapshots import _budget
from trader.store import Store, WriterLockHeldError
from trader.store.database_file import DatabaseFile, sqlite_sidecar_paths
from trader.store.market_recovery import (
    MissingMarketRecoveryHookError,
    recover_market,
)
from trader.store.migrate import SchemaFact, migrate
from trader.store.settings import DatabaseSettings, SynchronousMode, market_database_settings
from trader.store.snapshots import SnapshotBudget, SnapshotDeadlineError, SnapshotError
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
        self, database: DatabaseFile, lock: WriterLock, budget: SnapshotBudget
    ) -> None:
        budget.check()
        for store in self.stores:
            store.close()
        if any(path.exists() for path in sqlite_sidecar_paths(database.path)):
            raise MissingMarketRecoveryHookError("unretired real fixture sidecars")
        assert lock.verify_still_held()

    def build_staging(self, settings: DatabaseSettings, budget: SnapshotBudget) -> SchemaFact:
        budget.check()
        # As in the existing MarketSchemaOwner: FULL provisioning retires before NORMAL use.
        full = DatabaseSettings(
            path=settings.path,
            synchronous=SynchronousMode.FULL,
            busy_timeout_ms=settings.busy_timeout_ms,
            wal_autocheckpoint_pages=settings.wal_autocheckpoint_pages,
        )
        with Store(self.clock, mounts=local_disk_mounts(settings.path.parent)) as store:
            writer = store.open_writer(full)
            fact = migrate(writer, self.clock)
            if writer.query("PRAGMA quick_check") != [("ok",)]:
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
