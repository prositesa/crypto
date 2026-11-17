"""Delivery provenance across real relay queues, buffering and asynchronous consumers."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Callable

import pytest

from tests.unit.adapters.bybit.test_user_stream import consumer, exec_row, frame
from tests.unit.adapters.stream_support import LinkOpener, VenueLink, hub_of, next_event
from trader.adapters.base.sbox_verbs import (
    SUBSCRIBER_QUEUE_CAP,
    HubSignal,
    HubSubscription,
    StreamHub,
    StreamItem,
    StreamItemKind,
)
from trader.adapters.bybit.user_stream import BybitUserStream
from trader_domain.user_events import OrderEvent, StreamState, UserEvent
from trader_domain.venues import VenueId


async def until(predicate: Callable[[], bool]) -> None:
    async with asyncio.timeout(2):
        while not predicate():  # noqa: ASYNC110 - observe actual queue progress under a watchdog
            await asyncio.sleep(0)


def subscription(user: BybitUserStream) -> HubSubscription:
    sub = user._subscription  # observe actual queue admission, not a mock epoch
    assert sub is not None
    return sub


async def stop(hub: StreamHub) -> None:
    hub.close()
    task = hub._task  # reap the actual connection owner before leaving the loop
    if task is not None:
        await asyncio.gather(task, return_exceptions=True)


async def gap_states(events: AsyncIterator[UserEvent]) -> None:
    lost, opened = await next_event(events), await next_event(events)
    assert isinstance(lost, StreamState)
    assert not lost.connected
    assert isinstance(opened, StreamState)
    assert opened.connected


def test_queued_gap_invalidates_delivery_while_async_consumer_is_suspended() -> None:
    async def scenario() -> None:
        link = VenueLink(VenueId.BYBIT)
        hub = hub_of(LinkOpener(link))
        user, entered, resume = consumer(hub), asyncio.Event(), asyncio.Event()
        events = user.events()
        assert isinstance(events, AsyncGenerator)
        pending: asyncio.Task[tuple[OrderEvent, bool]] | None = None
        try:
            assert isinstance(await next_event(events), StreamState)
            epoch = user.epoch
            assert user.release(epoch)

            async def enrich() -> tuple[OrderEvent, bool]:
                event = await next_event(events)
                assert isinstance(event, OrderEvent)
                token = user.delivery_token
                assert user.delivery_current(token)
                entered.set()
                await resume.wait()
                return event, user.delivery_current(token)

            pending = asyncio.create_task(enrich())
            link.frame(frame("execution", exec_row()))
            await until(entered.is_set)
            sub = subscription(user)
            revision = sub.revision
            link.gap()
            await until(lambda: sub.revision > revision)
            assert user.epoch == epoch  # the relay queued GAP before the base generator resumed
            resume.set()
            event, current = await pending
            assert (event.trade_id, current) == ("e-1", False)
            await gap_states(events)
            assert user.epoch == epoch + 1
            assert user.release(user.epoch)
            link.frame(frame("execution", exec_row(execId="e-2"), frame_id="f-2"))
            fresh = await next_event(events)
            assert isinstance(fresh, OrderEvent)
            assert fresh.trade_id == "e-2"
            assert user.delivery_current(user.delivery_token)
            user.close()
            assert not user.delivery_current(user.delivery_token)
        finally:
            resume.set()
            if pending is not None and not pending.done():
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
            user.close()
            await events.aclose()
            await stop(hub)

    asyncio.run(scenario())


def test_released_buffer_keeps_original_revision_and_fill_dedupe_across_queued_gap() -> None:
    async def scenario() -> None:
        link = VenueLink(VenueId.BYBIT)
        hub = hub_of(LinkOpener(link))
        user = consumer(hub)
        events = user.events()
        assert isinstance(events, AsyncGenerator)
        pending: asyncio.Task[object] | None = None
        try:
            assert isinstance(await next_event(events), StreamState)
            epoch = user.epoch
            link.frame(frame("execution", exec_row(execId="e-1"), exec_row(execId="e-2")))
            pending = asyncio.create_task(next_event(events))
            await until(lambda: user.counters.frames == 1)
            assert not pending.done()
            assert user.release(epoch)
            first = await pending
            assert isinstance(first, OrderEvent)
            assert first.trade_id == "e-1"
            token = user.delivery_token
            assert user.delivery_current(token)
            sub = subscription(user)
            revision = sub.revision
            link.gap()
            await until(lambda: sub.revision > revision)
            assert user.epoch == epoch
            second = await next_event(events)  # the already released list precedes the GAP
            assert isinstance(second, OrderEvent)
            assert second.trade_id == "e-2"
            assert second.stamp == first.stamp
            assert not user.delivery_current(token)
            assert not user.delivery_current(user.delivery_token)
            await gap_states(events)
            assert user.release(user.epoch)
            link.frame(frame("execution", exec_row(execId="e-2"), frame_id="duplicate"))
            link.frame(frame("execution", exec_row(execId="e-3"), frame_id="fresh"))
            fresh = await next_event(events)
            assert isinstance(fresh, OrderEvent)
            assert fresh.trade_id == "e-3"
            assert user.counters.duplicates == 1
            assert user.delivery_current(user.delivery_token)
        finally:
            if pending is not None and not pending.done():
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
            user.close()
            await events.aclose()
            await stop(hub)

    asyncio.run(scenario())


def test_hub_revision_tracks_boundaries_and_overflow_without_changing_public_items() -> None:
    async def scenario() -> None:
        hub = hub_of(LinkOpener())
        sub = hub.subscribe(VenueId.BYBIT)
        other = hub.subscribe(VenueId.BYBIT)
        try:
            assert sub.lifetime is not other.lifetime
            assert (sub.revision, sub.dequeued_revision) == (0, 0)
            opened = HubSignal(opened=True)
            sub.put(opened)
            assert sub.revision == 1
            assert await sub.get() is opened
            assert sub.dequeued_revision == 1
            sub.wake()
            assert await sub.get() is None
            assert sub.revision == sub.dequeued_revision == 1
            gap = StreamItem(StreamItemKind.GAP)
            sub.put(gap)
            assert sub.revision == 2
            assert await sub.get() is gap
            assert sub.dequeued_revision == 2
            closed = HubSignal(opened=False)
            sub.put(closed)
            for _ in range(SUBSCRIBER_QUEUE_CAP - 1):
                sub.put(StreamItem(StreamItemKind.FRAME, text="earlier"))
            latest = StreamItem(StreamItemKind.FRAME, text="latest")
            sub.put(latest)  # overflow retains the last signal and the original incoming object
            assert sub.revision == 4
            implicit_gap = await sub.get()
            assert isinstance(implicit_gap, StreamItem)
            assert implicit_gap.kind is StreamItemKind.GAP
            assert await sub.get() is closed
            assert await sub.get() is latest
            assert sub.dequeued_revision == 4
        finally:
            sub.close()
            other.close()
            await stop(hub)

    asyncio.run(scenario())


async def publish_boundary(
    boundary: str, user: BybitUserStream, link: VenueLink, opener: LinkOpener, later: VenueLink
) -> None:
    sub = subscription(user)
    revision = sub.revision
    if boundary == "ordinary":
        for index in range(64):
            link.frame(frame("execution", exec_row(execId=f"next-{index}")))
        await until(lambda: sub._queue.qsize() >= 64)
        assert sub.revision == revision
    elif boundary == "overflow":
        for _ in range(SUBSCRIBER_QUEUE_CAP + 1):
            sub.put(StreamItem(StreamItemKind.FRAME, text="queued"))
        assert sub.revision > revision
    elif boundary in {"disconnect", "reconnect"}:
        link.drop()
        advance = 2 if boundary == "reconnect" else 1
        await until(lambda: sub.revision >= revision + advance)
        if boundary == "reconnect":
            assert opener.opened[-1] is later
    elif boundary == "hub-close":
        user._hub.close()
    else:
        sub.close()


@pytest.mark.parametrize(
    "boundary",
    ["ordinary", "disconnect", "reconnect", "overflow", "hub-close", "subscription-close"],
)
def test_async_observation_uses_native_lifecycle_not_ordinary_frame_rate(boundary: str) -> None:
    async def scenario() -> None:
        link, later = VenueLink(VenueId.BYBIT), VenueLink(VenueId.BYBIT)
        opener = LinkOpener(link, later)
        hub = hub_of(opener)
        user, resume, entered = consumer(hub), asyncio.Event(), asyncio.Event()
        events = user.events()
        assert isinstance(events, AsyncGenerator)
        pending: asyncio.Task[bool] | None = None
        try:
            assert isinstance(await next_event(events), StreamState)
            epoch = user.epoch
            assert user.release(epoch)
            link.frame(frame("execution", exec_row()))
            event = await next_event(events)
            assert isinstance(event, OrderEvent)
            token = user.delivery_token
            assert user.delivery_current(token)
            assert not user.delivery_current(object())

            async def observation() -> bool:
                entered.set()
                await resume.wait()  # DATA observation; no account/API or authority fabricated.
                return user.delivery_current(token)

            pending = asyncio.create_task(observation())
            await entered.wait()
            await publish_boundary(boundary, user, link, opener, later)
            assert user.epoch == epoch  # no boundary was dequeued by the event consumer
            assert user.delivery_token is token  # no recapture can relabel this old event
            resume.set()
            assert await pending is (boundary == "ordinary")
            assert event.trade_id == "e-1"
        finally:
            resume.set()
            if pending is not None and not pending.done():
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
            user.close()
            await events.aclose()
            await stop(hub)

    asyncio.run(scenario())
