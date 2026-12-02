"""Original used-risk DATA capture, real kernel/replay and same retained ENTRY.

These controls do not install a native owner or prove a durable runtime FULL.
The native kernel control reuses its original accepted-decision representation.
"""

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.config.support import valid_bootstrap
from tests.unit.paper.test_ladder_runtime import _capital_case
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.test_op2_financial import op2_case
from tests.unit.risk.test_paper_native_context import anchors, native_context, paper_native_case
from tests.unit.risk.test_paper_native_issuer import _native_decision_calculation_data
from trader.admin.ctl.virtual_account import policy_terms_from_settings
from trader.config.settings import build_settings
from trader.risk.memory_store import Committed, ContextBinding, bound_decision_context
from trader.risk.native_paper import (
    encode_paper_root,
    prepare_native_paper_decision,
    replay_paper_step,
    restore_paper_root,
)
from trader.risk.reservations import reservation_spec_from_context
from trader_domain import risk_evaluate
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import evaluate
from trader_domain.risk_inputs import RiskInputs, TradeOutcome
from trader_domain.risk_intent import SizingBasis, TradeIntent
from trader_domain.risk_records import GENESIS_HASH, RiskCheckRecord, plain_object
from trader_domain.risk_replay import DecisionContext, DecisionContextV3, capture_decision_context
from trader_domain.risk_reservations import reserve
from trader_domain.risk_sizing import (
    EffectiveRisk,
    KellyPhase,
    KellyState,
    effective_risk_fraction,
)
from trader_domain.risk_state import KellyBucket, RiskState
from trader_domain.risk_trace import UsedRiskMultiplier
from trader_domain.risk_verdict import RiskVerdict, check_record
from trader_domain.risk_verify import verify_approval

D = Decimal


def test_used_risk_trace_is_opt_in_and_leaves_original_economics_unchanged() -> None:
    case = entry_case()
    original = evaluate(*case)
    explicit_legacy = evaluate(*case[:5], replace(case[5], capture_used_risk=False))
    captured_case = (*case[:5], replace(case[5], capture_used_risk=True))
    captured = evaluate(*captured_case)
    assert original == explicit_legacy
    assert original.verdict.used_risk_trace is None
    assert "used_risk_trace" not in original.verdict.to_record()
    assert original.approval is not None
    assert "used_risk_trace" not in original.approval.model_dump()
    assert captured.approval is not None
    assert captured.verdict.used_risk_trace is captured.approval.used_risk_trace
    assert captured.verdict.approved_quantity == original.verdict.approved_quantity
    assert captured.verdict.max_loss_fraction == original.verdict.max_loss_fraction
    assert captured.verdict.effective_leverage == original.verdict.effective_leverage
    assert verify_approval(*captured_case, captured)
    assert captured.verdict.policy_hash != original.verdict.policy_hash


def test_used_risk_trace_records_actual_kernel_start_without_state_reference() -> None:
    case = entry_case()
    answer = evaluate(*case[:5], replace(case[5], capture_used_risk=True))
    assert answer.approval is not None
    trace = answer.verdict.used_risk_trace
    assert trace is not None
    assert trace.kelly.source == "KERNEL_START"
    assert trace.kelly.phase is KellyPhase.BOOTSTRAP
    assert trace.kelly.trades == 0
    assert trace.kelly.last_step_utc_ns == case[1].now_utc_ns
    assert trace.kelly.cap == D("0.0025")
    assert trace.kelly.state_ref is None
    assert trace.requested_risk_fraction == D("0.00015")
    assert trace.effective_risk_fraction == D("0.00015")
    assert trace.brake == D(1)


