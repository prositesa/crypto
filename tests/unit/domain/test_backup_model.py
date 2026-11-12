"""FN27 retention protects verified snapshots and the newest of every kind.

The store-recovery policy beside it (due rules, the snapshot attempt order, the S1 quick_check
outcome, checkpoints, the SW-5 restore precondition and the monthly drill) is pure. Each control
runs its subject on concrete inputs; a mutation test beside it rewrites the original source once
(exact single match, outside pytest.raises), executes it in a fresh namespace and shows the same
control RED. The controls take a module namespace, so the original module and every mutant build
their own inputs; outcomes are compared by their enum value.
"""

import ast
from collections import Counter
from collections.abc import Mapping
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from typing import Any, Final

import pytest

from tests.architecture.rules.clock import scan_host_clock
from tests.conftest import PROJECT_ROOT
from trader.config import default_registry
from trader.config.deferred import DEFERRED_KEYS
from trader.store.connection import CheckpointMode
from trader.store.constants import CORE_DB_FILENAME, MARKET_DB_FILENAME
from trader_domain import backup_model
from trader_domain.backup_model import (
    KIND_LIMITS,
    MARKET_CORRUPT_NAME,
    PROPOSED_DAILY_SNAPSHOT_OFFSET_MS,
    PROPOSED_IDLE_CHECKPOINT_MS,
    PROPOSED_MARKET_QUICK_CHECK_BUDGET_MS,
    PROPOSED_SNAPSHOT_INTERVAL_H,
    AttemptRefusal,
    AttemptState,
    AttemptStep,
    CheckpointAction,
    CheckpointRoleError,
    CheckpointTrigger,
    CheckStatus,
    CoreRunState,
    CoreStartAction,
    DrillFailure,
    DrillResult,
    DrillVerdict,
    MarketStartAction,
    MarketStartDecision,
    PreActivationReason,
    PreActivationRequest,
    QuickCheckResult,
    RestoreDecision,
    RestoreRefusal,
    RetentionPlan,
    Snapshot,
    SnapshotAttempt,
    SnapshotAttemptError,
    SnapshotKind,
    StoreDatabase,
    StoreRole,
    advance_attempt,
    checkpoint_action,
    core_start_action,
    daily_slot_utc_ms,
    drill_due,
    drill_result,
    market_corrupt_name,
    market_start_decision,
    pre_activation_snapshot_complete,
    restore_precondition,
    retention_plan,
    snapshot_due,
    snapshot_from_attempt,
)
from trader_domain.notify_model import EventKind
from trader_domain.release_model import (
    ReleaseFacts,
    ReleaseRefusalCode,
    ReleaseRefusalError,
    ReleaseState,
    begin_activation,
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


# ---------------------------------------------------------------------------------------------
# store-recovery policy: shared helpers
# ---------------------------------------------------------------------------------------------

type Namespace = Mapping[str, Any]

_ORIGINAL: Namespace = vars(backup_model)
_SOURCE: Final = PROJECT_ROOT / "src" / "trader_domain" / "backup_model.py"
_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)
_MIN: Final = 60_000
_HOUR: Final = 3_600_000
_DAY: Final = 86_400_000
# The one valid attempt order: the copy, a passed quick_check of it, the COMPLETE marker last.
_ORDER: Final = ("VACUUM_INTO", "QUICK_CHECK_OK", "COMPLETE_MARKER")


def _utc_ms(
    year: int,
    month: int,
    day: int,
    hour: int = 0,
    minute: int = 0,
    second: int = 0,
    microsecond: int = 0,
) -> int:
    """UTC milliseconds of that UTC moment; no clock is read."""
    moment = datetime(year, month, day, hour, minute, second, microsecond, tzinfo=UTC)
    return (moment - _EPOCH) // timedelta(milliseconds=1)


_DAY0: Final = _utc_ms(2026, 11, 12)
_SLOT: Final = _DAY0 + 30 * _MIN
_NOW_123: Final = _utc_ms(2026, 11, 12, 0, 30, 0, 123_000)
_RENAMED: Final = "market.db.corrupt-20261112T003000.123Z"


def _mutant_text(old: str, new: str) -> str:
    """The original module source with one exact edit; the anchor must occur exactly once."""
    text = _SOURCE.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"mutation anchor not unique: {old!r}"
    return text.replace(old, new)


def _mutant(old: str, new: str) -> dict[str, Any]:
    """The original module source with one exact edit, executed in a fresh namespace."""
    namespace: dict[str, Any] = {"__name__": "mutant_backup_model"}
    exec(compile(_mutant_text(old, new), str(_SOURCE), "exec"), namespace)  # noqa: S102
    return namespace


def _snap(ns: Namespace, snapshot_id: str, kind: str, created: int) -> Any:
    return ns["Snapshot"](
        snapshot_id, ns["SnapshotKind"](kind), created, 1, complete=True, quick_check_ok=True
    )


def _due(ns: Namespace, rows: list[Any], now: int) -> set[str]:
    return {kind.value for kind in ns["snapshot_due"](rows, now_utc_ms=now)}


def _ns_attempt(ns: Namespace, steps: tuple[str, ...]) -> Any:
    return ns["SnapshotAttempt"](
        "snap-1", ns["SnapshotKind"]("DAILY"), 1, tuple(ns["AttemptStep"](step) for step in steps)
    )


def _attempt(*steps: str) -> SnapshotAttempt:
    return SnapshotAttempt("snap-1", SnapshotKind.DAILY, 1, tuple(AttemptStep(s) for s in steps))


# ---------------------------------------------------------------------------------------------
# parameters and names
# ---------------------------------------------------------------------------------------------


def test_proposed_parameters_are_pinned() -> None:
    assert PROPOSED_SNAPSHOT_INTERVAL_H == 6
    assert PROPOSED_DAILY_SNAPSHOT_OFFSET_MS == 30 * 60_000
    assert PROPOSED_MARKET_QUICK_CHECK_BUDGET_MS == 60_000
    assert PROPOSED_IDLE_CHECKPOINT_MS == 3_600_000


def test_the_interval_is_an_unregistered_deferred_key_with_the_same_default() -> None:
    """Nothing reads runtime.backup.*: no key is registered, and the documented defaults of the
    deferred rows equal the copies here (lesson 10)."""
    rows = {row.name: row for row in DEFERRED_KEYS}
    assert rows["runtime.backup.interval_h"].default == PROPOSED_SNAPSHOT_INTERVAL_H
    assert rows["runtime.backup.keep_daily"].default == KIND_LIMITS["DAILY"]
    registered = {key.name for key in default_registry().keys}
    assert sorted(name for name in registered if name.startswith("runtime.backup.")) == []


