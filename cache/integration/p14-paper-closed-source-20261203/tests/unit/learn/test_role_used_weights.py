"""Role weight DATA fidelity; native pre-ENTRY bundle/FULL custody is separate.

The refs below are explicitly controlled UNIT DATA. These controls do not claim
an accepted call, bundle publication, actor or financial entry.
"""

from decimal import Decimal
from typing import Literal

import pytest
from pydantic import ValidationError

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_outputs import ObjectionLevel, Stance
from trader_domain.brain_used_weights import UsedRecordRefV1, UsedRoleEvidenceV1
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.learn_records import RoleBrainRecord

D = Decimal
_LEGACY_WEIGHT = D("0.123456789")
Semantics = Literal["PER_HORIZON_FORECAST_POOL", "NOT_APPLICABLE"]


def original_role(
    *,
    role: Role = Role.FORECASTER,
    provider: ProviderId = ProviderId.OLLAMA,
    model: str = "recorded-model",
    weight: Decimal | None = _LEGACY_WEIGHT,
    evidence: UsedRoleEvidenceV1 | None = None,
) -> RoleBrainRecord:
    return RoleBrainRecord(
        role=role,
        provider=provider,
        model=model,
        cli_version="1",
        stance=Stance.LONG,
        probability_up=D(50),
        probability_flat=D(30),
        probability_down=D(20),
        p_tp_first_pct=D(60),
        objection_level=ObjectionLevel.NONE,
        stated_ev_r=None,
        confidence_pct=D(99),
        weight_in_force=weight,
        latency_ns=1,
        dissent=False,
        self_critique_answer_refs=(),
        original_output_ref="unit-original-answer",
        used_weight_evidence=evidence,
    )


def original_evidence(
    *,
    role: Role = Role.FORECASTER,
    provider: ProviderId = ProviderId.OLLAMA,
    model: str = "recorded-model",
    semantics: Semantics = "PER_HORIZON_FORECAST_POOL",
) -> UsedRoleEvidenceV1:
    return UsedRoleEvidenceV1(
        role=role,
        provider=provider,
        account_id="acc_00000000000000000000000000",
        model_id=model,
        request_id="req_00000000000000000000000000",
        numeric_weight_semantics=semantics,
        selected_in_outcome=True,
        plan=UsedRecordRefV1(position=1, prev_hash="0" * 64, record_hash="1" * 64),
        dispatch=UsedRecordRefV1(position=2, prev_hash="1" * 64, record_hash="2" * 64),
        invocation=UsedRecordRefV1(position=3, prev_hash="2" * 64, record_hash="3" * 64),
        call=UsedRecordRefV1(position=4, prev_hash="3" * 64, record_hash="4" * 64),
    )


def test_legacy_scalar_wire_is_the_original_literal_without_a_new_field() -> None:
    record = original_role()
    expected = (
        b'{"cli_version":"1","confidence_pct":"99","dissent":false,'
        b'"latency_ns":1,"model":"recorded-model","objection_level":"NONE",'
        b'"original_output_ref":"unit-original-answer","p_tp_first_pct":"60",'
        b'"probability_down":"20","probability_flat":"30","probability_up":"50",'
        b'"provider":"ollama","role":"FORECASTER","self_critique_answer_refs":[],'
        b'"stance":"LONG","stated_ev_r":null,"weight_in_force":"0.123456789"}'
    )
    assert record.canonical_bytes() == expected
    assert RoleBrainRecord.from_bytes(expected) == record


@pytest.mark.parametrize(
    "weight", [D(0), D("0.000000001"), D("0.123456789123456789123456789123456789"), D(1)]
)
def test_legacy_scalar_keeps_exact_native_decimal_and_zero_is_not_missing(weight: Decimal) -> None:
    record = original_role(weight=weight)
    restored = RoleBrainRecord.from_bytes(record.canonical_bytes())
    assert restored.weight_in_force == weight
    assert restored.used_weight_evidence is None
    document = loads_strict(record.canonical_bytes())
    assert isinstance(document, dict)
    assert "used_weight_evidence" not in document


