"""Shared MINOR/MAJOR pending semantics over the original rollback reducer."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.learn import test_learn_rollback as original
from trader.learn.gate.actions import (
    MonitorObservation,
    MonitorUnavailable,
    action_from_observation,
    merge_pending_actions,
    monitor_action_key,
    monitor_status,
)
from trader.learn.gate.models import PendingGateAction
from trader.learn.gate.runtime import ChangeGate
from trader_domain.learn_rollback import (
    MajorCondition,
    MajorFacts,
    MajorPolicy,
    MajorProtectionFact,
    MajorSource,
    RollbackAction,
    RollbackDecision,
    rollback_triggers,
)
from trader_domain.learn_vocab import LearnLayer

D = Decimal


def observation(
    decision: RollbackDecision, *, name: str = "first", recorded: int = 100
) -> MonitorObservation:
    return MonitorObservation(
        input_id=f"monitor-input:{name}",
        source_event_id=f"monitor-event:{name}",
        source_sha256="ab" * 32,
        recorded_ns=recorded,
        decision=decision,
    )


def rollback() -> RollbackDecision:
    return rollback_triggers(original.facts(paired_cs_upper_r=D("-0.1")), policy=original.POLICY)


def off(*, change_ref: str = original.CHANGE) -> RollbackDecision:
    source = MajorSource(
        f"protection-source:{change_ref}", "cd" * 32, change_ref, "major-version", 10, 10
    )
    major = MajorFacts(
        change_ref,
        "major-version",
        10,
        MajorProtectionFact(source, MajorCondition.FAILED),
        None,
        None,
        None,
    )
    return rollback_triggers(
        original.facts(
            change_ref=change_ref,
            layer=LearnLayer.STRATEGY_VERSION,
            scope_probation_loosens=(change_ref,),
            all_probation_loosens=(change_ref,),
        ),
        policy=original.POLICY,
        major=major,
        major_policy=MajorPolicy(original.POLICY.policy_hash, D(30), D(72), D(12)),
    )


def required_action(value: MonitorObservation) -> PendingGateAction:
    result = action_from_observation(value)
    assert result is not None
    return result


def test_original_parameter_action_and_compatibility_key_keep_exact_source() -> None:
    decision = rollback()
    source = observation(decision)
    action = required_action(source)
    assert monitor_status(decision) == "ROLLBACK_REQUIRED"
    expected = (RollbackAction.ROLLBACK, (original.CHANGE,), (), False, False)
    assert monitor_action_key(decision) == expected
    assert ChangeGate._action(decision) == expected
    assert action.input_id == "monitor-input:first"
    assert action.source_event_id == "monitor-event:first"
    assert action.source_sha256 == "ab" * 32
    assert action.recorded_ns == 100
    assert action.decision == decision


@pytest.mark.parametrize("condition", ["clear", "missing", "pause"])
def test_clear_missing_or_paused_observations_never_acknowledge_an_unapplied_action(
    condition: str,
) -> None:
    first = required_action(observation(rollback()))
    if condition == "missing":
        facts = original.facts(paired_cs_upper_r=None)
    elif condition == "pause":
        facts = original.facts(flagged_trades=31)
    else:
        facts = original.facts()
    decision = rollback_triggers(facts, policy=original.POLICY)
    assert monitor_status(decision) == ("WAITING" if condition == "clear" else "SAFE_HOLD")
    later = action_from_observation(observation(decision, name=condition, recorded=80))
    assert later is None
    retained = merge_pending_actions((first,), later)
    assert retained == (first,)
    assert retained[0].input_id == "monitor-input:first"
    assert retained[0].recorded_ns == 100


def test_duplicate_action_with_new_measurement_keeps_original_input_and_order() -> None:
    first = required_action(observation(rollback()))
    changed = rollback_triggers(original.facts(paired_cs_upper_r=D("-0.5")), policy=original.POLICY)
    assert changed != first.decision
    candidate = required_action(observation(changed, name="later", recorded=80))
    retained = merge_pending_actions((first,), candidate)
    assert retained == (first,)
    assert retained[0].source_event_id == "monitor-event:first"
    assert retained[0].decision == first.decision


def test_major_off_uses_same_pending_record_and_preserves_existing_parameter_action() -> None:
    first = required_action(observation(rollback()))
    decision = off()
    assert decision.missing
    assert decision.component_action is RollbackAction.OFF
    assert monitor_status(decision) == "ROLLBACK_REQUIRED"
    second = required_action(observation(decision, name="major", recorded=80))
    assert monitor_action_key(decision) == (RollbackAction.OFF, (), (), False, False)
    retained = merge_pending_actions((first,), second)
    assert retained == (first, second)
    assert tuple(item.recorded_ns for item in retained) == (100, 80)
    assert merge_pending_actions(retained, None) == retained


def test_cost_raise_without_rollback_targets_still_requires_original_effect() -> None:
    decision = rollback_triggers(
        original.facts(execution_changes_in_probation=(), cost_ratio=D(2)), policy=original.POLICY
    )
    assert decision.rollback_refs == ()
    assert decision.raise_cost_model
    assert monitor_status(decision) == "ROLLBACK_REQUIRED"
    action = required_action(observation(decision, name="cost"))
    assert merge_pending_actions((), action) == (action,)


def test_pause_flag_remains_part_of_the_original_action_identity() -> None:
    first = required_action(observation(rollback()))
    combined = rollback_triggers(
        original.facts(paired_cs_upper_r=D("-0.1"), flagged_trades=31), policy=original.POLICY
    )
    assert combined.pause_clock
    assert monitor_action_key(first.decision) != monitor_action_key(combined)
    second = required_action(observation(combined, name="paused-effect"))
    assert merge_pending_actions((first,), second) == (first, second)


def test_missing_source_has_no_fabricated_clear_observation() -> None:
    unavailable = MonitorUnavailable(missing_sources=("POLICY_SOURCE_UNAVAILABLE",))
    assert unavailable.missing_sources == ("POLICY_SOURCE_UNAVAILABLE",)
    with pytest.raises(ValidationError):
        MonitorUnavailable(missing_sources=())
    first = required_action(observation(rollback()))
    assert merge_pending_actions((first,), None) == (first,)


def test_equal_actions_on_distinct_changes_keep_both_original_sources() -> None:
    first_decision = off()
    second_decision = off(change_ref="different-native-change")
    assert monitor_action_key(first_decision) == monitor_action_key(second_decision)
    first = required_action(observation(first_decision))
    second = required_action(observation(second_decision, name="other-change", recorded=80))
    pending = merge_pending_actions((first,), second)
    assert pending == (first, second)
    assert tuple(item.decision.change_ref for item in pending) == (
        original.CHANGE,
        "different-native-change",
    )
    assert tuple(item.source_event_id for item in pending) == (
        "monitor-event:first",
        "monitor-event:other-change",
    )