def test_database_names_equal_the_store_constants() -> None:
    assert StoreDatabase.CORE.value == CORE_DB_FILENAME == "core.db"
    assert StoreDatabase.MARKET.value == MARKET_DB_FILENAME == "market.db"
    assert [database.value for database in StoreDatabase] == ["core.db", "market.db"]


# ---------------------------------------------------------------------------------------------
# (1) which snapshots are due
# ---------------------------------------------------------------------------------------------


def _check_recent_interval(ns: Namespace) -> list[str]:
    """RECENT_6H: due with none; from the newest one, not due at 6 h - 1 ms and due at 6 h."""
    last = _DAY0 + 2 * _HOUR
    rows = [
        _snap(ns, "recent-1", "RECENT_6H", last - _HOUR),
        _snap(ns, "recent-2", "RECENT_6H", last),
    ]
    cases: tuple[tuple[str, list[Any], int, bool], ...] = (
        ("none yet", [], last, True),
        ("at the newest", rows, last, False),
        ("6 h - 1 ms", rows, last + 6 * _HOUR - 1, False),
        ("6 h", rows, last + 6 * _HOUR, True),
    )
    faults: list[str] = []
    for label, given, now, expected in cases:
        due = "RECENT_6H" in _due(ns, given, now)
        if due is not expected:
            faults.append(f"{label}: due={due}")
    return faults


def test_the_recent_snapshot_is_due_every_interval() -> None:
    assert _check_recent_interval(_ORIGINAL) == []


def test_recent_interval_control_is_red_at_the_6h_boundary() -> None:
    mutant = _mutant(">= interval_h * _MS_PER_HOUR", "> interval_h * _MS_PER_HOUR")
    assert _check_recent_interval(mutant) == ["6 h: due=False"]


def _check_daily_slot(ns: Namespace) -> list[str]:
    """DAILY: due once 00:30 UTC of the current day has passed with no DAILY at or after it."""
    yesterday = [_snap(ns, "daily-0", "DAILY", _SLOT - _DAY)]
    at_slot = [_snap(ns, "daily-1", "DAILY", _SLOT)]
    before_slot = [_snap(ns, "daily-2", "DAILY", _SLOT - 1)]
    cases: tuple[tuple[str, list[Any], int, bool], ...] = (
        ("00:29:59.999", yesterday, _SLOT - 1, False),
        ("00:30:00.000", yesterday, _SLOT, True),
        ("a daily at 00:30:00.000", at_slot, _SLOT + _HOUR, False),
        ("a daily at 00:29:59.999", before_slot, _SLOT + _HOUR, True),
        ("23:59:59.999 with none", [], _DAY0 + _DAY - 1, True),
        ("the next 00:00 after today's", at_slot, _DAY0 + _DAY, False),
    )
    faults: list[str] = []
    for label, given, now, expected in cases:
        due = "DAILY" in _due(ns, given, now)
        if due is not expected:
            faults.append(f"{label}: due={due}")
    return faults


def test_the_daily_snapshot_is_due_after_0030_utc() -> None:
    assert _check_daily_slot(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "new", "fault"),
    [
        ("if now_utc_ms < slot:", "if now_utc_ms <= slot:", "00:30:00.000: due=False"),
        (
            "snapshot.created_utc_ms >= slot",
            "snapshot.created_utc_ms > slot",
            "a daily at 00:30:00.000: due=True",
        ),
        (
            "PROPOSED_DAILY_SNAPSHOT_OFFSET_MS: Final = 30 * 60_000",
            "PROPOSED_DAILY_SNAPSHOT_OFFSET_MS: Final = 0",
            "00:29:59.999: due=True",
        ),
    ],
    ids=["slot-passed", "daily-at-slot", "slot-at-midnight"],
)
def test_daily_slot_control_is_red_at_the_0030_boundary(old: str, new: str, fault: str) -> None:
    mutant = _mutant(old, new)
    assert fault in _check_daily_slot(mutant)


def test_the_daily_slot_is_0030_utc_of_the_current_day() -> None:
    assert _utc_ms(2026, 11, 12, 0, 30) == _SLOT
    assert daily_slot_utc_ms(_DAY0) == _SLOT
    assert daily_slot_utc_ms(_DAY0 + _DAY - 1) == _SLOT
    assert daily_slot_utc_ms(_DAY0 + _DAY) == _SLOT + _DAY


def test_due_kinds_come_in_snapshot_kind_order() -> None:
    request = PreActivationRequest(PreActivationReason.MIGRATION, _SLOT)
    assert snapshot_due([], now_utc_ms=_SLOT, pre_activation=request) == (
        SnapshotKind.RECENT_6H,
        SnapshotKind.DAILY,
        SnapshotKind.PRE_ACTIVATION,
    )
    assert snapshot_due([], now_utc_ms=_SLOT - 1) == (SnapshotKind.RECENT_6H,)


def test_interval_h_sets_the_recent_interval() -> None:
    rows = [snapshot("recent", SnapshotKind.RECENT_6H, _DAY0)]
    early = snapshot_due(rows, now_utc_ms=_DAY0 + _HOUR - 1, interval_h=1)
    assert SnapshotKind.RECENT_6H not in early
    assert SnapshotKind.RECENT_6H in snapshot_due(rows, now_utc_ms=_DAY0 + _HOUR, interval_h=1)


def test_weekly_is_never_reported_due() -> None:
    """The PLAN keeps 8 weekly snapshots but gives no due rule; none is invented here."""
    old_weekly = [snapshot("weekly-0", SnapshotKind.WEEKLY, 0)]
    for now in range(_DAY0, _DAY0 + 8 * _DAY, _HOUR):
        assert SnapshotKind.WEEKLY not in snapshot_due([], now_utc_ms=now)
        assert SnapshotKind.WEEKLY not in snapshot_due(old_weekly, now_utc_ms=now)


@pytest.mark.parametrize("kind", list(SnapshotKind))
def test_a_now_before_the_last_snapshot_is_refused(kind: SnapshotKind) -> None:
    rows = [snapshot("latest", kind, _DAY0 + 1)]
    assert type(snapshot_due(rows, now_utc_ms=_DAY0 + 1)) is tuple
    with pytest.raises(ValueError, match="before the last snapshot"):
        snapshot_due(rows, now_utc_ms=_DAY0)


