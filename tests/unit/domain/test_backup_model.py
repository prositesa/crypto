"""FN27 retention protects verified snapshots and the newest of every kind.

The store-recovery policy beside it (due rules, the snapshot attempt order, the S1 quick_check
outcome, checkpoints, the SW-5 restore precondition and the daily in-job full check) is pure.
Each control runs its subject on concrete inputs; a mutation test rewrites the original source once
(exact single match, outside pytest.raises), executes it in a fresh namespace and shows the same
control RED. The controls take a module namespace, so the original module and every mutant build
their own inputs; outcomes are compared by their enum value.

Section (7) binds the snapshot file names, the strict COMPLETE marker codec and the directory
census. The FN32 restore entry grammar it must fit is a read-only copy of claude/p20-lane
src/trader_domain/restore_plan.py, never an import, as the store file names are pinned here.
"""

import ast
import json
import re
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
    KIND_DIRECTORIES,
    KIND_LIMITS,
    MARKER_FORMAT,
    MARKER_MAX_BYTES,
    MARKER_SUFFIX,
    MARKET_CORRUPT_NAME,
    PROPOSED_DAILY_SNAPSHOT_OFFSET_MS,
    PROPOSED_MARKET_QUICK_CHECK_BUDGET_MS,
    PROPOSED_SNAPSHOT_INTERVAL_H,
    SNAPSHOT_DATABASE,
    SNAPSHOT_NAME_MAX,
    SNAPSHOT_ROOT,
    AttemptRefusal,
    AttemptState,
    AttemptStep,
    CensusRefusal,
    CensusRefusalRow,
    CheckpointAction,
    CheckpointRoleError,
    CheckpointTrigger,
    CheckStatus,
    CoreRunState,
    CoreStartAction,
    DailySnapshotCheck,
    DirectoryListing,
    DrillFailure,
    DrillResult,
    DrillVerdict,
    ListedFile,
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
    SnapshotCensus,
    SnapshotEntryKind,
    SnapshotKind,
    SnapshotMarker,
    SnapshotMarkerError,
    SnapshotNameError,
    StoreDatabase,
    StoreRole,
    advance_attempt,
    checkpoint_action,
    classify_snapshot_entry,
    core_start_action,
    daily_slot_utc_ms,
    daily_snapshot_check,
    decode_marker,
    encode_marker,
    marker_name,
    market_corrupt_name,
    market_start_decision,
    parse_snapshot_name,
    pre_activation_snapshot_complete,
    prune_paths,
    restore_precondition,
    retention_plan,
    snapshot_census,
    snapshot_due,
    snapshot_from_attempt,
    snapshot_name,
    snapshot_path,
)
from trader_domain.canonical_json import canonical_bytes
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


_EXPECTED_KIND_LIMITS: Final = {"RECENT_6H": 4, "DAILY": 14, "WEEKLY": 8, "PRE_ACTIVATION": 5}


def test_retention_counts_cover_every_kind_and_never_delete_newest() -> None:
    rows: list[Snapshot] = []
    for kind in SnapshotKind:
        limit = _EXPECTED_KIND_LIMITS[kind.value]
        rows.extend(snapshot(f"{kind.value}-{index}", kind, index) for index in range(limit + 2))
    plan = retention_plan(rows)
    counts = Counter(snapshot.kind for snapshot in plan.keep)
    assert counts == {kind: _EXPECTED_KIND_LIMITS[kind.value] for kind in SnapshotKind}
    for kind in SnapshotKind:
        newest = _EXPECTED_KIND_LIMITS[kind.value] + 1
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
_ORDER: Final = ("VACUUM_INTO", "QUICK_CHECK_OK", "DAILY_CHECK_OK", "COMPLETE_MARKER")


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
    assert KIND_LIMITS == {"RECENT_6H": 4, "DAILY": 14, "WEEKLY": 8, "PRE_ACTIVATION": 5}
    assert PROPOSED_SNAPSHOT_INTERVAL_H == 6
    assert PROPOSED_DAILY_SNAPSHOT_OFFSET_MS == 30 * 60_000
    assert PROPOSED_MARKET_QUICK_CHECK_BUDGET_MS == 60_000


def test_the_interval_is_an_unregistered_deferred_key_with_the_same_default() -> None:
    """Nothing reads runtime.backup.*: no key is registered, and the documented defaults of the
    deferred rows equal the copies here (lesson 10)."""
    rows = {row.name: row for row in DEFERRED_KEYS}
    assert rows["runtime.backup.interval_h"].default == PROPOSED_SNAPSHOT_INTERVAL_H
    assert rows["runtime.backup.keep_daily"].default == 14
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
def test_backwards_wall_time_keeps_ordinary_schedules_and_original_snapshot_times(
    kind: SnapshotKind,
) -> None:
    rows = [snapshot("latest", kind, _DAY0 + 1)]
    due = snapshot_due(rows, now_utc_ms=_DAY0)
    assert due == (() if kind is SnapshotKind.RECENT_6H else (SnapshotKind.RECENT_6H,))
    assert rows[0].created_utc_ms == _DAY0 + 1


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


def test_a_pending_request_remains_due_after_clock_correction_without_completion_proof() -> None:
    request = PreActivationRequest(PreActivationReason.MIGRATION, _DAY0 + 1)
    accepted = snapshot_due([], now_utc_ms=_DAY0 + 1, pre_activation=request)
    assert SnapshotKind.PRE_ACTIVATION in accepted
    assert snapshot_due([], now_utc_ms=_DAY0, pre_activation=request) == (
        SnapshotKind.RECENT_6H,
        SnapshotKind.PRE_ACTIVATION,
    )
    before = snapshot("copied-after-clock-step", SnapshotKind.PRE_ACTIVATION, _DAY0)
    assert not pre_activation_snapshot_complete([before], request)
    assert request.requested_utc_ms == _DAY0 + 1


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


_MARKER_EDGE: Final = "(AttemptState.DAILY_CHECKED, AttemptStep.COMPLETE_MARKER)"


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
    ("CHECKED", "DAILY_CHECK_OK"): "DAILY_CHECKED",
    ("CHECKED", "DAILY_CHECK_FAILED"): "CHECK_FAILED",
    ("DAILY_CHECKED", "COMPLETE_MARKER"): "COMPLETE",
}


@pytest.mark.parametrize("state", list(AttemptState))
@pytest.mark.parametrize("step", list(AttemptStep))
def test_only_the_daily_transitions_exist(state: AttemptState, step: AttemptStep) -> None:
    expected = _TRANSITIONS.get((state.value, step.value))
    if expected is None:
        with pytest.raises(SnapshotAttemptError) as refused:
            advance_attempt(state, step, kind=SnapshotKind.DAILY)
        assert refused.value.code is AttemptRefusal.STEP_ORDER
    else:
        assert advance_attempt(state, step, kind=SnapshotKind.DAILY).value == expected


def test_attempt_vocabularies_are_closed() -> None:
    assert [step.value for step in AttemptStep] == [
        "VACUUM_INTO",
        "QUICK_CHECK_OK",
        "QUICK_CHECK_FAILED",
        "DAILY_CHECK_OK",
        "DAILY_CHECK_FAILED",
        "COMPLETE_MARKER",
    ]
    assert [state.value for state in AttemptState] == [
        "STARTED",
        "COPIED",
        "CHECKED",
        "DAILY_CHECKED",
        "CHECK_FAILED",
        "COMPLETE",
    ]
    assert [code.value for code in AttemptRefusal] == ["STEP_ORDER", "NOT_COMPLETE"]


