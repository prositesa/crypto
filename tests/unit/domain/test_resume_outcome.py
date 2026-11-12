"""FN25 S12/S14 and C9 resume outcome composition; pure contracts, no runtime restart.

Each control runs ``compose_resume_outcome`` (or the closed outcome type) on concrete inputs and
compares the actual result with a literal expected table. A mutation test beside it rewrites the
original source with exact edits (each anchor asserted to match once), executes it in a fresh
namespace before any ``pytest.raises`` block and shows the same control RED. The controls take a
module namespace, so the original module and every mutant build their own markers, intents and
outcomes; states are compared by their value.
"""

import ast
import inspect
from collections.abc import Mapping
from dataclasses import fields, replace
from decimal import Decimal
from typing import Any, Final

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain import resume_outcome
from trader_domain.guard_wire import HumanResumeKind
from trader_domain.notify_model import (
    MONEY_FIELDS,
    SAFE_FIELDS,
    EventKind,
    Urgency,
    rule_for,
    sanitize_fields,
)
from trader_domain.outage_model import BootClass, OutageRecord, OutageWindow
from trader_domain.release_model import (
    GATE_ORDER,
    ReleaseFacts,
    ReleaseProgress,
    ResumePath,
    apply_gate,
    begin_activation,
    record_human_stop,
    resume_path,
)
from trader_domain.resume_model import ResumeBlock, ResumeFacts, evaluate_resume
from trader_domain.resume_outcome import (
    MAX_UTC_MS,
    RESTART_UNKNOWN,
    UPDATE_HOLD_HUMAN,
    NotifyIntent,
    OutageEvidence,
    ResumeOutcome,
    ResumeState,
    compose_resume_outcome,
    notify_intent,
    outage_identity,
)

type Namespace = Mapping[str, Any]

_ORIGINAL: Namespace = vars(resume_outcome)
_SOURCE = PROJECT_ROOT / "src" / "trader_domain" / "resume_outcome.py"

# One outage of 60 s; this process protected at +5 s and recovered at +9 s; evaluated at +10 s.
_START: Final = 1_700_000_000_000
_END: Final = 1_700_000_060_000
_PROTECTED: Final = 1_700_000_065_000
_RECOVERED: Final = 1_700_000_069_000
_NOW: Final = 1_700_000_070_000
_SIX_H: Final = 21_600_000
_MAX: Final = 9_223_372_036_854_775_807
_OUTAGE_ID: Final = "outage-1700000000000-1700000060000"
_RESUME_GUARD: Final = "LIVE_RESUMED needs a clean predicate and no WAIT or HUMAN path"
_WAITING_GUARD: Final = "WAITING_FOR_YOU needs a reason and is never the WAIT hold path"

_RECORD = OutageRecord(
    boot_class=BootClass.HOST_REBOOT,
    window=OutageWindow(start_ms=_START, end_ms=_END),
    protected_ms=_PROTECTED,
    recovered_ms=_RECOVERED,
)
_UNRECOVERED = OutageRecord(
    boot_class=BootClass.PROCESS_RESTART, window=OutageWindow(start_ms=_START, end_ms=_END)
)

_GOOD = ResumeFacts(
    reconciliation_clean=True,
    positions_verified=True,
    clock_usable=True,
    quick_check_ok=True,
    emergency_journal_merged=True,
    same_limit_set=True,
    same_account=True,
    same_key=True,
    human_trips=frozenset(),
    crashes_in_hour=0,
)
_ALLOWED = evaluate_resume(_GOOD)
_BLOCKED = evaluate_resume(
    replace(
        _GOOD,
        clock_usable=False,
        same_key=False,
        human_trips=frozenset({HumanResumeKind.LIQUIDATION, HumanResumeKind.STOP_LIVE}),
    )
)
_EVERY_BLOCK = evaluate_resume(
    ResumeFacts(
        reconciliation_clean=False,
        positions_verified=False,
        clock_usable=False,
        quick_check_ok=False,
        emergency_journal_merged=False,
        same_limit_set=False,
        same_account=False,
        same_key=False,
        human_trips=frozenset(HumanResumeKind),
        crashes_in_hour=11,
    )
)


def _release_facts(*, update_hold: bool, brain_release: bool) -> ReleaseFacts:
    return ReleaseFacts(
        live_authorized=True,
        update_hold=update_hold,
        brain_release=brain_release,
        brain_disarmed=brain_release,
        halt_active=False,
        human_stop_active=False,
        order_in_flight=False,
        positions_verified=True,
        snapshot_complete=True,
        disk_free_gib=10,
        selfcheck_passed=True,
    )


def _gate(
    progress: ReleaseProgress, *, passed: bool = True, schema: bool = True
) -> ReleaseProgress:
    gate = progress.next_gate
    assert gate is not None
    return apply_gate(
        progress, gate, passed=passed, previous_schema_supported=schema, crashes_in_10m=0
    )


def _gates(progress: ReleaseProgress, count: int) -> ReleaseProgress:
    for _ in range(count):
        progress = _gate(progress)
    return progress


_ACTIVATING = begin_activation(_release_facts(update_hold=True, brain_release=False))
_HEALTH_WAIT = _gates(_ACTIVATING, 3)
_ROLLING_BACK = _gate(_HEALTH_WAIT, passed=False)
_ACTIVE = _gates(_ACTIVATING, len(GATE_ORDER))
_ROLLED_BACK = _gates(_ROLLING_BACK, len(GATE_ORDER))
_HUMAN_STOPPED = record_human_stop(_ACTIVE)
_STUCK_SAFE = _gate(_ACTIVATING, passed=False, schema=False)
_BRAIN_ACTIVE = _gates(
    begin_activation(_release_facts(update_hold=False, brain_release=True)), len(GATE_ORDER)
)


def _mutant(*edits: tuple[str, str]) -> dict[str, Any]:
    """The original module source with exact edits applied in order, each anchor unique."""
    text = _SOURCE.read_text(encoding="utf-8")
    for old, new in edits:
        assert text.count(old) == 1, f"mutation anchor not unique: {old!r}"
        text = text.replace(old, new)
    namespace: dict[str, Any] = {"__name__": "mutant_resume_outcome"}
    exec(compile(text, str(_SOURCE), "exec"), namespace)  # noqa: S102
    return namespace


