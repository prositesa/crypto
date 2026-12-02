"""FN25 resume and plan-gap contracts; no runtime restart is performed."""

import ast
import itertools
from dataclasses import MISSING, fields, replace
from typing import Any

import pytest

from tests.conftest import PROJECT_ROOT
from trader_domain.guard_wire import HumanResumeKind
from trader_domain.resume_model import (
    ArmingDecision,
    InvalidationState,
    PlanGapDecision,
    ResumeBlock,
    ResumeDecision,
    ResumeFacts,
    evaluate_arming,
    evaluate_plan_gap,
    evaluate_resume,
    fresh_transition,
)

_FACT_BLOCKS = (
    ("reconciliation_clean", ResumeBlock.RECONCILIATION),
    ("positions_verified", ResumeBlock.PROTECTION),
    ("clock_usable", ResumeBlock.CLOCK),
    ("quick_check_ok", ResumeBlock.QUICK_CHECK),
    ("emergency_journal_merged", ResumeBlock.EMERGENCY_JOURNAL),
    ("same_limit_set", ResumeBlock.LIMIT_SET),
    ("same_account", ResumeBlock.ACCOUNT),
    ("same_key", ResumeBlock.KEY),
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
_ALL_FIELDS = tuple(field.name for field in fields(ResumeFacts))
_NOT_BOOL: tuple[object, ...] = (1, 0, "False", "True", None)
_NOT_GAP: tuple[object, ...] = (-1, 1.5, True, False, None, "5")


def _good_without(name: str) -> dict[str, Any]:
    return {field: getattr(_GOOD, field) for field in _ALL_FIELDS if field != name}


def test_all_good_facts_resume_without_an_outage_length_rule() -> None:
    facts = replace(_GOOD, crashes_in_hour=10)
    assert evaluate_resume(facts) == ResumeDecision(allowed=True, reasons=(), urgent=False)
    assert evaluate_resume(_GOOD).allowed


@pytest.mark.parametrize(("field", "reason"), _FACT_BLOCKS)
def test_every_missing_fact_blocks(field: str, reason: ResumeBlock) -> None:
    facts = replace(_GOOD, human_trips=frozenset(), **{field: False})
    decision = evaluate_resume(facts)
    assert not decision.allowed
    assert decision.urgent
    assert decision.reasons == (reason,)
    assert decision.human_trips == ()


def test_resume_facts_have_no_default_and_are_keyword_only() -> None:
    """A producer cannot leave a fact out: missing evidence never becomes a resume."""
    assert (*(field for field, _ in _FACT_BLOCKS), "human_trips", "crashes_in_hour") == _ALL_FIELDS
    for field in fields(ResumeFacts):
        assert field.default is MISSING, field.name
        assert field.default_factory is MISSING, field.name
        assert field.kw_only, field.name
    with pytest.raises(TypeError, match="required keyword-only"):
        ResumeFacts()  # type: ignore[call-arg]


@pytest.mark.parametrize("name", _ALL_FIELDS)
def test_a_fact_left_out_is_refused(name: str) -> None:
    with pytest.raises(TypeError, match=f"'{name}'"):
        ResumeFacts(**_good_without(name))


def test_positional_facts_are_refused() -> None:
    values = tuple(getattr(_GOOD, field) for field in _ALL_FIELDS)
    with pytest.raises(TypeError, match="positional"):
        ResumeFacts(*values)  # type: ignore[call-arg]


def test_resume_predicate_truth_table() -> None:
    """Every combination: LIVE resumes only when every input is clean (FN25 test 1)."""
    cases = itertools.product(
        itertools.product((False, True), repeat=len(_FACT_BLOCKS)),
        (frozenset(), frozenset({HumanResumeKind.LIQUIDATION})),
        (10, 11),
    )
    for values, trips, crashes in cases:
        rows = tuple(zip(_FACT_BLOCKS, values, strict=True))
        facts = replace(
            _GOOD,
            **{field: value for (field, _), value in rows},
            human_trips=trips,
            crashes_in_hour=crashes,
        )
        crash_loop = crashes > 10
        pending = tuple(
            kind
            for kind in HumanResumeKind
            if kind in trips
            and kind
            not in {
                HumanResumeKind.ENGINE_FAULT,
                HumanResumeKind.RECON_UNRESOLVED,
                HumanResumeKind.LIQUIDATION,
            }
        )
        expected = (
            ((ResumeBlock.CRASH_LOOP,) if crash_loop else ())
            + tuple(block for (_, block), value in rows if not value)
            + ((ResumeBlock.HUMAN_TRIP,) if pending else ())
        )
        decision = evaluate_resume(facts)
        assert decision.reasons == expected
        assert decision.allowed is (not expected)
        assert decision.urgent is bool(expected)
        assert decision.human_trips == pending


@pytest.mark.parametrize(
    "kind",
    [
        kind
        for kind in HumanResumeKind
        if kind
        not in {
            HumanResumeKind.ENGINE_FAULT,
            HumanResumeKind.RECON_UNRESOLVED,
            HumanResumeKind.LIQUIDATION,
        }
    ],
)
def test_each_human_only_stop_blocks_and_is_named(kind: HumanResumeKind) -> None:
    decision = evaluate_resume(replace(_GOOD, human_trips=frozenset({kind})))
    assert not decision.allowed
    assert decision.urgent
    assert decision.reasons == (ResumeBlock.HUMAN_TRIP,)
    assert decision.human_trips == (kind,)


def test_every_pending_human_stop_is_named_in_a_stable_order() -> None:
    decision = evaluate_resume(replace(_GOOD, human_trips=frozenset(HumanResumeKind)))
    assert decision.reasons == (ResumeBlock.HUMAN_TRIP,)
    assert decision.human_trips == tuple(
        kind
        for kind in HumanResumeKind
        if kind
        not in {
            HumanResumeKind.ENGINE_FAULT,
            HumanResumeKind.RECON_UNRESOLVED,
            HumanResumeKind.LIQUIDATION,
        }
    )


def test_human_trip_and_crash_loop_block() -> None:
    tripped = evaluate_resume(replace(_GOOD, human_trips=frozenset({HumanResumeKind.STOP_LIVE})))
    assert tripped.allowed is False
    decision = evaluate_resume(replace(_GOOD, crashes_in_hour=11))
    assert not decision.allowed
    assert decision.urgent
    assert decision.reasons == (ResumeBlock.CRASH_LOOP,)


def test_crash_loop_holds_until_restart_checks_and_clean_current_facts() -> None:
    decision = evaluate_resume(replace(_GOOD, crashes_in_hour=11))
    assert decision == ResumeDecision(
        allowed=False,
        reasons=(ResumeBlock.CRASH_LOOP,),
        urgent=True,
        human_trips=(),
    )
    checked = replace(_GOOD, human_trips=frozenset({HumanResumeKind.ENGINE_FAULT}))
    assert evaluate_resume(checked).allowed
    assert not evaluate_resume(replace(checked, quick_check_ok=False)).allowed


@pytest.mark.parametrize(
    "kind",
    [HumanResumeKind.ENGINE_FAULT, HumanResumeKind.RECON_UNRESOLVED, HumanResumeKind.LIQUIDATION],
)
def test_recoverable_legacy_rows_never_invent_a_human_approval(kind: HumanResumeKind) -> None:
    checked = replace(_GOOD, human_trips=frozenset({kind}))
    assert evaluate_resume(checked).allowed
    assert not evaluate_resume(replace(checked, reconciliation_clean=False)).allowed
    assert not evaluate_resume(replace(checked, positions_verified=False)).allowed


def test_crash_loop_keeps_only_real_pending_human_stops() -> None:
    trips = frozenset(
        {HumanResumeKind.TOTAL_LOSS, HumanResumeKind.STOP_LIVE, HumanResumeKind.ENGINE_FAULT}
    )
    decision = evaluate_resume(replace(_GOOD, crashes_in_hour=12, human_trips=trips))
    assert decision.reasons == (ResumeBlock.CRASH_LOOP, ResumeBlock.HUMAN_TRIP)
    assert decision.human_trips == (HumanResumeKind.STOP_LIVE, HumanResumeKind.TOTAL_LOSS)


def test_arming_exact_120_and_plan_exact_900_boundaries() -> None:
    assert evaluate_arming(120) is ArmingDecision.KEEP
    assert evaluate_arming(121) is ArmingDecision.DISARMED_AFTER_GAP
    assert evaluate_plan_gap(900, InvalidationState.NOT_CROSSED) is PlanGapDecision.RELOADABLE
    invalidated = evaluate_plan_gap(901, InvalidationState.NOT_CROSSED)
    assert invalidated is PlanGapDecision.INVALIDATED_IN_GAP


def test_arming_after_a_ten_minute_gap_is_disarmed() -> None:
    assert evaluate_arming(10 * 60) is ArmingDecision.DISARMED_AFTER_GAP


@pytest.mark.parametrize("state", [InvalidationState.CROSSED, InvalidationState.UNKNOWN])
def test_crossed_or_unknown_invalidation_never_reloads(state: InvalidationState) -> None:
    assert evaluate_plan_gap(1, state) is PlanGapDecision.INVALIDATED_IN_GAP


def test_only_fresh_false_to_true_transition_fires() -> None:
    assert fresh_transition(previous=False, current=True)
    assert not fresh_transition(previous=True, current=True)
    assert not fresh_transition(previous=False, current=False)
    assert not fresh_transition(previous=True, current=False)


def test_invalid_native_values_are_refused() -> None:
    with pytest.raises(ValueError, match="crashes_in_hour"):
        replace(_GOOD, crashes_in_hour=-1)
    with pytest.raises(TypeError, match="native bool"):
        replace(_GOOD, clock_usable=1)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="native bool"):
        fresh_transition(previous=0, current=True)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("field", "value"), [(field, value) for field, _ in _FACT_BLOCKS for value in _NOT_BOOL]
)
def test_every_fact_must_be_a_native_bool(field: str, value: object) -> None:
    with pytest.raises(TypeError, match=f"{field} must be a native bool"):
        replace(_GOOD, **{field: value})  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [-1, True, False, 1.5, None, "11"])
