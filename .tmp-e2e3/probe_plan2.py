"""Scratch probe: plan_dispatch outcomes around filter boundaries (LIMIT and MARKET)."""

import sys
from dataclasses import replace
from decimal import Decimal as D

WT = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-13"
sys.path.insert(0, WT + r"\src")
sys.path.insert(0, WT)

from tests.unit.execution import test_plan as tp  # noqa: E402
from tests.unit.risk.input_support import make_spec  # noqa: E402
from trader_domain import exec_plan as plan  # noqa: E402
from trader_domain.risk_intent import OrderKind, TimeInForce  # noqa: E402
from trader_domain.risk_verdict import ApprovedOrderIntent  # noqa: E402


def show(native, spec, **changes):
    result = plan.plan_dispatch(native, spec, replace(tp.facts(native), **changes))
    if isinstance(result, plan.Refusal):
        return f"Refusal({result.code})"
    return f"Plan tif={result.request.tif} price={result.request.price}"


limit = tp.approval()
base = make_spec()
notional = limit.quantity * limit.entry_price
print("notional", notional)
for label, update in (
    ("min_notional+1", {"min_notional": notional + 1}),
    ("min_notional=", {"min_notional": notional}),
    ("min_qty+step", {"min_qty": limit.quantity + base.step}),
    ("min_qty=", {"min_qty": limit.quantity}),
    ("max_qty-step", {"max_qty": limit.quantity - base.step}),
    ("max_qty=", {"max_qty": limit.quantity}),
    ("market_max-step", {"market_max_qty": limit.quantity - base.step}),
):
    print("LIMIT", label, show(limit, base.model_copy(update=update)))
print("LIMIT resting_allowed False GTC", show(
    limit.model_copy(update={"time_in_force": TimeInForce.GTC}).sealed(), base,
    resting_allowed=False))
try:
    market = ApprovedOrderIntent.model_validate(
        limit.model_copy(update={"order_kind": OrderKind.MARKET, "entry_price": limit.entry_price})
    ).sealed()
    print("MARKET base", show(market, base))
    for label, update in (
        ("market_step 0.007", {"market_step": D("0.007")}),
        ("market_step 0.010", {"market_step": D("0.010")}),
        ("market_min+step", {"market_min_qty": market.quantity + base.step}),
        ("market_min=", {"market_min_qty": market.quantity}),
        ("market_max-step", {"market_max_qty": market.quantity - base.step}),
        ("market_max=", {"market_max_qty": market.quantity}),
        ("min_qty+step (limit field)", {"min_qty": market.quantity + base.step}),
    ):
        print("MARKET", label, show(market, base.model_copy(update=update)))
except Exception as exc:  # noqa: BLE001
    print("MARKET build failed", type(exc).__name__, str(exc)[:300])