def _compose(
    ns: Namespace,
    outage: Any,
    decision: Any,
    hold: Any,
    *,
    now: int = _NOW,
    last: int | None = None,
    amounts: bool = False,
) -> Any:
    return ns["compose_resume_outcome"](
        outage=outage,
        decision=decision,
        hold=hold,
        now_utc_ms=now,
        last_urgent_utc_ms=last,
        include_amounts=amounts,
    )


def _outage(ns: Namespace, name: str) -> Any:
    if name == "unknown":
        return ns["RESTART_UNKNOWN"]
    return _RECORD if name == "outage" else _UNRECOVERED


def _signature(outcome: Any) -> tuple[tuple[EventKind, object], ...]:
    return tuple((intent.event, intent.fields.get("reason_code")) for intent in outcome.intents)


def test_fixtures_are_the_intended_paths_and_decisions() -> None:
    """The fixtures reach their subject: each hold path and decision is the real model's."""
    assert resume_path(_ACTIVATING) is ResumePath.WAIT
    assert resume_path(_HEALTH_WAIT) is ResumePath.WAIT
    assert resume_path(_ROLLING_BACK) is ResumePath.WAIT
    assert resume_path(_ACTIVE) is ResumePath.PREDICATE
    assert resume_path(_ROLLED_BACK) is ResumePath.PREDICATE
    assert resume_path(_HUMAN_STOPPED) is ResumePath.HUMAN
    assert resume_path(_STUCK_SAFE) is ResumePath.HUMAN
    assert resume_path(_BRAIN_ACTIVE) is ResumePath.PREDICATE
    assert not _BRAIN_ACTIVE.update_hold
    assert _ALLOWED.allowed
    assert _BLOCKED.reasons == (ResumeBlock.CLOCK, ResumeBlock.KEY, ResumeBlock.HUMAN_TRIP)
    assert _BLOCKED.human_trips == (HumanResumeKind.STOP_LIVE, HumanResumeKind.LIQUIDATION)
    assert _EVERY_BLOCK.human_trips == tuple(HumanResumeKind)
    assert _RECORD.is_recovered
    assert not _UNRECOVERED.is_recovered


# ---------------------------------------------------------------------------------------------
# The truth table: hold path x decision x outage
# ---------------------------------------------------------------------------------------------

type _Events = tuple[tuple[EventKind, str | None], ...]
type _Reasons = tuple[tuple[ResumeBlock, ...], tuple[HumanResumeKind, ...]]

_DONE: Final[_Events] = ((EventKind.RECOVERY_DONE, None),)
_RESUMED: Final[_Events] = ((EventKind.AUTOMATIC_RESUME, None),)
_FAILED: Final[_Events] = (
    (EventKind.RECOVERY_FAILED, "CLOCK.KEY"),
    (EventKind.HUMAN_STOP, "STOP_LIVE"),
    (EventKind.HUMAN_STOP, "LIQUIDATION"),
)
_HOLD_HUMAN: Final[_Events] = ((EventKind.HUMAN_STOP, "UPDATE_HOLD_HUMAN"),)
_HOLDS: Final[dict[str, ReleaseProgress | None]] = {
    "none": None,
    "WAIT": _ACTIVATING,
    "PREDICATE": _ACTIVE,
    "HUMAN": _HUMAN_STOPPED,
}
# What WAITING_FOR_YOU shows: the decision's non-HUMAN blocks and its pending HUMAN-only stops,
# the same on every hold path (the WAIT/UPDATE_HOLD rows included).
_NO_REASONS: Final[_Reasons] = ((), ())
_BLOCKED_REASONS: Final[_Reasons] = (
    (ResumeBlock.CLOCK, ResumeBlock.KEY),
    (HumanResumeKind.STOP_LIVE, HumanResumeKind.LIQUIDATION),
)
_TABLE: Final[dict[tuple[str, bool], tuple[str, _Events, _Reasons]]] = {
    ("none", True): ("LIVE_RESUMED", _RESUMED, _NO_REASONS),
    ("none", False): ("WAITING_FOR_YOU", _FAILED, _BLOCKED_REASONS),
    ("WAIT", True): ("UPDATE_HOLD", (), _NO_REASONS),
    ("WAIT", False): ("UPDATE_HOLD", (), _BLOCKED_REASONS),
    ("PREDICATE", True): ("LIVE_RESUMED", _RESUMED, _NO_REASONS),
    ("PREDICATE", False): ("WAITING_FOR_YOU", _FAILED, _BLOCKED_REASONS),
    ("HUMAN", True): ("WAITING_FOR_YOU", _HOLD_HUMAN, _NO_REASONS),
    ("HUMAN", False): ("WAITING_FOR_YOU", _FAILED + _HOLD_HUMAN, _BLOCKED_REASONS),
}
# The outage dimension: its expected outage_id and its RECOVERY_DONE. An unrecovered record keeps
# the identity of its window; only RESTART_UNKNOWN has no outage_id.
_OUTAGES: Final[dict[str, tuple[str | None, _Events]]] = {
    "outage": (_OUTAGE_ID, _DONE),
    "unrecovered": (_OUTAGE_ID, ()),
    "unknown": (None, ()),
}


def _names(rows: tuple[ResumeBlock, ...] | tuple[HumanResumeKind, ...]) -> str:
    return ".".join(row.value for row in rows)


def _check_case(ns: Namespace, hold: str, allowed: bool, outage: str) -> str | None:
    try:
        actual = _compose(ns, _outage(ns, outage), _ALLOWED if allowed else _BLOCKED, _HOLDS[hold])
    except (ValueError, TypeError) as error:
        return f"refused: {error}"
    return _outcome_fault(actual, hold, allowed, outage)


