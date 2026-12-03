"""LE13 additions to the original RB reducer; synthetic policy/source DATA only."""

from dataclasses import asdict, replace
from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from tests.unit.learn import test_learn_rollback as original
from trader_domain.canonical_json import canonical_bytes
from trader_domain.learn_rollback import (
    DAY_NS,
    HOUR_NS,
    MAJOR_TRIGGER_ORDER,
    TRIGGER_ORDER,
    MajorCondition,
    MajorCoverage,
    MajorDurationFact,
    MajorExecutionFact,
    MajorFacts,
    MajorPolicy,
    MajorProtectionFact,
    MajorSource,
    MajorTrigger,
    RollbackAction,
    RollbackDecision,
    TriggerStatus,
    rollback_triggers,
)
from trader_domain.learn_vocab import LearnLayer

_OBSERVED_NS = 60 * DAY_NS
_AS_OF_NS = _OBSERVED_NS + 1
_POLICY = MajorPolicy(original.POLICY.policy_hash, Decimal(30), Decimal(72), Decimal(12))


def source(name: str) -> MajorSource:
    return MajorSource(
        source_ref=f"synthetic:{name}",
        source_sha256="ab" * 32,
        change_ref=original.CHANGE,
        version_ref="major-v1",
        observed_ns=_OBSERVED_NS,
        available_ns=_AS_OF_NS,
    )


def major_facts() -> MajorFacts:
    return MajorFacts(
        change_ref=original.CHANGE,
        version_ref="major-v1",
        as_of_ns=_AS_OF_NS,
        protection=MajorProtectionFact(source("protection"), MajorCondition.CLEAR),
        execution=MajorExecutionFact(
            source("execution"),
            MajorCoverage.COMPLETE,
            _OBSERVED_NS - 30 * DAY_NS,
            _OBSERVED_NS,
            None,
        ),
        quorum=MajorDurationFact(source("quorum"), MajorCondition.CLEAR, None),
        data_quality=MajorDurationFact(source("dq"), MajorCondition.CLEAR, None),
    )


def evaluate(major: MajorFacts | None, *, pin: bool = False) -> RollbackDecision:
    return rollback_triggers(
        original.facts(layer=LearnLayer.STRATEGY_VERSION, human_pin=pin),
        policy=original.POLICY,
        major=major,
        major_policy=_POLICY,
    )


def status(decision: RollbackDecision, trigger: MajorTrigger) -> TriggerStatus:
    return next(row.status for row in decision.rows if row.trigger is trigger)


def test_minor_rows_and_serialized_result_keep_their_original_shape() -> None:
    minor = original.facts()
    first = rollback_triggers(minor, policy=original.POLICY)
    explicit = rollback_triggers(minor, policy=original.POLICY, major=None, major_policy=None)
    assert canonical_bytes(asdict(first)) == canonical_bytes(asdict(explicit))
    assert tuple(row.trigger for row in first.rows) == TRIGGER_ORDER
    major = evaluate(major_facts())
    assert major.rows[: len(TRIGGER_ORDER)] == first.rows
    assert tuple(row.trigger for row in major.rows) == (*TRIGGER_ORDER, *MAJOR_TRIGGER_ORDER)
    assert major.complete
    assert major.component_action is RollbackAction.NONE
    encoded = canonical_bytes(asdict(major))
    assert TypeAdapter(RollbackDecision).validate_json(encoded, strict=True) == major


def test_missing_major_sources_are_four_missing_rows_with_the_actual_policy() -> None:
    decision = evaluate(None)
    assert decision.missing == MAJOR_TRIGGER_ORDER
    assert not decision.complete
    assert decision.component_action is RollbackAction.NONE
    assert all(
        status(decision, trigger) is TriggerStatus.MISSING for trigger in MAJOR_TRIGGER_ORDER
    )


@pytest.mark.parametrize("pin", [False, True])
def test_original_protection_failure_immediately_outranks_other_actions(pin: bool) -> None:
    major = replace(
        major_facts(),
        protection=MajorProtectionFact(source("protection"), MajorCondition.FAILED),
    )
    decision = rollback_triggers(
        original.facts(
            layer=LearnLayer.STRATEGY_VERSION,
            human_pin=pin,
            paired_cs_upper_r=Decimal("-0.1"),
        ),
        policy=original.POLICY,
        major=major,
        major_policy=_POLICY,
    )
    assert status(decision, MajorTrigger.PROTECTION_FAILURE) is TriggerStatus.FIRED
    assert decision.component_action is RollbackAction.OFF
    assert decision.rollback_refs == (original.CHANGE,)


@pytest.mark.parametrize(
    ("offset", "expected"), [(0, TriggerStatus.FIRED), (-1, TriggerStatus.CLEAR)]
)
def test_execution_window_includes_exact_policy_boundary(
    offset: int, expected: TriggerStatus
) -> None:
    execution = major_facts().execution
    assert execution is not None
    execution = replace(execution, last_incident_ns=_OBSERVED_NS - 30 * DAY_NS + offset)
    decision = evaluate(replace(major_facts(), execution=execution))
    assert status(decision, MajorTrigger.EXECUTION_INCIDENT) is expected
    expected_action = (
        RollbackAction.THROTTLE if expected is TriggerStatus.FIRED else RollbackAction.NONE
    )
    assert decision.component_action is expected_action