def test_advance_needs_a_native_state_and_step() -> None:
    with pytest.raises(TypeError, match="native attempt state and step"):
        advance_attempt("STARTED", AttemptStep.VACUUM_INTO, kind=SnapshotKind.DAILY)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="native attempt state and step"):
        advance_attempt(AttemptState.STARTED, "VACUUM_INTO", kind=SnapshotKind.DAILY)  # type: ignore[arg-type]


@pytest.mark.parametrize("kind", [kind for kind in SnapshotKind if kind is not SnapshotKind.DAILY])
def test_nondaily_snapshots_require_quick_check_without_a_full_daily_check(
    kind: SnapshotKind,
) -> None:
    steps = (AttemptStep.VACUUM_INTO, AttemptStep.QUICK_CHECK_OK, AttemptStep.COMPLETE_MARKER)
    attempt = SnapshotAttempt("recent", kind, 1, steps)
    assert attempt.eligible
    with pytest.raises(SnapshotAttemptError) as refused:
        SnapshotAttempt("recent", kind, 1, (*steps[:2], AttemptStep.DAILY_CHECK_OK))
    assert refused.value.code is AttemptRefusal.STEP_ORDER


def test_daily_completion_requires_the_extra_check_after_quick_check() -> None:
    with pytest.raises(SnapshotAttemptError) as refused:
        _attempt("VACUUM_INTO", "QUICK_CHECK_OK", "COMPLETE_MARKER")
    assert refused.value.code is AttemptRefusal.STEP_ORDER
    failed = _attempt("VACUUM_INTO", "QUICK_CHECK_OK", "DAILY_CHECK_FAILED")
    assert failed.state is AttemptState.CHECK_FAILED
    assert not failed.eligible


def test_a_skipped_daily_check_mutant_is_caught() -> None:
    mutant = _mutant(_MARKER_EDGE, "(AttemptState.CHECKED, AttemptStep.COMPLETE_MARKER)")
    assert _replay(mutant, ("VACUUM_INTO", "QUICK_CHECK_OK", "COMPLETE_MARKER")) == "COMPLETE"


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
        ("idle, none yet", trigger.IDLE, _DAY0, None, "NOT_DUE"),
        ("idle 1 h - 1 ms", trigger.IDLE, _DAY0 + _HOUR - 1, _DAY0, "NOT_DUE"),
        ("idle 1 h", trigger.IDLE, _DAY0 + _HOUR, _DAY0, "NOT_DUE"),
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
            "    return CheckpointAction.NOT_DUE",
            "    return CheckpointAction.TRUNCATE",
            "idle 1 h: TRUNCATE",
        ),
        ("if role is not StoreRole.WRITER:", "if False:", "reader GRACEFUL_STOP: TRUNCATE"),
    ],
    ids=["idle-not-enabled", "writer-only"],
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


