"""E14: memory plateau of the whole hub with STALLED consumers (three subscriptions, three policies,
never read) over 60 virtual minutes: traced memory at minute 10 / 30 / 60, queue counters, task count.
"""

import asyncio
import gc
import tracemalloc

import common
from common import run

from tests.unit.marketdata.hubrig import make_hub
from trader.marketdata.events import MarketEventKind
from trader.marketdata.feeds import FeedPolicy
from trader_domain.clock import NS_PER_S

K = MarketEventKind


async def main():
    rig = make_hub()
    hub = rig.hub
    await hub.start()
    subs = [
        hub.subscribe_events(set(K), None, 500, FeedPolicy.CONFLATE_BY_KEY),
        hub.subscribe_events(set(K), None, 500, FeedPolicy.DROP_OLDEST_COUNTED),
        hub.subscribe_events(set(K), None, 500, FeedPolicy.NEVER_DROP_MARK_INCOMPLETE),
    ]
    tracemalloc.start(8)
    marks = {}
    for minute in range(1, 41):
        await rig.hold(60, step_s=1)
        rig.waiter.deadlines.clear()
        if minute in (10, 25, 40):
            gc.collect()
            cur, peak = tracemalloc.get_traced_memory()
            marks[minute] = cur
            print(f"minute {minute}: traced={cur/1e6:.2f} MB, tasks={len(asyncio.all_tasks())}, "
                  f"events pending={[s.pending for s in subs]}")
    for i, s in enumerate(subs):
        print(f"sub{i} {s._feed.policy.value}: {s.counters}")  # noqa: SLF001
    print("growth 10->25:", f"{(marks[25]-marks[10])/1e3:.0f} KB", " 25->40:", f"{(marks[40]-marks[25])/1e3:.0f} KB")
    top = tracemalloc.take_snapshot().statistics("lineno")[:6]
    for stat in top:
        print("   ", stat)
    await hub.stop()


run(main())
