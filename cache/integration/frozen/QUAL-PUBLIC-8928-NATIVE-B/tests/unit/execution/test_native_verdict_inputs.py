"""E2 must validate native verdict values before copying, deciding or rechecking."""

from dataclasses import replace
from decimal import Decimal
from typing import Literal, cast

import pytest

from tests.unit.execution import oms_property_inputs as inputs
from trader_domain import exec_machine as machine
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect
from trader_domain.risk_verdict import RiskVerdict, VerdictDecision

type _Boundary = Literal["record", "decision", "recheck"]
type _SnapshotBoundary = Literal["record", "decision", "step"]
_BOUNDARIES: tuple[_Boundary, ...] = ("record", "decision", "recheck")


class _VerdictSubclass(RiskVerdict):
    """A valid schema is still a different native kind at the E2 boundary."""


def _received() -> machine.IntentRecord:
    return replace(
        inputs.approved(), state=machine.IntentState.RECEIVED, verdict=None, approval=None
    )


def _rejected() -> RiskVerdict:
    """Reuse the approved fixture's identity and the existing rejection shape."""
    own = inputs.approved()
    assert own.verdict is not None
    fields = own.verdict.model_dump()
    for name in (
        "approved_quantity",
        "approved_notional_usd",
        "approved_notional_fraction",
        "effective_leverage",
        "margin_type",
        "margin_asset",
        "max_loss_fraction",
        "worst_case_loss_r",
        "risk_reward_net",
        "liq_price_estimate",
        "liq_distance_fraction",
        "liq_required_fraction",
        "cvar_contribution_fraction",
        "valid_until_utc_ns",
        "reservation_id",
    ):
        fields[name] = None
    fields.update(
        effect=IntentEffect.RISK_REDUCING,
        decision=VerdictDecision.REJECTED,
        reason_codes=(RiskCode.CALC_FAILURE,),
        binding_constraint=None,
    )
    return RiskVerdict.model_validate(fields, strict=True)


def _apply(boundary: _Boundary, candidate: object) -> machine.IntentRecord:
    """Send the same supplied value through each public E2 validation site."""
    if boundary == "record":
        return replace(
            _received(),
            state=machine.IntentState.REJECTED,
            verdict=cast("RiskVerdict", candidate),
            approval=None,
        )
    evidence: machine.IntentDecisionEvidence | machine.IntentDispatchEvidence
    if boundary == "decision":
        own = _received()
        evidence = machine.IntentDecisionEvidence(
            own.created_utc_ns, cast("RiskVerdict", candidate), None
        )
    else:
        own = inputs.approved()
        evidence = replace(inputs.tx(own), recheck=cast("RiskVerdict", candidate))
    updated, effects = machine.intent_step(own, evidence)
    assert updated.state is machine.IntentState.REJECTED
    assert effects == (machine.IntentEffectKind.RELEASE_RESERVATION,)
    return updated


@pytest.mark.parametrize("boundary", _BOUNDARIES)
def test_valid_rejected_native_verdict_still_crosses_each_boundary(boundary: _Boundary) -> None:
    result = _apply(boundary, _rejected())
    assert type(result.verdict) is RiskVerdict


@pytest.mark.parametrize("boundary", _BOUNDARIES)
@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("engine_version", 123, id="engine-version-int"),
        pytest.param("inputs_hash", "not-a-sha256", id="malformed-input-hash"),
        pytest.param("dry_run", 0, id="bool-field-int"),
    ],
)
def test_invalid_native_field_is_not_hidden_by_rejected_state(
    boundary: _Boundary, field: str, value: object
) -> None:
    candidate = _rejected()
    object.__setattr__(candidate, field, value)
    with pytest.raises(ValueError, match=r"E2_|validation error"):
        _apply(boundary, candidate)


def _envelope_fault(verdict: RiskVerdict, fault: str) -> object:
    if fault == "mapping":
        return verdict.model_dump()
    if fault == "subclass":
        return _VerdictSubclass.model_validate(verdict.model_dump(), strict=True)
    if fault == "dict-extra":
        verdict.__dict__["unexpected"] = "marker"
    elif fault == "model-extra":
        object.__setattr__(verdict, "__pydantic_extra__", {"unexpected": "marker"})
    elif fault == "private":
        object.__setattr__(verdict, "__pydantic_private__", {"_unexpected": "marker"})
    elif fault == "field-set-extra":
        verdict.__pydantic_fields_set__.add("unexpected")
    else:
        raise AssertionError(f"unknown test fault: {fault}")
    return verdict


@pytest.mark.parametrize("boundary", _BOUNDARIES)
@pytest.mark.parametrize(
    "fault", ["mapping", "subclass", "dict-extra", "model-extra", "private", "field-set-extra"]
)
def test_native_verdict_envelope_is_not_silently_normalized(
    boundary: _Boundary, fault: str
) -> None:
    candidate = _envelope_fault(_rejected(), fault)
    with pytest.raises(ValueError, match=r"E2_|validation error"):
        _apply(boundary, candidate)


def test_same_canonical_hash_does_not_turn_decimal_text_into_native_quantity() -> None:
    own = inputs.approved()
    assert own.verdict is not None
    assert own.approval is not None
    candidate = own.verdict
    original_hash = candidate.verdict_hash
    native_text = candidate.to_record()["approved_quantity"]
    assert type(native_text) is str
    assert own.approval.verdict_hash == original_hash
    object.__setattr__(candidate, "approved_quantity", native_text)

    def require_refusal_before_a_second_serialization() -> None:
        assert candidate.verdict_hash == original_hash
        assert len(emitted) == 1
        assert "field_name='approved_quantity'" in str(emitted[0].message)
        with pytest.raises(ValueError, match=r"E2_|validation error"):
            replace(own, verdict=candidate)
        assert len(emitted) == 1, "native refusal must precede invalid-value serialization"

    with pytest.warns(UserWarning, match="Pydantic serializer warnings:") as emitted:
        require_refusal_before_a_second_serialization()


@pytest.mark.parametrize("boundary", ["record", "decision", "step"])
def test_verdict_snapshot_does_not_retain_caller_or_nested_model_aliases(
    boundary: _SnapshotBoundary,
) -> None:
    candidate = _rejected()
    if boundary == "step":
        own = _apply("record", candidate)
        assert own.verdict is not None
        candidate = own.verdict
        updated, effects = machine.intent_step(own, machine.IntentTimeEvidence(own.created_utc_ns))
        assert effects == ()
    else:
        updated = _apply(boundary, candidate)
    assert updated.verdict is not None
    before = candidate.model_dump()
    before_hash = candidate.verdict_hash
    assert candidate.utilization
    caller_use = candidate.utilization[0]
    assert updated.verdict is not candidate
    assert updated.verdict.utilization[0] is not caller_use
    object.__setattr__(candidate, "engine_version", "caller_mutated")
    object.__setattr__(caller_use, "used", Decimal(0))
    assert updated.verdict.model_dump() == before
    assert updated.verdict.verdict_hash == before_hash
