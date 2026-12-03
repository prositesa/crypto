"""Synthetic original-document adapter controls; no native producer acceptance is claimed."""

import hashlib
from dataclasses import replace
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.learn import test_learn_rollback as original
from trader.learn.gate.major import (
    OriginalMajorSource,
    evaluate_major,
    major_policy_from_values,
    read_major_facts,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.learn_rollback import (
    DAY_NS,
    MAJOR_TRIGGER_ORDER,
    MajorCondition,
    MajorPolicy,
    MajorTrigger,
    RollbackAction,
    TriggerStatus,
)
from trader_domain.learn_vocab import LearnLayer

_OBSERVED_NS = 60 * DAY_NS
_AS_OF_NS = _OBSERVED_NS + 1
_POLICY = MajorPolicy(original.POLICY.policy_hash, Decimal(30), Decimal(72), Decimal(12))


def source(payload: dict[str, object], **changes: object) -> OriginalMajorSource:
    source_ref = f"synthetic:{payload['kind']}"
    document = {
        "schema_version": 1,
        "clock_domain": "CORE_UTC_NS",
        "source_ref": source_ref,
        "change_ref": original.CHANGE,
        "version_ref": "major-v1",
        "observed_ns": _OBSERVED_NS,
        "available_ns": _AS_OF_NS,
        "payload": payload,
        **changes,
    }
    raw = canonical_bytes(document)
    return OriginalMajorSource(source_ref, hashlib.sha256(raw).hexdigest(), raw)


def read(*sources: OriginalMajorSource) -> object:
    return read_major_facts(
        sources, change_ref=original.CHANGE, version_ref="major-v1", as_of_ns=_AS_OF_NS
    )


def test_original_identity_hash_times_and_missing_sources_are_kept() -> None:
    original_source = source({"kind": "PROTECTION", "condition": "FAILED"})
    facts = read_major_facts(
        (original_source,),
        change_ref=original.CHANGE,
        version_ref="major-v1",
        as_of_ns=_AS_OF_NS,
    )
    assert facts.protection is not None
    assert facts.protection.condition is MajorCondition.FAILED
    assert facts.protection.source.source_ref == original_source.source_ref
    assert facts.protection.source.source_sha256 == original_source.source_sha256
    assert facts.protection.source.observed_ns == _OBSERVED_NS
    assert facts.protection.source.available_ns == _AS_OF_NS
    assert facts.execution is None
    assert facts.quorum is None
    assert facts.data_quality is None
    decision = evaluate_major(
        original.facts(layer=LearnLayer.STRATEGY_VERSION),
        originals=(original_source,),
        version_ref="major-v1",
        as_of_ns=_AS_OF_NS,
        policy=original.POLICY,
        major_policy=_POLICY,
    )
    assert decision.component_action is RollbackAction.OFF
    assert decision.missing == MAJOR_TRIGGER_ORDER[1:]


def test_complete_execution_query_and_explicit_current_conditions_feed_the_same_reducer() -> None:
    inputs = (
        source({"kind": "PROTECTION", "condition": "CLEAR"}),
        source(
            {
                "kind": "EXECUTION",
                "coverage": "COMPLETE",
                "window_start_ns": _OBSERVED_NS - 30 * DAY_NS,
                "window_end_ns": _OBSERVED_NS,
                "last_incident_ns": None,
            }
        ),
        source({"kind": "ROLE_QUORUM", "condition": "NOT_APPLICABLE", "since_ns": None}),
        source({"kind": "DATA_QUALITY", "condition": "CLEAR", "since_ns": None}),
    )
    decision = evaluate_major(
        original.facts(layer=LearnLayer.STRATEGY_VERSION),
        originals=inputs,
        version_ref="major-v1",
        as_of_ns=_AS_OF_NS,
        policy=original.POLICY,
        major_policy=_POLICY,
    )
    assert decision.complete
    assert decision.component_action is RollbackAction.NONE
    quorum = next(row for row in decision.rows if row.trigger is MajorTrigger.ROLE_QUORUM)
    assert quorum.status is TriggerStatus.NOT_APPLICABLE


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"change_ref": "other-change"}, "same change and version"),
        ({"version_ref": "other-version"}, "same change and version"),
        ({"available_ns": _AS_OF_NS + 1}, "available at the original cutoff"),
        ({"observed_ns": _AS_OF_NS + 1}, "available after it is observed"),
        ({"source_ref": "other-source"}, "ORIGINAL_SOURCE_REF_MISMATCH"),
    ],
)
def test_original_change_version_availability_and_reference_mismatches_refuse(
    changes: dict[str, object], expected: str
) -> None:
    document = source({"kind": "PROTECTION", "condition": "CLEAR"}, **changes)
    with pytest.raises(ValueError, match=expected):
        read(document)


def test_hash_roster_canonical_bytes_and_source_size_are_boundary_checks() -> None:
    document = source({"kind": "PROTECTION", "condition": "CLEAR"})
    with pytest.raises(ValueError, match="HASH_MISMATCH"):
        read(replace(document, source_sha256="00" * 32))
    with pytest.raises(ValueError, match="SOURCE_DUPLICATE"):
        read(document, document)
    OriginalMajorSource("synthetic:at-limit", "ab" * 32, b"x" * 262_144)
    too_large = b"x" * 262_145
    with pytest.raises(ValueError, match="SOURCE_SIZE_REFUSED"):
        OriginalMajorSource("synthetic:large", "ab" * 32, too_large)
    spaced = b" " + document.document
    with pytest.raises(ValueError, match="CANONICAL_REQUIRED"):
        read(replace(document, document=spaced, source_sha256=hashlib.sha256(spaced).hexdigest()))


def test_extra_healthy_flag_and_duplicate_json_never_create_a_clear_measurement() -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        read(source({"kind": "PROTECTION", "condition": "UNKNOWN", "healthy": True}))
    duplicate = b'{"source_ref":"synthetic:a","source_ref":"synthetic:b"}'
    with pytest.raises(ValueError, match="key occurs twice"):
        read(OriginalMajorSource("synthetic:a", hashlib.sha256(duplicate).hexdigest(), duplicate))


def test_a_foreign_clock_domain_is_refused_before_major_fact_construction() -> None:
    document = source({"kind": "PROTECTION", "condition": "CLEAR"}, clock_domain="MONOTONIC_NS")
    with pytest.raises(ValidationError, match="literal_error"):
        read(document)


def test_policy_adapter_requires_each_actual_effective_key_and_exact_types() -> None:
    values = {
        "promo.demote.exec_incidents.window_days": Decimal(30),
        "promo.demote.aal.max_hours": Decimal(72),
        "promo.demote.dq.max_hours": Decimal(12),
    }
    assert major_policy_from_values(values, policy_hash=original.POLICY.policy_hash) == _POLICY
    custom = {**values, "promo.demote.dq.max_hours": Decimal(6)}
    assert major_policy_from_values(
        custom, policy_hash=original.POLICY.policy_hash
    ).dq_max_hours == (Decimal(6))
    for absent in values:
        missing = {key: value for key, value in values.items() if key != absent}
        with pytest.raises(ValueError, match=r"SYS\.POLICY_INCOMPLETE"):
            major_policy_from_values(missing, policy_hash=original.POLICY.policy_hash)
    with pytest.raises(ValueError, match=r"SYS\.POLICY_INCOMPLETE"):
        major_policy_from_values(
            {**values, "promo.demote.dq.max_hours": True}, policy_hash=original.POLICY.policy_hash
        )
