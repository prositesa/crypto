"""E1: stale snapshot tasks pile up behind a long ban and delay the fresh requests afterwards.

Hub on fakes (virtual time). 13 symbols are watched. Every depth read answers BANNED with
retry_after = D seconds. After D seconds the ban is lifted. We count asyncio tasks while the ban
lasts and measure how long after the lift the books take to become usable.
"""

import asyncio
import sys

import common
from common import run

from tests.unit.marketdata.hubrig import make_hub
from trader_domain.clock import NS_PER_S
from trader_domain.market_ports import MarketRestError, MarketRestFault
from trader_domain.order_book import BookState

S = NS_PER_S
WATCH = [
    "BTCUSDT", "ETHUSDT", "XAUUSDT", "TSLAUSDT", "NVDAUSDT", "LGELECTRONICSUSDT",
    "BTCUSDC", "BTCUSDT_261225", "BTCUSDT_270326", "ETHUSDT_270326",
    "BTCUSD_PERP", "BTCUSD_261225", "ETHUSD_PERP",
]


async def scenario(ban_s: int) -> None:
    rig = make_hub()
    hub = rig.hub
    await hub.start()
    await rig.hold(6)
    # take over the watch set before any snapshot succeeded: ban first
    rig.rest.broken["depth"] = MarketRestError(
        MarketRestFault.BANNED, "ban", http_status=418, retry_after_ns=ban_s * S
    )
    hub.watch(WATCH)
    t0 = rig.clock.monotonic_ns()
    peak = 0
    elapsed = 0
    while elapsed < ban_s:
        await rig.hold(30, step_s=5)
        elapsed += 30
        n = len(asyncio.all_tasks())
        peak = max(peak, n)
        if elapsed % 600 == 0:
            d = hub.diagnostics()
            print(f"  t+{elapsed:5d}s tasks={n:5d} snapshots_requested={d.sync.snapshots_requested}"
                  f" abandoned={d.sync.snapshots_abandoned} in_flight={d.scheduler.high_water}"
                  f" skipped_unwanted={d.scheduler.skipped_unwanted}")
    print(f"ban {ban_s}s: peak tasks {peak}")
    del rig.rest.broken["depth"]
    lifted = rig.clock.monotonic_ns()
    ready_after = None
    for i in range(1, 4000):
        await rig.hold(1, step_s=1)
        states = hub._sync.book_states()
        usable = [s for s in states.values() if s in (BookState.SYNCED, BookState.SEEDED)]
        if len(usable) == len(WATCH):
            ready_after = i
            break
    d = hub.diagnostics()
    print(f"after the lift: all {len(WATCH)} books usable after {ready_after} s; "
          f"skipped_unwanted={d.scheduler.skipped_unwanted} tasks now={len(asyncio.all_tasks())}")
    await hub.stop()


async def main() -> None:
    for ban in (int(a) for a in sys.argv[1:]) or (600,):
        print(f"--- ban {ban} s")
        await scenario(ban)


run(main())
