"""Scratch probe: plan_dispatch outcomes around the stop/mark/liquidation boundaries."""

import sys
from dataclasses import replace
from decimal import Decimal as D

WT = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-13"
sys.path.insert(0, WT + r"\src")
sys.path.insert(0, WT)

from tests.unit.execution import test_plan as tp  # noqa: E402
from tests.unit.risk.input_support import make_spec  # noqa: E402
from trader_domain import exec_plan as plan  # noqa: E402
from trader_domain.exchange_models import Side  # noqa: E402
from trader_domain.risk_verdict import ApprovedOrderIntent  # noqa: E402


def sided(side):
    original = tp.approval()
    trigger = original.stop.trigger_price if side is Side.BUY else D(84_000)
    return ApprovedOrderIntent.model_validate(
        original.model_copy(
            update={
                "side": side,
                "stop": original.stop.model_copy(update={"trigger_price": trigger}),
                "provenance": original.provenance.model_copy(update={"declared_stop": trigger}),
            }
        )
    ).sealed()


def show(native, **changes):
    result = plan.plan_dispatch(native, make_spec(), replace(tp.facts(native), **changes))
    if isinstance(result, plan.Refusal):
        return f"Refusal({result.code})"
    return f"Plan tif={result.request.tif} price={result.request.price}"


spec = make_spec()
print("spec", spec.tick, spec.step, spec.min_qty, spec.max_qty, spec.market_min_qty,
      spec.market_max_qty, spec.market_step, spec.min_notional, spec.contract_size,
      spec.contract_value, spec.percent_price_up, spec.percent_price_down, spec.market_take_bound)
for side in (Side.BUY, Side.SELL):
    native = sided(side)
    trig = native.stop.trigger_price
    print(side, "entry", native.entry_price, "trigger", trig, "qty", native.quantity,
          native.order_kind, native.time_in_force)
    away = D(500) if side is Side.BUY else D(-500)
    for liq in (trig - away, trig, trig + away):
        print("  liq", liq, show(native, liquidation_price=liq))
    t = spec.tick
    safe = trig + t if side is Side.BUY else trig - t
    beyond = trig - t if side is Side.BUY else trig + t
    for mark in (safe, trig, beyond):
        print("  mark", mark, show(native, liquidation_price=trig - away, mark_price=mark,
                                   reference_price=native.entry_price))