def test_disabled_idle_checkpoint_remains_not_due_across_backwards_wall_time() -> None:
    assert (
        checkpoint_action(
            role=StoreRole.WRITER,
            trigger=CheckpointTrigger.IDLE,
            now_utc_ms=_DAY0,
            last_checkpoint_utc_ms=_DAY0 + 1,
        )
        is CheckpointAction.NOT_DUE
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
# (6) full checks inside the daily snapshot job
# ---------------------------------------------------------------------------------------------


_COUNTS: Final = {"orders": 0, "fills": 12}


def test_a_clean_daily_check_passes_and_is_not_urgent() -> None:
    result = daily_snapshot_check(
        integrity_check=CheckStatus.OK,
        schema_version=7,
        expected_schema_version=7,
        row_counts=_COUNTS,
    )
    assert result == DrillResult(verdict=DrillVerdict.PASS, urgent=False, failures=())


def test_row_counts_may_be_any_mapping() -> None:
    result = daily_snapshot_check(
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
    result = daily_snapshot_check(expected_schema_version=7, **observed)
    assert result.verdict is DrillVerdict.FAIL
    assert result.urgent is True
    assert result.failures == (failure,)


def test_a_bool_schema_is_not_the_version() -> None:
    result = daily_snapshot_check(
        integrity_check=CheckStatus.OK,
        schema_version=True,
        expected_schema_version=1,
        row_counts=_COUNTS,
    )
    assert result.failures == (DrillFailure.SCHEMA_MISMATCH,)


def test_every_drill_failure_is_reported_in_order() -> None:
    result = daily_snapshot_check(
        integrity_check=None, schema_version=None, expected_schema_version=7, row_counts=None
    )
    assert result == DrillResult(
        verdict=DrillVerdict.FAIL, urgent=True, failures=tuple(DrillFailure)
    )


@pytest.mark.parametrize("expected", [-1, True, "7", None])
def test_an_invalid_expected_schema_version_is_refused(expected: object) -> None:
    with pytest.raises(ValueError, match="expected_schema_version"):
        daily_snapshot_check(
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


# ---------------------------------------------------------------------------------------------
# (7) snapshot files: names, the COMPLETE marker and the directory census
# ---------------------------------------------------------------------------------------------

_MAX_MS: Final = 253_402_300_799_999
_SIZE: Final = 4096
_ABSENT: Final = "absent"
# Distinct SHA-256 hex digests by index; a digest is DATA here, no file is read.
_H: Final = tuple(f"{index:064x}" for index in range(16))
_GOLDEN_NAME: Final = "core-daily-20261112T003000.123Z.db"
_GOLDEN_DIGEST: Final = "0123456789abcdef" * 4
_GOLDEN_FIELDS: Final = MappingProxyType(
    {
        "created_utc_ms": 1_794_443_400_123,
        "format": "trader-snapshot-complete-v2",
        "kind": "DAILY",
        "name": _GOLDEN_NAME,
        "quick_check": "OK",
        "daily_check": {
            "integrity_check": "OK",
            "schema_version": 7,
            "expected_schema_version": 7,
            "row_counts": {"orders": 2},
        },
        "sha256": _GOLDEN_DIGEST,
        "size_bytes": 4096,
    }
)
_GOLDEN_MARKER: Final = (
    b'{"created_utc_ms":1794443400123,"daily_check":{"expected_schema_version":7,'
    b'"integrity_check":"OK","row_counts":{"orders":2},"schema_version":7},'
    b'"format":"trader-snapshot-complete-v2","kind":"DAILY",'
    b'"name":"core-daily-20261112T003000.123Z.db","quick_check":"OK","sha256":'
    b'"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","size_bytes":4096}'
)
_GOLDEN_PATH: Final = f"snapshot/daily/{_GOLDEN_NAME}"
_MARKET_DAILY: Final = "market-daily-20261112T003000.123Z.db"
_FILE: Final = ListedFile(_SIZE, _GOLDEN_DIGEST)
# Read-only copy of the FN32 entry grammar of claude/p20-lane src/trader_domain/restore_plan.py
# (its _SEGMENT, PATH_MAX_LENGTH and the daily prefix); that module is never imported here.
_RESTORE_SEGMENT: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_RESTORE_PATH_MAX: Final = 255
_RESTORE_DAILY_PREFIX: Final = ("snapshot", "daily")


def _t(index: int) -> int:
    """The start of the ``index``-th hour of 2026-11-12 UTC."""
    return _DAY0 + index * _HOUR


def _complete_row(name: str, kind: SnapshotKind, created: int) -> Snapshot:
    return Snapshot(name, kind, created, _SIZE, complete=True, quick_check_ok=True)


def _name(ns: Namespace, kind: str, index: int) -> str:
    return str(ns["snapshot_name"](ns["SnapshotKind"](kind), _t(index)))


def _daily_check(ns: Namespace, kind: str = "DAILY") -> Any:
    if kind != "DAILY":
        return None
    return ns["DailySnapshotCheck"](ns["CheckStatus"].OK, 7, 7, {"orders": 2})


def _marker(
    ns: Namespace, kind: str, index: int, *, size: int = _SIZE, digest: str | None = None
) -> bytes:
    """The encoded COMPLETE marker of the ``kind`` snapshot taken at ``_t(index)``."""
    snapshot_kind = ns["SnapshotKind"](kind)
    created = _t(index)
    marker = ns["SnapshotMarker"](
        ns["snapshot_name"](snapshot_kind, created),
        snapshot_kind,
        created,
        size,
        _H[index] if digest is None else digest,
        ns["CheckStatus"].OK,
        _daily_check(ns, kind),
    )
    return bytes(ns["encode_marker"](marker))


def _directory(
    ns: Namespace, files: Mapping[str, tuple[int, str]], markers: Mapping[str, bytes]
) -> Any:
    listed = {name: ns["ListedFile"](size, digest) for name, (size, digest) in files.items()}
    return ns["DirectoryListing"](listed, dict(markers))


def _render(ns: Namespace, census: Any) -> dict[str, str]:
    """Every path the census accounts for, with its class; a refused marker HOLDs its file."""
    directories = ns["KIND_DIRECTORIES"]
    rows: dict[str, str] = {}
    for row in census.complete:
        path = f"snapshot/{directories[row.kind]}/{row.snapshot_id}"
        rows[path] = "COMPLETE"
        rows[f"{path}.complete"] = "COMPLETE"
    rows.update(dict.fromkeys(census.incomplete, "INCOMPLETE"))
    for refusal in census.refused:
        rows[refusal.marker_path] = refusal.code.value
        if refusal.snapshot_path is not None:
            rows[refusal.snapshot_path] = "HELD"
    rows.update(dict.fromkeys(census.foreign, "FOREIGN"))
    return rows


def _compare(expected: Mapping[str, str], actual: Mapping[str, str]) -> list[str]:
    return [
        f"{path}: {actual.get(path, _ABSENT)}"
        for path in sorted(expected.keys() | actual.keys())
        if actual.get(path, _ABSENT) != expected.get(path, _ABSENT)
    ]


def test_snapshot_names_directories_and_the_marker_are_pinned() -> None:
    assert SNAPSHOT_ROOT == "snapshot"
    assert {kind.value: directory for kind, directory in KIND_DIRECTORIES.items()} == {
        "RECENT_6H": "recent_6h",
        "DAILY": "daily",
        "WEEKLY": "weekly",
        "PRE_ACTIVATION": "pre_activation",
    }
    assert list(KIND_DIRECTORIES) == list(SnapshotKind)
    assert MARKER_SUFFIX == ".complete"
    assert MARKER_FORMAT == "trader-snapshot-complete-v2"
    assert MARKER_MAX_BYTES == 65_536
    assert SNAPSHOT_NAME_MAX == 128
    assert _NOW_123 == 1_794_443_400_123
    assert snapshot_name(SnapshotKind.DAILY, _NOW_123) == _GOLDEN_NAME
    assert marker_name(_GOLDEN_NAME) == "core-daily-20261112T003000.123Z.db.complete"
    assert snapshot_path(SnapshotKind.DAILY, _NOW_123) == _GOLDEN_PATH
    assert [snapshot_name(kind, 0) for kind in SnapshotKind] == [
        "core-recent_6h-19700101T000000.000Z.db",
        "core-daily-19700101T000000.000Z.db",
        "core-weekly-19700101T000000.000Z.db",
        "core-pre_activation-19700101T000000.000Z.db",
    ]
    last = snapshot_name(SnapshotKind.PRE_ACTIVATION, _MAX_MS)
    assert last == "core-pre_activation-99991231T235959.999Z.db"


@pytest.mark.parametrize("created", [0, _NOW_123, _MAX_MS])
def test_names_reuse_the_market_corrupt_utc_format(created: int) -> None:
    stamp = market_corrupt_name(created).removeprefix("market.db.corrupt-")
    assert MARKET_CORRUPT_NAME.fullmatch(f"market.db.corrupt-{stamp}") is not None
    for kind in SnapshotKind:
        assert snapshot_name(kind, created) == f"core-{KIND_DIRECTORIES[kind]}-{stamp}.db"


def test_only_core_db_is_snapshotted() -> None:
    assert SNAPSHOT_DATABASE is StoreDatabase.CORE
    assert SNAPSHOT_DATABASE.value == CORE_DB_FILENAME == "core.db"
    core_stem = CORE_DB_FILENAME.removesuffix(".db")
    market_stem = MARKET_DB_FILENAME.removesuffix(".db")
    for kind in SnapshotKind:
        name = snapshot_name(kind, _NOW_123)
        assert name.startswith(f"{core_stem}-")
        assert name.endswith(".db")
        assert not name.startswith(f"{market_stem}-")
    with pytest.raises(SnapshotNameError, match="not a snapshot file name"):
        parse_snapshot_name(_MARKET_DAILY, kind=SnapshotKind.DAILY)


_NAME_REFUSALS: Final = (
    ("leap second", "DAILY", "core-daily-20261231T235960.000Z.db"),
    ("non-ASCII digit", "DAILY", "core-daily-20261112T00300\u0663.123Z.db"),
    ("wrong kind directory", "WEEKLY", _GOLDEN_NAME),
    ("over-long", "DAILY", _GOLDEN_NAME + "0" * SNAPSHOT_NAME_MAX),
    ("February 30", "DAILY", "core-daily-20260230T000000.000Z.db"),
    ("hour 24", "DAILY", "core-daily-20261112T240000.000Z.db"),
    ("before 1970", "DAILY", "core-daily-19691231T235959.999Z.db"),
    ("year 0", "DAILY", "core-daily-00001112T003000.123Z.db"),
    ("full-width digit", "DAILY", "core-daily-2026111\uff12T003000.123Z.db"),
    ("lower-case z", "DAILY", "core-daily-20261112T003000.123z.db"),
    ("no milliseconds", "DAILY", "core-daily-20261112T003000Z.db"),
    ("upper-case kind", "DAILY", "core-DAILY-20261112T003000.123Z.db"),
    ("market database", "DAILY", _MARKET_DAILY),
    ("temporary suffix", "DAILY", f"{_GOLDEN_NAME}.tmp"),
    ("marker name", "DAILY", f"{_GOLDEN_NAME}.complete"),
    ("trailing newline", "DAILY", f"{_GOLDEN_NAME}\n"),
)


def _name_outcome(ns: Namespace, kind: str, name: str) -> str:
    try:
        created = ns["parse_snapshot_name"](name, kind=ns["SnapshotKind"](kind))
    except ns["SnapshotNameError"]:
        return "refused"
    return f"accepted {created}"


def _check_snapshot_names(ns: Namespace) -> list[str]:
    """Every kind round-trips at the first, a current and the last instant; a name that is not
    exactly a snapshot name of the asked kind is refused."""
    faults: list[str] = []
    for kind in ns["SnapshotKind"]:
        for created in (0, _NOW_123, _MAX_MS):
            outcome = _name_outcome(ns, kind.value, ns["snapshot_name"](kind, created))
            if outcome != f"accepted {created}":
                faults.append(f"{kind.value} at {created}: {outcome}")
    faults.extend(
        f"{label}: accepted"
        for label, kind_value, name in _NAME_REFUSALS
        if _name_outcome(ns, kind_value, name) != "refused"
    )
    return faults


def test_snapshot_names_round_trip_and_refuse_every_other_name() -> None:
    assert _check_snapshot_names(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "new", "fault"),
    [
        ("if named is not kind:", "if False:", "wrong kind directory: accepted"),
        ("(?P<second>[0-9]{2})", r"(?P<second>\d{2})", "non-ASCII digit: accepted"),
        ('int(match["second"])', 'min(int(match["second"]), 59)', "leap second: accepted"),
    ],
    ids=["wrong-kind-directory", "non-ascii-digit", "leap-second"],
)
def test_snapshot_name_control_is_red_on_each_mutant(old: str, new: str, fault: str) -> None:
    assert fault in _check_snapshot_names(_mutant(old, new))


@pytest.mark.parametrize(
    ("name", "kind", "cause"),
    [
        ("core-daily-20261231T235960.000Z.db", SnapshotKind.DAILY, "not a UTC instant"),
        ("core-daily-20261112T00300\u0663.123Z.db", SnapshotKind.DAILY, "not a snapshot file"),
        (_GOLDEN_NAME, SnapshotKind.WEEKLY, "another kind"),
        (_GOLDEN_NAME + "0" * SNAPSHOT_NAME_MAX, SnapshotKind.DAILY, "over-long"),
        ("core-daily-19691231T235959.999Z.db", SnapshotKind.DAILY, "before 1970"),
        ("core-daily-00001112T003000.123Z.db", SnapshotKind.DAILY, "not a UTC instant"),
    ],
    ids=[
        "leap-second",
        "non-ascii-digit",
        "wrong-kind-directory",
        "over-long",
        "before-1970",
        "year-0",
    ],
)
def test_each_name_refusal_names_its_cause(name: str, kind: SnapshotKind, cause: str) -> None:
    with pytest.raises(SnapshotNameError, match=cause):
        parse_snapshot_name(name, kind=kind)


def test_names_need_a_native_kind_and_native_text() -> None:
    with pytest.raises(TypeError, match="native snapshot kind"):
        snapshot_name("DAILY", 0)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="native snapshot kind"):
        parse_snapshot_name(_GOLDEN_NAME, kind="DAILY")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="native text"):
        parse_snapshot_name(_GOLDEN_NAME.encode("ascii"), kind=SnapshotKind.DAILY)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="native text"):
        marker_name(None)  # type: ignore[arg-type]
    with pytest.raises(SnapshotNameError, match="not a snapshot file name"):
        marker_name("notes.txt")