def _outcome_fault(actual: Any, hold: str, allowed: bool, outage: str) -> str | None:
    """The first field of one composed outcome that differs from its truth-table row."""
    state, events, (blocks, stops) = _TABLE[hold, allowed]
    outage_id, done = _OUTAGES[outage]
    expected = done + events
    if actual.state.value != state:
        return str(actual.state.value)
    if _signature(actual) != expected:
        return f"intents {_signature(actual)}"
    path = None if hold == "none" else ResumePath(hold)
    due = _NOW + _SIX_H if state == "WAITING_FOR_YOU" else None
    if actual.hold_path is not path or actual.next_urgent_due_utc_ms != due:
        return f"hold {actual.hold_path} next {actual.next_urgent_due_utc_ms}"
    if actual.blocks != blocks or actual.human_stops != stops:
        return f"blocks [{_names(actual.blocks)}] stops [{_names(actual.human_stops)}]"
    if actual.outage_id != outage_id:
        return f"outage_id {actual.outage_id}"
    return None


def _check_truth_table(ns: Namespace) -> dict[str, str]:
    faults: dict[str, str] = {}
    for hold, allowed in _TABLE:
        for outage in _OUTAGES:
            fault = _check_case(ns, hold, allowed, outage)
            if fault is not None:
                verdict = "allowed" if allowed else "blocked"
                faults[f"{hold}/{verdict}/{outage}"] = fault
    return faults


def test_truth_table_over_hold_path_decision_and_outage() -> None:
    assert len(_TABLE) == 8
    assert tuple(_OUTAGES) == ("outage", "unrecovered", "unknown")
    assert _check_truth_table(_ORIGINAL) == {}


def test_an_unrecovered_record_keeps_its_outage_id_without_recovery_done() -> None:
    """The outage dimension reaches its subject: an unrecovered record is not RESTART_UNKNOWN."""
    for decision in (_ALLOWED, _BLOCKED):
        outcome = compose_resume_outcome(
            outage=_UNRECOVERED,
            decision=decision,
            hold=None,
            now_utc_ms=_NOW,
            last_urgent_utc_ms=None,
            include_amounts=False,
        )
        assert outcome.outage_id == _OUTAGE_ID
        assert outcome.intents
        assert all(intent.event is not EventKind.RECOVERY_DONE for intent in outcome.intents)
        assert all(intent.fields["outage_id"] == _OUTAGE_ID for intent in outcome.intents)


_PREDICATE_ANCHOR: Final = "if path is None or path is ResumePath.PREDICATE:"
_HUMAN_AS_PREDICATE: Final = (
    _PREDICATE_ANCHOR,
    "if path is None or path in (ResumePath.PREDICATE, ResumePath.HUMAN):",
)
_WAIT_AS_PREDICATE: Final = (
    _PREDICATE_ANCHOR,
    "if path is None or path in (ResumePath.PREDICATE, ResumePath.WAIT):",
)
_BLOCKED_RESUMED: Final = (
    "return ResumeState.LIVE_RESUMED if decision.allowed else ResumeState.WAITING_FOR_YOU",
    "return ResumeState.LIVE_RESUMED",
)
_NO_RESUME_GUARD: Final = (
    "if waiting_reason or self.hold_path not in _RESUMING_PATHS:",
    "if False:",
)
_NO_BLOCKS: Final = ("blocks=_blocks(checked),", "blocks=(),")
_NO_HUMAN_STOPS: Final = ("human_stops=checked.human_trips,", "human_stops=(),")
_UNRECOVERED_LOSES_ID: Final = (
    "outage_id=None if record is None else outage_identity(record),",
    (
        "outage_id=None if record is None or record.recovered_ms is None"
        " else outage_identity(record),"
    ),
)


def _both(case: str, fault: str) -> dict[str, str]:
    """The expected fault of one hold/decision case under every outage of ``_OUTAGES``."""
    return {f"{case}/{outage}": fault for outage in _OUTAGES}


def _every_row(outage: str, fault: str) -> dict[str, str]:
    """The expected fault of every hold/decision case under one outage."""
    rows = ((hold, "allowed" if allowed else "blocked") for hold, allowed in _TABLE)
    return {f"{hold}/{verdict}/{outage}": fault for hold, verdict in rows}


def _every_blocked(fault: str) -> dict[str, str]:
    """The expected fault of every blocked case (every hold path, every outage)."""
    return {key: fault for hold in _HOLDS for key in _both(f"{hold}/blocked", fault)}


_REFUSED_RESUME: Final = f"refused: {_RESUME_GUARD}"
_REFUSED_WAITING: Final = f"refused: {_WAITING_GUARD}"


def test_human_treated_as_predicate_is_red() -> None:
    """HX3: HUMAN read as PREDICATE is refused by the outcome guard, and resumes without it."""
    single = _check_truth_table(_mutant(_HUMAN_AS_PREDICATE))
    assert single == _both("HUMAN/allowed", _REFUSED_RESUME)
    both = _check_truth_table(_mutant(_HUMAN_AS_PREDICATE, _NO_RESUME_GUARD))
    assert both == _both("HUMAN/allowed", "LIVE_RESUMED")


def test_wait_treated_as_predicate_is_red() -> None:
    single = _check_truth_table(_mutant(_WAIT_AS_PREDICATE))
    assert single == {
        **_both("WAIT/allowed", _REFUSED_RESUME),
        **_both("WAIT/blocked", _REFUSED_WAITING),
    }
    both = _check_truth_table(_mutant(_WAIT_AS_PREDICATE, _NO_RESUME_GUARD))
    assert both == {
        **_both("WAIT/allowed", "LIVE_RESUMED"),
        **_both("WAIT/blocked", _REFUSED_WAITING),
    }


def test_a_blocked_decision_resumed_is_red() -> None:
    single = _check_truth_table(_mutant(_BLOCKED_RESUMED))
    assert single == {
        **_both("none/blocked", _REFUSED_RESUME),
        **_both("PREDICATE/blocked", _REFUSED_RESUME),
    }
    both = _check_truth_table(_mutant(_BLOCKED_RESUMED, _NO_RESUME_GUARD))
    assert both == {
        **_both("none/blocked", "LIVE_RESUMED"),
        **_both("PREDICATE/blocked", "LIVE_RESUMED"),
    }


def test_dropped_blocks_are_red() -> None:
    """WAITING_FOR_YOU shows its reason: the pending HUMAN stops alone satisfy the outcome guard,
    so only the truth table's blocks column refuses an outcome without its non-HUMAN reasons."""
    faults = _check_truth_table(_mutant(_NO_BLOCKS))
    assert faults == _every_blocked("blocks [] stops [STOP_LIVE.LIQUIDATION]")