def test_pre_activation_is_due_until_a_newer_complete_snapshot_exists() -> None:
    request = PreActivationRequest(PreActivationReason.ACTIVATION, _DAY0 + _HOUR)
    older = snapshot("pre-older", SnapshotKind.PRE_ACTIVATION, _DAY0)
    same = snapshot("pre-same", SnapshotKind.PRE_ACTIVATION, _DAY0 + _HOUR)
    newer = snapshot("pre-newer", SnapshotKind.PRE_ACTIVATION, _DAY0 + _HOUR + 1)
    daily_after = snapshot("daily-after", SnapshotKind.DAILY, _DAY0 + 2 * _HOUR)
    now = _DAY0 + 3 * _HOUR
    assert SnapshotKind.PRE_ACTIVATION not in snapshot_due([], now_utc_ms=now)
    for rows in ([], [older], [older, same], [daily_after]):
        assert not pre_activation_snapshot_complete(rows, request)
        due = snapshot_due(rows, now_utc_ms=now, pre_activation=request)
        assert SnapshotKind.PRE_ACTIVATION in due
    assert pre_activation_snapshot_complete([older, newer], request)
    done = snapshot_due([older, newer], now_utc_ms=now, pre_activation=request)
    assert SnapshotKind.PRE_ACTIVATION not in done


def _release_facts(*, snapshot_complete: bool) -> ReleaseFacts:
    """FN31 facts at their passing values except the consumed snapshot answer."""
    return ReleaseFacts(
        live_authorized=False,
        update_hold=False,
        brain_release=False,
        brain_disarmed=False,
        halt_active=False,
        human_stop_active=False,
        order_in_flight=False,
        positions_verified=True,
        snapshot_complete=snapshot_complete,
        disk_free_gib=10,
        selfcheck_passed=True,
    )


def test_the_pre_activation_answer_feeds_release_snapshot_required() -> None:
    request = PreActivationRequest(PreActivationReason.ACTIVATION, _DAY0)
    stale = [snapshot("pre-stale", SnapshotKind.PRE_ACTIVATION, _DAY0)]
    fresh = [*stale, snapshot("pre-fresh", SnapshotKind.PRE_ACTIVATION, _DAY0 + 1)]
    refused_facts = _release_facts(
        snapshot_complete=pre_activation_snapshot_complete(stale, request)
    )
    with pytest.raises(ReleaseRefusalError) as refused:
        begin_activation(refused_facts)
    assert refused.value.code is ReleaseRefusalCode.SNAPSHOT_REQUIRED
    started_facts = _release_facts(
        snapshot_complete=pre_activation_snapshot_complete(fresh, request)
    )
    assert begin_activation(started_facts).state is ReleaseState.ACTIVATING


def test_a_now_before_the_pre_activation_request_is_refused() -> None:
    request = PreActivationRequest(PreActivationReason.MIGRATION, _DAY0 + 1)
    accepted = snapshot_due([], now_utc_ms=_DAY0 + 1, pre_activation=request)
    assert SnapshotKind.PRE_ACTIVATION in accepted
    with pytest.raises(ValueError, match="before the pre-activation request"):
        snapshot_due([], now_utc_ms=_DAY0, pre_activation=request)


def test_pre_activation_reasons_are_closed() -> None:
    assert [reason.value for reason in PreActivationReason] == ["ACTIVATION", "MIGRATION"]
    with pytest.raises(TypeError, match="pre-activation reason"):
        PreActivationRequest("ACTIVATION", _DAY0)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="requested_utc_ms"):
        PreActivationRequest(PreActivationReason.ACTIVATION, -1)


def test_pre_activation_must_be_a_request() -> None:
    with pytest.raises(TypeError, match="PreActivationRequest"):
        snapshot_due([], now_utc_ms=_DAY0, pre_activation="ACTIVATION")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="PreActivationRequest"):
        pre_activation_snapshot_complete([], "ACTIVATION")  # type: ignore[arg-type]


@pytest.mark.parametrize("now", [-1, True, 253_402_300_800_000, 1.0, "1"])
def test_an_invalid_now_is_refused(now: object) -> None:
    with pytest.raises(ValueError, match="native integer UTC millisecond"):
        snapshot_due([], now_utc_ms=now)  # type: ignore[arg-type]


def test_the_last_accepted_now_is_the_end_of_year_9999() -> None:
    last = _utc_ms(9999, 12, 31, 23, 59, 59, 999_000)
    assert last == 253_402_300_799_999
    assert snapshot_due([], now_utc_ms=last) == (SnapshotKind.RECENT_6H, SnapshotKind.DAILY)


@pytest.mark.parametrize("interval_h", [0, -6, True, 6.0, "6"])
def test_an_invalid_interval_is_refused(interval_h: object) -> None:
    with pytest.raises(ValueError, match="interval_h must be a positive native integer"):
        snapshot_due([], now_utc_ms=_DAY0, interval_h=interval_h)  # type: ignore[arg-type]


@pytest.mark.parametrize("rows", [iter(()), range(0), "abc", {"a": 1}, None])
def test_due_rows_must_be_a_list_or_tuple(rows: object) -> None:
    with pytest.raises(TypeError, match="list or tuple"):
        snapshot_due(rows, now_utc_ms=_DAY0)  # type: ignore[arg-type]


def test_due_rows_must_be_unique_validated_snapshots() -> None:
    with pytest.raises(TypeError, match="validated Snapshot"):
        snapshot_due([{"snapshot_id": "fake"}], now_utc_ms=_DAY0)  # type: ignore[list-item]
    duplicate = [snapshot("same"), snapshot("same", SnapshotKind.DAILY)]
    with pytest.raises(ValueError, match="duplicate snapshot id"):
        snapshot_due(duplicate, now_utc_ms=_DAY0)


# ---------------------------------------------------------------------------------------------
# (2) one snapshot attempt
# ---------------------------------------------------------------------------------------------


def _replay(ns: Namespace, steps: tuple[str, ...]) -> str:
    """The state of the attempt ``ns`` builds from ``steps``, or its refusal code."""
    try:
        attempt = _ns_attempt(ns, steps)
    except ns["SnapshotAttemptError"] as error:
        return f"refused {error.code.value}"
    return str(attempt.state.value)


