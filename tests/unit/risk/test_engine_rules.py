"""R9 protective actions are independent of every entry-only dependency."""

from decimal import Decimal
from typing import Any

import pytest

from tests.unit.risk.input_support import (
    make_account,
    make_inputs,
    make_position,
    make_working_entry,
)
from tests.unit.risk.support import CLIENT_ORDER_ID, TRADE_ID, make_intent, make_limits
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_evaluate import classify_effect, evaluate
from trader_domain.risk_inputs import RiskInputs
from trader_domain.risk_intent import IntentEffect, TradeIntent
from trader_domain.risk_verdict import VerdictDecision


def protective(action: str, **changes: Any) -> TradeIntent:
    fields: dict[str, Any] = {
        "action": action, "trade_ref": TRADE_ID, "leg": 2,
        "sizing": None, "leverage_request": None, "margin_type_pref": None,
        "invalidation_price": None,
    }
    if action == "REDUCE":
        fields.update(order_kind="MARKET", entry_price=None, time_in_force=None,
                      reduce_fraction="0.5", protection=None, timeframe=None)
    elif action == "CLOSE":
        fields.update(protection=None, timeframe=None)
    else:
        fields.update(order_kind=None, entry_price=None, time_in_force=None)
    if action == "CANCEL_ENTRY":
        fields.update(target_ref=CLIENT_ORDER_ID, protection=None, timeframe=None)
    fields.update(changes)
    return make_intent(**fields)


@pytest.mark.parametrize("action", ["REDUCE", "CLOSE", "MOVE_PROTECTION", "CANCEL_ENTRY"])
def test_protection_needs_no_limits_state_statistics_or_guard(action: str) -> None:
    intent = protective(action)
    held = make_position(stop_price=Decimal("81000"))
    working = make_working_entry(symbol="BTCUSDT", client_order_id=CLIENT_ORDER_ID)
    inputs = make_inputs(accounts=(make_account(positions=(held,), working_entries=(working,)),),
                         markets=(), instruments=(), fees=(), brackets=())
    answer = evaluate(intent, inputs, None, None, None, None)
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.verdict.limit_set_hash is None
    assert answer.verdict.limit_set_status is None
    assert answer.approval is None


def test_protection_does_not_even_read_entry_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    intent = protective("CLOSE")
    inputs = make_inputs(accounts=(make_account(positions=(make_position(),)),))
    original = RiskInputs.__getattribute__

    def guarded(self: RiskInputs, name: str) -> Any:
        assert name not in {"markets", "instruments", "brackets", "fees", "global_quality",
                            "operating", "reservations", "outcomes", "live_authorization"}
        return original(self, name)

    monkeypatch.setattr(RiskInputs, "__getattribute__", guarded)
    assert evaluate(intent, inputs, None, None, None, None).verdict.decision is VerdictDecision.APPROVED


@pytest.mark.parametrize("action", ["REDUCE", "CLOSE", "CANCEL_ENTRY"])
def test_unknown_protective_target_has_only_reduce_only_refusal(action: str) -> None:
    answer = evaluate(protective(action), make_inputs(), None, None, None, None)
    assert answer.verdict.reason_codes == (RiskCode.REDUCE_ONLY_REQUIRED,)
    assert answer.approval is None


@pytest.mark.parametrize("direction,old,new,expected", [
    (PositionDirection.LONG, "81000", "81518.60", IntentEffect.RISK_REDUCING),
    (PositionDirection.LONG, "82000", "81518.60", IntentEffect.RISK_INCREASING),
    (PositionDirection.SHORT, "84000", "81518.60", IntentEffect.RISK_REDUCING),
    (PositionDirection.SHORT, "81000", "81518.60", IntentEffect.RISK_INCREASING),
])
def test_stop_tightening_and_widening_classify_from_position_only(
    direction: PositionDirection, old: str, new: str, expected: IntentEffect,
) -> None:
    intent = protective("MOVE_PROTECTION", protection={
        "stop": {"trigger_price": new, "working_type": "MARK_PRICE"},
        "take_profits": [], "trailing": None,
    })
    inputs = make_inputs(accounts=(make_account(positions=(make_position(
        direction=direction, stop_price=Decimal(old)),)),), markets=())
    assert classify_effect(intent, inputs) is expected


def test_failed_entry_without_required_facts_returns_a_closed_verdict() -> None:
    answer = evaluate(make_intent(), make_inputs(), make_limits(), None, None, None)
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
