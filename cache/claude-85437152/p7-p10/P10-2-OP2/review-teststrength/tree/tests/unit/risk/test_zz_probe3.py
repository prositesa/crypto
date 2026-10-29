from decimal import Decimal

from tests.unit.risk.input_support import make_position
from tests.unit.risk.op2_support import authorised, fast_use
from tests.unit.risk.support import TRADE_ID
from trader_domain.risk_evaluate import decide
from trader_domain.risk_intent import TradeIntent

D = Decimal


def _case(quantity: str, stop: str, loss: Decimal):  # type: ignore[no-untyped-def]
    intent, inputs, limits, state, derived, policy = authorised(use=fast_use(day_loss_usd=loss))
    held = make_position(quantity=D(quantity))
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
    for quantity in ("0.009", "0.006", "0.005", "0.008"):
        for stop in ("81500.00", "81400.00", "81300.00"):
            a = decide(*_case(quantity, stop, D(0)))
            print("held", quantity, stop, a.verdict.effect, a.verdict.decision, a.verdict.reason_codes)
    assert False