def _check_marker_written_last(ns: Namespace) -> list[str]:
    """The COMPLETE marker only follows a passed quick_check: never first, and a kill -9 at any
    earlier point of the one valid order leaves an attempt that is not COMPLETE."""
    faults: list[str] = []
    outcome = _replay(ns, _ORDER)
    if outcome != "COMPLETE":
        faults.append(f"the one valid order: {outcome}")
    for cut in range(len(_ORDER)):
        outcome = _replay(ns, _ORDER[:cut])
        if outcome == "COMPLETE":
            faults.append(f"kill -9 after {cut} steps: COMPLETE")
    for steps in (
        ("COMPLETE_MARKER",),
        ("COMPLETE_MARKER", "VACUUM_INTO", "QUICK_CHECK_OK"),
        ("VACUUM_INTO", "COMPLETE_MARKER", "QUICK_CHECK_OK"),
    ):
        outcome = _replay(ns, steps)
        if outcome != "refused STEP_ORDER":
            faults.append(f"{'+'.join(steps)}: {outcome}")
    return faults


def _check_quick_check_required(ns: Namespace) -> list[str]:
    """A snapshot without a passed quick_check is never COMPLETE; a failed check is terminal."""
    faults: list[str] = []
    for steps in (
        ("VACUUM_INTO", "COMPLETE_MARKER"),
        ("VACUUM_INTO", "QUICK_CHECK_FAILED", "COMPLETE_MARKER"),
        ("QUICK_CHECK_OK",),
        ("VACUUM_INTO", "QUICK_CHECK_OK", "QUICK_CHECK_OK"),
    ):
        outcome = _replay(ns, steps)
        if outcome != "refused STEP_ORDER":
            faults.append(f"{'+'.join(steps)}: {outcome}")
    outcome = _replay(ns, ("VACUUM_INTO", "QUICK_CHECK_FAILED"))
    if outcome != "CHECK_FAILED":
        faults.append(f"a failed check: {outcome}")
    return faults


_MARKER_EDGE: Final = "(AttemptState.CHECKED, AttemptStep.COMPLETE_MARKER)"


def test_the_complete_marker_is_written_last() -> None:
    assert _check_marker_written_last(_ORIGINAL) == []


def test_complete_written_first_control_is_red() -> None:
    mutant = _mutant(_MARKER_EDGE, "(AttemptState.STARTED, AttemptStep.COMPLETE_MARKER)")
    assert "COMPLETE_MARKER: COMPLETE" in _check_marker_written_last(mutant)


def test_a_snapshot_needs_a_passed_quick_check() -> None:
    assert _check_quick_check_required(_ORIGINAL) == []


def test_snapshot_without_quick_check_control_is_red() -> None:
    mutant = _mutant(_MARKER_EDGE, "(AttemptState.COPIED, AttemptStep.COMPLETE_MARKER)")
    assert "VACUUM_INTO+COMPLETE_MARKER: COMPLETE" in _check_quick_check_required(mutant)


@pytest.mark.parametrize("cut", range(len(_ORDER)))
def test_a_kill_mid_snapshot_is_never_complete_or_eligible(cut: int) -> None:
    attempt = _attempt(*_ORDER[:cut])
    assert attempt.state is not AttemptState.COMPLETE
    assert not attempt.eligible
    with pytest.raises(SnapshotAttemptError) as refused:
        snapshot_from_attempt(attempt, size_bytes=1)
    assert refused.value.code is AttemptRefusal.NOT_COMPLETE


def test_a_failed_quick_check_is_terminal_and_never_eligible() -> None:
    failed = _attempt("VACUUM_INTO", "QUICK_CHECK_FAILED")
    assert failed.state is AttemptState.CHECK_FAILED
    assert not failed.eligible
    with pytest.raises(SnapshotAttemptError) as refused:
        snapshot_from_attempt(failed, size_bytes=1)
    assert refused.value.code is AttemptRefusal.NOT_COMPLETE


def test_the_complete_attempt_bridges_to_a_retention_snapshot() -> None:
    attempt = _attempt(*_ORDER)
    assert attempt.state is AttemptState.COMPLETE
    assert attempt.eligible
    bridged = snapshot_from_attempt(attempt, size_bytes=10)
    assert bridged == Snapshot(
        "snap-1", SnapshotKind.DAILY, 1, 10, complete=True, quick_check_ok=True
    )
    assert retention_plan([bridged]).keep == (bridged,)


@pytest.mark.parametrize("size", [0, -1, True, 1.5])
def test_the_bridge_keeps_the_snapshot_validators(size: object) -> None:
    attempt = _attempt(*_ORDER)
    with pytest.raises(ValueError, match="size_bytes must be a positive native integer"):
        snapshot_from_attempt(attempt, size_bytes=size)  # type: ignore[arg-type]


def test_the_bridge_needs_an_attempt() -> None:
    with pytest.raises(TypeError, match="SnapshotAttempt is required"):
        snapshot_from_attempt(snapshot("row"), size_bytes=1)  # type: ignore[arg-type]


_TRANSITIONS: Final = {
    ("STARTED", "VACUUM_INTO"): "COPIED",
    ("COPIED", "QUICK_CHECK_OK"): "CHECKED",
    ("COPIED", "QUICK_CHECK_FAILED"): "CHECK_FAILED",
    ("CHECKED", "COMPLETE_MARKER"): "COMPLETE",
}


@pytest.mark.parametrize("state", list(AttemptState))
@pytest.mark.parametrize("step", list(AttemptStep))
def test_only_the_four_transitions_exist(state: AttemptState, step: AttemptStep) -> None:
    expected = _TRANSITIONS.get((state.value, step.value))
    if expected is None:
        with pytest.raises(SnapshotAttemptError) as refused:
            advance_attempt(state, step)
        assert refused.value.code is AttemptRefusal.STEP_ORDER
    else:
        assert advance_attempt(state, step).value == expected


def test_attempt_vocabularies_are_closed() -> None:
    assert [step.value for step in AttemptStep] == [
        "VACUUM_INTO",
        "QUICK_CHECK_OK",
        "QUICK_CHECK_FAILED",
        "COMPLETE_MARKER",
    ]
    assert [state.value for state in AttemptState] == [
        "STARTED",
        "COPIED",
        "CHECKED",
        "CHECK_FAILED",
        "COMPLETE",
    ]
    assert [code.value for code in AttemptRefusal] == ["STEP_ORDER", "NOT_COMPLETE"]


