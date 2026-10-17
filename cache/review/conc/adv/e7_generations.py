"""E7: late frames of an OLD generation must not touch the NEW book (and vice versa).

The old session's close() is held open by a gate, so the old connection keeps delivering AFTER the
hand-over (commit). A gap event is pushed on the old connection; the new generation's book must stay
SYNCED. The mirror case: a gap on the STANDBY connection must not hurt the serving (old) book.
"""

import asyncio

import common
from common import describe, other_tasks, run

import trader.marketdata.link as link_module
from tests.contract.stream.fakes import FakeStreamSession
from tests.unit.marketdata.bookrig import (
    BTC,
    book_snapshot,
    depth_frame,
    make_book_rig,
)
from tests.unit.marketdata.hubkit import FSTREAM_PUBLIC, S
from trader_domain.order_book import BookState

KEY = FSTREAM_PUBLIC


def snap_state(books):
    s = books.rig.store.snapshot(BTC)
    return None if s is None else (s.book_state.value, s.book_last_update_id)


async def scenario(case: str):
    saved = link_module.HOUR_NS
    link_module.HOUR_NS = 10 * S
    try:
        books = make_book_rig(settings_overrides={"rotate_after_h": 23})
    finally:
        link_module.HOUR_NS = saved
    rig = books.rig
    gate = asyncio.Event()
    original_close = FakeStreamSession.close
    key_target = rig.endpoint(KEY).target

    async def slow_close(self):
        if self.peer.endpoint.target == key_target and not gate.is_set():
            await gate.wait()
        return await original_close(self)

    FakeStreamSession.close = slow_close  # type: ignore[method-assign]
    try:
        from tests.unit.marketdata.bookkit import FakeDepthRest  # noqa: F401
        rig.carry(["BTCUSDT"])
        from trader.marketdata.book_sync import book_targets

        books.sync.set_targets(book_targets(rig.tracker, list(rig.tracker.watched), rig.catalog, rig.settings))
        await rig.supervisor.start()
        loop = asyncio.create_task(books.scheduler.run(books.sync))
        await rig.hold(3)
        books.rest.serve(BTC, book_snapshot(100), book_snapshot(305))
        rig.peer(KEY).push_text(depth_frame(BTC, 90, 105, 80))
        await rig.hold(2)
        print(case, "synced:", snap_state(books))
        old_peer = rig.endpoint(KEY).peers[0]
        await rig.hold(220, step_s=5)
        if case == "late-old-after-commit":
            for _ in range(60):
                rig.push_canary()
                if len(rig.endpoint(KEY).peers) == 2:
                    new_peer = rig.endpoint(KEY).peers[1]
                    if not new_peer.closed and new_peer.inbound.empty():
                        # the replacement delivers its first event (joins snapshot 305)
                        if not getattr(scenario, "pushed", False):
                            new_peer.push_text(depth_frame(BTC, 300, 310, 290))
                            scenario.pushed = True
                await rig.driver.seconds(1)
                if books.sync.counters.generations_committed:
                    break
            print(case, "committed:", books.sync.counters.generations_committed, "old closed:", old_peer.closed,
                  "state:", snap_state(books))
            # the old connection is still delivering (close is gated): feed it a GAP
            before = books.sync.counters
            old_peer.push_text(depth_frame(BTC, 500, 510, 400))  # pu 400 != last
            old_peer.push_text(depth_frame(BTC, 511, 520, 510))
            await rig.hold(2)
            after = books.sync.counters
            print(case, "state after late old events:", snap_state(books),
                  "stale_generation:", after.depth_stale_generation - before.depth_stale_generation,
                  "desyncs:", after.desyncs, "resyncs_scheduled:", after.resyncs_scheduled)
        elif case == "gap-on-standby":
            for tick in range(80):
                rig.push_canary()
                if len(rig.endpoint(KEY).peers) == 2:
                    new_peer = rig.endpoint(KEY).peers[1]
                    if not new_peer.closed and not getattr(scenario, "gap_sent", False):
                        new_peer.push_text(depth_frame(BTC, 300, 310, 290))
                        new_peer.push_text(depth_frame(BTC, 311, 320, 300))  # a gap on the standby
                        scenario.gap_sent = True
                await rig.driver.seconds(1)
                if getattr(scenario, "gap_sent", False) and len(rig.endpoint(KEY).peers) == 2 and tick < 70:
                    rows = [(h.generation, h.standby, h.state.value, h.last_update_id, h.buffered_events) for h in books.sync.health(rig.clock.monotonic_ns())]
                    print("  t", rig.clock.monotonic_ns() // S, rows, "events", books.sync.counters.depth_events, "applied", books.sync.counters.events_applied)
            c = books.sync.counters
            print(case, "serving state:", snap_state(books), "desyncs:", c.desyncs, "committed:", c.generations_committed,
                  "discarded:", c.generations_discarded, "rotations:", rig.status(KEY).rotations)
        gate.set()
        loop.cancel()
        await asyncio.gather(loop, return_exceptions=True)
    finally:
        FakeStreamSession.close = original_close  # type: ignore[method-assign]
        gate.set()
        await rig.supervisor.stop()
    print(case, "leaked:", describe(other_tasks()))


async def main():
    for case in ("late-old-after-commit", "gap-on-standby"):
        scenario.__dict__.pop("pushed", None)
        scenario.__dict__.pop("gap_sent", None)
        await scenario(case)


run(main())
