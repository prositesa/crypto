"""E13: the snapshot scheduler as a shared resource: books + on-demand depth_snapshot callers.

* at most 2 reads in flight, starts at least 250 ms apart, even with 50 concurrent on-demand callers
* callers cancelled while queued / in flight leave no slot taken and no counter wrong
* a refusal (BUDGET_REFUSED with a wait) holds everybody back, nobody retries in a loop
"""

import asyncio

import common
from common import run

from tests.unit.marketdata.hubrig import make_hub
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.market_ports import MarketRestError, MarketRestFault

S = NS_PER_S
SYMS = ["BTCUSDT", "ETHUSDT", "XAUUSDT", "TSLAUSDT", "NVDAUSDT", "LGELECTRONICSUSDT", "BTCUSDC", "BTCUSDT_261225"]


async def main():
    rig = make_hub(round_trip_s=0.5)
    hub = rig.hub
    await hub.start()
    await rig.hold(10)
    callers = [asyncio.create_task(hub.depth_snapshot(SYMS[i % len(SYMS)], 100)) for i in range(50)]
    await asyncio.sleep(0)
    # cancel a third of them at random moments
    for i, task in enumerate(callers):
        if i % 3 == 0:
            await rig.driver.advance(137 * NS_PER_MS)
            task.cancel()
    await rig.driver.seconds(60)
    results = await asyncio.gather(*callers, return_exceptions=True)
    done = sum(1 for r in results if not isinstance(r, BaseException))
    cancelled = sum(1 for r in results if isinstance(r, asyncio.CancelledError))
    print(f"callers: 50, answered {done}, cancelled {cancelled}, other {50 - done - cancelled}")
    depth_calls = rig.rest.calls_of("depth")
    starts = sorted(c.at_mono_ns for c in depth_calls)
    gaps = [b - a for a, b in zip(starts, starts[1:])]
    print(f"depth reads: {len(depth_calls)}, high_water in flight = {rig.rest.depth_high_water}, "
          f"min gap between starts = {min(gaps) / 1e6:.0f} ms (limit 250), scheduler.in_flight now = {hub._scheduler.in_flight}")
    c = hub.diagnostics().scheduler
    print("scheduler counters:", c)

    # a refusal holds everybody back
    rig.rest.failures["depth"] = [MarketRestError(MarketRestFault.BUDGET_REFUSED, "pool", retry_after_ns=20 * S)]
    callers = [asyncio.create_task(hub.depth_snapshot(SYMS[i], 5)) for i in range(5)]
    t0 = rig.clock.monotonic_ns()
    await rig.driver.seconds(15)
    n_during = len([c for c in rig.rest.calls_of("depth") if c.at_mono_ns >= t0])
    print(f"during the 20 s refusal: depth reads started = {n_during} (expect 1: the refused one)")
    await rig.driver.seconds(30)
    results = await asyncio.gather(*callers, return_exceptions=True)
    print("after the wait:", [type(r).__name__ for r in results])
    await hub.stop()
    print("leaked tasks:", len([t for t in asyncio.all_tasks() if t is not asyncio.current_task()]))


run(main())