def test_dropped_human_stops_are_red() -> None:
    """The non-HUMAN blocks alone satisfy the outcome guard, so only the truth table's stops
    column refuses an outcome without its pending HUMAN-only stops."""
    faults = _check_truth_table(_mutant(_NO_HUMAN_STOPS))
    assert faults == _every_blocked("blocks [CLOCK.KEY] stops []")


def test_an_unrecovered_record_losing_its_outage_id_is_red() -> None:
    """No RECOVERY_DONE ties an unrecovered outcome to its outage_id; the truth table does."""
    faults = _check_truth_table(_mutant(_UNRECOVERED_LOSES_ID))
    assert faults == _every_row("unrecovered", "outage_id None")


@pytest.mark.parametrize("hold", [_HUMAN_STOPPED, _STUCK_SAFE, record_human_stop(_ROLLED_BACK)])
def test_a_human_hold_path_never_resumes_even_when_the_predicate_holds(
    hold: ReleaseProgress,
) -> None:
    """PLAN :1640: UPDATE_HOLD is never a way to resume after a HUMAN-only stop or STUCK_SAFE."""
    outcome = compose_resume_outcome(
        outage=_RECORD,
        decision=_ALLOWED,
        hold=hold,
        now_utc_ms=_NOW,
        last_urgent_utc_ms=None,
        include_amounts=False,
    )
    assert outcome.state is ResumeState.WAITING_FOR_YOU
    assert outcome.hold_human
    assert outcome.blocks == ()
    assert outcome.human_stops == ()
    human = outcome.intents[-1]
    assert human.event is EventKind.HUMAN_STOP
    assert human.fields["reason_code"] == UPDATE_HOLD_HUMAN
    assert human.fields["update_result"] == hold.state.value


@pytest.mark.parametrize("hold", [_ACTIVE, _ROLLED_BACK])
def test_the_predicate_hold_path_resumes_with_his_notice(hold: ReleaseProgress) -> None:
    outcome = compose_resume_outcome(
        outage=_RECORD,
        decision=_ALLOWED,
        hold=hold,
        now_utc_ms=_NOW,
        last_urgent_utc_ms=None,
        include_amounts=False,
    )
    assert outcome.state is ResumeState.LIVE_RESUMED
    notice = outcome.intents[-1]
    assert notice.event is EventKind.AUTOMATIC_RESUME
    assert dict(notice.fields) == {
        "outage_id": _OUTAGE_ID,
        "status": "HOST_REBOOT",
        "update_result": hold.state.value,
        "recovery_state": "LIVE_RESUMED",
        "occurred_utc_ns": _NOW * 1_000_000,
    }


@pytest.mark.parametrize("hold", [_ACTIVATING, _HEALTH_WAIT, _ROLLING_BACK])
@pytest.mark.parametrize("last", [None, _NOW - _SIX_H])
def test_the_wait_hold_path_holds_without_an_urgent_intent(
    hold: ReleaseProgress, last: int | None
) -> None:
    outcome = compose_resume_outcome(
        outage=_RECORD,
        decision=_BLOCKED,
        hold=hold,
        now_utc_ms=_NOW,
        last_urgent_utc_ms=last,
        include_amounts=False,
    )
    assert outcome.state is ResumeState.UPDATE_HOLD
    assert outcome.next_urgent_due_utc_ms is None
    assert _signature(outcome) == _DONE
    assert all(intent.urgency is not Urgency.URGENT for intent in outcome.intents)


# ---------------------------------------------------------------------------------------------
# The closed outcome refuses an unsafe LIVE_RESUMED by itself
# ---------------------------------------------------------------------------------------------


def _check_resume_guard(ns: Namespace) -> dict[str, str]:
    """Direct LIVE_RESUMED rows: only a clean one without a WAIT or HUMAN path is accepted."""
    notice = ns["notify_intent"](
        EventKind.AUTOMATIC_RESUME,
        "restart-unknown-at-1",
        {"status": "RESTART_UNKNOWN"},
        include_amounts=False,
    )
    rows: dict[str, tuple[ResumePath | None, tuple[ResumeBlock, ...], tuple[HumanResumeKind, ...]]]
    rows = {
        "clean": (None, (), ()),
        "PREDICATE": (ResumePath.PREDICATE, (), ()),
        "WAIT": (ResumePath.WAIT, (), ()),
        "HUMAN": (ResumePath.HUMAN, (), ()),
        "blocked": (None, (ResumeBlock.CLOCK,), ()),
        "human-stop": (None, (), (HumanResumeKind.STOP_LIVE,)),
    }
    faults: dict[str, str] = {}
    for name, (path, blocks, stops) in rows.items():
        wanted = name in {"clean", "PREDICATE"}
        try:
            ns["ResumeOutcome"](
                state=ns["ResumeState"].LIVE_RESUMED,
                hold_path=path,
                blocks=blocks,
                human_stops=stops,
                outage_id=None,
                intents=(notice,),
                next_urgent_due_utc_ms=None,
            )
        except ValueError as error:
            if wanted or str(error) != _RESUME_GUARD:
                faults[name] = f"refused: {error}"
        else:
            if not wanted:
                faults[name] = "accepted"
    return faults


def test_outcome_refuses_an_unsafe_live_resumed() -> None:
    assert _check_resume_guard(_ORIGINAL) == {}


def test_outcome_guard_control_is_red_without_the_guard() -> None:
    faults = _check_resume_guard(_mutant(_NO_RESUME_GUARD))
    assert faults == dict.fromkeys(("WAIT", "HUMAN", "blocked", "human-stop"), "accepted")