def test_crashes_in_hour_must_be_a_non_negative_native_int(value: object) -> None:
    with pytest.raises(ValueError, match="crashes_in_hour"):
        replace(_GOOD, crashes_in_hour=value)  # type: ignore[arg-type]


@pytest.mark.parametrize("gap", _NOT_GAP)
def test_arming_refuses_an_invalid_gap(gap: object) -> None:
    with pytest.raises(ValueError, match="gap_s"):
        evaluate_arming(gap)  # type: ignore[arg-type]


@pytest.mark.parametrize("gap", _NOT_GAP)
def test_plan_gap_refuses_an_invalid_gap(gap: object) -> None:
    with pytest.raises(ValueError, match="gap_s"):
        evaluate_plan_gap(gap, InvalidationState.NOT_CROSSED)  # type: ignore[arg-type]


@pytest.mark.parametrize("state", ["NOT_CROSSED", None, True])
def test_plan_gap_refuses_a_non_enum_invalidation(state: object) -> None:
    with pytest.raises(TypeError, match="InvalidationState"):
        evaluate_plan_gap(1, state)  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [1, "False", None])
def test_fresh_transition_refuses_a_non_bool_current(value: object) -> None:
    with pytest.raises(TypeError, match="current must be a native bool"):
        fresh_transition(previous=False, current=value)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "trips",
    [
        {HumanResumeKind.STOP_LIVE},
        (HumanResumeKind.STOP_LIVE,),
        frozenset({"STOP_LIVE"}),
        True,
    ],
)
def test_human_trips_must_be_a_frozenset_of_kinds(trips: object) -> None:
    with pytest.raises(TypeError, match="human_trips"):
        replace(_GOOD, human_trips=trips)  # type: ignore[arg-type]