@pytest.mark.parametrize("created", [-1, True, _MAX_MS + 1, 1.0, "0"])
def test_names_refuse_an_invalid_created_time(created: object) -> None:
    with pytest.raises(ValueError, match="native integer UTC millisecond"):
        snapshot_name(SnapshotKind.DAILY, created)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="native integer UTC millisecond"):
        snapshot_path(SnapshotKind.DAILY, created)  # type: ignore[arg-type]


@pytest.mark.parametrize("created", [0, _NOW_123, _MAX_MS])
def test_the_daily_path_is_the_fn32_restore_entry(created: int) -> None:
    path = snapshot_path(SnapshotKind.DAILY, created)
    parts = tuple(path.split("/"))
    assert parts == (*_RESTORE_DAILY_PREFIX, snapshot_name(SnapshotKind.DAILY, created))
    assert all(_RESTORE_SEGMENT.fullmatch(part) is not None for part in parts)
    assert len(path) <= _RESTORE_PATH_MAX


@pytest.mark.parametrize("kind", list(SnapshotKind))
def test_every_kind_path_fits_the_restore_segment_grammar(kind: SnapshotKind) -> None:
    for created in (0, _MAX_MS):
        path = snapshot_path(kind, created)
        assert len(snapshot_name(kind, created)) <= SNAPSHOT_NAME_MAX
        for text in (path, path + MARKER_SUFFIX):
            assert all(_RESTORE_SEGMENT.fullmatch(part) is not None for part in text.split("/"))
            assert len(text) <= _RESTORE_PATH_MAX


def test_the_name_is_the_snapshot_id_and_unique_across_kinds() -> None:
    """RECENT_6H and DAILY are both due at 00:30 with none yet: taken in one millisecond, their
    names (the snapshot ids) still differ, so retention_plan keeps both."""
    assert snapshot_due([], now_utc_ms=_SLOT) == (SnapshotKind.RECENT_6H, SnapshotKind.DAILY)
    rows = [_complete_row(snapshot_name(kind, _SLOT), kind, _SLOT) for kind in SnapshotKind]
    assert len({row.snapshot_id for row in rows}) == len(SnapshotKind)
    assert set(retention_plan(rows).keep) == set(rows)


# --- the COMPLETE marker codec ---------------------------------------------------------------


def _marker_variants(data: bytes) -> list[tuple[str, bytes]]:
    """Every cut of the canonical marker ``data`` and every non-canonical or invalid marker."""
    fields: dict[str, Any] = dict(_GOLDEN_FIELDS)

    def changed(**changes: object) -> bytes:
        return canonical_bytes(fields | changes)

    without_check = {key: value for key, value in fields.items() if key != "quick_check"}
    variants = [(f"cut at {cut} bytes", data[:cut]) for cut in range(len(data))]
    variants += [
        ("trailing newline", data + b"\n"),
        ("spaced", json.dumps(fields, sort_keys=True).encode("ascii")),
        (
            "unsorted keys",
            json.dumps(dict(reversed(fields.items())), separators=(",", ":")).encode("ascii"),
        ),
        ("byte order mark", b"\xef\xbb\xbf" + data),
        ("not UTF-8", b"\xff" + data),
        ("not an object", b"[]"),
        ("duplicate key", data[:-1] + b',"size_bytes":4096}'),
        ("missing quick_check", canonical_bytes(without_check)),
        ("extra key", changed(extra=1)),
        ("another format", changed(format="trader-snapshot-complete-v1")),
        ("quick_check FAILED", changed(quick_check="FAILED")),
        ("quick_check UNKNOWN", changed(quick_check="UNKNOWN")),
        ("daily check absent", changed(daily_check=None)),
        (
            "daily integrity failed",
            changed(daily_check=fields["daily_check"] | {"integrity_check": "FAILED"}),
        ),
        (
            "daily schema mismatch",
            changed(daily_check=fields["daily_check"] | {"schema_version": 6}),
        ),
        (
            "daily count absent",
            changed(daily_check=fields["daily_check"] | {"row_counts": {}}),
        ),
        ("kind of another name", changed(kind="WEEKLY")),
        ("unknown kind", changed(kind="MONTHLY")),
        ("created of another time", changed(created_utc_ms=_NOW_123 + 1)),
        ("created as text", changed(created_utc_ms=str(_NOW_123))),
        ("created as a boolean", changed(created_utc_ms=True)),
        ("size zero", changed(size_bytes=0)),
        ("size as a fraction", data.replace(b'"size_bytes":4096', b'"size_bytes":4096.0')),
        ("upper-case digest", changed(sha256=_GOLDEN_DIGEST.upper())),
        ("short digest", changed(sha256=_GOLDEN_DIGEST[:-1])),
        ("name of no snapshot", changed(name="core.db")),
        ("over-long", b" " * (MARKER_MAX_BYTES + 1)),
    ]
    return variants