def test_used_risk_trace_keeps_stored_kelly_and_actual_ordered_product() -> None:
    original, inputs, limits, state, derived, policy = entry_case()
    intent = TradeIntent.model_validate(
        plain_object(original) | {"sizing": {"basis": "RISK_FRACTION", "value": "0.003"}}
    )
    bucket = KellyState(
        phase=KellyPhase.ACTIVE,
        cap=D("0.002"),
        trades=100,
        last_step_utc_ns=inputs.now_utc_ns - 1,
    )
    state = RiskState.model_validate(
        {name: getattr(state, name) for name in type(state).model_fields}
        | {
            "kelly": (KellyBucket(strategy_version_id=intent.strategy_version_id, state=bucket),),
            "resume_remaining": 1,
            "resume_multiplier": D("0.5"),
        }
    )
    policy = replace(policy, capture_used_risk=True, downward_multipliers=(D("0.8"), D("0.5")))
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.approval is not None
    assert verify_approval(intent, inputs, limits, state, derived, policy, answer)
    trace = answer.verdict.used_risk_trace
    assert trace is not None
    assert trace.kelly.source == "STORED_BUCKET"
    assert trace.kelly.phase is KellyPhase.ACTIVE
    assert trace.kelly.cap == D("0.002")
    assert trace.kelly.trades == 100
    assert trace.kelly.last_step_utc_ns == inputs.now_utc_ns - 1
    assert tuple((item.name, item.value) for item in trace.multipliers) == (
        ("volatility", D(1)),
        ("drawdown", D(1)),
        ("day", D(1)),
        ("streak", D(1)),
        ("resume", D("0.5")),
        ("authority", D(1)),
        ("policy_downward_0", D("0.5")),
        ("policy_downward_1", D("0.8")),
    )
    assert trace.requested_risk_fraction == D("0.003")
    assert trace.kelly_cap == D("0.002")
    assert trace.per_trade_cap == D("0.005")
    assert trace.brake == D("0.2")
    assert trace.effective_risk_fraction == D("0.0004")
    assert trace.binding_constraint is RiskCode.LIMIT_RISK_PER_TRADE
    assert answer.verdict.max_loss_fraction is not None
    assert answer.verdict.max_loss_fraction <= trace.effective_risk_fraction


def test_used_risk_trace_copies_the_actual_notional_conversion_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original, inputs, limits, state, derived, policy = entry_case()
    intent = TradeIntent.model_validate(
        plain_object(original) | {"sizing": {"basis": "NOTIONAL_FRACTION", "value": "0.02"}}
    )
    seen: list[Decimal] = []
    actual = effective_risk_fraction

    def observe(
        *,
        requested: Decimal,
        kelly_cap: Decimal,
        per_trade_cap: Decimal,
        multipliers: Sequence[Decimal],
        reentry_cap: Decimal | None,
    ) -> EffectiveRisk:
        seen.append(requested)
        return actual(
            requested=requested,
            kelly_cap=kelly_cap,
            per_trade_cap=per_trade_cap,
            multipliers=multipliers,
            reentry_cap=reentry_cap,
        )

    monkeypatch.setattr(risk_evaluate, "effective_risk_fraction", observe)
    answer = evaluate(
        intent, inputs, limits, state, derived, replace(policy, capture_used_risk=True)
    )
    assert answer.approval is not None
    trace = answer.verdict.used_risk_trace
    assert trace is not None
    assert trace.requested_sizing_basis is SizingBasis.NOTIONAL_FRACTION
    assert trace.requested_sizing_value == D("0.02")
    assert seen == [trace.requested_risk_fraction]
    assert D(0) < trace.requested_risk_fraction < D("0.02")


def test_used_risk_trace_preserves_actual_reentry_cap_and_binding() -> None:
    intent, inputs, limits, state, derived, policy = entry_case()
    loss = TradeOutcome(
        trade_ref="trd_01JA0000000000000000000000",
        book=intent.book,
        strategy_version_id=intent.strategy_version_id,
        symbol=intent.symbol,
        venue=intent.venue,
        direction=PositionDirection.LONG,
        quantity=D(1),
        risk_fraction=D("0.00014"),
        r_net=D(-1),
        pnl_net=D(-1),
        opened_utc_ns=inputs.now_utc_ns - 2,
        closed_utc_ns=inputs.now_utc_ns - 1,
    )
    inputs = RiskInputs.model_validate(
        {name: getattr(inputs, name) for name in type(inputs).model_fields} | {"outcomes": (loss,)}
    )
    policy = replace(policy, capture_used_risk=True)
    answer = evaluate(intent, inputs, limits, state, derived, policy)
    assert answer.approval is not None
    assert verify_approval(intent, inputs, limits, state, derived, policy, answer)
    trace = answer.verdict.used_risk_trace
    assert trace is not None
    assert trace.reentry_cap == D("0.00014")
    assert trace.effective_risk_fraction == D("0.00014")
    assert trace.binding_constraint is RiskCode.INV_LOSS_CHASING


