"""Original per-account capital consumer controls from the accepted P13 delta.

No runtime LadderCoordinator or native activation producer is adopted here.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.risk.test_engine_execution_caps import _live_stage_case
from trader_domain import risk_evaluate
from trader_domain.guard_wire import GuardFacts
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import LiveCapitalAllocation, RiskInputs
from trader_domain.risk_intent import LiveStage
from trader_domain.risk_records import GENESIS_HASH
from trader_domain.risk_replay import DecisionContext, DecisionContextV2
from trader_domain.risk_state import LiveCapitalState, RiskState, StateStatus
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.risk_verify import verify_approval
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from tests.unit.risk.family_support import FamilyCase


def _capital_case() -> FamilyCase:
    intent, inputs, limits, current, derived, policy = _live_stage_case(
        LiveStage.FULL, Decimal(10_000)
    )
    allocation = LiveCapitalAllocation(
        venue_id=VenueId.BINANCE,
        mode="LADDER",
        rung=Decimal("0.25"),
        ai_share=None,
        source_ref="state-unit:fixture:1",
        revision=1,
    )
    capital = LiveCapitalState(
        mode=allocation.mode,
        rung=allocation.rung,
        ai_share=None,
        source_ref=allocation.source_ref,
        revision=allocation.revision,
        ai_source_ref=None,
        step_started_exchange_ms=0,
        drawdown_trip_id=None,
        drawdown_resume_ref=None,
        step_facts_ref=None,
    )
    current = RiskState.model_validate(
        {
            **dict(current),
            "durable": True,
            "status": StateStatus.RESTORED,
            "capital_ladder": capital,
        },
        strict=True,
    )
    inputs = RiskInputs.model_validate(
        {**dict(inputs), "live_capital_allocations": (allocation,)}, strict=True
    )
    return intent, inputs, limits, current, derived, replace(policy, live_ladder=allocation)


@pytest.mark.parametrize(
    "fault",
    ["state", "inputs", "policy", "mode", "rung", "ai", "event", "revision", "ledger", "memory"],
)
def test_capital_consumer_requires_same_original_state_policy_inputs_and_ledger(fault: str) -> None:
    intent, inputs, limits, current, derived, policy = _capital_case()
    capital = current.capital_ladder
    assert capital is not None
    if fault == "state":
        current = RiskState.model_validate({**dict(current), "capital_ladder": None}, strict=True)
    elif fault == "inputs":
        inputs = RiskInputs.model_validate(
            {**dict(inputs), "live_capital_allocations": ()}, strict=True
        )
    elif fault == "policy":
        policy = replace(policy, live_ladder=None)
    elif fault == "ledger":
        ledger = type(current.ledger).model_validate(
            {**dict(current.ledger), "reference_capital": Decimal(20_000)}, strict=True
        )
        current = RiskState.model_validate({**dict(current), "ledger": ledger}, strict=True)
    elif fault == "memory":
        current = RiskState.model_validate({**dict(current), "durable": False}, strict=True)
    else:
        changes: dict[str, object] = {
            "mode": "SMALL" if fault == "mode" else capital.mode,
            "rung": Decimal("0.50") if fault == "rung" else capital.rung,
            "ai_share": Decimal("0.10") if fault == "ai" else capital.ai_share,
            "ai_source_ref": "ai:fixture" if fault == "ai" else capital.ai_source_ref,
            "source_ref": "other-state-unit" if fault == "event" else capital.source_ref,
            "revision": 2 if fault == "revision" else capital.revision,
        }
        changed = LiveCapitalState.model_validate({**dict(capital), **changes}, strict=True)
        current = RiskState.model_validate(
            {**dict(current), "capital_ladder": changed}, strict=True
        )
    answer = risk_evaluate.evaluate(intent, inputs, limits, current, derived, policy)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.LIMIT_STAGE_ALLOCATION in answer.verdict.reason_codes
    assert answer.approval is None


def test_independent_capital_budget_catches_engine_whole_equity_defect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = _capital_case()
    good = risk_evaluate.evaluate(*case)
    assert good.approval is not None, good.verdict.reason_codes
    assert verify_approval(*case, good)

    def whole_equity(equity: Decimal, **_operands: object) -> Decimal:
        return equity

    # A real sizing defect in the engine: the independent verifier retains its
    # own per-venue capital computation and the executable candidate is refused.
    monkeypatch.setattr(risk_evaluate, "base_equity", whole_equity)
    defective = risk_evaluate.evaluate(*case)
    assert defective.approval is None
    assert defective.verdict.decision is VerdictDecision.REJECTED
    assert RiskCode.CALC_FAILURE in defective.verdict.reason_codes


def test_allocated_decision_requires_v2_and_round_trips_original_capital_operands() -> None:
    case = _capital_case()
    answer = risk_evaluate.evaluate(*case)
    assert answer.approval is not None, answer.verdict.reason_codes
    with pytest.raises(ValueError, match="v1 cannot store capital allocation"):
        DecisionContext.capture(
            *case, record_prev_hash=GENESIS_HASH, record_at_utc_ns=case[1].now_utc_ns
        )
    guard = case[5].guard
    assert isinstance(guard, GuardFacts)
    context = DecisionContextV2.capture(
        *case,
        original_ceiling=case[5].ceiling,
        original_guard=guard,
        expected_answer=answer,
        release_sha256="d" * 64,
        record_prev_hash=GENESIS_HASH,
        record_at_utc_ns=case[1].now_utc_ns,
    )
    restored = DecisionContextV2.from_bytes(
        context.to_bytes(), expected_context_hash=context.context_hash
    )
    assert restored.evaluation_policy().live_ladder == case[5].live_ladder
    assert (
        restored.payload.decision.inputs.live_capital_allocations
        == case[1].live_capital_allocations
    )
    assert restored.payload.decision.pre_state.capital_ladder == case[3].capital_ladder
    assert restored.to_bytes() == context.to_bytes()
