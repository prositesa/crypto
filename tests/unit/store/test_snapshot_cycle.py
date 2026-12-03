"""Real original-Store snapshot-cycle controls; behavior is Linux-only and UNRUN.

Copy, schema/integrity validation and COMPLETE publication use the original SQLite owner.
Faults target real filesystem sync boundaries, not an alternative authorizer or fake receipt.
"""

from __future__ import annotations

import errno
import os
import stat
from pathlib import Path
from threading import Event
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.support import local_disk_mounts
from trader.store import Store
from trader.store.database_file import resolve_database_file
from trader.store.migrate import migrate
from trader.store.settings import core_database_settings
from trader.store.snapshot_cycle import SnapshotCycle
from trader.store.snapshot_owner import SQLiteSnapshotOwner
from trader.store.snapshots import (
    Directory,
    SnapshotBudget,
    SnapshotCancelledError,
    SnapshotDeadlineError,
    SnapshotDurabilityError,
    SnapshotError,
    verify_snapshot,
)
from trader_domain.backup_model import (
    PreActivationReason,
    PreActivationRequest,
    SnapshotKind,
    marker_name,
)
from trader_domain.clock import NS_PER_MS, ManualClock

if TYPE_CHECKING:
    from collections.abc import Iterator

    from trader.store.migrate import SchemaFact
    from trader.store.settings import DatabaseSettings
    from trader.store.snapshots import SnapshotResult

type Case = tuple[
    SnapshotCycle, ManualClock, DatabaseSettings, SchemaFact, Path, SQLiteSnapshotOwner
]

_NOW_MS = 1_794_443_400_123  # 00:30 UTC, a real ordinary/daily policy boundary
_SIX_HOURS_MS = 21_600_000
_DAY_MS = 86_400_000


@pytest.fixture
def case(tmp_path: Path) -> Iterator[Case]:
    state, backups = tmp_path / "state", tmp_path / "backups"
    state.mkdir(mode=0o700)
    backups.mkdir(mode=0o700)
    clock = ManualClock(_NOW_MS * NS_PER_MS)
    settings = core_database_settings(state)
    with Store(clock, mounts=local_disk_mounts(state)) as store:
        schema = migrate(store.open_writer(settings), clock)
        sqlite = SQLiteSnapshotOwner(store, settings)
        cycle = SnapshotCycle(
            source=resolve_database_file(settings.path, create=False),
            settings=settings,
            expected_schema=schema,
            directory=backups,
            owner_uid=os.geteuid(),
            sqlite_owner=sqlite,
        )
        try:
            yield cycle, clock, settings, schema, backups, sqlite
        finally:
            cycle.close()


def _budget(clock: ManualClock, *, cancellation: Event | None = None) -> SnapshotBudget:
    return SnapshotBudget(
        clock,
        clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS,
        Event() if cancellation is None else cancellation,
    )


def _tree(root: Path) -> tuple[tuple[str, int], ...]:
    return tuple(
        sorted((path.relative_to(root).as_posix(), path.stat().st_size) for path in root.rglob("*"))
    )


def _run(case: Case, instant: int) -> tuple[SnapshotResult, ...]:
    cycle, clock, *_ = case
    return cycle.run_due(now_utc_ms=instant, interval_h=6, budget=_budget(clock))


def test_cycle_provisions_fixed_children_and_publishes_original_checked_sqlite(case: Case) -> None:
    cycle, clock, settings, schema, backups, sqlite = case
    assert tuple(backups.iterdir()) == ()
    previous_umask = os.umask(0o022)
    try:
        results = cycle.run_due(now_utc_ms=_NOW_MS, interval_h=6, budget=_budget(clock))
    finally:
        os.umask(previous_umask)
    for result in results:
        assert stat.S_IMODE(result.path.stat().st_mode) == 0o600
        complete = result.path.with_name(marker_name(result.path.name))
        assert stat.S_IMODE(complete.stat().st_mode) == 0o600
    assert tuple(result.marker.kind for result in results) == (
        SnapshotKind.RECENT_6H,
        SnapshotKind.DAILY,
    )
    assert {path.name for path in (backups / "snapshot").iterdir()} == {
        "recent_6h",
        "daily",
        "weekly",
        "pre_activation",
    }
    daily = results[1]
    with Directory(daily.path.parent, os.geteuid()) as directory:
        actual = verify_snapshot(
            directory=directory,
            name=daily.path.name,
            settings=settings,
            expected_schema=schema,
            budget=_budget(clock),
            sqlite_owner=sqlite,
        )
    assert actual.daily_check is not None
    assert actual.daily_check.schema_version == schema.version
    assert actual.daily_check.row_counts["schema_migrations"] > 0
    assert cycle.completed == results
    assert cycle.last_prune is not None
    before = _tree(backups)
    assert cycle.run_due(now_utc_ms=_NOW_MS, interval_h=6, budget=_budget(clock)) == ()
    assert _tree(backups) == before