def test_decision_cannot_be_inconsistent() -> None:
    with pytest.raises(ValueError, match="allowed and reasons"):
        ResumeDecision(allowed=True, reasons=(ResumeBlock.CLOCK,), urgent=False)
    with pytest.raises(ValueError, match="allowed and urgent"):
        ResumeDecision(allowed=False, reasons=(ResumeBlock.KEY,), urgent=False)
    with pytest.raises(ValueError, match="allowed and urgent"):
        ResumeDecision(allowed=True, reasons=(), urgent=True)
    with pytest.raises(ValueError, match="HUMAN_TRIP and human_trips"):
        ResumeDecision(allowed=False, reasons=(ResumeBlock.HUMAN_TRIP,), urgent=True)
    with pytest.raises(ValueError, match="HUMAN_TRIP and human_trips"):
        ResumeDecision(
            allowed=False,
            reasons=(ResumeBlock.CLOCK,),
            urgent=True,
            human_trips=(HumanResumeKind.TOTAL_LOSS,),
        )
    with pytest.raises(ValueError, match="HumanResumeKind order"):
        ResumeDecision(
            allowed=False,
            reasons=(ResumeBlock.HUMAN_TRIP,),
            urgent=True,
            human_trips=(HumanResumeKind.TOTAL_LOSS, HumanResumeKind.STOP_LIVE),
        )
    with pytest.raises(ValueError, match="must not repeat"):
        ResumeDecision(allowed=False, reasons=(ResumeBlock.KEY, ResumeBlock.KEY), urgent=True)
    with pytest.raises(TypeError, match="tuple of ResumeBlock"):
        ResumeDecision(
            allowed=False,
            reasons=[ResumeBlock.KEY],  # type: ignore[arg-type]
            urgent=True,
        )


@pytest.mark.parametrize("value", [0, 1, "False", None])
def test_decision_flags_must_be_native_bools(value: object) -> None:
    with pytest.raises(TypeError, match="allowed must be a native bool"):
        ResumeDecision(allowed=value, reasons=(), urgent=False)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="urgent must be a native bool"):
        ResumeDecision(
            allowed=False,
            reasons=(ResumeBlock.KEY,),
            urgent=value,  # type: ignore[arg-type]
        )


@pytest.mark.parametrize(
    "trips", [[HumanResumeKind.STOP_LIVE], frozenset({HumanResumeKind.STOP_LIVE}), ("STOP_LIVE",)]
)
def test_decision_human_trips_must_be_a_tuple_of_kinds(trips: object) -> None:
    with pytest.raises(TypeError, match="human_trips"):
        ResumeDecision(
            allowed=False,
            reasons=(ResumeBlock.HUMAN_TRIP,),
            urgent=True,
            human_trips=trips,  # type: ignore[arg-type]
        )


def test_resume_model_is_pure() -> None:
    """Standard library plus the L0 HumanResumeKind vocabulary only; no file access."""
    path = PROJECT_ROOT / "src" / "trader_domain" / "resume_model.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    assert imported <= {"dataclasses", "enum", "typing", "trader_domain.guard_wire"}
    assert not any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open"
        for node in ast.walk(tree)
    )


def test_human_stop_wire_values() -> None:
    assert HumanResumeKind.STOP_LIVE.value == "STOP_LIVE"
    assert HumanResumeKind.TOTAL_LOSS.value == "TOTAL_LOSS"