def test_advance_needs_a_native_state_and_step() -> None:
    with pytest.raises(TypeError, match="native attempt state and step"):
        advance_attempt("STARTED", AttemptStep.VACUUM_INTO)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="native attempt state and step"):
        advance_attempt(AttemptState.STARTED, "VACUUM_INTO")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("snapshot_id", "", ValueError),
        ("snapshot_id", "bad id", ValueError),
        ("kind", "DAILY", TypeError),
        ("created_utc_ms", -1, ValueError),
        ("created_utc_ms", True, ValueError),
        ("steps", ["VACUUM_INTO"], TypeError),
        ("steps", ("VACUUM_INTO",), TypeError),
    ],
)
def test_invalid_attempt_fields_are_refused(
    field: str, value: object, error: type[Exception]
) -> None:
    valid = _attempt()
    with pytest.raises(error):
        replace(valid, **{field: value})  # type: ignore[arg-type]


def test_an_attempt_is_immutable() -> None:
    attempt = _attempt("VACUUM_INTO")
    with pytest.raises(FrozenInstanceError):
        attempt.steps = ()  # type: ignore[misc]


# ---------------------------------------------------------------------------------------------
# (3) the quick_check outcome at S1
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("result", "action"),
    [
        (QuickCheckResult(StoreDatabase.CORE, CheckStatus.OK, 5), CoreStartAction.PROCEED),
        (QuickCheckResult(StoreDatabase.CORE, CheckStatus.OK, 600_000), CoreStartAction.PROCEED),
        (QuickCheckResult(StoreDatabase.CORE, CheckStatus.FAILED, 5), CoreStartAction.HALTED),
        (QuickCheckResult(StoreDatabase.CORE, CheckStatus.UNKNOWN, 5), CoreStartAction.HALTED),
        (None, CoreStartAction.HALTED),
    ],
    ids=["ok", "ok-slow", "failed", "unknown", "absent"],
)
def test_core_db_proceeds_only_on_ok(
    result: QuickCheckResult | None, action: CoreStartAction
) -> None:
    assert core_start_action(result) is action


def test_core_refuses_a_foreign_or_untyped_result() -> None:
    market = QuickCheckResult(StoreDatabase.MARKET, CheckStatus.OK, 0)
    with pytest.raises(ValueError, match=r"core\.db"):
        core_start_action(market)
    with pytest.raises(TypeError, match="QuickCheckResult or None"):
        core_start_action("OK")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("result", "action"),
    [
        (QuickCheckResult(StoreDatabase.MARKET, CheckStatus.OK, 0), MarketStartAction.PROCEED),
        (
            QuickCheckResult(StoreDatabase.MARKET, CheckStatus.OK, 60_000),
            MarketStartAction.PROCEED,
        ),
        (
            QuickCheckResult(StoreDatabase.MARKET, CheckStatus.OK, 60_001),
            MarketStartAction.RENAME_AND_REBUILD,
        ),
        (
            QuickCheckResult(StoreDatabase.MARKET, CheckStatus.FAILED, 1),
            MarketStartAction.RENAME_AND_REBUILD,
        ),
        (
            QuickCheckResult(StoreDatabase.MARKET, CheckStatus.UNKNOWN, 60_000),
            MarketStartAction.RENAME_AND_REBUILD,
        ),
        (None, MarketStartAction.RENAME_AND_REBUILD),
    ],
    ids=["ok", "ok-at-budget", "over-budget", "failed", "unknown", "absent"],
)
def test_market_db_is_renamed_and_rebuilt_unless_ok_within_budget(
    result: QuickCheckResult | None, action: MarketStartAction
) -> None:
    decision = market_start_decision(result, now_utc_ms=_NOW_123)
    assert decision.action is action
    expected = None if action is MarketStartAction.PROCEED else _RENAMED
    assert decision.rename_to == expected


def test_market_refuses_a_foreign_result() -> None:
    core = QuickCheckResult(StoreDatabase.CORE, CheckStatus.OK, 0)
    with pytest.raises(ValueError, match=r"market\.db"):
        market_start_decision(core, now_utc_ms=_NOW_123)


@pytest.mark.parametrize(
    ("now", "name"),
    [
        (0, "market.db.corrupt-19700101T000000.000Z"),
        (_NOW_123, _RENAMED),
        (253_402_300_799_999, "market.db.corrupt-99991231T235959.999Z"),
    ],
)
def test_the_corrupt_name_has_one_pinned_utc_format(now: int, name: str) -> None:
    assert market_corrupt_name(now) == name
    assert MARKET_CORRUPT_NAME.fullmatch(name) is not None


@pytest.mark.parametrize("now", [-1, 253_402_300_800_000, True])
def test_the_corrupt_name_refuses_an_invalid_now(now: int) -> None:
    with pytest.raises(ValueError, match="native integer UTC millisecond"):
        market_corrupt_name(now)


@pytest.mark.parametrize(
    ("action", "rename_to"),
    [
        (MarketStartAction.PROCEED, _RENAMED),
        (MarketStartAction.RENAME_AND_REBUILD, None),
        (MarketStartAction.RENAME_AND_REBUILD, "market.db.corrupt-2026"),
        (MarketStartAction.RENAME_AND_REBUILD, "core.db.corrupt-20261112T003000.123Z"),
        (MarketStartAction.RENAME_AND_REBUILD, "market.db"),
    ],
)
def test_the_market_decision_binds_the_name_to_the_action(
    action: MarketStartAction, rename_to: str | None
) -> None:
    with pytest.raises(ValueError, match=r"PROCEED renames nothing|pinned market"):
        MarketStartDecision(action, rename_to)


@pytest.mark.parametrize(
    ("database", "status", "elapsed", "error"),
    [
        ("core.db", CheckStatus.OK, 0, TypeError),
        (StoreDatabase.CORE, "OK", 0, TypeError),
        (StoreDatabase.CORE, CheckStatus.OK, -1, ValueError),
        (StoreDatabase.CORE, CheckStatus.OK, True, ValueError),
    ],
)
def test_invalid_quick_check_results_are_refused(
    database: object, status: object, elapsed: object, error: type[Exception]
) -> None:
    with pytest.raises(error):
        QuickCheckResult(database, status, elapsed)  # type: ignore[arg-type]