def _marker_outcome(ns: Namespace, data: bytes) -> str:
    try:
        ns["decode_marker"](data)
    except ns["SnapshotMarkerError"]:
        return "refused"
    return "accepted"


def _check_marker_codec(ns: Namespace) -> list[str]:
    """The marker encodes to the pinned canonical bytes and decodes back; every cut,
    non-canonical or invalid variant of those bytes is refused."""
    kind = ns["SnapshotKind"]("DAILY")
    marker = ns["SnapshotMarker"](
        _GOLDEN_NAME, kind, _NOW_123, _SIZE, _GOLDEN_DIGEST, ns["CheckStatus"].OK, _daily_check(ns)
    )
    data = ns["encode_marker"](marker)
    faults: list[str] = []
    if data != _GOLDEN_MARKER:
        faults.append(f"encoded {data!r}")
    if _marker_outcome(ns, data) != "accepted" or ns["decode_marker"](data) != marker:
        faults.append("the canonical marker does not round-trip")
    faults.extend(
        f"{label}: accepted"
        for label, variant in _marker_variants(_GOLDEN_MARKER)
        if _marker_outcome(ns, variant) != "refused"
    )
    return faults


def test_the_marker_codec_is_strict_and_canonical() -> None:
    assert _check_marker_codec(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "new", "fault"),
    [
        ("if encode_marker(marker) != data:", "if False:", "trailing newline: accepted"),
        (
            "if self.quick_check is not CheckStatus.OK:",
            "if False:",
            "quick_check FAILED: accepted",
        ),
    ],
    ids=["canonical-bytes-unchecked", "quick-check-unchecked"],
)
def test_marker_codec_control_is_red_on_each_mutant(old: str, new: str, fault: str) -> None:
    assert fault in _check_marker_codec(_mutant(old, new))


def test_the_marker_has_one_pinned_canonical_form() -> None:
    marker = SnapshotMarker(
        _GOLDEN_NAME,
        SnapshotKind.DAILY,
        _NOW_123,
        _SIZE,
        _GOLDEN_DIGEST,
        CheckStatus.OK,
        _daily_check(_ORIGINAL),
    )
    assert encode_marker(marker) == _GOLDEN_MARKER
    assert canonical_bytes(dict(_GOLDEN_FIELDS)) == _GOLDEN_MARKER
    assert decode_marker(_GOLDEN_MARKER) == marker
    assert len(_GOLDEN_MARKER) < MARKER_MAX_BYTES


def test_the_daily_check_copies_its_observed_table_counts() -> None:
    counts = {"orders": 2}
    check = DailySnapshotCheck(CheckStatus.OK, 7, 7, counts)
    counts.clear()
    assert dict(check.row_counts) == {"orders": 2}
    with pytest.raises(TypeError):
        check.row_counts["orders"] = 0  # type: ignore[index]


@pytest.mark.parametrize("kind", [kind for kind in SnapshotKind if kind is not SnapshotKind.DAILY])
def test_nondaily_markers_do_not_claim_a_full_daily_check(kind: SnapshotKind) -> None:
    name = snapshot_name(kind, _NOW_123)
    marker = SnapshotMarker(name, kind, _NOW_123, _SIZE, _GOLDEN_DIGEST, CheckStatus.OK)
    assert decode_marker(encode_marker(marker)) == marker
    with pytest.raises(ValueError, match="daily only"):
        replace(marker, daily_check=_daily_check(_ORIGINAL))


def test_daily_marker_without_a_full_check_is_refused() -> None:
    with pytest.raises(ValueError, match="passed integrity, schema and row-count"):
        SnapshotMarker(
            _GOLDEN_NAME, SnapshotKind.DAILY, _NOW_123, _SIZE, _GOLDEN_DIGEST, CheckStatus.OK
        )


@pytest.mark.parametrize(
    ("data", "cause"),
    [
        (_GOLDEN_MARKER[:-1], "not strict JSON"),
        (_GOLDEN_MARKER + b"\n", "not canonical"),
        (b"[]", "closed keys"),
        (_GOLDEN_MARKER.replace(b"complete-v2", b"complete-v1"), "unknown marker format"),
        (_GOLDEN_MARKER.replace(b'"OK"', b'"FAILED"'), "invalid marker fields"),
        (b" " * (MARKER_MAX_BYTES + 1), "over-long marker"),
    ],
    ids=["cut", "trailing-newline", "not-an-object", "format", "quick-check-failed", "over-long"],
)
def test_each_marker_refusal_names_its_cause(data: bytes, cause: str) -> None:
    with pytest.raises(SnapshotMarkerError, match=cause):
        decode_marker(data)


def test_encode_needs_a_marker() -> None:
    with pytest.raises(TypeError, match="SnapshotMarker is required"):
        encode_marker(dict(_GOLDEN_FIELDS))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "data",
    [_GOLDEN_MARKER.decode("ascii"), bytearray(_GOLDEN_MARKER), memoryview(_GOLDEN_MARKER), None],
)
def test_decode_needs_native_bytes(data: object) -> None:
    with pytest.raises(TypeError, match="native bytes"):
        decode_marker(data)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("name", "core-daily-20261112T003000.124Z.db", ValueError),
        ("name", "core-weekly-20261112T003000.123Z.db", ValueError),
        ("name", None, TypeError),
        ("kind", "DAILY", TypeError),
        ("created_utc_ms", _NOW_123 + 1, ValueError),
        ("created_utc_ms", True, ValueError),
        ("size_bytes", 0, ValueError),
        ("size_bytes", True, ValueError),
        ("sha256", _GOLDEN_DIGEST.upper(), ValueError),
        ("sha256", _GOLDEN_DIGEST[:-1], ValueError),
        ("sha256", None, ValueError),
        ("quick_check", CheckStatus.FAILED, ValueError),
        ("quick_check", CheckStatus.UNKNOWN, ValueError),
        ("quick_check", "OK", ValueError),
    ],
)
def test_invalid_marker_fields_are_refused(
    field: str, value: object, error: type[Exception]
) -> None:
    valid = SnapshotMarker(
        _GOLDEN_NAME,
        SnapshotKind.DAILY,
        _NOW_123,
        _SIZE,
        _GOLDEN_DIGEST,
        CheckStatus.OK,
        _daily_check(_ORIGINAL),
    )
    with pytest.raises(error):
        replace(valid, **{field: value})  # type: ignore[arg-type]


# --- the directory census --------------------------------------------------------------------


