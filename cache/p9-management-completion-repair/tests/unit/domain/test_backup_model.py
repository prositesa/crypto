"""FN27 retention protects verified snapshots and the newest of every kind."""

from collections import Counter
from dataclasses import FrozenInstanceError, replace

import pytest

from trader_domain.backup_model import (
    KIND_LIMITS,
    RetentionPlan,
    Snapshot,
    SnapshotKind,
    retention_plan,
)


def snapshot(
    snapshot_id: str,
    kind: SnapshotKind = SnapshotKind.RECENT_6H,
    created: int = 1,
    size: int = 1,
    *,
    complete: bool = True,
    quick_check_ok: bool = True,
) -> Snapshot:
    return Snapshot(snapshot_id, kind, created, size, complete, quick_check_ok)


def test_retention_counts_cover_every_kind_and_never_delete_newest() -> None:
    rows: list[Snapshot] = []
    for kind in SnapshotKind:
        limit = KIND_LIMITS[kind.value]
        rows.extend(snapshot(f"{kind.value}-{index}", kind, index) for index in range(limit + 2))
    plan = retention_plan(rows)
    counts = Counter(snapshot.kind for snapshot in plan.keep)
    assert counts == {kind: KIND_LIMITS[kind.value] for kind in SnapshotKind}
    for kind in SnapshotKind:
        newest = KIND_LIMITS[kind.value] + 1
        assert f"{kind.value}-{newest}" in {snapshot.snapshot_id for snapshot in plan.keep}
    assert len(plan.prune) == 2 * len(SnapshotKind)
    assert plan.bytes_kept == sum(snapshot.size_bytes for snapshot in plan.keep)


def test_cap_prunes_oldest_first_and_preserves_newest() -> None:
    rows = [
        snapshot("newest", created=3, size=40),
        snapshot("middle", created=2, size=30),
        snapshot("oldest", created=1, size=20),
    ]
    plan = retention_plan(rows, cap_bytes=60)
    assert [snapshot.snapshot_id for snapshot in plan.keep] == ["newest"]
    assert [snapshot.snapshot_id for snapshot in plan.prune] == ["oldest", "middle"]
    assert plan.bytes_kept == 40


def test_cap_is_not_met_by_deleting_the_newest() -> None:
    with pytest.raises(ValueError, match="newest of a kind exceeds"):
        retention_plan([snapshot("only", size=61)], cap_bytes=60)


def test_equal_timestamps_have_a_deterministic_tiebreak() -> None:
    rows = [
        snapshot("b", created=1, size=40),
        snapshot("a", created=1, size=40),
    ]
    first = retention_plan(rows, cap_bytes=40)
    second = retention_plan(list(reversed(rows)), cap_bytes=40)
    assert first == second
    assert [snapshot.snapshot_id for snapshot in first.keep] == ["a"]
    assert [snapshot.snapshot_id for snapshot in first.prune] == ["b"]


def test_duplicate_snapshot_ids_are_refused() -> None:
    with pytest.raises(ValueError, match="duplicate snapshot id"):
        retention_plan([snapshot("same"), snapshot("same", SnapshotKind.DAILY)])


@pytest.mark.parametrize(
    ("complete", "quick_check_ok"),
    [(False, True), (True, False), (False, False), (1, True), (True, 1)],
)
def test_unverified_snapshots_are_never_retention_eligible(
    complete: bool, quick_check_ok: bool
) -> None:
    with pytest.raises((TypeError, ValueError), match=r"native booleans|unverified"):
        snapshot("unsafe", complete=complete, quick_check_ok=quick_check_ok)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("snapshot_id", ""),
        ("snapshot_id", "bad id"),
        ("kind", "DAILY"),
        ("created_utc_ms", -1),
        ("created_utc_ms", True),
        ("size_bytes", 0),
        ("size_bytes", -1),
        ("size_bytes", True),
    ],
)
def test_invalid_snapshot_fields_are_refused(field: str, value: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        replace(snapshot("valid"), **{field: value})  # type: ignore[arg-type]


@pytest.mark.parametrize("cap", [0, -1, True, "50"])
def test_invalid_cap_is_refused(cap: object) -> None:
    with pytest.raises(ValueError, match="positive native integer"):
        retention_plan([], cap_bytes=cap)  # type: ignore[arg-type]


def test_non_snapshot_input_is_refused() -> None:
    with pytest.raises(TypeError, match="validated Snapshot"):
        retention_plan([{"snapshot_id": "fake"}])  # type: ignore[list-item]


def test_empty_input_and_plan_immutability() -> None:
    plan = retention_plan([])
    assert plan == RetentionPlan((), (), 0)
    with pytest.raises(FrozenInstanceError):
        plan.bytes_kept = 1  # type: ignore[misc]