def test_check_vocabularies_are_closed() -> None:
    assert [status.value for status in CheckStatus] == ["OK", "FAILED", "UNKNOWN"]
    assert [action.value for action in CoreStartAction] == ["PROCEED", "HALTED"]
    assert [action.value for action in MarketStartAction] == ["PROCEED", "RENAME_AND_REBUILD"]


# ---------------------------------------------------------------------------------------------
# (4) checkpoints
# ---------------------------------------------------------------------------------------------


def _reader_outcome(ns: Namespace, trigger: Any) -> str:
    try:
        outcome = ns["checkpoint_action"](
            role=ns["StoreRole"].READER,
            trigger=trigger,
            now_utc_ms=_DAY0 + _HOUR,
            last_checkpoint_utc_ms=_DAY0,
        )
    except ns["CheckpointRoleError"]:
        return "refused"
    return str(outcome.value)


def _check_checkpoint_policy(ns: Namespace) -> list[str]:
    """TRUNCATE on a graceful stop; at idle once 1 h passed; only the writer may checkpoint."""
    trigger = ns["CheckpointTrigger"]
    cases: tuple[tuple[str, Any, int, int | None, str], ...] = (
        ("stop", trigger.GRACEFUL_STOP, _DAY0 + 1, _DAY0, "TRUNCATE"),
        ("idle, none yet", trigger.IDLE, _DAY0, None, "TRUNCATE"),
        ("idle 1 h - 1 ms", trigger.IDLE, _DAY0 + _HOUR - 1, _DAY0, "NOT_DUE"),
        ("idle 1 h", trigger.IDLE, _DAY0 + _HOUR, _DAY0, "TRUNCATE"),
    )
    faults: list[str] = []
    for label, when, now, last, expected in cases:
        outcome = ns["checkpoint_action"](
            role=ns["StoreRole"].WRITER, trigger=when, now_utc_ms=now, last_checkpoint_utc_ms=last
        )
        if outcome.value != expected:
            faults.append(f"{label}: {outcome.value}")
    for when in trigger:
        outcome_text = _reader_outcome(ns, when)
        if outcome_text != "refused":
            faults.append(f"reader {when.value}: {outcome_text}")
    return faults


def test_the_checkpoint_policy() -> None:
    assert _check_checkpoint_policy(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "new", "fault"),
    [
        (
            "if now - last >= PROPOSED_IDLE_CHECKPOINT_MS:",
            "if now - last > PROPOSED_IDLE_CHECKPOINT_MS:",
            "idle 1 h: NOT_DUE",
        ),
        ("if role is not StoreRole.WRITER:", "if False:", "reader IDLE: TRUNCATE"),
    ],
    ids=["idle-hour", "writer-only"],
)
def test_checkpoint_control_is_red_on_each_mutant(old: str, new: str, fault: str) -> None:
    mutant = _mutant(old, new)
    assert fault in _check_checkpoint_policy(mutant)


def test_a_graceful_stop_truncates_whatever_the_clock_says() -> None:
    action = checkpoint_action(
        role=StoreRole.WRITER,
        trigger=CheckpointTrigger.GRACEFUL_STOP,
        now_utc_ms=_DAY0,
        last_checkpoint_utc_ms=_DAY0 + 1,
    )
    assert action is CheckpointAction.TRUNCATE


def test_an_idle_now_before_the_last_checkpoint_is_refused() -> None:
    with pytest.raises(ValueError, match="before the last checkpoint"):
        checkpoint_action(
            role=StoreRole.WRITER,
            trigger=CheckpointTrigger.IDLE,
            now_utc_ms=_DAY0,
            last_checkpoint_utc_ms=_DAY0 + 1,
        )


@pytest.mark.parametrize("trigger", list(CheckpointTrigger))
def test_a_reader_may_never_checkpoint(trigger: CheckpointTrigger) -> None:
    with pytest.raises(CheckpointRoleError, match="READER role may not checkpoint"):
        checkpoint_action(
            role=StoreRole.READER, trigger=trigger, now_utc_ms=_DAY0, last_checkpoint_utc_ms=None
        )


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"role": "WRITER"}, TypeError),
        ({"trigger": "IDLE"}, TypeError),
        ({"now_utc_ms": -1}, ValueError),
        ({"last_checkpoint_utc_ms": True}, ValueError),
    ],
)
def test_invalid_checkpoint_inputs_are_refused(
    changes: dict[str, Any], error: type[Exception]
) -> None:
    arguments: dict[str, Any] = {
        "role": StoreRole.WRITER,
        "trigger": CheckpointTrigger.IDLE,
        "now_utc_ms": _DAY0,
        "last_checkpoint_utc_ms": None,
    } | changes
    with pytest.raises(error):
        checkpoint_action(**arguments)


def test_checkpoint_vocabularies_are_closed() -> None:
    assert [role.value for role in StoreRole] == ["WRITER", "READER"]
    assert [trigger.value for trigger in CheckpointTrigger] == ["GRACEFUL_STOP", "IDLE"]
    assert [action.value for action in CheckpointAction] == ["TRUNCATE", "NOT_DUE"]
    assert CheckpointAction.TRUNCATE.value == CheckpointMode.TRUNCATE.value


# ---------------------------------------------------------------------------------------------
# (5) restore precondition (SW-5)
# ---------------------------------------------------------------------------------------------


def _check_restore_needs_a_stopped_core(ns: Namespace) -> list[str]:
    """SW-5: a COMPLETE snapshot restores only while core is STOPPED; other states refuse."""
    complete = _ns_attempt(ns, _ORDER)
    faults: list[str] = []
    for state in ns["CoreRunState"]:
        decision = ns["restore_precondition"](core_state=state, attempt=complete)
        refusals = [code.value for code in decision.refusals]
        expected = [] if state.value == "STOPPED" else ["CORE_NOT_STOPPED"]
        if decision.allowed is not (not expected) or refusals != expected:
            faults.append(f"{state.value}: allowed={decision.allowed} {refusals}")
    return faults


def test_a_restore_needs_a_stopped_core() -> None:
    assert _check_restore_needs_a_stopped_core(_ORIGINAL) == []


def test_restore_while_core_runs_control_is_red() -> None:
    mutant = _mutant(
        "if core_state is not CoreRunState.STOPPED:",
        "if core_state not in (CoreRunState.STOPPED, CoreRunState.RUNNING):",
    )
    assert "RUNNING: allowed=True []" in _check_restore_needs_a_stopped_core(mutant)


