"""Original producer inputs and sealed trace DATA; not native trace capture/custody proof."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

import pytest

from tests.unit.risk.engine_support import entry_case, without_guard
from tests.unit.risk.support import ULID_B
from tests.unit.risk.test_cash_requirement import _fees
from tests.unit.risk.test_reservation_factory import _case as reservation_case
from trader_domain import risk_evaluate
from trader_domain.canonical_json import canonical_bytes
from trader_domain.learn_entry import (
    EntryMissingReason,
    EntryProjectionError,
    EntryRiskProjection,
    project_entry,
)
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_intent import OrderKind, SizingBasis, parse_intent_json
from trader_domain.risk_records import GENESIS_HASH, content_hash, plain_object
from trader_domain.risk_sizing import EffectiveRisk, KellyPhase, effective_risk_fraction
from trader_domain.risk_trace import UsedKellyState, UsedRiskMultiplier, UsedRiskTrace
from trader_domain.risk_verdict import (
    ApprovedOrderIntent,
    RiskVerdict,
    VerdictDecision,
    check_record,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from tests.unit.risk.engine_support import EngineCase
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_records import RiskCheckRecord


D = Decimal


def changed_intent(case: EngineCase, **updates: object) -> EngineCase:
    original = case[0]
    document = original.model_dump(mode="json") | updates
    intent = parse_intent_json(canonical_bytes(document))
    # Keep the original six immutable evaluation operands; change only the
    # explicit intent under test, without querying a current account or clock.
    return intent, case[1], case[2], case[3], case[4], case[5]


def produced(
    case: EngineCase | None = None,
) -> tuple[TradeIntent, RiskVerdict, ApprovedOrderIntent, RiskCheckRecord]:
    originals = entry_case() if case is None else case
    answer = evaluate(*originals)
    assert answer.verdict.decision in {
        VerdictDecision.APPROVED,
        VerdictDecision.APPROVED_CLIPPED,
    }
    assert answer.approval is not None
    answer.approval.verify()
    record = check_record(
        originals[0],
        answer.verdict,
        prev_hash=GENESIS_HASH,
        at_utc_ns=originals[1].now_utc_ns,
    )
    record.verify()
    return originals[0], answer.verdict, answer.approval, record


def test_projects_original_requested_and_approved_risk_without_using_notional() -> None:
    intent, verdict, approval, record = produced()
    projected = project_entry(intent, verdict, approval, risk_record=record)
    assert projected.requested_sizing_basis is SizingBasis.RISK_FRACTION
    assert projected.requested_sizing_value == D("0.00015")
    assert projected.requested_risk_fraction == D("0.00015")
    assert projected.approved_risk_fraction == verdict.max_loss_fraction
    assert projected.approved_risk_fraction != verdict.approved_notional_fraction
    assert projected.intent_id == intent.intent_id
    assert projected.intent_sha256 == content_hash(plain_object(intent))
    assert projected.strategy_version_id == intent.strategy_version_id
    assert projected.decision_id == intent.decision_id
    assert projected.key == intent.instrument_key
    assert projected.verdict_hash == verdict.verdict_hash
    assert projected.approval_hash == approval.approval_hash
    assert projected.risk_record_hash == record.record_hash
    assert projected.risk_record_at_utc_ns == record.at_utc_ns
    assert projected.limit_set_hash == verdict.limit_set_hash
    assert projected.inputs_hash == verdict.inputs_hash
    assert projected.policy_hash == verdict.policy_hash
    assert projected.derived_hash == verdict.derived_hash
    assert approval.provenance is not None
    assert projected.provenance_sha256 == content_hash(plain_object(approval.provenance))


def test_unrecorded_named_brakes_and_kelly_do_not_acquire_neutral_defaults() -> None:
    intent, verdict, approval, record = produced()
    projected = project_entry(intent, verdict, approval, risk_record=record)
    assert projected.multiplier_chain is None
    assert projected.m_learn is None
    assert projected.kelly_phase is None
    assert projected.kelly_state_ref is None
    assert projected.missing == (
        EntryMissingReason.MULTIPLIER_CHAIN_NOT_RECORDED,
        EntryMissingReason.M_LEARN_NOT_RECORDED,
        EntryMissingReason.KELLY_PHASE_NOT_RECORDED,
        EntryMissingReason.KELLY_STATE_REF_NOT_RECORDED,
        EntryMissingReason.DECISION_CONTEXT_NOT_RECORDED,
    )
    assert projected.decision_context_sha256 is None


def test_notional_request_stays_a_notional_request_without_a_new_risk_conversion() -> None:
    case = changed_intent(entry_case(), sizing={"basis": "NOTIONAL_FRACTION", "value": "0.01"})
    intent, verdict, approval, record = produced(case)
    projected = project_entry(intent, verdict, approval, risk_record=record)
    assert projected.requested_sizing_basis is SizingBasis.NOTIONAL_FRACTION
    assert projected.requested_sizing_value == D("0.01")
    assert projected.requested_risk_fraction is None
    assert EntryMissingReason.REQUESTED_RISK_REQUIRES_ORIGINAL_CONVERSION in projected.missing
    assert projected.approved_risk_fraction == verdict.max_loss_fraction


def test_a_clipped_original_retains_the_actual_verdict_fraction() -> None:
    case = changed_intent(entry_case(), sizing={"basis": "RISK_FRACTION", "value": "0.01"})
    intent, verdict, approval, record = produced(case)
    assert verdict.decision is VerdictDecision.APPROVED_CLIPPED
    projected = project_entry(intent, verdict, approval, risk_record=record)
    assert projected.requested_risk_fraction == D("0.01")
    assert projected.approved_risk_fraction == verdict.max_loss_fraction
    assert projected.approved_risk_fraction is not None
    assert projected.approved_risk_fraction < projected.requested_risk_fraction


def test_original_policy_hash_does_not_reconstruct_or_name_missing_factors() -> None:
    case = changed_intent(entry_case(), sizing={"basis": "RISK_FRACTION", "value": "0.01"})
    policy = replace(case[5], downward_multipliers=(D("0.8"), D("0.8")))
    originals = case[0], case[1], case[2], case[3], case[4], policy
    intent, verdict, approval, record = produced(originals)
    projected = project_entry(intent, verdict, approval, risk_record=record)
    assert projected.policy_hash == policy.policy_hash
    assert projected.multiplier_chain is None
    assert projected.m_learn is None
    assert EntryMissingReason.MULTIPLIER_CHAIN_NOT_RECORDED in projected.missing
    assert EntryMissingReason.M_LEARN_NOT_RECORDED in projected.missing


@pytest.mark.parametrize(
    "updates",
    [
        {"sizing": {"basis": "RISK_FRACTION", "value": "0.00014"}},
        {"entry_price": "82761.00"},
        {"decision_id": f"dec_{ULID_B}"},
        {"created_utc_ns": entry_case()[0].created_utc_ns + 1},
    ],
    ids=["size", "planned-price", "decision", "creation-time"],
)
def test_full_original_binding_refuses_different_content_with_the_same_intent_id(
    updates: dict[str, object],
) -> None:
    originals = entry_case()
    intent, verdict, approval, record = produced(originals)
    changed = changed_intent(originals, **updates)[0]
    assert changed.intent_id == intent.intent_id
    with pytest.raises(EntryProjectionError, match="ORIGINAL_FULL_INTENT_CHANGED"):
        project_entry(changed, verdict, approval, risk_record=record)


def test_actual_approval_for_another_entry_is_refused_by_the_original_gate_contract() -> None:
    intent, verdict, _approval, record = produced()
    other = changed_intent(entry_case(), strategy_version_id="other_vol@v1.2#9f3a1c22")
    other_intent, _other_verdict, other_approval, _other_record = produced(other)
    assert other_intent.intent_id != intent.intent_id
    with pytest.raises(ValueError, match="approval belongs to another verdict"):
        project_entry(intent, verdict, other_approval, risk_record=record)


def test_actual_verdict_from_another_original_policy_cannot_replace_the_recorded_one() -> None:
    originals = entry_case()
    intent, _verdict, approval, record = produced(originals)
    policy = replace(originals[5], engine_version="other-public-risk-version")
    other = originals[0], originals[1], originals[2], originals[3], originals[4], policy
    _intent, other_verdict, _approval, _record = produced(other)
    with pytest.raises(EntryProjectionError, match="ORIGINAL_VERDICT_CHANGED"):
        project_entry(intent, other_verdict, approval, risk_record=record)


def test_an_original_rejected_evaluation_is_not_an_entry_projection() -> None:
    originals = entry_case()
    intent, _verdict, approval, _record = produced(originals)
    rejected = evaluate(*originals[:5], without_guard(originals[5]))
    assert rejected.verdict.decision is VerdictDecision.REJECTED
    record = check_record(
        intent,
        rejected.verdict,
        prev_hash=GENESIS_HASH,
        at_utc_ns=originals[1].now_utc_ns,
    )
    with pytest.raises(EntryProjectionError, match="ACCEPTED_OPENING_VERDICT_REQUIRED"):
        project_entry(intent, rejected.verdict, approval, risk_record=record)


def test_an_original_dry_run_never_acquires_an_entry_projection() -> None:
    originals = entry_case()
    intent, _verdict, approval, _record = produced(originals)
    preview = evaluate(*originals[:5], replace(originals[5], dry_run=True))
    assert preview.verdict.dry_run
    assert preview.approval is None
    record = check_record(
        intent,
        preview.verdict,
        prev_hash=GENESIS_HASH,
        at_utc_ns=originals[1].now_utc_ns,
    )
    with pytest.raises(EntryProjectionError, match="ACCEPTED_OPENING_VERDICT_REQUIRED"):
        project_entry(intent, preview.verdict, approval, risk_record=record)


def test_a_marketable_worst_price_does_not_become_a_planned_entry() -> None:
    # Reuse the approved MARKET request from test_cash_requirement: the original
    # 100 notional is above the captured 50 minimum without changing its limits.
    case = changed_intent(
        _fees(reservation_case()), order_kind="MARKET", entry_price=None, time_in_force=None
    )
    intent, verdict, approval, record = produced(case)
    assert intent.order_kind is OrderKind.MARKET
    assert intent.entry_price is None
    assert approval.order_kind is OrderKind.LIMIT
    assert approval.entry_price is not None
    projected = project_entry(intent, verdict, approval, risk_record=record)
    assert projected.intent_sha256 == content_hash(plain_object(intent))
    assert record.intent["entry_price"] is None
    assert projected.requested_risk_fraction is None
    assert projected.approved_risk_fraction == verdict.max_loss_fraction
    assert projected.kelly_phase is None


def test_canonical_projection_round_trip_preserves_explicit_missing_data() -> None:
    intent, verdict, approval, record = produced()
    original = project_entry(intent, verdict, approval, risk_record=record)
    read_back = EntryRiskProjection.from_bytes(original.canonical_bytes())
    assert read_back == original
    assert read_back.multiplier_chain is None
    assert read_back.kelly_phase is None
    assert read_back.missing == original.missing


def sealed_trace_inputs(
    originals: tuple[TradeIntent, RiskVerdict, ApprovedOrderIntent, RiskCheckRecord],
    trace: UsedRiskTrace,
) -> tuple[TradeIntent, RiskVerdict, ApprovedOrderIntent, RiskCheckRecord]:
    """Use the existing constructors/seals for explicit trace DATA, without claiming capture."""
    intent, original_verdict, original_approval, original_record = originals
    verdict = RiskVerdict.from_record(
        original_verdict.to_record() | {"used_risk_trace": plain_object(trace)}
    )
    approval = ApprovedOrderIntent.model_validate(
        original_approval.model_dump()
        | {
            "verdict_hash": verdict.verdict_hash,
            "used_risk_trace": trace,
            "approval_hash": "",
        }
    ).sealed()
    record = check_record(
        intent, verdict, prev_hash=GENESIS_HASH, at_utc_ns=original_record.at_utc_ns
    )
    approval.verify()
    record.verify()
    assert approval.verdict_hash == verdict.verdict_hash
    assert record.used_risk_trace == verdict.used_risk_trace == approval.used_risk_trace
    return intent, verdict, approval, record


def trace_data(
    intent: TradeIntent, *, phase: KellyPhase, source: Literal["KERNEL_START", "STORED_BUCKET"]
) -> UsedRiskTrace:
    assert intent.sizing is not None
    # Explicit test inputs to the original typed trace constructor; they are not
    # an assertion that this carrier's unmodified evaluate captured a trace.
    return UsedRiskTrace(
        strategy_version_id=intent.strategy_version_id,
        requested_sizing_basis=intent.sizing.basis,
        requested_sizing_value=intent.sizing.value,
        requested_risk_fraction=intent.sizing.value,
        kelly=UsedKellyState(
            source=source,
            phase=phase,
            cap=D("0.002"),
            trades=100,
            last_step_utc_ns=1,
            state_ref=None,
        ),
        kelly_cap=D("0.002"),
        per_trade_cap=D("0.005"),
        reentry_cap=None,
        multipliers=(
            UsedRiskMultiplier(name="policy_downward_1", value=D("0.8")),
            UsedRiskMultiplier(name="policy_downward_0", value=D("0.5")),
        ),
        brake=D("0.4"),
        effective_risk_fraction=D("0.00006"),
        binding_constraint=None,
    )


@pytest.mark.parametrize(
    ("source", "phase"),
    [("KERNEL_START", KellyPhase.BOOTSTRAP), ("STORED_BUCKET", KellyPhase.ACTIVE)],
)
def test_sealed_trace_copies_original_order_phase_and_full_operands_without_learning_refs(
    source: Literal["KERNEL_START", "STORED_BUCKET"],
    phase: KellyPhase,
) -> None:
    originals = produced()
    trace = trace_data(originals[0], phase=phase, source=source)
    intent, verdict, approval, record = sealed_trace_inputs(originals, trace)

    projected = project_entry(intent, verdict, approval, risk_record=record)

    assert projected.used_risk_trace == record.used_risk_trace == trace
    assert projected.multiplier_chain == trace.multipliers
    assert projected.multiplier_chain is not None
    assert tuple((item.name, item.value) for item in projected.multiplier_chain) == (
        ("policy_downward_1", D("0.8")),
        ("policy_downward_0", D("0.5")),
    )
    assert all(isinstance(item, UsedRiskMultiplier) for item in projected.multiplier_chain)
    assert projected.requested_risk_fraction == trace.requested_risk_fraction
    assert projected.approved_risk_fraction == verdict.max_loss_fraction
    assert projected.kelly_phase is phase
    assert projected.kelly_state_ref == record.record_hash
    assert trace.kelly.state_ref is None
    assert record.used_risk_trace is not None
    assert record.used_risk_trace.kelly.state_ref is None
    assert projected.m_learn is None
    assert projected.missing == (
        EntryMissingReason.M_LEARN_NOT_RECORDED,
        EntryMissingReason.DECISION_CONTEXT_NOT_RECORDED,
    )
    assert EntryRiskProjection.from_bytes(projected.canonical_bytes()) == projected


def test_actual_notional_conversion_is_copied_from_the_sealed_record_without_recalculation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = changed_intent(entry_case(), sizing={"basis": "NOTIONAL_FRACTION", "value": "0.02"})
    original = effective_risk_fraction
    seen: list[
        tuple[Decimal, Decimal, Decimal, tuple[Decimal, ...], Decimal | None, EffectiveRisk]
    ] = []

    def observe(
        *,
        requested: Decimal,
        kelly_cap: Decimal,
        per_trade_cap: Decimal,
        multipliers: Sequence[Decimal],
        reentry_cap: Decimal | None,
    ) -> EffectiveRisk:
        result = original(
            requested=requested,
            kelly_cap=kelly_cap,
            per_trade_cap=per_trade_cap,
            multipliers=multipliers,
            reentry_cap=reentry_cap,
        )
        seen.append((requested, kelly_cap, per_trade_cap, tuple(multipliers), reentry_cap, result))
        return result

    with monkeypatch.context() as patch:
        patch.setattr(risk_evaluate, "effective_risk_fraction", observe)
        originals = produced(case)
    assert len(seen) == 1
    request, kelly_cap, cap, factors, reentry, effective = seen[0]
    assert D(0) < request < D("0.02")
    intent = originals[0]
    assert intent.sizing is not None
    trace = UsedRiskTrace(
        strategy_version_id=intent.strategy_version_id,
        requested_sizing_basis=intent.sizing.basis,
        requested_sizing_value=intent.sizing.value,
        requested_risk_fraction=request,
        kelly=UsedKellyState(
            source="KERNEL_START",
            phase=KellyPhase.BOOTSTRAP,
            cap=kelly_cap,
            trades=0,
            last_step_utc_ns=case[1].now_utc_ns,
        ),
        kelly_cap=kelly_cap,
        per_trade_cap=cap,
        reentry_cap=reentry,
        multipliers=tuple(
            UsedRiskMultiplier(name=f"provided_operand_{index}", value=value)
            for index, value in enumerate(factors)
        ),
        brake=effective.brake,
        effective_risk_fraction=effective.fraction,
        binding_constraint=effective.binding,
    )
    intent, verdict, approval, record = sealed_trace_inputs(originals, trace)
    projected = project_entry(intent, verdict, approval, risk_record=record)
    assert projected.requested_sizing_value == D("0.02")
    assert projected.requested_risk_fraction == request
    assert projected.multiplier_chain == trace.multipliers
    assert EntryMissingReason.REQUESTED_RISK_REQUIRES_ORIGINAL_CONVERSION not in projected.missing
    assert len(seen) == 1


def test_a_differently_sealed_approval_trace_is_refused_even_with_the_same_verdict_reference() -> (
    None
):
    originals = produced()
    trace = trace_data(originals[0], phase=KellyPhase.BOOTSTRAP, source="KERNEL_START")
    intent, verdict, approval, record = sealed_trace_inputs(originals, trace)
    other_trace = trace_data(intent, phase=KellyPhase.ACTIVE, source="STORED_BUCKET")
    other = ApprovedOrderIntent.model_validate(
        approval.model_dump()
        | {
            "used_risk_trace": other_trace,
            "approval_hash": "",
        }
    ).sealed()
    other.verify()
    record.verify()
    assert other.verdict_hash == verdict.verdict_hash
    with pytest.raises(EntryProjectionError, match="APPROVAL_USED_RISK_TRACE_CHANGED"):
        project_entry(intent, verdict, other, risk_record=record)


def test_native_multiplier_exact_decimal_width_is_not_coerced_to_a_learning_record() -> None:
    originals = produced()
    original = trace_data(originals[0], phase=KellyPhase.ACTIVE, source="STORED_BUCKET")
    value = D("0." + "0" * 600 + "1")
    trace = UsedRiskTrace.model_validate(
        original.model_dump()
        | {
            "multipliers": (
                UsedRiskMultiplier(name="owner_operand_without_a_learning_source", value=value),
            ),
        }
    )
    intent, verdict, approval, record = sealed_trace_inputs(originals, trace)
    projected = project_entry(intent, verdict, approval, risk_record=record)
    assert projected.multiplier_chain == trace.multipliers
    assert projected.multiplier_chain is not None
    assert projected.multiplier_chain[0].value == value
    assert EntryRiskProjection.from_bytes(projected.canonical_bytes()) == projected


def test_legacy_none_projection_keeps_its_original_canonical_wire() -> None:
    intent, verdict, approval, record = produced()
    assert record.used_risk_trace is None
    assert intent.sizing is not None
    assert approval.provenance is not None
    expected = {
        "schema_version": 1,
        "book": intent.book.value,
        "key": {
            "segment": intent.instrument_key.segment.value,
            "symbol": intent.instrument_key.symbol,
        },
        "intent_id": intent.intent_id,
        "intent_sha256": content_hash(record.intent),
        "strategy_version_id": intent.strategy_version_id,
        "decision_id": intent.decision_id,
        "verdict_hash": verdict.verdict_hash,
        "approval_hash": approval.approval_hash,
        "risk_record_hash": record.record_hash,
        "risk_record_at_utc_ns": record.at_utc_ns,
        "limit_set_hash": verdict.limit_set_hash,
        "inputs_hash": verdict.inputs_hash,
        "derived_hash": verdict.derived_hash,
        "policy_hash": verdict.policy_hash,
        "decision_context_sha256": None,
        "provenance_sha256": content_hash(plain_object(approval.provenance)),
        "requested_sizing_basis": "RISK_FRACTION",
        "requested_sizing_value": "0.00015",
        "requested_risk_fraction": "0.00015",
        "approved_risk_fraction": plain_object(verdict)["max_loss_fraction"],
        "multiplier_chain": None,
        "m_learn": None,
        "kelly_phase": None,
        "kelly_state_ref": None,
        "missing": [
            "MULTIPLIER_CHAIN_NOT_RECORDED",
            "M_LEARN_NOT_RECORDED",
            "KELLY_PHASE_NOT_RECORDED",
            "KELLY_STATE_REF_NOT_RECORDED",
            "DECISION_CONTEXT_NOT_RECORDED",
        ],
    }
    projected = project_entry(intent, verdict, approval, risk_record=record)
    assert projected.canonical_bytes() == canonical_bytes(expected)
    assert "used_risk_trace" not in projected.model_dump(mode="json")


def test_original_used_kelly_reference_survives_record_roundtrip_without_rewriting_trace() -> None:
    originals = produced()
    trace = trace_data(originals[0], phase=KellyPhase.ACTIVE, source="STORED_BUCKET")
    intent, verdict, approval, record = sealed_trace_inputs(originals, trace)
    original_wire = record.to_json()
    reopened = type(record).from_json(original_wire)

    projected = project_entry(intent, verdict, approval, risk_record=reopened)

    assert projected.kelly_state_ref == record.record_hash == reopened.record_hash
    assert reopened.to_json() == original_wire
    assert reopened.used_risk_trace == trace
    assert trace.kelly.state_ref is None
    assert EntryMissingReason.KELLY_STATE_REF_NOT_RECORDED not in projected.missing
    assert projected.m_learn is None


def test_an_existing_original_kelly_state_row_reference_is_retained() -> None:
    originals = produced()
    original_trace = trace_data(originals[0], phase=KellyPhase.ACTIVE, source="STORED_BUCKET")
    kelly = UsedKellyState.model_validate(
        original_trace.kelly.model_dump() | {"state_ref": "kelly-state:original-recorded-unit"}
    )
    trace = UsedRiskTrace.model_validate(original_trace.model_dump() | {"kelly": kelly})
    intent, verdict, approval, record = sealed_trace_inputs(originals, trace)

    projected = project_entry(intent, verdict, approval, risk_record=record)

    assert projected.kelly_state_ref == "kelly-state:original-recorded-unit"
    assert projected.kelly_state_ref != record.record_hash
    assert projected.used_risk_trace == trace
    assert record.used_risk_trace == trace


def trace_with_recorded_multipliers(
    trace: UsedRiskTrace, multipliers: tuple[UsedRiskMultiplier, ...]
) -> UsedRiskTrace:
    """Consistent explicit TRACE UNITDATA, not a claim that Risk captured these values."""
    effective = effective_risk_fraction(
        requested=trace.requested_risk_fraction,
        kelly_cap=trace.kelly_cap,
        per_trade_cap=trace.per_trade_cap,
        multipliers=tuple(item.value for item in multipliers),
        reentry_cap=trace.reentry_cap,
    )
    return trace.model_copy(
        update={
            "multipliers": multipliers,
            "brake": effective.brake,
            "effective_risk_fraction": effective.fraction,
            "binding_constraint": effective.binding,
        }
    )


@pytest.mark.parametrize("value", [D(0), D("0.5"), D(1)], ids=["zero", "half", "one"])
def test_sealed_named_learning_operand_is_copied_without_default_or_reordering(
    value: Decimal,
) -> None:
    originals = produced()
    original = trace_data(originals[0], phase=KellyPhase.ACTIVE, source="STORED_BUCKET")
    multipliers = (
        original.multipliers[0],
        UsedRiskMultiplier(name="m_learn", value=value),
        original.multipliers[1],
    )
    trace = trace_with_recorded_multipliers(original, multipliers)
    intent, verdict, approval, record = sealed_trace_inputs(originals, trace)

    projected = project_entry(intent, verdict, approval, risk_record=record)

    assert projected.m_learn == value
    assert projected.multiplier_chain == trace.multipliers == multipliers
    assert projected.used_risk_trace == record.used_risk_trace == trace
    assert EntryMissingReason.M_LEARN_NOT_RECORDED not in projected.missing
    assert EntryRiskProjection.from_bytes(projected.canonical_bytes()) == projected


@pytest.mark.parametrize("recorded_trace", [False, True], ids=["legacy-none", "other-names"])
def test_learning_operand_stays_missing_without_its_exact_recorded_name(
    recorded_trace: bool,
) -> None:
    originals = produced()
    if recorded_trace:
        original = trace_data(originals[0], phase=KellyPhase.ACTIVE, source="STORED_BUCKET")
        trace = trace_with_recorded_multipliers(original, original.multipliers)
        originals = sealed_trace_inputs(originals, trace)
    intent, verdict, approval, record = originals

    projected = project_entry(intent, verdict, approval, risk_record=record)

    assert projected.m_learn is None
    assert EntryMissingReason.M_LEARN_NOT_RECORDED in projected.missing
    assert (projected.used_risk_trace is not None) is recorded_trace


@pytest.mark.parametrize("values", [(D("0.5"), D("0.5")), (D(0), D(1))], ids=["equal", "different"])
def test_duplicate_original_learning_operands_are_ambiguous_even_when_values_agree(
    values: tuple[Decimal, Decimal],
) -> None:
    originals = produced()
    original = trace_data(originals[0], phase=KellyPhase.ACTIVE, source="STORED_BUCKET")
    multipliers = original.multipliers + tuple(
        UsedRiskMultiplier(name="m_learn", value=value) for value in values
    )
    trace = trace_with_recorded_multipliers(original, multipliers)
    intent, verdict, approval, record = sealed_trace_inputs(originals, trace)

    with pytest.raises(EntryProjectionError, match="ENTRY_ORIGINAL_M_LEARN_AMBIGUOUS"):
        project_entry(intent, verdict, approval, risk_record=record)


def test_recorded_learning_operand_retains_native_exact_width_in_projection_wire() -> None:
    originals = produced()
    original = trace_data(originals[0], phase=KellyPhase.ACTIVE, source="STORED_BUCKET")
    value = D("0." + "9" * 60)
    multipliers = (*original.multipliers, UsedRiskMultiplier(name="m_learn", value=value))
    trace = trace_with_recorded_multipliers(original, multipliers)
    intent, verdict, approval, record = sealed_trace_inputs(originals, trace)

    projected = project_entry(intent, verdict, approval, risk_record=record)
    wire = projected.canonical_bytes()
    reopened = EntryRiskProjection.from_bytes(wire)

    assert projected.m_learn == value
    assert reopened.m_learn is not None
    assert reopened.m_learn.as_tuple() == value.as_tuple()
    assert f'"m_learn":"{value}"'.encode("ascii") in wire
    assert reopened.multiplier_chain == trace.multipliers
    assert EntryMissingReason.M_LEARN_NOT_RECORDED not in reopened.missing


@pytest.mark.parametrize("mismatch", ["recorded-verdict", "approval-trace"])
def test_named_learning_operand_still_requires_same_sealed_record_and_approval(
    mismatch: str,
) -> None:
    originals = produced()
    original = trace_data(originals[0], phase=KellyPhase.ACTIVE, source="STORED_BUCKET")
    trace = trace_with_recorded_multipliers(
        original, (*original.multipliers, UsedRiskMultiplier(name="m_learn", value=D("0.5")))
    )
    intent, verdict, approval, record = sealed_trace_inputs(originals, trace)
    if mismatch == "recorded-verdict":
        record = originals[3]
        error = "ENTRY_ORIGINAL_VERDICT_CHANGED"
    else:
        other = trace_with_recorded_multipliers(
            original,
            (*original.multipliers, UsedRiskMultiplier(name="m_learn", value=D("0.25"))),
        )
        approval = ApprovedOrderIntent.model_validate(
            approval.model_dump() | {"used_risk_trace": other, "approval_hash": ""}
        ).sealed()
        error = "ENTRY_APPROVAL_USED_RISK_TRACE_CHANGED"
    approval.verify()
    record.verify()

    with pytest.raises(EntryProjectionError, match=error):
        project_entry(intent, verdict, approval, risk_record=record)
