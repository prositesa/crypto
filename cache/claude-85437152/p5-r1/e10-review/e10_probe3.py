"""Read-only probe: funding-caused breach with a positive boundary past the mark."""

import sys

ROOT = sys.argv[1]
sys.path[:0] = [ROOT + "/src", ROOT]

from decimal import Decimal as D  # noqa: E402

from tests.unit.sim import NOW, core, frame, order, profile  # noqa: E402

engine, _ = core(profile(fee="0"), collateral="11")
engine.observe(frame())  # mark 100, bid 99, ask 101
engine.accept(order(engine.profile))
print("[P9 entry]", engine.entry_price, "boundary before", engine.liquidation_price())
income = engine.funding("f", D("0.095"), utc_ns=NOW)
last = engine.fills[-1]
print("[P9 funding]", income.amount, "| liquidation fill price", last.price, "| mark 100 bid 99",
      "| reason", last.liquidation_reason, "| realized", last.realized_pnl)
