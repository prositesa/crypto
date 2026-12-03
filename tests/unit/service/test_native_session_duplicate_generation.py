"""Two scoped consumers of one scripted relay must not lose buffered events.

The link is the existing in-memory scoped relay fixture. No real venue, account,
private key, authentication, signing, or production readiness is claimed here.
"""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_user_stream import ATTRIBUTION, MemoryOpener, order_frame
from tests.unit.service.test_native_venue_stream import ScopedMemoryLink
from trader.adapters.base.sbox_verbs import (
    HubSignal,
    StreamHub,
    StreamItem,
    StreamItemKind,
)
from trader.adapters.binance.user_stream import BinanceUserStream
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import OrderEvent, StreamState
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    import pytest

    from trader.adapters.base.user_stream import FrameVerdict


def test_same_generation_for_late_subscriber_preserves_existing_buffer(  # noqa: PLR0915 -- Both consumers and the retained event share one lifetime.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        clock = SystemClock()
        link = ScopedMemoryLink()
        hub = StreamHub(MemoryOpener(link), clock)
        first_scope = VenueScope(
            book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        second_scope = VenueScope(
            book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        first = BinanceUserStream(first_scope, hub=hub, clock=clock, attribution=ATTRIBUTION)
        second = BinanceUserStream(second_scope, hub=hub, clock=clock, attribution=ATTRIBUTION)
        first_open, second_open = asyncio.Event(), asyncio.Event()
        first_decoded, marker_decoded = asyncio.Event(), asyncio.Event()
        decoded = 0
        # session_events() frames are scoped: BinanceUserStream decodes them with decode_scoped
        # (0f520cf8a6), never with decode, so the observer wraps the decoder actually used.
        original_decode = first.decode_scoped

        def observe_decode(
            text: str, *, received_mono_ns: int, received_utc_ns: int
        ) -> FrameVerdict:
            nonlocal decoded
            result = original_decode(
                text, received_mono_ns=received_mono_ns, received_utc_ns=received_utc_ns
            )
            decoded += 1
            (first_decoded if decoded == 1 else marker_decoded).set()
            return result

        async def consume(user: BinanceUserStream, opened: asyncio.Event) -> None:
            async for event in user.session_events():
                if isinstance(event, StreamState) and event.connected:
                    opened.set()

        monkeypatch.setattr(first, "decode_scoped", observe_decode)
        first_task = asyncio.create_task(consume(first, first_open))
        second_task: asyncio.Task[None] | None = None
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await first_open.wait()
                epoch = first.epoch
                link.frame(order_frame(1))
                await first_decoded.wait()
                before = tuple(
                    event.order_id for event, _, _ in first._buffer if isinstance(event, OrderEvent)
                )
                assert before == ("1",)
                # This second subscription asks the original link for the same LIVE generation.
                second_task = asyncio.create_task(consume(second, second_open))
                await second_open.wait()
                link.frame(order_frame(2))
                # The first stream has now processed everything before this later marker.
                await marker_decoded.wait()
                requests = [
                    json.loads(body)["payload"]
                    for body in link.sent
                    if set(json.loads(body)["payload"]) == {"venue", "segment"}
                ]
                assert len(requests) == 2
                assert first.counters.gaps == 0
                after = tuple(
                    event.order_id for event, _, _ in first._buffer if isinstance(event, OrderEvent)
                )
                assert (first.epoch, after) == (epoch, ("1", "2"))
        finally:
            first.close()
            second.close()
            try:
                tasks = [first_task] if second_task is None else [first_task, second_task]
                await asyncio.wait_for(asyncio.gather(*tasks), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            finally:
                await asyncio.wait_for(hub.reap(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert hub.release_ready

    asyncio.run(exercise())


def test_session_snapshot_is_replayed_after_gap_and_overflow() -> None:
    async def exercise() -> None:
        hub = StreamHub(MemoryOpener(ScopedMemoryLink()), SystemClock())
        subscription = hub.subscribe_session(VenueId.BINANCE, ContractVenue.USD_M)
        try:
            subscription.put_session(1, "LIVE")
            assert await subscription.get() == HubSignal(opened=True)
            subscription.put_session(1, "LIVE")
            subscription.put(StreamItem(StreamItemKind.GAP))
            subscription.put_session(1, "LIVE")
            assert await subscription.get() == StreamItem(StreamItemKind.GAP)
            assert await subscription.get() == HubSignal(opened=True)
            subscription.put_session(2, "DOWN")
            down = await subscription.get()
            assert isinstance(down, HubSignal)
            assert not down.opened
            subscription.put_session(3, "LIVE")
            assert await subscription.get() == HubSignal(opened=True)
            for _ in range(10_000):
                subscription.put(None)
            subscription.put_session(4, "LIVE")
            assert await subscription.get() == StreamItem(StreamItemKind.GAP)
            assert await subscription.get() is None
            subscription.put_session(4, "LIVE")
            assert await subscription.get() == HubSignal(opened=True)
        finally:
            subscription.close()
            hub.close()

    asyncio.run(asyncio.wait_for(exercise(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000))
