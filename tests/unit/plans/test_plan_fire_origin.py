"""FIRE envelopes preserve the existing financial and management byte contracts."""

import pytest

from tests.unit.plans.test_plan_intent import execution_record
from trader_domain.canonical_json import canonical_bytes
from trader_domain.plan_fire import (
    ORIGIN_V1,
    ORIGIN_V2,
    ORIGIN_V3,
    financial_plan_origin,
    split_plan_origin,
)
from trader_domain.plan_records import PendingPlanFire, PlanTransition


def _legacy(*, management: bool) -> dict[str, object]:
    # Opaque payloads here are deliberately NOT financial approvals. The original
    # P5 model validator still validates these six fields after this projection.
    result: dict[str, object] = {
        "format": ORIGIN_V2 if management else ORIGIN_V1,
        "approval_json": "{}",
        "spec_json": "{}",
        "facts_json": "{}",
        "request_json": "{}",
        "record_json": "{}",
    }
    if management:
        result["management_entry_json"] = canonical_bytes({"retained": "historical-data"}).decode()
    return result


def _batch() -> PendingPlanFire:
    record = execution_record()
    return PendingPlanFire(
        transitions=(PlanTransition(previous_revision=record.revision - 1, record=record),)
    )


@pytest.mark.parametrize("management", [False, True])
def test_existing_origin_versions_are_returned_byte_for_byte(management: bool) -> None:
    original = canonical_bytes(_legacy(management=management))
    assert split_plan_origin(original) == (original, None)


@pytest.mark.parametrize("management", [False, True])
def test_fire_preserves_the_exact_preexisting_envelope_and_pending_batch(management: bool) -> None:
    original = _legacy(management=management)
    batch = _batch()
    extended = {
        **original,
        "format": ORIGIN_V3,
        "pending_plan_fire_json": batch.canonical_bytes().decode("ascii"),
    }
    raw = canonical_bytes(extended)
    base, decoded = split_plan_origin(raw)
    assert base == canonical_bytes(original)
    assert decoded == batch
    assert decoded is not None
    assert decoded.intent == batch.intent
    assert financial_plan_origin(raw) == canonical_bytes(_legacy(management=False))
    assert raw == canonical_bytes(extended)  # projection never replaces the full stored envelope


def test_fire_cannot_reuse_the_existing_management_version_number() -> None:
    row = _legacy(management=False)
    row["format"] = ORIGIN_V2
    row["pending_plan_fire_json"] = _batch().canonical_bytes().decode("ascii")
    with pytest.raises(ValueError, match="unsupported shape"):
        split_plan_origin(canonical_bytes(row))


def test_fire_requires_a_valid_retained_transition_not_only_a_version_label() -> None:
    row = _legacy(management=True)
    row["format"] = ORIGIN_V3
    row["pending_plan_fire_json"] = '{"transitions":[]}'
    with pytest.raises(ValueError, match="transitions"):
        split_plan_origin(canonical_bytes(row))