def test_partial_execution_window_never_proves_absence_but_retains_a_known_incident() -> None:
    execution = major_facts().execution
    assert execution is not None
    partial = replace(execution, coverage=MajorCoverage.INCOMPLETE, window_start_ns=None)
    assert status(
        evaluate(replace(major_facts(), execution=partial)), MajorTrigger.EXECUTION_INCIDENT
    ) is (TriggerStatus.MISSING)
    incident = replace(partial, last_incident_ns=_OBSERVED_NS - 1)
    decision = evaluate(replace(major_facts(), execution=incident))
    assert status(decision, MajorTrigger.EXECUTION_INCIDENT) is TriggerStatus.FIRED
    assert decision.component_action is RollbackAction.THROTTLE


@pytest.mark.parametrize(
    ("trigger", "hours"), [(MajorTrigger.ROLE_QUORUM, 72), (MajorTrigger.DATA_QUALITY, 12)]
)
@pytest.mark.parametrize(
    ("offset", "expected"), [(0, TriggerStatus.FIRED), (1, TriggerStatus.CLEAR)]
)
def test_continuous_failure_uses_original_onset_and_exact_policy_boundary(
    trigger: MajorTrigger, hours: int, offset: int, expected: TriggerStatus
) -> None:
    fact = MajorDurationFact(
        source("duration"), MajorCondition.FAILED, _OBSERVED_NS - hours * HOUR_NS + offset
    )
    major = (
        replace(major_facts(), quorum=fact)
        if trigger is MajorTrigger.ROLE_QUORUM
        else replace(major_facts(), data_quality=fact)
    )
    assert status(evaluate(major), trigger) is expected


@pytest.mark.parametrize("condition", [MajorCondition.UNKNOWN, MajorCondition.FAILED])
def test_absent_onset_or_unknown_condition_never_becomes_healthy(condition: MajorCondition) -> None:
    fact = MajorDurationFact(source("quorum"), condition, None)
    decision = evaluate(replace(major_facts(), quorum=fact))
    assert status(decision, MajorTrigger.ROLE_QUORUM) is TriggerStatus.MISSING
    assert not decision.complete


def test_no_unobserved_continuation_is_added_to_a_duration() -> None:
    fact = MajorDurationFact(source("quorum"), MajorCondition.FAILED, _OBSERVED_NS - 71 * HOUR_NS)
    major = replace(major_facts(), as_of_ns=_AS_OF_NS + 72 * HOUR_NS, quorum=fact)
    assert status(evaluate(major), MajorTrigger.ROLE_QUORUM) is TriggerStatus.CLEAR


def test_actual_policy_changes_the_boundary_without_plan_value_fallbacks() -> None:
    fact = MajorDurationFact(source("dq"), MajorCondition.FAILED, _OBSERVED_NS - 6 * HOUR_NS)
    decision = rollback_triggers(
        original.facts(layer=LearnLayer.STRATEGY_VERSION),
        policy=original.POLICY,
        major=replace(major_facts(), data_quality=fact),
        major_policy=replace(_POLICY, dq_max_hours=Decimal(6)),
    )
    assert status(decision, MajorTrigger.DATA_QUALITY) is TriggerStatus.FIRED
    assert status(
        evaluate(replace(major_facts(), data_quality=fact)), MajorTrigger.DATA_QUALITY
    ) is (TriggerStatus.CLEAR)


def test_quorum_inapplicability_is_explicit_and_dq_cannot_be_waived() -> None:
    fact = MajorDurationFact(source("quorum"), MajorCondition.NOT_APPLICABLE, None)
    assert status(evaluate(replace(major_facts(), quorum=fact)), MajorTrigger.ROLE_QUORUM) is (
        TriggerStatus.NOT_APPLICABLE
    )
    with pytest.raises(ValueError, match="data quality is always applicable"):
        replace(major_facts(), data_quality=fact)


def test_source_identity_availability_and_policy_domains_are_bound() -> None:
    with pytest.raises(ValueError, match="same change and version"):
        replace(major_facts(), version_ref="different")
    with pytest.raises(ValueError, match="available at the original cutoff"):
        replace(major_facts(), as_of_ns=_OBSERVED_NS)
    with pytest.raises(ValueError, match="available after it is observed"):
        replace(source("quorum"), available_ns=_OBSERVED_NS - 1)
    with pytest.raises(ValueError, match="failure onset"):
        MajorDurationFact(source("quorum"), MajorCondition.CLEAR, _OBSERVED_NS)
    with pytest.raises(ValueError, match=r"SYS\.POLICY_INCOMPLETE"):
        replace(_POLICY, quorum_max_hours=Decimal("0.5"))
    with pytest.raises(ValueError, match=r"SYS\.POLICY_INCOMPLETE"):
        rollback_triggers(original.facts(layer=LearnLayer.STRATEGY_VERSION), policy=original.POLICY)
    with pytest.raises(ValueError, match="same frozen policy content"):
        rollback_triggers(
            original.facts(layer=LearnLayer.STRATEGY_VERSION),
            policy=original.POLICY,
            major_policy=replace(_POLICY, policy_hash="ef" * 32),
        )
    with pytest.raises(ValueError, match="only to STRATEGY_VERSION"):
        rollback_triggers(original.facts(), policy=original.POLICY, major_policy=_POLICY)