def test_used_risk_trace_replays_through_original_v1_policy_and_record() -> None:
    case = entry_case()
    case = (*case[:5], replace(case[5], capture_used_risk=True))
    context = DecisionContext.capture(
        *case, record_prev_hash=GENESIS_HASH, record_at_utc_ns=case[1].now_utc_ns
    )
    restored = DecisionContext.from_bytes(
        context.to_bytes(), expected_context_hash=context.context_hash
    )
    replay = restored.replay()
    assert restored.payload.policy.restore().capture_used_risk
    assert replay.answer.approval is not None
    trace = replay.answer.verdict.used_risk_trace
    assert trace is not None
    assert replay.answer.approval.used_risk_trace == trace
    assert replay.record.used_risk_trace == trace
    reread = RiskCheckRecord.from_json(replay.record.to_json())
    assert reread.used_risk_trace == trace


@pytest.mark.parametrize("native", [False, True])
def test_used_risk_trace_survives_original_complete_context(native: bool) -> None:
    case = paper_native_case() if native else entry_case()
    case = (*case[:5], replace(case[5], capture_used_risk=True))
    answer = evaluate(*case)
    assert answer.approval is not None
    context = capture_decision_context(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=case[5].guard,
        expected_answer=answer,
        release_sha256="c" * 64,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
    )
    record = context.cited_record()
    replay = context.replay(
        expected_context_hash=context.context_hash,
        expected_release_sha256="c" * 64,
        expected_record_bytes=record.to_json().encode("ascii"),
    )
    assert context.evaluation_policy().capture_used_risk
    assert replay.answer == answer
    assert record.used_risk_trace == answer.verdict.used_risk_trace
    assert replay.record.used_risk_trace == record.used_risk_trace


def test_used_risk_trace_is_retained_by_the_original_native_decision_step() -> None:
    before, original_unit, source = _native_decision_calculation_data()
    binding = original_unit.context
    assert binding is not None
    old_context = bound_decision_context(binding)
    assert isinstance(old_context, DecisionContextV3)
    decision = old_context.payload.decision
    context = native_context(
        (
            decision.intent,
            decision.inputs,
            decision.limits,
            decision.pre_state,
            decision.derived.restore(),
            replace(old_context.evaluation_policy(), capture_used_risk=True),
        )
    )
    replay = context.replay(**anchors(context))
    spec = reservation_spec_from_context(context.to_bytes(), **anchors(context))
    record = replay.record
    unit = replace(
        original_unit,
        answer=replay.answer,
        records=(record,),
        context=ContextBinding(
            context.to_bytes(),
            context.context_hash,
            binding.release_sha256,
            record.record_hash,
            context,
        ),
        reservation_spec=spec,
        proposed_ledger=reserve(before.books[decision.intent.book].ledger, spec).ledger,
    )
    parent = sha256(encode_paper_root(before)).hexdigest()
    retained = prepare_native_paper_decision(before, unit, source, parent=parent)
    assert isinstance(retained.result, Committed)
    assert retained.after is not None
    assert retained.step is not None
    trace = replay.answer.verdict.used_risk_trace
    assert trace is not None
    assert retained.result.receipt.answer.verdict.used_risk_trace == trace
    assert retained.result.receipt.answer.approval is not None
    assert retained.result.receipt.answer.approval.used_risk_trace == trace
    restored = restore_paper_root(before, encode_paper_root(retained.after))
    assert encode_paper_root(restored) == encode_paper_root(retained.after)
    assert replay_paper_step(before, retained.step, parent) == retained.after