def test_each_before_change_request_gets_its_actual_copy_not_future_timestamp_credit(
    case: Case,
) -> None:
    cycle, clock, _, _, _, _ = case
    first = PreActivationRequest(PreActivationReason.ACTIVATION, _NOW_MS)
    clock.advance_ns(_DAY_MS * NS_PER_MS)
    prior = cycle.before_change(
        request=first, created_utc_ms=_NOW_MS + _DAY_MS, budget=_budget(clock)
    )
    second = PreActivationRequest(PreActivationReason.MIGRATION, _NOW_MS)
    clock.advance_ns(NS_PER_MS)
    current = cycle.before_change(
        request=second, created_utc_ms=_NOW_MS + _DAY_MS + 1, budget=_budget(clock)
    )
    assert prior.path != current.path
    assert prior.path.exists()
    assert current.path.exists()
    assert prior.path.with_name(marker_name(prior.path.name)).exists()
    assert current.path.with_name(marker_name(current.path.name)).exists()
    assert cycle.before_change_results == ((first, prior), (second, current))


@pytest.mark.parametrize("cancel", [False, True], ids=["expired", "cancelled"])
def test_refused_original_budget_has_no_provision_side_effect_and_does_not_poison(
    case: Case, cancel: bool
) -> None:
    cycle, clock, _, _, backups, _ = case
    budget = _budget(clock)
    if cancel:
        budget.cancellation.set()
    else:
        clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
    with pytest.raises(SnapshotCancelledError if cancel else SnapshotDeadlineError):
        cycle.run_due(now_utc_ms=_NOW_MS, interval_h=6, budget=budget)
    assert tuple(backups.iterdir()) == ()
    assert cycle.created_directories == ()
    assert not cycle.durability_failed
    assert _run(case, _NOW_MS)