def test_outcome_refuses_inconsistent_waiting_and_hold_rows() -> None:
    base: dict[str, Any] = {
        "blocks": (),
        "human_stops": (),
        "outage_id": None,
        "intents": (),
    }
    with pytest.raises(ValueError, match=_WAITING_GUARD):
        ResumeOutcome(
            state=ResumeState.WAITING_FOR_YOU,
            hold_path=None,
            next_urgent_due_utc_ms=_NOW,
            **base,
        )
    with pytest.raises(ValueError, match="UPDATE_HOLD is the WAIT hold path only"):
        ResumeOutcome(
            state=ResumeState.UPDATE_HOLD,
            hold_path=ResumePath.PREDICATE,
            next_urgent_due_utc_ms=None,
            **base,
        )
    with pytest.raises(ValueError, match="only WAITING_FOR_YOU has a next urgent reminder"):
        ResumeOutcome(
            state=ResumeState.UPDATE_HOLD,
            hold_path=ResumePath.WAIT,
            next_urgent_due_utc_ms=_NOW,
            **base,
        )
    accepted = ResumeOutcome(
        state=ResumeState.UPDATE_HOLD,
        hold_path=ResumePath.WAIT,
        next_urgent_due_utc_ms=None,
        **base,
    )
    assert accepted.state is ResumeState.UPDATE_HOLD


def test_outcome_shape_is_closed_without_a_router_dies_now_table() -> None:
    """C19's table is the FN12/FN28 renderer's input, never a field of this outcome."""
    assert tuple(field.name for field in fields(ResumeOutcome)) == (
        "state",
        "hold_path",
        "blocks",
        "human_stops",
        "outage_id",
        "intents",
        "next_urgent_due_utc_ms",
    )
    assert tuple(field.name for field in fields(NotifyIntent)) == (
        "event",
        "identity",
        "key",
        "fields",
        "include_amounts",
    )


# ---------------------------------------------------------------------------------------------
# The S14 urgent reminder through next_urgent_reminder
# ---------------------------------------------------------------------------------------------

_URGENT_EVENTS: Final = frozenset({EventKind.RECOVERY_FAILED, EventKind.HUMAN_STOP})
_REMINDER_CASES: Final = (
    ("first", None, True, _NOW + _SIX_H),
    ("just-sent", _NOW, False, _NOW + _SIX_H),
    ("under-6h", _NOW - _SIX_H + 1, False, _NOW + 1),
    ("at-6h", _NOW - _SIX_H, True, _NOW + _SIX_H),
    ("past-6h", _NOW - 3 * _SIX_H, True, _NOW + _SIX_H),
)


def _check_reminder(ns: Namespace) -> dict[str, str]:
    faults: dict[str, str] = {}
    for name, last, due, next_due in _REMINDER_CASES:
        try:
            outcome = _compose(ns, _RECORD, _BLOCKED, None, last=last)
        except (ValueError, TypeError) as error:
            faults[name] = f"refused: {error}"
            continue
        urgent = tuple(i.event for i in outcome.intents if i.event in _URGENT_EVENTS)
        wanted = (EventKind.RECOVERY_FAILED, EventKind.HUMAN_STOP, EventKind.HUMAN_STOP)
        if urgent != (wanted if due else ()) or outcome.next_urgent_due_utc_ms != next_due:
            faults[name] = f"{urgent} {outcome.next_urgent_due_utc_ms}"
    try:
        outcome = _compose(ns, _RECORD, _BLOCKED, None, last=_NOW + 1)
    except ValueError as error:
        if "went backwards" not in str(error):
            faults["clock-back"] = f"refused: {error}"
    else:
        faults["clock-back"] = f"accepted {outcome.state.value}"
    return faults


def test_reminder_due_not_due_and_clock_back() -> None:
    assert _check_reminder(_ORIGINAL) == {}


def test_reminder_control_is_red_when_due_is_ignored() -> None:
    faults = _check_reminder(_mutant(("if reminder.due:", "if True:")))
    assert set(faults) == {"just-sent", "under-6h"}


def test_reminder_control_is_red_when_the_last_e_mail_is_ignored() -> None:
    mutant = _mutant(
        (
            "reminder = next_urgent_reminder(last_urgent_utc_ms, now)",
            "reminder = next_urgent_reminder(None, now)",
        )
    )
    assert set(_check_reminder(mutant)) == {"just-sent", "under-6h", "clock-back"}


# ---------------------------------------------------------------------------------------------
# A clock that went back is refused in every state
# ---------------------------------------------------------------------------------------------


def _clock_cases(ns: Namespace) -> dict[str, tuple[Any, Any, Any, int, int | None]]:
    return {
        "waiting-last-after-now": (_RECORD, _BLOCKED, None, _NOW, _NOW + 1),
        "resumed-last-after-now": (_RECORD, _ALLOWED, None, _NOW, _NOW + 1),
        "unknown-last-after-now": (ns["RESTART_UNKNOWN"], _ALLOWED, None, _NOW, _NOW + 1),
        "now-before-recovered": (_RECORD, _ALLOWED, None, _RECOVERED - 1, None),
        "now-before-protected": (replace(_RECORD, recovered_ms=None), _ALLOWED, None, _END, None),
        "now-before-start": (_UNRECOVERED, _ALLOWED, None, _END - 1, None),
    }


def _check_clock(ns: Namespace) -> dict[str, str]:
    faults: dict[str, str] = {}
    for name, (outage, decision, hold, now, last) in _clock_cases(ns).items():
        try:
            outcome = _compose(ns, outage, decision, hold, now=now, last=last)
        except ValueError as error:
            if "went backwards" not in str(error):
                faults[name] = f"refused: {error}"
        else:
            faults[name] = f"accepted {outcome.state.value}"
    return faults


def test_a_clock_that_went_back_is_refused() -> None:
    assert _check_clock(_ORIGINAL) == {}
    at_end = compose_resume_outcome(
        outage=_UNRECOVERED,
        decision=_ALLOWED,
        hold=None,
        now_utc_ms=_END,
        last_urgent_utc_ms=_END,
        include_amounts=False,
    )
    assert at_end.state is ResumeState.LIVE_RESUMED


def test_clock_control_is_red_without_each_refusal() -> None:
    reminder = _mutant(
        (
            "reminder = next_urgent_reminder(last_urgent_utc_ms, now)",
            "reminder = next_urgent_reminder(None, now)",
        )
    )
    assert set(_check_clock(reminder)) == {
        "waiting-last-after-now",
        "resumed-last-after-now",
        "unknown-last-after-now",
    }
    record = _mutant(("        _not_before_record(record, now)\n", "        pass\n"))
    assert set(_check_clock(record)) == {
        "now-before-recovered",
        "now-before-protected",
        "now-before-start",
    }