@pytest.mark.parametrize(
    ("steps", "refusals"),
    [
        ((), ("SNAPSHOT_NOT_COMPLETE", "QUICK_CHECK_NOT_OK")),
        (("VACUUM_INTO",), ("SNAPSHOT_NOT_COMPLETE", "QUICK_CHECK_NOT_OK")),
        (("VACUUM_INTO", "QUICK_CHECK_OK"), ("SNAPSHOT_NOT_COMPLETE",)),
        (("VACUUM_INTO", "QUICK_CHECK_FAILED"), ("SNAPSHOT_NOT_COMPLETE", "QUICK_CHECK_NOT_OK")),
        (_ORDER, ()),
    ],
    ids=["started", "copied", "checked", "check-failed", "complete"],
)
def test_a_restore_needs_a_complete_snapshot_with_quick_check_ok(
    steps: tuple[str, ...], refusals: tuple[str, ...]
) -> None:
    decision = restore_precondition(core_state=CoreRunState.STOPPED, attempt=_attempt(*steps))
    assert tuple(code.value for code in decision.refusals) == refusals
    assert decision.allowed is (not refusals)


def test_every_restore_refusal_is_reported_together() -> None:
    decision = restore_precondition(
        core_state=CoreRunState.RUNNING, attempt=_attempt("VACUUM_INTO")
    )
    assert decision == RestoreDecision(allowed=False, refusals=tuple(RestoreRefusal))


def test_restore_inputs_are_typed() -> None:
    with pytest.raises(TypeError, match="CoreRunState"):
        restore_precondition(core_state="STOPPED", attempt=_attempt(*_ORDER))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="SnapshotAttempt"):
        restore_precondition(core_state=CoreRunState.STOPPED, attempt=snapshot("row"))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("allowed", "refusals", "error"),
    [
        (True, (RestoreRefusal.CORE_NOT_STOPPED,), ValueError),
        (False, (), ValueError),
        (False, (RestoreRefusal.QUICK_CHECK_NOT_OK, RestoreRefusal.CORE_NOT_STOPPED), ValueError),
        (False, (RestoreRefusal.CORE_NOT_STOPPED, RestoreRefusal.CORE_NOT_STOPPED), ValueError),
        (1, (), TypeError),
        (False, [RestoreRefusal.CORE_NOT_STOPPED], TypeError),
        (False, ("CORE_NOT_STOPPED",), TypeError),
    ],
)
def test_invalid_restore_decisions_are_refused(
    allowed: object, refusals: object, error: type[Exception]
) -> None:
    with pytest.raises(error):
        RestoreDecision(allowed=allowed, refusals=refusals)  # type: ignore[arg-type]


def test_restore_vocabularies_are_closed() -> None:
    assert [state.value for state in CoreRunState] == [
        "STOPPED",
        "STARTING",
        "RUNNING",
        "STOPPING",
        "UNKNOWN",
    ]
    assert [code.value for code in RestoreRefusal] == [
        "CORE_NOT_STOPPED",
        "SNAPSHOT_NOT_COMPLETE",
        "QUICK_CHECK_NOT_OK",
    ]


# ---------------------------------------------------------------------------------------------
# (6) the monthly restore drill
# ---------------------------------------------------------------------------------------------


def _check_drill_month(ns: Namespace) -> list[str]:
    """Due once per UTC calendar month: year and month both count."""
    cases: tuple[tuple[str, int | None, int, bool], ...] = (
        ("first drill", None, _DAY0, True),
        ("same month", _utc_ms(2026, 11, 1), _utc_ms(2026, 11, 30, 23, 59, 59, 999_000), False),
        ("same instant", _DAY0, _DAY0, False),
        ("next month", _utc_ms(2026, 10, 31, 23, 59, 59, 999_000), _utc_ms(2026, 11, 1), True),
        ("next year", _utc_ms(2026, 12, 15), _utc_ms(2027, 1, 2), True),
        ("same month a year later", _utc_ms(2025, 11, 12), _DAY0, True),
    )
    faults: list[str] = []
    for label, last, now, expected in cases:
        due = ns["drill_due"](last_drill_utc_ms=last, now_utc_ms=now)
        if due is not expected:
            faults.append(f"{label}: due={due}")
    return faults


def test_the_drill_is_due_once_per_utc_calendar_month() -> None:
    assert _check_drill_month(_ORIGINAL) == []


def test_drill_month_control_is_red_on_a_month_only_mutant() -> None:
    mutant = _mutant("return moment.year, moment.month", "return moment.month")
    assert "same month a year later: due=False" in _check_drill_month(mutant)


def test_a_now_before_the_last_drill_is_refused() -> None:
    with pytest.raises(ValueError, match="before the last drill"):
        drill_due(last_drill_utc_ms=_DAY0 + 1, now_utc_ms=_DAY0)


@pytest.mark.parametrize(("last", "now"), [(-1, _DAY0), (None, -1), (True, _DAY0), (None, "1")])
def test_invalid_drill_times_are_refused(last: object, now: object) -> None:
    with pytest.raises(ValueError, match="native integer UTC millisecond"):
        drill_due(last_drill_utc_ms=last, now_utc_ms=now)  # type: ignore[arg-type]


_COUNTS: Final = {"orders": 0, "fills": 12}


def test_a_clean_drill_passes_and_is_not_urgent() -> None:
    result = drill_result(
        integrity_check=CheckStatus.OK,
        schema_version=7,
        expected_schema_version=7,
        row_counts=_COUNTS,
    )
    assert result == DrillResult(verdict=DrillVerdict.PASS, urgent=False, failures=())


def test_row_counts_may_be_any_mapping() -> None:
    result = drill_result(
        integrity_check=CheckStatus.OK,
        schema_version=0,
        expected_schema_version=0,
        row_counts=MappingProxyType({"orders": 3}),
    )
    assert result.verdict is DrillVerdict.PASS


