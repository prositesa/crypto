import asyncio, sys
sys.path.insert(0, ".")
from tests.unit.marketdata.test_candle_keeper import *
from trader_domain.market_ports import MarketRestError, MarketRestFault

world = make_world(start_ms=Q + 7 * MINUTE + 30_000, bootstrapped=False)
world.exchange.broken = MarketRestError(MarketRestFault.SERVER_ERROR, "x")
async def main():
    task = asyncio.ensure_future(world.keeper.run())
    t0 = world.rig.clock.monotonic_ns()
    last = 0
    for sec in range(1, 260):
        await world.driver.seconds(1)
        c = world.keeper.counters
        if c.bootstraps_started != last:
            last = c.bootstraps_started
            print("second", sec, "started", c.bootstraps_started, "partial", c.bootstraps_partial, "calls", len(world.exchange.calls))
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
asyncio.run(main())
