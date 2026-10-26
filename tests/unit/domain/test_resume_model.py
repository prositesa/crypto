"""FN25 resume and plan-gap contracts; no runtime restart is performed."""

import ast
from dataclasses import replace

import pytest

from tests.conftest import PROJECT_ROOT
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


def test_all_good_facts_resume_without_an_outage_length_rule() -> None:
    facts = ResumeFacts(
        reconciliation_clean=True,
        positions_verified=True,
        clock_usable=True,
        quick_check_ok=True,
        emergency_journal_merged=True,
        same_limit_set=True,
        same_account=True,
        same_key=True,
        crashes_in_hour=10,
    )
    assert evaluate_resume(facts) == ResumeDecision(allowed=True, reasons=(), urgent=False)
    assert evaluate_resume(replace(facts, crashes_in_hour=10)).allowed


@pytest.mark.parametrize(
    ("field", "reason"),
    [
        ("reconciliation_clean", ResumeBlock.RECONCILIATION),
        ("positions_verified", ResumeBlock.PROTECTION),
        ("clock_usable", ResumeBlock.CLOCK),
        ("quick_check_ok", ResumeBlock.QUICK_CHECK),
        ("emergency_journal_merged", ResumeBlock.EMERGENCY_JOURNAL),
        ("same_limit_set", ResumeBlock.LIMIT_SET),
        ("same_account", ResumeBlock.ACCOUNT),
        ("same_key", ResumeBlock.KEY),
    ],
)
def test_every_missing_fact_blocks(field: str, reason: ResumeBlock) -> None:
    good = ResumeFacts(
        reconciliation_clean=True,
        positions_verified=True,
        clock_usable=True,
        quick_check_ok=True,
        emergency_journal_merged=True,
        same_limit_set=True,
        same_account=True,
        same_key=True,
    )
    facts = replace(good, **{field: False})
    decision = evaluate_resume(facts)
    assert not decision.allowed
    assert decision.urgent
    assert decision.reasons == (reason,)


def test_human_trip_and_crash_loop_block() -> None:
    good = ResumeFacts(
        reconciliation_clean=True,
        positions_verified=True,
        clock_usable=True,
        quick_check_ok=True,
        emergency_journal_merged=True,
        same_limit_set=True,
        same_account=True,
        same_key=True,
    )
    assert evaluate_resume(replace(good, human_trip_pending=True)).allowed is False
    decision = evaluate_resume(replace(good, crashes_in_hour=11))
    assert not decision.allowed
    assert decision.reasons == (ResumeBlock.CRASH_LOOP,)


def test_arming_exact_120_and_plan_exact_900_boundaries() -> None:
    assert evaluate_arming(120) is ArmingDecision.KEEP
    assert evaluate_arming(121) is ArmingDecision.DISARMED_AFTER_GAP
    assert evaluate_plan_gap(900, InvalidationState.NOT_CROSSED) is PlanGapDecision.RELOADABLE
    invalidated = evaluate_plan_gap(901, InvalidationState.NOT_CROSSED)
    assert invalidated is PlanGapDecision.INVALIDATED_IN_GAP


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
        ResumeFacts(crashes_in_hour=-1)
    with pytest.raises(TypeError, match="native bool"):
        ResumeFacts(clock_usable=1)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="native bool"):
        fresh_transition(previous=0, current=True)  # type: ignore[arg-type]


def test_decision_cannot_be_inconsistent() -> None:
    with pytest.raises(ValueError, match="allowed and reasons"):
        ResumeDecision(allowed=True, reasons=(ResumeBlock.CLOCK,), urgent=False)


def test_resume_model_is_stdlib_only() -> None:
    path = PROJECT_ROOT / "src" / "trader_domain" / "resume_model.py"
    tree = ast.parse(path.read_bytes(), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".", 1)[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".", 1)[0])
    assert imported <= {"dataclasses", "enum", "typing"}
    assert not any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open"
        for node in ast.walk(tree)
    )
