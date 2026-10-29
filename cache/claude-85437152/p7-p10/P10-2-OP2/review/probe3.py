"""Reviewer probe E of P10-2-OP2: a pair without a judged local book (warm pair, K28) with only DepthFacts."""

from decimal import Decimal as D

from tests.unit.risk.op2_support import authorised, with_partial_depth
from trader_domain.risk_evaluate import decide

for judged in (True, False):
    intent, inputs, limits, state, derived, policy = with_partial_depth(authorised(), ask_usd=D(5000))
    (market,) = inputs.markets
    quality = market.quality.model_copy(update={"book_judged": judged})
    market = market.model_copy(update={"quality": quality})
    inputs = inputs.model_copy(update={"markets": (market,)})
    v = decide(intent, inputs, limits, state, derived, policy).verdict
    print(f"book_judged={judged}, DepthFacts only (lower bound 5000 USD): {v.decision.value} q={v.approved_quantity} codes={[c.value for c in v.reason_codes]}")