# ---------------------------------------------------------------------------------------------
# RECOVERY_DONE once per outage; RESTART_UNKNOWN never invents one
# ---------------------------------------------------------------------------------------------


def _check_recovery_done(ns: Namespace) -> dict[str, str]:
    faults: dict[str, str] = {}
    cases = {
        "waiting": (_RECORD, _BLOCKED, None, _NOW),
        "resumed-later": (_RECORD, _ALLOWED, None, _NOW + _SIX_H),
        "held": (_RECORD, _ALLOWED, _ACTIVATING, _NOW + 1),
        "unrecovered": (_UNRECOVERED, _ALLOWED, None, _NOW),
        "unknown": (ns["RESTART_UNKNOWN"], _ALLOWED, None, _NOW),
    }
    wanted = {
        "outage_id": _OUTAGE_ID,
        "status": "HOST_REBOOT",
        "occurred_utc_ns": _RECOVERED * 1_000_000,
    }
    for name, (outage, decision, hold, now) in cases.items():
        try:
            outcome = _compose(ns, outage, decision, hold, now=now)
        except (ValueError, TypeError) as error:
            faults[name] = f"refused: {error}"
            continue
        done = [i for i in outcome.intents if i.event is EventKind.RECOVERY_DONE]
        expected = 1 if outage is _RECORD else 0
        if len(done) != expected or any(
            i.key != f"RECOVERY_DONE:{_OUTAGE_ID}" or dict(i.fields) != wanted for i in done
        ):
            faults[name] = f"{[(i.key, dict(i.fields)) for i in done]}"
    return faults


def test_recovery_done_is_once_per_outage_and_needs_recovered_ms() -> None:
    assert _check_recovery_done(_ORIGINAL) == {}


def test_recovery_done_control_is_red_without_the_recovered_check() -> None:
    mutant = _mutant(
        (
            "if record is None or record.recovered_ms is None:",
            "if record is None:",
        )
    )
    faults = _check_recovery_done(mutant)
    assert set(faults) == {"unrecovered"}
    assert faults["unrecovered"].startswith("refused: unsupported operand")


def test_restart_unknown_never_invents_an_outage() -> None:
    for decision, state in ((_ALLOWED, "LIVE_RESUMED"), (_BLOCKED, "WAITING_FOR_YOU")):
        outcome = compose_resume_outcome(
            outage=RESTART_UNKNOWN,
            decision=decision,
            hold=None,
            now_utc_ms=_NOW,
            last_urgent_utc_ms=None,
            include_amounts=True,
        )
        assert outcome.state.value == state
        assert outcome.outage_id is None
        assert outcome.intents
        for intent in outcome.intents:
            assert "outage_id" not in intent.fields
            assert intent.fields["status"] == "RESTART_UNKNOWN"
            assert intent.identity.startswith("restart-unknown-")
    assert RESTART_UNKNOWN is OutageEvidence.RESTART_UNKNOWN


# ---------------------------------------------------------------------------------------------
# Fields pass sanitize_fields; amounts-off drops the money fields
# ---------------------------------------------------------------------------------------------


def _check_amounts(ns: Namespace) -> dict[str, str]:
    faults: dict[str, str] = {}
    for amounts in (False, True):
        for hold, allowed in _TABLE:
            decision = _ALLOWED if allowed else _BLOCKED
            name = f"{amounts}/{hold}/{allowed}"
            outcome = _compose(ns, _RECORD, decision, _HOLDS[hold], amounts=amounts)
            for intent in outcome.intents:
                names = set(intent.fields)
                safe = sanitize_fields(intent.fields, include_amounts=amounts)
                if (
                    intent.include_amounts is not amounts
                    or dict(safe) != dict(intent.fields)
                    or not names <= SAFE_FIELDS
                    or names & MONEY_FIELDS
                ):
                    faults[f"{name}/{intent.key}"] = f"{intent.include_amounts} {sorted(names)}"
    return faults


def test_every_field_passes_sanitize_fields_under_the_amount_policy() -> None:
    assert _check_amounts(_ORIGINAL) == {}


def test_amounts_control_is_red_when_include_amounts_is_ignored() -> None:
    mutant = _mutant(
        (
            'amounts = _bool(include_amounts, "include_amounts")',
            'amounts = _bool(include_amounts, "include_amounts") or True',
        )
    )
    faults = _check_amounts(mutant)
    assert faults
    assert all(name.startswith("False/") for name in faults)
    assert all(detail.startswith("True ") for detail in faults.values())


def test_amounts_off_drops_the_money_fields() -> None:
    supplied = {
        "outage_id": _OUTAGE_ID,
        "occurred_utc_ns": 5,
        "net_pnl": Decimal("-12.5"),
        "quantity": Decimal("0.01"),
        "take_profit_prices": (Decimal(101), Decimal(102)),
    }
    off = notify_intent(EventKind.RECOVERY_DONE, _OUTAGE_ID, supplied, include_amounts=False)
    assert dict(off.fields) == {"outage_id": _OUTAGE_ID, "occurred_utc_ns": 5}
    assert not off.include_amounts
    on = notify_intent(EventKind.RECOVERY_DONE, _OUTAGE_ID, supplied, include_amounts=True)
    assert dict(on.fields) == supplied
    assert on.include_amounts


def _check_intent_fields_guard(ns: Namespace) -> str | None:
    """A money field under amounts-off is refused, never kept or silently rewritten."""
    try:
        ns["NotifyIntent"](
            event=EventKind.RECOVERY_DONE,
            identity=_OUTAGE_ID,
            key=f"RECOVERY_DONE:{_OUTAGE_ID}",
            fields={"outage_id": _OUTAGE_ID, "net_pnl": Decimal(1)},
            include_amounts=False,
        )
    except ValueError as error:
        if "sanitize_fields" in str(error):
            return None
        return f"refused: {error}"
    return "accepted"