@pytest.mark.parametrize(
    ("changes", "failure"),
    [
        ({"integrity_check": CheckStatus.FAILED}, DrillFailure.INTEGRITY_NOT_OK),
        ({"integrity_check": CheckStatus.UNKNOWN}, DrillFailure.INTEGRITY_NOT_OK),
        ({"integrity_check": None}, DrillFailure.INTEGRITY_NOT_OK),
        ({"integrity_check": "OK"}, DrillFailure.INTEGRITY_NOT_OK),
        ({"schema_version": 6}, DrillFailure.SCHEMA_MISMATCH),
        ({"schema_version": None}, DrillFailure.SCHEMA_MISMATCH),
        ({"schema_version": 7.0}, DrillFailure.SCHEMA_MISMATCH),
        ({"row_counts": None}, DrillFailure.ROW_COUNTS_INVALID),
        ({"row_counts": {}}, DrillFailure.ROW_COUNTS_INVALID),
        ({"row_counts": {"orders": -1}}, DrillFailure.ROW_COUNTS_INVALID),
        ({"row_counts": {"orders": True}}, DrillFailure.ROW_COUNTS_INVALID),
        ({"row_counts": {"orders": 1.0}}, DrillFailure.ROW_COUNTS_INVALID),
        ({"row_counts": {"orders": "1"}}, DrillFailure.ROW_COUNTS_INVALID),
        ({"row_counts": {"": 1}}, DrillFailure.ROW_COUNTS_INVALID),
        ({"row_counts": {"bad name": 1}}, DrillFailure.ROW_COUNTS_INVALID),
        ({"row_counts": [("orders", 1)]}, DrillFailure.ROW_COUNTS_INVALID),
    ],
)
def test_each_failed_drill_check_fails_the_drill_urgently(
    changes: dict[str, Any], failure: DrillFailure
) -> None:
    observed: dict[str, Any] = {
        "integrity_check": CheckStatus.OK,
        "schema_version": 7,
        "row_counts": _COUNTS,
    } | changes
    result = drill_result(expected_schema_version=7, **observed)
    assert result.verdict is DrillVerdict.FAIL
    assert result.urgent is True
    assert result.failures == (failure,)


def test_a_bool_schema_is_not_the_version() -> None:
    result = drill_result(
        integrity_check=CheckStatus.OK,
        schema_version=True,
        expected_schema_version=1,
        row_counts=_COUNTS,
    )
    assert result.failures == (DrillFailure.SCHEMA_MISMATCH,)


def test_every_drill_failure_is_reported_in_order() -> None:
    result = drill_result(
        integrity_check=None, schema_version=None, expected_schema_version=7, row_counts=None
    )
    assert result == DrillResult(
        verdict=DrillVerdict.FAIL, urgent=True, failures=tuple(DrillFailure)
    )


@pytest.mark.parametrize("expected", [-1, True, "7", None])
def test_an_invalid_expected_schema_version_is_refused(expected: object) -> None:
    with pytest.raises(ValueError, match="expected_schema_version"):
        drill_result(
            integrity_check=CheckStatus.OK,
            schema_version=7,
            expected_schema_version=expected,  # type: ignore[arg-type]
            row_counts=_COUNTS,
        )


@pytest.mark.parametrize(
    ("verdict", "urgent", "failures", "error"),
    [
        (DrillVerdict.PASS, True, (), ValueError),
        (DrillVerdict.FAIL, False, (DrillFailure.INTEGRITY_NOT_OK,), ValueError),
        (DrillVerdict.PASS, False, (DrillFailure.INTEGRITY_NOT_OK,), ValueError),
        (DrillVerdict.FAIL, True, (), ValueError),
        (
            DrillVerdict.FAIL,
            True,
            (DrillFailure.SCHEMA_MISMATCH, DrillFailure.INTEGRITY_NOT_OK),
            ValueError,
        ),
        (
            DrillVerdict.FAIL,
            True,
            (DrillFailure.SCHEMA_MISMATCH, DrillFailure.SCHEMA_MISMATCH),
            ValueError,
        ),
        ("PASS", False, (), TypeError),
        (DrillVerdict.PASS, 0, (), TypeError),
        (DrillVerdict.FAIL, True, ["SCHEMA_MISMATCH"], TypeError),
    ],
)
def test_invalid_drill_results_are_refused(
    verdict: object, urgent: object, failures: object, error: type[Exception]
) -> None:
    with pytest.raises(error):
        DrillResult(verdict=verdict, urgent=urgent, failures=failures)  # type: ignore[arg-type]


def test_drill_vocabularies_are_closed() -> None:
    assert [verdict.value for verdict in DrillVerdict] == ["PASS", "FAIL"]
    assert [failure.value for failure in DrillFailure] == [
        "INTEGRITY_NOT_OK",
        "SCHEMA_MISMATCH",
        "ROW_COUNTS_INVALID",
    ]


def test_notify_model_has_no_drill_event_yet() -> None:
    """The urgent drill e-mail is a recorded Phase 17 obligation: notify_model has no drill
    event. When one is added this turns RED, so the drill FAIL gets wired to it."""
    assert [kind.value for kind in EventKind if "DRILL" in kind.value] == []


# ---------------------------------------------------------------------------------------------
# purity (AR-D-01: stdlib and trader_domain only; no I/O, clock or settings)
# ---------------------------------------------------------------------------------------------

_STDLIB: Final = frozenset(
    {"re", "collections.abc", "dataclasses", "datetime", "enum", "types", "typing"}
)
_FORBIDDEN_CALLS: Final = frozenset({"open", "exec", "eval", "__import__"})


def _purity_faults(text: str) -> list[str]:
    tree = ast.parse(text)
    faults: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = ["." * node.level + (node.module or "")]
        else:
            continue
        faults.extend(
            f"imports {name}"
            for name in names
            if name not in _STDLIB
            and name != "trader_domain"
            and not name.startswith("trader_domain.")
        )
    faults.extend(
        f"calls {node.func.id}"
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _FORBIDDEN_CALLS
    )
    faults.extend(violation.render() for violation in scan_host_clock(tree, "backup_model.py"))
    return faults


def test_backup_model_is_pure() -> None:
    assert _purity_faults(_SOURCE.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("old", "new", "fault"),
    [
        ("import re\n", "import os\nimport re\n", "imports os"),
        ("import re\n", "import re\nfrom trader.config import keys\n", "imports trader.config"),
        (
            "_EPOCH: Final = datetime(1970, 1, 1, tzinfo=UTC)",
            "_EPOCH: Final = datetime.now(UTC)",
            "[CLK-1] datetime.datetime.now reads the host clock",
        ),
    ],
    ids=["os", "settings", "clock"],
)
def test_purity_control_is_red_on_each_mutant(old: str, new: str, fault: str) -> None:
    faults = _purity_faults(_mutant_text(old, new))
    assert any(fault in row for row in faults), faults
