"""Read-only probe: SimExchange mark-cross liquidation at a computed (non-terminating) boundary."""

import asyncio
import sys

ROOT = sys.argv[1]
sys.path[:0] = [ROOT + "/src", ROOT]

from decimal import Decimal as D  # noqa: E402

from tests.unit.sim import NOW, frame, order, profile  # noqa: E402
from trader.adapters.sim.exchange import SimExchange  # noqa: E402
from trader.adapters.sim.scripts import FaultScript  # noqa: E402
from trader.adapters.sim.settings import SimCapital, SimSettings  # noqa: E402
from trader_domain.clock import ManualClock  # noqa: E402
from trader_domain.venue_ports import DispatchToken  # noqa: E402

DL = 10**15


async def main() -> None:
    p = profile(fee="0")
    ex = SimExchange(
        SimSettings(scope=p.capabilities.scope, profiles=(p,),
                    capital=(SimCapital(key=p.key, wallet=D(11), isolated_collateral=D(11), leverage=10),),
                    dual_side_position=False, multi_assets_margin=False),
        ManualClock(NOW), FaultScript(()),
    )
    ex.observe(p.key, frame())
    req = order(p)
    await ex.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DL)
    try:
        ex.observe(p.key, frame(sequence=2, now=NOW + 1, mark="90", contract="90",
                                bids=(("89", "9"),), asks=(("91", "9"),)))
        print("[P10 observe] ok")
    except Exception as exc:  # noqa: BLE001
        core = ex.cores[p.key]
        print("[P10 observe raised]", type(exc).__name__, str(exc)[:160].replace("\n", " "),
              "| core position now", core.quantity, "| core fills", len(core.fills))
    for name, call in (
        ("fills_since", lambda: ex.fills_since(p.key, 0, until_ms=None, deadline_ns=DL)),
        ("liquidations_since", lambda: ex.liquidations_since(None, 0, until_ms=None, deadline_ns=DL)),
        ("orders_since", lambda: ex.orders_since(p.key, 0, until_ms=None, deadline_ns=DL)),
    ):
        try:
            r = await call()
            print(f"[P10 {name}]", r.outcome.outcome_class.value, None if r.snapshot is None else len(r.snapshot))
        except Exception as exc:  # noqa: BLE001
            print(f"[P10 {name} raised]", type(exc).__name__, str(exc)[:160].replace("\n", " "))


asyncio.run(main())