def _check_census(ns: Namespace) -> list[str]:
    """The census truth table on one listing: COMPLETE only with a marker binding the name,
    kind, size and digest; a file without a marker INCOMPLETE; a cut, mismatched or orphan
    marker refused, holding its file; every other name, a snapshot name of another kind and an
    unknown directory FOREIGN. Every listed path is in exactly one class."""
    day = {index: _name(ns, "DAILY", index) for index in range(1, 8)}
    week = {index: _name(ns, "WEEKLY", index) for index in (8, 9, 11)}
    daily_files = {name: (_SIZE, _H[index]) for index, name in day.items() if index != 7}
    daily_files |= {
        "notes.txt": (5, _H[0]),
        week[8]: (_SIZE, _H[8]),
        week[9]: (_SIZE, _H[9]),
        _MARKET_DAILY: (_SIZE, _H[10]),
    }
    daily_markers = {
        day[1] + ".complete": _marker(ns, "DAILY", 1),
        day[3] + ".complete": _marker(ns, "DAILY", 3, digest=_H[13]),
        day[4] + ".complete": _marker(ns, "DAILY", 4, size=_SIZE - 1),
        day[5] + ".complete": _marker(ns, "WEEKLY", 5),
        day[6] + ".complete": _marker(ns, "DAILY", 6)[:-1],
        day[7] + ".complete": _marker(ns, "DAILY", 7),
        week[8] + ".complete": _marker(ns, "WEEKLY", 8),
    }
    weekly_markers = {week[11] + ".complete": _marker(ns, "WEEKLY", 11)}
    listing = {
        "daily": _directory(ns, daily_files, daily_markers),
        "weekly": _directory(ns, {week[11]: (_SIZE, _H[11])}, weekly_markers),
        "monthly": _directory(ns, {"core-monthly.db": (_SIZE, _H[12])}, {}),
    }
    expected = {f"snapshot/daily/{day[index]}": "HELD" for index in (3, 4, 5, 6)}
    expected |= {
        f"snapshot/daily/{day[1]}": "COMPLETE",
        f"snapshot/daily/{day[1]}.complete": "COMPLETE",
        f"snapshot/daily/{day[2]}": "INCOMPLETE",
        f"snapshot/daily/{day[3]}.complete": "MARKER_MISMATCH",
        f"snapshot/daily/{day[4]}.complete": "MARKER_MISMATCH",
        f"snapshot/daily/{day[5]}.complete": "MARKER_MISMATCH",
        f"snapshot/daily/{day[6]}.complete": "MARKER_INVALID",
        f"snapshot/daily/{day[7]}.complete": "MARKER_ORPHAN",
        "snapshot/daily/notes.txt": "FOREIGN",
        f"snapshot/daily/{week[8]}": "FOREIGN",
        f"snapshot/daily/{week[8]}.complete": "FOREIGN",
        f"snapshot/daily/{week[9]}": "FOREIGN",
        f"snapshot/daily/{_MARKET_DAILY}": "FOREIGN",
        f"snapshot/weekly/{week[11]}": "COMPLETE",
        f"snapshot/weekly/{week[11]}.complete": "COMPLETE",
        "snapshot/monthly/": "FOREIGN",
    }
    return _compare(expected, _render(ns, ns["snapshot_census"](listing)))


def test_the_census_truth_table() -> None:
    assert _check_census(_ORIGINAL) == []


@pytest.mark.parametrize(
    ("old", "new", "fault"),
    [
        (
            "expected = (name, kind, facts.size_bytes, facts.sha256)",
            "expected = (name, kind, facts.size_bytes, marker.sha256)",
            "snapshot/daily/core-daily-20261112T030000.000Z.db: COMPLETE",
        ),
        (
            "return _FileVerdict.INCOMPLETE",
            "return _FileVerdict.COMPLETE",
            "snapshot/daily/core-daily-20261112T020000.000Z.db: COMPLETE",
        ),
        (
            "tally.foreign.append(path)",
            "tally.incomplete.append(path)",
            "snapshot/daily/notes.txt: INCOMPLETE",
        ),
        (
            "if named is not kind:",
            "if False:",
            "snapshot/daily/core-weekly-20261112T090000.000Z.db: INCOMPLETE",
        ),
    ],
    ids=[
        "marker-digest-unchecked",
        "db-without-marker-counted",
        "foreign-name-deleted",
        "wrong-kind-directory-accepted",
    ],
)
def test_census_control_is_red_on_each_mutant(old: str, new: str, fault: str) -> None:
    assert fault in _check_census(_mutant(old, new))


def _check_kill_prefixes(ns: Namespace) -> list[str]:
    """kill -9 at every durable prefix of one attempt is never COMPLETE: the copy without its
    marker is INCOMPLETE (deletable) and every cut of the marker bytes is MARKER_INVALID, its
    file held; only the whole marker completes the snapshot."""
    name = _name(ns, "DAILY", 1)
    marker = _marker(ns, "DAILY", 1)
    stages: list[tuple[str, dict[str, bytes], str]] = [("copy without marker", {}, "INCOMPLETE")]
    stages += [
        (f"marker cut at {cut} bytes", {f"{name}.complete": marker[:cut]}, "HELD")
        for cut in range(len(marker))
    ]
    stages.append(("whole marker", {f"{name}.complete": marker}, "COMPLETE"))
    faults: list[str] = []
    for label, markers, expected in stages:
        census = ns["snapshot_census"]({"daily": _directory(ns, {name: (_SIZE, _H[1])}, markers)})
        state = _render(ns, census).get(f"snapshot/daily/{name}", _ABSENT)
        if state != expected:
            faults.append(f"{label}: {state}")
    return faults


def test_a_kill_at_any_prefix_is_never_complete() -> None:
    assert _check_kill_prefixes(_ORIGINAL) == []


def test_kill_prefix_control_is_red_when_a_file_without_marker_counts() -> None:
    mutant = _mutant("return _FileVerdict.INCOMPLETE", "return _FileVerdict.COMPLETE")
    assert "copy without marker: COMPLETE" in _check_kill_prefixes(mutant)


def _check_prune_order(ns: Namespace) -> list[str]:
    """A prune deletes the marker first: a kill -9 between the two deletions leaves a file
    without a marker (INCOMPLETE, deletable), never an orphan marker."""
    kind = ns["SnapshotKind"]("DAILY")
    name = _name(ns, "DAILY", 1)
    row = ns["Snapshot"](name, kind, _t(1), _SIZE, complete=True, quick_check_ok=True)
    file_path = f"snapshot/daily/{name}"
    marker_path = f"{file_path}.complete"
    order = tuple(ns["prune_paths"](row))
    faults: list[str] = []
    if sorted(order) != [file_path, marker_path]:
        faults.append(f"paths {order}")
    for deleted, expected in enumerate(("COMPLETE", "INCOMPLETE", "nothing")):
        gone = set(order[:deleted])
        files = {} if file_path in gone else {name: (_SIZE, _H[1])}
        markers = {} if marker_path in gone else {f"{name}.complete": _marker(ns, "DAILY", 1)}
        census = ns["snapshot_census"]({"daily": _directory(ns, files, markers)})
        states = "+".join(sorted(set(_render(ns, census).values()))) or "nothing"
        if states != expected:
            faults.append(f"after {deleted} deletions: {states}")
    return faults