def test_used_risk_trace_keeps_the_old_record_golden_exact() -> None:
    data = (
        Path(__file__).resolve().parents[2] / "fixtures/risk/r10-approved-check-v1.json"
    ).read_bytes()
    assert sha256(data).hexdigest() == (
        "34ed528f803e08d1fd8a6e9f12e24bdcb2d567d35dcfda3dd8c65a80b0aa89cc"
    )
    record = RiskCheckRecord.from_json(data)
    assert record.used_risk_trace is None
    assert "used_risk_trace" not in record.verdict
    assert "used_risk_trace" not in record.model_dump()
    assert record.to_json().encode("ascii") == data
    intent = TradeIntent.model_validate(record.intent)
    verdict = RiskVerdict.from_record(record.verdict)
    assert (
        check_record(
            intent, verdict, prev_hash=record.prev_hash, at_utc_ns=record.at_utc_ns
        ).record_hash
        == record.record_hash
    )


def test_used_risk_trace_production_policy_builder_enables_actual_new_capture() -> None:
    settings = build_settings(valid_bootstrap(), ())
    terms = policy_terms_from_settings(settings)
    assert terms.capture_used_risk
    case = entry_case()
    original = case[5]
    policy = terms.policy(
        funding=original.funding,
        reference_equity=original.reference_equity,
        gate_codes=original.gate_codes,
        ceiling=original.ceiling,
        guard=original.guard,
        guard_origin=original.guard_origin,
        guard_leverage=original.guard_leverage,
        book_terms=original.book_terms,
    )
    assert policy.capture_used_risk


def test_used_risk_trace_uses_existing_unbounded_exact_decimal_codec() -> None:
    value = D("0." + "0" * 600 + "1")
    record = UsedRiskMultiplier(name="policy_downward_0", value=value)
    assert UsedRiskMultiplier.model_validate(plain_object(record)).value == value
    with pytest.raises(ValidationError):
        UsedRiskMultiplier.model_validate({"name": "volatility", "value": 0.5})


def test_used_risk_trace_preserves_actual_fast_budget_factor_once() -> None:
    case = op2_case()
    original = evaluate(*case)
    captured_case = (*case[:5], replace(case[5], capture_used_risk=True))
    captured = evaluate(*captured_case)
    assert original.approval is not None, original.verdict.reason_codes
    assert captured.approval is not None, captured.verdict.reason_codes
    assert verify_approval(*captured_case, captured)
    trace = captured.verdict.used_risk_trace
    limits = case[5].fast_limits
    assert trace is not None
    assert limits is not None
    assert tuple(item.name for item in trace.multipliers) == (
        "volatility",
        "drawdown",
        "day",
        "streak",
        "resume",
        "authority",
        "fast_budget",
    )
    assert trace.multipliers[-1].value == limits.risk_fraction_of_normal == D("0.5")
    assert trace.requested_risk_fraction == D("0.0002")
    assert trace.effective_risk_fraction == D("0.0001")
    assert captured.approval.quantity == original.approval.quantity == D(1)
    assert captured.verdict.max_loss_fraction == original.verdict.max_loss_fraction
    assert captured.verdict.effective_leverage == original.verdict.effective_leverage


def test_used_risk_trace_and_live_ladder_restore_both_original_optional_operands() -> None:
    case = _capital_case()
    case = (*case[:5], replace(case[5], capture_used_risk=True))
    answer = evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    context = capture_decision_context(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=case[5].guard,
        expected_answer=answer,
        release_sha256="c" * 64,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
    )
    policy = context.evaluation_policy()
    assert policy.capture_used_risk
    assert policy.live_ladder == case[5].live_ladder
    replay = context.replay(
        expected_context_hash=context.context_hash,
        expected_release_sha256="c" * 64,
        expected_record_bytes=context.cited_record().to_json().encode("ascii"),
    )
    assert replay.answer == answer
    assert replay.record.used_risk_trace == answer.verdict.used_risk_trace
