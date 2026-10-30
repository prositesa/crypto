"""Scratch repro (review only): a live frame overtakes the released buffer."""

import asyncio

from tests.unit.adapters.binance.test_user_stream import (
    MemoryLink,
    MemoryOpener,
    next_event,
    order_frame,
    order_ids,
    stream,
)


def test_release_racing_a_live_frame_keeps_arrival_order() -> None:
    async def scenario() -> list[str]:
        link = MemoryLink()
        user = stream(MemoryOpener(link))
        events = user.events()
        await next_event(events)  # OPENED: buffering starts, consumer keeps iterating
        epoch = user.epoch
        link.frame(order_frame(1))
        link.frame(order_frame(2))
        pending = asyncio.ensure_future(next_event(events))
        await asyncio.sleep(0.2)
        assert not pending.done()  # 1 and 2 are held in the buffer
        link.frame(order_frame(3))  # arrives while the FULL run finishes
        await asyncio.sleep(0)  # the reader task queues it; the serve loop is woken
        assert user.release(epoch)  # the FULL run completes in the same tick
        got = [await pending] + [await next_event(events) for _ in range(2)]
        user.close()
        return order_ids(got)

    assert asyncio.run(scenario()) == ["1", "2", "3"]