def test_a_prune_deletes_the_marker_first() -> None:
    assert _check_prune_order(_ORIGINAL) == []
    row = _complete_row(_GOLDEN_NAME, SnapshotKind.DAILY, _NOW_123)
    assert prune_paths(row) == (f"{_GOLDEN_PATH}.complete", _GOLDEN_PATH)


def test_prune_order_control_is_red_when_the_file_goes_first() -> None:
    mutant = _mutant(
        "return file_path + MARKER_SUFFIX, file_path",
        "return file_path, file_path + MARKER_SUFFIX",
    )
    assert "after 1 deletions: MARKER_ORPHAN" in _check_prune_order(mutant)


def test_prune_paths_need_a_snapshot_named_by_the_grammar() -> None:
    with pytest.raises(TypeError, match="Snapshot is required"):
        prune_paths(_attempt(*_ORDER))  # type: ignore[arg-type]
    with pytest.raises(SnapshotNameError, match="not a snapshot file name"):
        prune_paths(snapshot("snap-1"))
    with pytest.raises(SnapshotNameError, match="another kind"):
        prune_paths(_complete_row(_GOLDEN_NAME, SnapshotKind.WEEKLY, _NOW_123))
    with pytest.raises(ValueError, match="does not name its created time"):
        prune_paths(_complete_row(_GOLDEN_NAME, SnapshotKind.DAILY, _NOW_123 + 1))


def test_the_census_feeds_retention_and_lets_only_safe_paths_go() -> None:
    """census -> retention_plan -> prune_paths: the deletions are the pruned snapshots (marker
    first) and the killed copies; foreign names, refused markers and the newest of every kind
    stay, and the census rows answer snapshot_due."""
    daily = [_SLOT + index * _DAY for index in range(16)]
    recent = [_DAY0 + index * 6 * _HOUR for index in range(5)]
    files: dict[str, dict[str, ListedFile]] = {"daily": {}, "recent_6h": {}}
    markers: dict[str, dict[str, bytes]] = {"daily": {}, "recent_6h": {}}
    for kind, times in ((SnapshotKind.DAILY, daily), (SnapshotKind.RECENT_6H, recent)):
        directory = KIND_DIRECTORIES[kind]
        for index, created in enumerate(times):
            name = snapshot_name(kind, created)
            files[directory][name] = ListedFile(_SIZE, _H[index])
            marker = SnapshotMarker(
                name,
                kind,
                created,
                _SIZE,
                _H[index],
                CheckStatus.OK,
                _daily_check(_ORIGINAL, kind.value),
            )
            markers[directory][marker_name(name)] = encode_marker(marker)
    files["daily"][snapshot_name(SnapshotKind.DAILY, _SLOT + 16 * _DAY)] = _FILE
    files["daily"]["notes.txt"] = ListedFile(5, _H[0])
    orphan = marker_name(snapshot_name(SnapshotKind.DAILY, _SLOT + 17 * _DAY))
    markers["daily"][orphan] = b"{}"
    census = snapshot_census({key: DirectoryListing(files[key], markers[key]) for key in files})
    killed = snapshot_path(SnapshotKind.DAILY, _SLOT + 16 * _DAY)
    assert census.incomplete == (killed,)
    assert census.foreign == ("snapshot/daily/notes.txt",)
    orphan_row = CensusRefusalRow(f"snapshot/daily/{orphan}", None, CensusRefusal.MARKER_ORPHAN)
    assert census.refused == (orphan_row,)
    plan = retention_plan(census.complete)
    assert len(plan.keep) == 18  # documented 14 DAILY plus 4 RECENT_6H
    kept = {row.snapshot_id for row in plan.keep}
    assert snapshot_name(SnapshotKind.DAILY, daily[-1]) in kept
    assert snapshot_name(SnapshotKind.RECENT_6H, recent[-1]) in kept
    pruned = [
        snapshot_path(SnapshotKind.RECENT_6H, recent[0]),
        snapshot_path(SnapshotKind.DAILY, daily[0]),
        snapshot_path(SnapshotKind.DAILY, daily[1]),
    ]
    deletions = [path for row in plan.prune for path in prune_paths(row)]
    assert [*deletions, *census.incomplete] == [
        *(path for file_path in pruned for path in (f"{file_path}.complete", file_path)),
        killed,
    ]
    assert snapshot_due(census.complete, now_utc_ms=daily[-1] + _HOUR) == (SnapshotKind.RECENT_6H,)


def test_the_golden_marker_completes_its_file() -> None:
    listing = DirectoryListing({_GOLDEN_NAME: _FILE}, {marker_name(_GOLDEN_NAME): _GOLDEN_MARKER})
    row = _complete_row(_GOLDEN_NAME, SnapshotKind.DAILY, _NOW_123)
    assert snapshot_census({"daily": listing}) == SnapshotCensus((row,), (), (), ())


def test_an_empty_listing_is_an_empty_census() -> None:
    empty = SnapshotCensus((), (), (), ())
    assert snapshot_census({}) == empty
    assert snapshot_census({"daily": DirectoryListing({}, {})}) == empty


@pytest.mark.parametrize("size", [0, 1, _SIZE])
def test_a_killed_copy_of_any_size_is_incomplete(size: int) -> None:
    listing = DirectoryListing({_GOLDEN_NAME: ListedFile(size, _GOLDEN_DIGEST)}, {})
    assert snapshot_census({"daily": listing}) == SnapshotCensus((), (_GOLDEN_PATH,), (), ())


def test_an_unknown_directory_is_foreign_and_never_inspected() -> None:
    census = snapshot_census({"DAILY": None, "daily.old": None})
    assert census == SnapshotCensus((), (), (), ("snapshot/DAILY/", "snapshot/daily.old/"))


def _check_foreign_metadata(ns: Namespace) -> list[str]:
    """Foreign names and unknown folders require neither a read nor an invented digest."""
    listing = ns["DirectoryListing"]({}, {}, ("protected-bootstrap.blob", "nested-folder"))
    census = ns["snapshot_census"](
        {"daily": listing, "unknown-folder": None}, foreign_root=("bootstrap.blob",)
    )
    expected = (
        "snapshot/bootstrap.blob",
        "snapshot/daily/nested-folder",
        "snapshot/daily/protected-bootstrap.blob",
        "snapshot/unknown-folder/",
    )
    faults = [] if census.foreign == expected else ["foreign metadata lost"]
    if census.complete or census.incomplete or census.refused:
        faults.append("foreign metadata became an owned-content or delete row")
    return faults


def test_foreign_names_and_unknown_folders_are_metadata_only_and_never_deletable() -> None:
    assert _check_foreign_metadata(_ORIGINAL) == []


def test_losing_foreign_metadata_turns_the_control_red() -> None:
    mutant = _mutant(
        "tally.foreign.extend(_entry_path(directory, name) for name in entries.foreign)",
        "tally.foreign.extend(())",
    )
    assert _check_foreign_metadata(mutant) == ["foreign metadata lost"]


@pytest.mark.parametrize("name", ["protected-bootstrap.blob", "bootstrap.complete", "notes.txt"])
def test_entry_names_are_classified_before_content_is_requested(name: str) -> None:
    assert classify_snapshot_entry(name, kind=SnapshotKind.DAILY) is SnapshotEntryKind.FOREIGN


