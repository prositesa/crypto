"""Reviewer probe D of P10-2-OP2: ADD to a held FAST trade when risk.limits.fast.max_open_positions is 0."""

from decimal import Decimal as D

from tests.unit.risk.input_support import make_position
from tests.unit.risk.op2_support import authorised, fast_limits, fast_use
from tests.unit.risk.support import TRADE_ID
from trader_domain.risk_evaluate import decide, evaluate_gates
from trader_domain.risk_intent import TradeIntent

for limit in (0, 2):
    intent, inputs, limits, state, derived, policy = authorised(
        limits=fast_limits(max_open_positions=limit), use=fast_use(open_trades=1)
    )
    held = make_position(quantity=D("0.009"))
    (account,) = inputs.accounts
    inputs = inputs.model_copy(update={"accounts": (account.model_copy(update={"positions": (held,)}),)})
    add = TradeIntent.model_validate(
        intent.model_dump(mode="json") | {"action": "ADD", "trade_ref": TRADE_ID, "leg": 2}
    )
    gates = evaluate_gates(add, inputs, limits, state, policy)
    answer = decide(add, inputs, limits, state, derived, policy)
    print(
        f"fast max_open_positions={limit}: gate codes={[c.value for c in gates.codes]} "
        f"decision={answer.verdict.decision.value} q={answer.verdict.approved_quantity} "
        f"codes={[c.value for c in answer.verdict.reason_codes]}"
    )
