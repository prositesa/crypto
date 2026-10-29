"""Probe: a FAST-class protection widening under an exhausted and a fresh FAST day."""

from decimal import Decimal

from tests.unit.risk.input_support import make_position
from tests.unit.risk.op2_support import authorised, fast_use
from tests.unit.risk.support import TRADE_ID
from trader_domain.risk_evaluate import decide
from trader_domain.risk_intent import TradeIntent

D = Decimal


def _widening(loss: Decimal, stop: str):  # type: ignore[no-untyped-def]
    intent, inputs, limits, state, derived, policy = authorised(use=fast_use(day_loss_usd=loss))
    held = make_position(quantity=D("0.009"))
    (account,) = inputs.accounts
    inputs = inputs.model_copy(
        update={"accounts": (account.model_copy(update={"positions": (held,)}),)}
    )
    document = intent.model_dump(mode="json") | {
        "action": "MOVE_PROTECTION",
        "trade_ref": TRADE_ID,
        "leg": 2,
        "sizing": None,
        "leverage_request": None,
        "margin_type_pref": None,
        "invalidation_price": None,
        "order_kind": None,
        "entry_price": None,
        "time_in_force": None,
        "protection": {
            "stop": {"trigger_price": stop, "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
    }
    return TradeIntent.model_validate(document), inputs, limits, state, derived, policy


def test_probe() -> None:
    for stop in ("81000.00", "80000.00", "82000.00"):
        for loss in (D(0), D(50)):
            answer = decide(*_widening(loss, stop))
            print("widen", stop, loss, answer.verdict.effect, answer.verdict.decision, answer.verdict.reason_codes)
    assert False