def test_per_horizon_forecast_evidence_survives_without_choosing_one_scalar() -> None:
    evidence = original_evidence()
    record = original_role(weight=None, evidence=evidence)
    assert record.weight_in_force is None
    assert record.used_weight_evidence == evidence
    restored = RoleBrainRecord.from_bytes(record.canonical_bytes())
    assert restored == record
    retained = restored.used_weight_evidence
    assert retained is not None
    assert retained.numeric_weight_semantics == "PER_HORIZON_FORECAST_POOL"
    assert retained.plan.record_hash == "1" * 64
    assert retained.dispatch.record_hash == "2" * 64
    assert retained.invocation.record_hash == "3" * 64
    assert retained.call.record_hash == "4" * 64
    document = loads_strict(record.canonical_bytes())
    assert isinstance(document, dict)
    assert document["weight_in_force"] is None
    assert document["used_weight_evidence"] == loads_strict(
        evidence.model_dump_json().encode("utf-8")
    )


@pytest.mark.parametrize("role", [Role.BULL, Role.BEAR, Role.RISK, Role.FINAL])
def test_original_advisory_evidence_is_not_applicable_instead_of_a_vote(role: Role) -> None:
    evidence = original_evidence(
        role=role, provider=ProviderId.CODEX_CLI, semantics="NOT_APPLICABLE"
    )
    record = original_role(role=role, provider=ProviderId.CODEX_CLI, weight=None, evidence=evidence)
    assert record.weight_in_force is None
    assert record.used_weight_evidence == evidence
    assert RoleBrainRecord.from_bytes(record.canonical_bytes()) == record


def test_unknown_weight_without_original_role_evidence_still_refuses() -> None:
    with pytest.raises(ValidationError, match="needs original USED role evidence"):
        original_role(weight=None)
    raw = (
        original_role()
        .canonical_bytes()
        .replace(b'"weight_in_force":"0.123456789"', b'"weight_in_force":null')
    )
    with pytest.raises(ValidationError, match="needs original USED role evidence"):
        RoleBrainRecord.from_bytes(raw)


@pytest.mark.parametrize("weight", [D(0), D("0.5"), D(1)])
def test_original_non_scalar_evidence_never_accepts_an_inferred_scalar(weight: Decimal) -> None:
    with pytest.raises(ValidationError, match="has no single scalar weight"):
        original_role(weight=weight, evidence=original_evidence())


@pytest.mark.parametrize(
    "evidence",
    [
        original_evidence(role=Role.BULL, semantics="NOT_APPLICABLE"),
        original_evidence(provider=ProviderId.CODEX_CLI),
        original_evidence(model="another-recorded-model"),
    ],
)
def test_non_scalar_source_must_describe_the_same_role_provider_and_model(
    evidence: UsedRoleEvidenceV1,
) -> None:
    with pytest.raises(ValidationError, match="same role, provider and model"):
        original_role(weight=None, evidence=evidence)


def test_forecaster_cannot_be_relabelled_as_advisory_not_applicable() -> None:
    with pytest.raises(ValidationError, match="separate original per-horizon pools"):
        original_role(weight=None, evidence=original_evidence(semantics="NOT_APPLICABLE"))


@pytest.mark.parametrize("role", [Role.BULL, Role.BEAR, Role.RISK, Role.FINAL])
def test_advisory_role_cannot_be_relabelled_as_a_forecast_pool(role: Role) -> None:
    with pytest.raises(ValidationError, match="no original numeric voting weight"):
        original_role(role=role, weight=None, evidence=original_evidence(role=role))


@pytest.mark.parametrize("role", [Role.SCREENER, Role.PORTFOLIO])
def test_unrecorded_role_semantics_are_not_manufactured(role: Role) -> None:
    with pytest.raises(ValidationError, match="no recorded non-scalar weight semantics"):
        original_role(
            role=role,
            weight=None,
            evidence=original_evidence(role=role, semantics="NOT_APPLICABLE"),
        )


def test_original_probability_validation_still_applies_to_native_weight_evidence() -> None:
    record = original_role(weight=None, evidence=original_evidence())
    document = loads_strict(record.canonical_bytes())
    assert isinstance(document, dict)
    document["probability_up"] = "49"
    with pytest.raises(ValidationError, match="probabilities sum to 100"):
        RoleBrainRecord.from_bytes(canonical_bytes(document))
