"""Probe: how E1 classifies the Sim's native codes on the COIN-M segment (scratch only)."""

import asyncio
import os
import sys

root = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_727bfb2f-74e-12"
sys.path.insert(0, os.path.join(root, "src"))
sys.path.insert(0, root)

from tests.unit.sim import order, profile, simulation  # noqa: E402
from trader_domain.exchange_models import TimeInForce  # noqa: E402
from trader_domain.venue_ports import DispatchToken  # noqa: E402


async def main() -> None:
    for inverse in (False, True):
        exchange, p = simulation(supplied_profile=profile(inverse=inverse))
        req = order(p, price="98", tif=TimeInForce.GTC)
        token = DispatchToken(req.dispatch_key)
        await exchange.submit_order(token, req, deadline_ns=10**15)
        dup = await exchange.submit_order(token, req, deadline_ns=10**15)
        gtx = order(p, serial=2, price="102", tif=TimeInForce.GTX)
        cross = await exchange.submit_order(
            DispatchToken(gtx.dispatch_key), gtx, deadline_ns=10**15
        )
        missing = await exchange.order_by_client_id(
            p.key, order(p, serial=3).client_id, deadline_ns=10**15
        )
        print(
            p.key.segment.value,
            "dup",
            dup.outcome.outcome_class.value,
            dup.outcome.exchange_code,
            "gtx",
            cross.outcome.outcome_class.value,
            cross.outcome.exchange_code,
            "missing",
            missing.outcome.outcome_class.value,
            missing.outcome.exchange_code,
        )


asyncio.run(main())
