"""Promotion import/wire compatibility; schema DATA supplies no producer or authority."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from trader.learn.promote import models as legacy
from trader_domain import promotion_models as neutral
from trader_domain.promo_desk import DeskVerdict
from trader_domain.promo_stage import Stage

_VERSION = "strategy@v1.0#01234567"
_GATE_WIRE = (
    b'{"candidate_ids":["strategy@v1.0#01234567"],"family_id":"family1",'
    b'"gate":"observe_to_paper","niche_id":"niche1","policy_ref":"policy1",'
    b'"recorded_ns":100,"sources":[{"artifact_id":"family1","audit_sequence":1,'
    b'"kind":"FAMILY","payload_sha256":'
    b'"0000000000000000000000000000000000000000000000000000000000000000"}],'
    b'"trigger":"EVAL_INTERVAL","version_id":"strategy@v1.0#01234567"}'
)
_START_WIRE = (
    b'{"candidate_ids":["strategy@v1.0#01234567"],"family_id":null,'
    b'"kind":"START_OBSERVE","niche_id":"niche1","policy_ref":"policy1",'
    b'"readiness_ref":null,"recorded_ns":100,'
    b'"registration_ref":"strategy@v1.0#01234567","sources":[],'
    b'"version_id":"strategy@v1.0#01234567"}'
)
_HOLD_WIRE = (
    b'{"audit_sequence":1,"input_id":"input1","kind":"UNINITIALIZED_HOLD",'
    b'"missing_owners":["POLICY_OWNER"],"niche_id":"niche1","niche_revision":0,'
    b'"observed_utc_ns":100,"operation_id":"operation1","reason":"SOURCE_UNAVAILABLE",'
    b'"revision":0,"verdict":"HOLD","version_id":"strategy@v1.0#01234567"}'
)
_STAGE_WIRE = (
    b'{"current_niche_revision":1,"niche_id":"niche1","observed_utc_ns":100,'
    b'"original_audit_sequence":1,"payload_sha256":'
    b'"0000000000000000000000000000000000000000000000000000000000000000",'
    b'"prm_record_id":"prm_00000000000000000000000000","revision":1,'
    b'"stage":"FULL_LIVE","stage_entered_ns":100,'
    b'"version_id":"strategy@v1.0#01234567"}'
)


def test_legacy_public_dtos_and_codecs_are_the_same_objects() -> None:
    assert legacy.PromotionInput is neutral.PromotionInput
    assert legacy.ObserveStartInput is neutral.ObserveStartInput
    assert legacy.PromotionStageAssignment is neutral.PromotionStageAssignment
    assert legacy.SourceReference is neutral.SourceReference
    assert legacy.DeskVerdict is DeskVerdict
    assert legacy.Stage is Stage
    assert legacy.decode_promotion_input is neutral.decode_promotion_input
    assert legacy.decode_promotion_result is neutral.decode_promotion_result


def test_original_gate_and_uninitialized_hold_literal_wires_keep_their_identity() -> None:
    old_command: legacy.PromotionCommand = neutral.decode_promotion_input(_GATE_WIRE)
    new_command: neutral.PromotionCommand = legacy.decode_promotion_input(_GATE_WIRE)
    assert isinstance(old_command, legacy.PromotionInput)
    assert isinstance(new_command, neutral.PromotionInput)
    assert old_command.canonical_bytes() == _GATE_WIRE
    assert new_command.canonical_bytes() == _GATE_WIRE

    old_result: legacy.StoredPromotionResult = neutral.decode_promotion_result(_HOLD_WIRE)
    new_result: neutral.StoredPromotionResult = legacy.decode_promotion_result(_HOLD_WIRE)
    assert isinstance(old_result, legacy.UninitializedPromotionResult)
    assert isinstance(new_result, neutral.UninitializedPromotionResult)
    assert old_result.canonical_bytes() == _HOLD_WIRE
    assert new_result.canonical_bytes() == _HOLD_WIRE
    assert old_result.revision == 0
    assert old_result.verdict is DeskVerdict.HOLD


def test_original_bootstrap_and_historical_stage_literal_wires_are_preserved() -> None:
    start = legacy.decode_promotion_input(_START_WIRE)
    assert isinstance(start, neutral.ObserveStartInput)
    assert start.canonical_bytes() == _START_WIRE
    assert start.registration_ref == _VERSION
    assert start.readiness_ref is None
    assert start.sources == ()

    assignment = legacy.PromotionStageAssignment.from_bytes(_STAGE_WIRE)
    assert assignment.canonical_bytes() == _STAGE_WIRE
    assert assignment.stage is Stage.FULL_LIVE
    assert assignment.observed_utc_ns == 100
    assert assignment.original_audit_sequence == 1


def test_native_full_cohort_bound_and_reference_domains_remain_validated() -> None:
    start = neutral.decode_promotion_input(_START_WIRE)
    assert isinstance(start, neutral.ObserveStartInput)
    candidates = tuple(sorted(f"strategy@v{index}.0#01234567" for index in range(81)))
    request = legacy.ObserveStartInput.model_validate(
        {**start.model_dump(mode="python"), "candidate_ids": candidates}
    )
    assert request.candidate_ids == candidates
    assert len(request.candidate_ids) == 81

    oversized = tuple(sorted(f"strategy@v{index}.0#01234567" for index in range(82)))
    with pytest.raises(ValidationError) as error:
        legacy.ObserveStartInput.model_validate(
            {**start.model_dump(mode="python"), "candidate_ids": oversized}
        )
    assert any(
        detail["loc"] == ("candidate_ids",) and detail["type"] == "too_long"
        for detail in error.value.errors()
    )

    coordinates = {"audit_sequence": 1, "payload_sha256": "0" * 64}
    strategy = legacy.SourceReference.model_validate(
        {**coordinates, "kind": neutral.SourceKind.STRATEGY, "artifact_id": _VERSION}
    )
    assert strategy.artifact_id == _VERSION
    opaque = "paper@v1.0#01234567/window"
    paper = legacy.SourceReference.model_validate(
        {**coordinates, "kind": neutral.SourceKind.PAPER_GATE, "artifact_id": opaque}
    )
    assert paper.artifact_id == opaque
    with pytest.raises(ValidationError):
        legacy.SourceReference.model_validate(
            {**coordinates, "kind": neutral.SourceKind.POLICY, "artifact_id": _VERSION}
        )