def test_intent_refuses_a_money_field_under_amounts_off() -> None:
    assert _check_intent_fields_guard(_ORIGINAL) is None
    mutant = _mutant(("if dict(safe) != dict(self.fields):", "if False:"))
    assert _check_intent_fields_guard(mutant) == "accepted"


@pytest.mark.parametrize(
    ("identity", "supplied", "message"),
    [
        ("free text", {"status": "x"}, "bounded notification identity"),
        (_OUTAGE_ID, {"reason_code": "free text here"}, "never free text"),
        (_OUTAGE_ID, {"email": "x"}, "allow-list"),
        (_OUTAGE_ID, {"occurred_utc_ns": True}, "non-negative integer"),
    ],
)
def test_intent_refuses_free_text_and_unknown_fields(
    identity: str, supplied: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        notify_intent(EventKind.HUMAN_STOP, identity, supplied, include_amounts=True)


def test_intent_key_must_be_the_delivery_key() -> None:
    with pytest.raises(ValueError, match=r"key must be delivery_key\(event, identity\)"):
        NotifyIntent(
            event=EventKind.HUMAN_STOP,
            identity=_OUTAGE_ID,
            key=f"RECOVERY_FAILED:{_OUTAGE_ID}",
            fields={},
            include_amounts=False,
        )
    with pytest.raises(TypeError, match="EventKind"):
        NotifyIntent(
            event="HUMAN_STOP",  # type: ignore[arg-type]
            identity=_OUTAGE_ID,
            key=f"HUMAN_STOP:{_OUTAGE_ID}",
            fields={},
            include_amounts=False,
        )


def test_urgency_is_read_through_rule_for() -> None:
    outcome = compose_resume_outcome(
        outage=_RECORD,
        decision=_BLOCKED,
        hold=_HUMAN_STOPPED,
        now_utc_ms=_NOW,
        last_urgent_utc_ms=None,
        include_amounts=False,
    )
    for intent in outcome.intents:
        assert intent.urgency is rule_for(intent.event).urgency
        assert intent.template_id == rule_for(intent.event).template_id
    assert {intent.event: intent.urgency for intent in outcome.intents} == {
        EventKind.RECOVERY_DONE: Urgency.IMMEDIATE,
        EventKind.RECOVERY_FAILED: Urgency.URGENT,
        EventKind.HUMAN_STOP: Urgency.URGENT,
    }
    assert rule_for(EventKind.AUTOMATIC_RESUME).urgency is Urgency.IMMEDIATE


# ---------------------------------------------------------------------------------------------
# Delivery keys: literal, bounded and deterministic
# ---------------------------------------------------------------------------------------------


def test_delivery_keys_are_literal_and_deterministic() -> None:
    def evaluate() -> ResumeOutcome:
        return compose_resume_outcome(
            outage=_RECORD,
            decision=_BLOCKED,
            hold=_HUMAN_STOPPED,
            now_utc_ms=_NOW,
            last_urgent_utc_ms=None,
            include_amounts=False,
        )

    outcome = evaluate()
    stamp = f"{_OUTAGE_ID}-"
    assert tuple(intent.key for intent in outcome.intents) == (
        f"RECOVERY_DONE:{_OUTAGE_ID}",
        f"RECOVERY_FAILED:{stamp}at-1700000070000",
        f"HUMAN_STOP:{stamp}STOP_LIVE-at-1700000070000",
        f"HUMAN_STOP:{stamp}LIQUIDATION-at-1700000070000",
        f"HUMAN_STOP:{stamp}UPDATE_HOLD_HUMAN-at-1700000070000",
    )
    assert evaluate() == outcome
    assert outage_identity(_RECORD) == _OUTAGE_ID
    resumed = compose_resume_outcome(
        outage=RESTART_UNKNOWN,
        decision=_ALLOWED,
        hold=None,
        now_utc_ms=_NOW,
        last_urgent_utc_ms=None,
        include_amounts=False,
    )
    assert [intent.key for intent in resumed.intents] == [
        "AUTOMATIC_RESUME:restart-unknown-at-1700000070000"
    ]


def _bound_record(end: int) -> OutageRecord:
    return OutageRecord(
        boot_class=BootClass.HOST_REBOOT,
        window=OutageWindow(start_ms=end - 1, end_ms=end),
        recovered_ms=end,
    )


def _check_bounds(ns: Namespace) -> dict[str, str]:
    faults: dict[str, str] = {}
    try:
        outcome = _compose(ns, _bound_record(_MAX - 1), _EVERY_BLOCK, _STUCK_SAFE, now=_MAX)
    except ValueError as error:
        faults["max"] = f"refused: {error}"
    else:
        lengths = [len(intent.identity) for intent in outcome.intents]
        if len(lengths) != 11 or max(lengths) > 128:
            faults["max"] = f"{lengths}"
    over = {"now-over": (_RECORD, _MAX + 1), "window-over": (_bound_record(_MAX + 1), _MAX + 1)}
    for name, (outage, now) in over.items():
        try:
            _compose(ns, outage, _ALLOWED, None, now=now)
        except ValueError as error:
            if "MAX_UTC_MS" not in str(error):
                faults[name] = f"refused: {error}"
        else:
            faults[name] = "accepted"
    return faults


def test_delivery_keys_stay_bounded_at_the_largest_times() -> None:
    assert MAX_UTC_MS == _MAX
    assert _check_bounds(_ORIGINAL) == {}
    outcome = compose_resume_outcome(
        outage=_bound_record(_MAX - 1),
        decision=_EVERY_BLOCK,
        hold=_STUCK_SAFE,
        now_utc_ms=_MAX,
        last_urgent_utc_ms=None,
        include_amounts=False,
    )
    failed = outcome.intents[1]
    assert failed.event is EventKind.RECOVERY_FAILED
    assert failed.fields["reason_code"] == (
        "CRASH_LOOP.RECONCILIATION.PROTECTION.CLOCK.QUICK_CHECK.EMERGENCY_JOURNAL"
        ".LIMIT_SET.ACCOUNT.KEY"
    )
    assert [i.fields["reason_code"] for i in outcome.intents[2:]] == [
        *(kind.value for kind in HumanResumeKind),
        UPDATE_HOLD_HUMAN,
    ]
    for intent in outcome.intents:
        assert intent.key == f"{intent.event.value}:{intent.identity}"


def test_bounds_control_is_red_with_a_wider_bound() -> None:
    mutant = _mutant(("MAX_UTC_MS: Final = 2**63 - 1", "MAX_UTC_MS: Final = 2**64"))
    assert _check_bounds(mutant) == {"now-over": "accepted", "window-over": "accepted"}


# ---------------------------------------------------------------------------------------------
# Inputs: every one a required keyword, every one checked
# ---------------------------------------------------------------------------------------------


def test_every_input_is_a_required_keyword() -> None:
    parameters = inspect.signature(compose_resume_outcome).parameters
    assert list(parameters) == [
        "outage",
        "decision",
        "hold",
        "now_utc_ms",
        "last_urgent_utc_ms",
        "include_amounts",
    ]
    for parameter in parameters.values():
        assert parameter.kind is inspect.Parameter.KEYWORD_ONLY, parameter.name
        assert parameter.default is inspect.Parameter.empty, parameter.name
    supplied: dict[str, Any] = {
        "outage": _RECORD,
        "decision": _ALLOWED,
        "hold": None,
        "now_utc_ms": _NOW,
        "last_urgent_utc_ms": None,
        "include_amounts": False,
    }
    for name in supplied:
        partial = {key: value for key, value in supplied.items() if key != name}
        with pytest.raises(TypeError, match=f"'{name}'"):
            compose_resume_outcome(**partial)


_VALID: Final[dict[str, Any]] = {
    "outage": _RECORD,
    "decision": _ALLOWED,
    "hold": None,
    "now_utc_ms": _NOW,
    "last_urgent_utc_ms": None,
    "include_amounts": False,
}


@pytest.mark.parametrize(
    ("name", "value", "error", "message"),
    [
        ("outage", None, TypeError, "RESTART_UNKNOWN"),
        ("outage", "RESTART_UNKNOWN", TypeError, "RESTART_UNKNOWN"),
        ("outage", _RECORD.window, TypeError, "RESTART_UNKNOWN"),
        ("decision", _GOOD, TypeError, "ResumeDecision"),
        ("decision", None, TypeError, "ResumeDecision"),
        ("hold", "ACTIVE", TypeError, "ReleaseProgress"),
        ("hold", _BRAIN_ACTIVE, ValueError, "update_hold"),
        ("now_utc_ms", -1, ValueError, "now_utc_ms"),
        ("now_utc_ms", True, ValueError, "now_utc_ms"),
        ("now_utc_ms", 1.5, ValueError, "now_utc_ms"),
        ("last_urgent_utc_ms", -1, ValueError, "last_urgent_utc_ms"),
        ("last_urgent_utc_ms", False, ValueError, "last_urgent_utc_ms"),
        ("include_amounts", 1, TypeError, "include_amounts"),
        ("include_amounts", None, TypeError, "include_amounts"),
    ],
)
def test_invalid_inputs_are_refused(
    name: str, value: object, error: type[Exception], message: str
) -> None:
    supplied = {**_VALID, name: value}
    with pytest.raises(error, match=message):
        compose_resume_outcome(**supplied)


def test_the_valid_control_input_reaches_an_outcome() -> None:
    """The refusal rows change one field of this complete valid input."""
    assert compose_resume_outcome(**_VALID).state is ResumeState.LIVE_RESUMED


def test_hold_must_be_entered_from_live_with_update_hold() -> None:
    held = replace(_ACTIVATING)
    assert held.update_hold
    outcome = compose_resume_outcome(**{**_VALID, "hold": held})
    assert outcome.state is ResumeState.UPDATE_HOLD


# ---------------------------------------------------------------------------------------------
# Purity: nothing restated, no clock, file or settings access
# ---------------------------------------------------------------------------------------------

_ALLOWED_IMPORTS: Final = frozenset(
    {
        "re",
        "collections.abc",
        "dataclasses",
        "enum",
        "typing",
        "trader_domain.guard_wire",
        "trader_domain.notify_model",
        "trader_domain.outage_model",
        "trader_domain.release_model",
        "trader_domain.resume_model",
    }
)
_FORBIDDEN_NAMES: Final = frozenset(
    {"open", "time", "datetime", "Settings", "os", "ReleaseState", "EVENT_RULES", "_URGENT_EVENTS"}
)
_FORBIDDEN_ATTRIBUTES: Final = frozenset({"human_stop", "lva_kept", "STUCK_SAFE"})
_REQUIRED_CALLS: Final = frozenset(
    {"resume_path", "rule_for", "next_urgent_reminder", "delivery_key", "sanitize_fields"}
)


def _impurities(source: str) -> list[str]:
    """Imports outside L0/stdlib, clock/file names, and any restated path or urgency."""
    tree = ast.parse(source)
    found: list[str] = []
    calls: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [alias.name for alias in node.names if alias.name not in _ALLOWED_IMPORTS]
        elif isinstance(node, ast.ImportFrom) and node.module not in _ALLOWED_IMPORTS:
            found.append(str(node.module))
        elif isinstance(node, ast.Name) and node.id in _FORBIDDEN_NAMES:
            found.append(node.id)
        elif isinstance(node, ast.Attribute) and node.attr in _FORBIDDEN_ATTRIBUTES:
            found.append(f".{node.attr}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            calls.add(node.func.id)
    found += sorted(f"missing {name}" for name in _REQUIRED_CALLS - calls)
    return found


def test_resume_outcome_is_pure_and_restates_nothing() -> None:
    assert _impurities(_SOURCE.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("old", "new", "fault"),
    [
        ("import re\n", "import re\nimport time\n", "time"),
        (
            "path = None if progress is None else resume_path(progress)",
            "path = None if progress is None or progress.human_stop else resume_path(progress)",
            ".human_stop",
        ),
        (
            "        return rule_for(self.event).urgency\n",
            "        return EVENT_RULES[self.event].urgency\n",
            "EVENT_RULES",
        ),
    ],
)
def test_purity_control_is_red_on_each_mutant(old: str, new: str, fault: str) -> None:
    text = _SOURCE.read_text(encoding="utf-8")
    assert text.count(old) == 1
    assert fault in _impurities(text.replace(old, new))