def test_owned_name_classification_only_selects_the_content_observation_shape() -> None:
    assert (
        classify_snapshot_entry(_GOLDEN_NAME, kind=SnapshotKind.DAILY) is SnapshotEntryKind.SNAPSHOT
    )
    assert (
        classify_snapshot_entry(marker_name(_GOLDEN_NAME), kind=SnapshotKind.DAILY)
        is SnapshotEntryKind.MARKER
    )
    assert (
        classify_snapshot_entry(_GOLDEN_NAME, kind=SnapshotKind.RECENT_6H)
        is SnapshotEntryKind.FOREIGN
    )


def test_foreign_metadata_cannot_overlap_content_observations() -> None:
    with pytest.raises(ValueError, match="has no content row"):
        DirectoryListing({_GOLDEN_NAME: _FILE}, {}, (_GOLDEN_NAME,))


@pytest.mark.parametrize(
    ("listing", "error", "match"),
    [
        ([("daily", DirectoryListing({}, {}))], TypeError, "map directory names"),
        ({"daily": {}}, TypeError, "DirectoryListing"),
        ({"a/b": DirectoryListing({}, {})}, ValueError, "one directory entry name"),
        ({"": DirectoryListing({}, {})}, ValueError, "one directory entry name"),
        ({1: DirectoryListing({}, {})}, TypeError, "native text"),
    ],
)
def test_invalid_listings_are_refused(listing: object, error: type[Exception], match: str) -> None:
    with pytest.raises(error, match=match):
        snapshot_census(listing)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("files", "markers", "error", "match"),
    [
        ({f"{_GOLDEN_NAME}.complete": _FILE}, {}, ValueError, "not as a file"),
        ({}, {_GOLDEN_NAME: b""}, ValueError, "only a marker"),
        ({_GOLDEN_NAME: (_SIZE, _GOLDEN_DIGEST)}, {}, TypeError, "ListedFile"),
        ({}, {f"{_GOLDEN_NAME}.complete": bytearray()}, TypeError, "native bytes"),
        ({"a/b": _FILE}, {}, ValueError, "one directory entry name"),
        ({"..": _FILE}, {}, ValueError, "one directory entry name"),
        ({"a\x00b": _FILE}, {}, ValueError, "one directory entry name"),
        ({b"notes": _FILE}, {}, TypeError, "native text"),
        ([(_GOLDEN_NAME, _FILE)], {}, TypeError, "files must be a mapping"),
        ({}, [(f"{_GOLDEN_NAME}.complete", b"")], TypeError, "markers must be a mapping"),
    ],
)
def test_invalid_directory_listings_are_refused(
    files: object, markers: object, error: type[Exception], match: str
) -> None:
    with pytest.raises(error, match=match):
        DirectoryListing(files, markers)  # type: ignore[arg-type]


def test_a_directory_listing_is_a_read_only_copy() -> None:
    files = {_GOLDEN_NAME: _FILE}
    markers = {marker_name(_GOLDEN_NAME): _GOLDEN_MARKER}
    listing = DirectoryListing(files, markers)
    files.clear()
    markers.clear()
    assert dict(listing.files) == {_GOLDEN_NAME: _FILE}
    assert dict(listing.markers) == {marker_name(_GOLDEN_NAME): _GOLDEN_MARKER}
    with pytest.raises(TypeError):
        listing.files[_GOLDEN_NAME] = _FILE  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        listing.files = {}  # type: ignore[misc]


@pytest.mark.parametrize(
    ("size", "digest"),
    [
        (-1, _GOLDEN_DIGEST),
        (True, _GOLDEN_DIGEST),
        (1.0, _GOLDEN_DIGEST),
        (0, _GOLDEN_DIGEST.upper()),
        (0, f"{_GOLDEN_DIGEST}0"),
        (0, None),
    ],
)
def test_invalid_listed_files_are_refused(size: object, digest: object) -> None:
    assert ListedFile(0, _GOLDEN_DIGEST).size_bytes == 0
    with pytest.raises(ValueError, match=r"size_bytes|sha256"):
        ListedFile(size, digest)  # type: ignore[arg-type]


def test_refusal_rows_hold_exactly_their_own_file() -> None:
    marker_path = f"{_GOLDEN_PATH}.complete"
    assert CensusRefusalRow(marker_path, None, CensusRefusal.MARKER_ORPHAN).snapshot_path is None
    held = CensusRefusalRow(marker_path, _GOLDEN_PATH, CensusRefusal.MARKER_MISMATCH)
    assert held.snapshot_path == _GOLDEN_PATH
    assert [code.value for code in CensusRefusal] == [
        "MARKER_ORPHAN",
        "MARKER_INVALID",
        "MARKER_MISMATCH",
    ]


@pytest.mark.parametrize(
    ("marker_path", "held", "code", "error"),
    [
        (f"{_GOLDEN_PATH}.complete", _GOLDEN_PATH, CensusRefusal.MARKER_ORPHAN, ValueError),
        (f"{_GOLDEN_PATH}.complete", None, CensusRefusal.MARKER_MISMATCH, ValueError),
        (
            f"{_GOLDEN_PATH}.complete",
            "snapshot/daily/x.db",
            CensusRefusal.MARKER_INVALID,
            ValueError,
        ),
        (_GOLDEN_PATH, None, CensusRefusal.MARKER_ORPHAN, ValueError),
        (None, None, CensusRefusal.MARKER_ORPHAN, ValueError),
        (f"{_GOLDEN_PATH}.complete", None, "MARKER_ORPHAN", TypeError),
    ],
)
def test_invalid_refusal_rows_are_refused(
    marker_path: object, held: object, code: object, error: type[Exception]
) -> None:
    with pytest.raises(error):
        CensusRefusalRow(marker_path, held, code)  # type: ignore[arg-type]


def test_a_census_puts_every_path_in_exactly_one_class() -> None:
    held = CensusRefusalRow(f"{_GOLDEN_PATH}.complete", _GOLDEN_PATH, CensusRefusal.MARKER_INVALID)
    with pytest.raises(ValueError, match="exactly one census class"):
        SnapshotCensus((), (_GOLDEN_PATH,), (held,), ())
    with pytest.raises(ValueError, match="exactly one census class"):
        SnapshotCensus((), (), (), (_GOLDEN_PATH, _GOLDEN_PATH))
    row = _complete_row(_GOLDEN_NAME, SnapshotKind.DAILY, _NOW_123)
    with pytest.raises(ValueError, match="exactly one census class"):
        SnapshotCensus((row,), (_GOLDEN_PATH,), (), ())
    with pytest.raises(ValueError, match="exactly one census class"):
        SnapshotCensus((row,), (), (), (f"{_GOLDEN_PATH}.complete",))
    with pytest.raises(SnapshotNameError, match="not a snapshot file name"):
        SnapshotCensus((), ("snapshot/daily/notes.txt",), (), ())
    with pytest.raises(ValueError, match="duplicate snapshot id"):
        SnapshotCensus((row, row), (), (), ())
    with pytest.raises(TypeError, match="must be a tuple"):
        SnapshotCensus([row], (), (), ())  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="must be a Snapshot"):
        SnapshotCensus((_GOLDEN_PATH,), (), (), ())  # type: ignore[arg-type]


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