@pytest.mark.parametrize("stage", ["provision", "copy", "marker"])
def test_actual_sync_failure_latches_producer_before_any_later_attempt(
    case: Case, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    cycle, clock, _, _, backups, _ = case
    sync = os.fsync
    failed: list[str] = []
    syncs: list[str] = []

    def fault(fd: int) -> None:
        path = str(Path(f"/proc/self/fd/{fd}").readlink())
        syncs.append(path)
        matches = (
            (stage == "provision" and path == str(backups))
            or (stage == "copy" and path.endswith(".pending"))
            or (stage == "marker" and path.endswith(".marker-pending"))
        )
        if matches and not failed:
            failed.append(path)
            raise OSError(errno.EIO, "actual snapshot-cycle sync EIO")
        sync(fd)

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", fault)
        with pytest.raises((SnapshotDurabilityError, BaseExceptionGroup)):
            cycle.run_due(now_utc_ms=_NOW_MS, interval_h=6, budget=_budget(clock))
        assert len(failed) == 1
        assert cycle.durability_failed
        assert cycle.errors
        assert not tuple(backups.rglob("*.complete"))
        before, calls = _tree(backups), len(syncs)
        with pytest.raises(SnapshotError, match="poisoned"):
            cycle.run_due(now_utc_ms=_NOW_MS + _SIX_HOURS_MS, interval_h=6, budget=_budget(clock))
        assert _tree(backups) == before
        assert len(syncs) == calls
    assert cycle.created_directories


def test_cancel_after_actual_complete_retains_copy_and_next_cycle_only_makes_missing_kind(
    case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    cycle, clock, _, _, backups, _ = case
    cancellation = Event()
    sync = os.fsync
    completed_marker = backups / "snapshot" / "recent_6h"

    def cancel_after_complete(fd: int) -> None:
        sync(fd)
        if str(Path(f"/proc/self/fd/{fd}").readlink()) == str(completed_marker) and tuple(
            completed_marker.glob("*.complete")
        ):
            cancellation.set()

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", cancel_after_complete)
        with pytest.raises(SnapshotCancelledError):
            cycle.run_due(
                now_utc_ms=_NOW_MS,
                interval_h=6,
                budget=_budget(clock, cancellation=cancellation),
            )
    assert not cycle.durability_failed
    assert len(cycle.completed) == 1
    retained = cycle.completed[0]
    assert retained.marker.kind is SnapshotKind.RECENT_6H
    assert retained.path.with_name(marker_name(retained.path.name)).exists()
    following = cycle.run_due(now_utc_ms=_NOW_MS, interval_h=6, budget=_budget(clock))
    assert tuple(result.marker.kind for result in following) == (SnapshotKind.DAILY,)
    assert cycle.completed == (retained, *following)


def test_published_before_change_result_survives_actual_kind_close_error(
    case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    cycle, clock, _, _, backups, _ = case
    request = PreActivationRequest(PreActivationReason.MIGRATION, _NOW_MS)
    kind = backups / "snapshot" / "pre_activation"
    sync, close = os.fsync, Directory.close
    witnessed_publish: list[Path] = []
    failed_close: list[Path] = []

    def witness_final_publish_sync(fd: int) -> None:
        sync(fd)
        if str(Path(f"/proc/self/fd/{fd}").readlink()) == str(kind) and tuple(
            kind.glob("*.complete")
        ):
            witnessed_publish.append(kind)

    def close_then_report(owner: Directory) -> None:
        close(owner)
        if owner.path == kind and witnessed_publish and not failed_close:
            failed_close.append(owner.path)
            raise OSError(errno.EIO, "actual published-kind directory retirement EIO")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", witness_final_publish_sync)
        patch.setattr(Directory, "close", close_then_report)
        with pytest.raises(OSError, match="actual published-kind directory retirement") as error:
            cycle.before_change(request=request, created_utc_ms=_NOW_MS, budget=_budget(clock))
        assert error.value.errno == errno.EIO
        assert witnessed_publish
        assert failed_close == [kind]
        assert cycle.durability_failed
        assert cycle.errors[-1] is error.value
        assert len(cycle.completed) == 1
        completed = cycle.completed[0]
        assert completed.path.exists()
        assert completed.path.with_name(marker_name(completed.path.name)).exists()
        assert cycle.before_change_results == ((request, completed),)
        before = _tree(backups)
        with pytest.raises(SnapshotError, match="poisoned"):
            cycle.before_change(request=request, created_utc_ms=_NOW_MS + 1, budget=_budget(clock))
        assert _tree(backups) == before
        assert failed_close == [kind]


def test_original_retention_failure_retains_marker_first_debt_and_new_completed_copies(
    case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    cycle, clock, _, _, backups, _ = case
    for index in range(4):
        if index:
            clock.advance_ns(_SIX_HOURS_MS * NS_PER_MS)
        _run(case, _NOW_MS + index * _SIX_HOURS_MS)
    old = next(row for row in cycle.completed if row.marker.kind is SnapshotKind.RECENT_6H)
    before_completed = len(cycle.completed)
    sync = os.fsync
    failed: list[int] = []

    def fail_prune_sync(fd: int) -> None:
        debt = cycle.prune_debt
        if debt is not None and debt.marker_removed and not debt.marker_synced and not failed:
            failed.append(fd)
            raise OSError(errno.EIO, "actual marker removal sync EIO")
        sync(fd)

    clock.advance_ns(_SIX_HOURS_MS * NS_PER_MS)
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", fail_prune_sync)
        with pytest.raises(SnapshotDurabilityError):
            _run(case, _NOW_MS + _DAY_MS)
        assert failed
        debt = cycle.prune_debt
        assert debt is not None
        assert debt.marker_removed
        assert not debt.marker_synced
        assert old.path.exists()
        assert not old.path.with_name(marker_name(old.path.name)).exists()
        assert len(cycle.completed) > before_completed
        before = _tree(backups)
        with pytest.raises(SnapshotError, match="poisoned"):
            _run(case, _NOW_MS + _DAY_MS + _SIX_HOURS_MS)
        assert _tree(backups) == before
        assert cycle.prune_debt is debt


def test_missing_parent_is_never_created(case: Case) -> None:
    cycle, clock, settings, schema, backups, sqlite = case
    del cycle
    absent = backups / "not-provisioned-parent"
    other = SnapshotCycle(
        source=resolve_database_file(settings.path, create=False),
        settings=settings,
        expected_schema=schema,
        directory=absent,
        owner_uid=os.geteuid(),
        sqlite_owner=sqlite,
    )
    try:
        with pytest.raises(FileNotFoundError):
            other.run_due(now_utc_ms=_NOW_MS, interval_h=6, budget=_budget(clock))
        assert not absent.exists()
    finally:
        other.close()


def test_unsafe_owned_parent_is_refused_without_changing_its_permissions(case: Case) -> None:
    cycle, clock, _, _, backups, _ = case
    backups.chmod(0o770)
    try:
        with pytest.raises(SnapshotError, match="ownership or write permissions"):
            cycle.run_due(now_utc_ms=_NOW_MS, interval_h=6, budget=_budget(clock))
        assert backups.stat().st_mode & 0o777 == 0o770
        assert tuple(backups.iterdir()) == ()
    finally:
        backups.chmod(0o700)


def test_close_releases_the_actual_original_root_kernel_lease(case: Case) -> None:
    cycle, clock, _, _, backups, _ = case
    _run(case, _NOW_MS)
    root = backups / "snapshot"
    with pytest.raises(BlockingIOError):
        Directory(root, os.geteuid())
    cycle.close()
    with Directory(root, os.geteuid()) as reopened:
        reopened.check()
    with pytest.raises(SnapshotError, match="closed"):
        cycle.run_due(now_utc_ms=_NOW_MS + _DAY_MS, interval_h=6, budget=_budget(clock))
