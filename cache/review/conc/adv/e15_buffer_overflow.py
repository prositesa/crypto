"""E15: the depth buffer of a book that waits for its snapshot overflows (the snapshot never comes).

Counters must show it (build_overflows, overflow_resyncs, health.resyncs), memory stays bounded (the
buffer is cut at 1000 events), the allowance of resyncs is not consumed, and the book is not shown usable.
"""

import asyncio
import tracemalloc

import common
from common import run

from tests.unit.marketdata.bookrig import BTC, book_snapshot, depth_frame, make_book_rig
from tests.unit.marketdata.bookkit import refusal
from tests.unit.marketdata.hubkit import FSTREAM_PUBLIC
from trader.marketdata.book_sync import MAX_BUFFER_EVENTS
from trader_domain.market_ports import MarketRestFault


async def main():
    books = make_book_rig(round_trip_s=0.2)
    rig = books.rig
    rig.carry([BTC])
    from trader.marketdata.book_sync import book_targets

    books.sync.set_targets(book_targets(rig.tracker, list(rig.tracker.watched), rig.catalog, rig.settings))
    await rig.supervisor.start()
    loop = asyncio.create_task(books.scheduler.run(books.sync))
    await rig.hold(3)
    # every snapshot request fails for a long time: the build keeps buffering
    books.rest.serve(BTC, refusal(MarketRestFault.SERVER_ERROR))
    tracemalloc.start()
    last = 1000
    for n in range(3 * MAX_BUFFER_EVENTS + 50):
        peer = rig.peer(FSTREAM_PUBLIC)
        first, end = last + 1, last + 2
        peer.push_text(depth_frame(BTC, first, end, last))
        last = end
        if n % 100 == 99:
            rig.push_canary()
            await rig.driver.advance(200_000_000)
    await rig.hold(2)
    cur, peak = tracemalloc.get_traced_memory()
    c = books.sync.counters
    h = books.sync.health(rig.clock.monotonic_ns())
    print("events pushed:", 3 * MAX_BUFFER_EVENTS + 50, " depth_events:", c.depth_events)
    print("build_overflows:", c.build_overflows, " store.overflow_resyncs:", rig.store.counters.overflow_resyncs,
          " snapshots_failed:", c.snapshots_failed, " resyncs_scheduled:", c.resyncs_scheduled, " desyncs:", c.desyncs)
    print("book rows:", [(x.state.value, x.buffered_events, x.building) for x in h])
    print(f"traced memory {cur/1e6:.2f} MB (peak {peak/1e6:.2f} MB)")
    print("resync table (store):", dict(rig.store.resyncs()))
    snap = rig.store.snapshot(BTC)
    print("store book_state:", snap.book_state.value)
    loop.cancel()
    await asyncio.gather(loop, return_exceptions=True)
    await rig.supervisor.stop()


run(main())
