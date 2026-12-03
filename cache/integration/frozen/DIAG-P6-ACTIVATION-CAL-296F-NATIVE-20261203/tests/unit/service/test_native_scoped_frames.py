"""Scoped relay tags retain their actual session generation through the original hub."""

from __future__ import annotations

import asyncio

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_user_stream import (
    ATTRIBUTION,
    MemoryLink,
    MemoryOpener,
    item,
    order_frame,
)
from tests.unit.recon.e13_support import recon_rig
from trader.adapters.base.sbox_verbs import (
    OPEN_TIMEOUT_S,
    HubSignal,
    StreamHub,
    StreamItem,
    StreamItemKind,
    VerbRefusedError,
    decode_relay_item,
)
from trader.adapters.binance.user_stream import BinanceUserStream
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId


@pytest.mark.parametrize(
    "change",
    [
        {"segment": "BYBIT_LINEAR"},
        {"generation": 0},
        {"generation": True},
        {"seq": 0},
        {"extra": True},
    ],
)
def test_scoped_wire_rejects_invalid_origin_or_generation(change: dict[str, object]) -> None:
    payload: dict[str, object] = {
        "venue": "BINANCE",
        "segment": "USD_M",
        "generation": 1,
        "frame": "{}",
        "seq": 1,
    }
    payload.update(change)
    with pytest.raises(VerbRefusedError):
        decode_relay_item(item(payload))


def test_original_scope_and_generation_gate_the_existing_hub() -> None:
    rig = recon_rig(protect=False, entry_seed="flat")

    async def scenario() -> None:
        hub = StreamHub(MemoryOpener(MemoryLink()), rig.clock)
        venue, segment = VenueId.BINANCE, ContractVenue.USD_M
        scope = VenueScope(book=RiskBook.SIMULATION, venue_id=venue, segment=segment)
        scoped = hub.subscribe_session(venue, segment)
        legacy = hub.subscribe(venue)
        hub._pending[venue] = 1.0
        hub._dispatch(*decode_relay_item(item({"attached": "BINANCE"})))
        assert await legacy.get() == HubSignal(opened=True)
        hub._scoped_requested[venue] = asyncio.get_running_loop().time() + OPEN_TIMEOUT_S
        hub._dispatch(*decode_relay_item(item({"scoped": "BINANCE"})))
        hub._session_requested.add((venue, segment))
        hub._dispatch(
            *decode_relay_item(
                item(
                    {
                        "venue": "BINANCE",
                        "segment": "USD_M",
                        "state": "LIVE",
                        "generation": 2,
                        "seq": 1,
                    }
                )
            )
        )
        assert await scoped.get() == HubSignal(opened=True)
        text = order_frame(1)
        hub._dispatch(
            *decode_relay_item(
                item(
                    {
                        "venue": "BINANCE",
                        "segment": "COIN_M",
                        "generation": 99,
                        "frame": text,
                        "seq": 2,
                    }
                )
            )
        )
        assert scoped._queue.empty()
        assert await legacy.get() == StreamItem(StreamItemKind.FRAME, seq=2, text=text)
        hub._dispatch(
            *decode_relay_item(
                item(
                    {
                        "venue": "BINANCE",
                        "segment": "USD_M",
                        "generation": 2,
                        "frame": text,
                        "seq": 3,
                    }
                )
            )
        )
        tagged = await scoped.get()
        assert isinstance(tagged, StreamItem)
        assert tagged.segment is segment
        assert tagged.generation == 2
        legacy_frame = await legacy.get()
        assert isinstance(legacy_frame, StreamItem)
        assert legacy_frame.text == text
        assert legacy_frame.segment is None
        stream = BinanceUserStream(scope, hub=hub, clock=rig.clock, attribution=ATTRIBUTION)
        assert stream.decode_scoped(text, received_mono_ns=1, received_utc_ns=1).events
        hub._dispatch(
            *decode_relay_item(
                item(
                    {
                        "venue": "BINANCE",
                        "segment": "USD_M",
                        "generation": 1,
                        "frame": text,
                        "seq": 4,
                    }
                )
            )
        )
        stale = await scoped.get()
        assert isinstance(stale, StreamItem)
        assert stale.kind is StreamItemKind.GAP
        assert (venue, segment) not in hub._session_requested
        assert await legacy.get() == StreamItem(StreamItemKind.FRAME, seq=4, text=text)
        scoped.close()
        legacy.close()
        hub.close()

    async def bounded() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await scenario()

    asyncio.run(bounded())


def test_new_generation_invalidates_an_already_queued_old_frame() -> None:
    rig = recon_rig(protect=False, entry_seed="flat")

    async def scenario() -> None:
        hub = StreamHub(MemoryOpener(MemoryLink()), rig.clock)
        venue, segment = VenueId.BINANCE, ContractVenue.USD_M
        sub = hub.subscribe_session(venue, segment)
        hub._pending[venue] = 1.0
        hub._dispatch(*decode_relay_item(item({"attached": "BINANCE"})))
        hub._scoped_requested[venue] = asyncio.get_running_loop().time() + OPEN_TIMEOUT_S
        hub._dispatch(*decode_relay_item(item({"scoped": "BINANCE"})))
        hub._session_requested.add((venue, segment))
        hub._dispatch(
            *decode_relay_item(
                item(
                    {
                        "venue": "BINANCE",
                        "segment": "USD_M",
                        "state": "LIVE",
                        "generation": 1,
                        "seq": 1,
                    }
                )
            )
        )
        assert await sub.get() == HubSignal(opened=True)
        text = order_frame(1)
        hub._dispatch(
            *decode_relay_item(
                item(
                    {
                        "venue": "BINANCE",
                        "segment": "USD_M",
                        "generation": 1,
                        "frame": text,
                        "seq": 2,
                    }
                )
            )
        )
        hub._dispatch(
            *decode_relay_item(
                item(
                    {
                        "venue": "BINANCE",
                        "segment": "USD_M",
                        "state": "LIVE",
                        "generation": 2,
                        "seq": 3,
                    }
                )
            )
        )
        old = await sub.get()
        assert isinstance(old, StreamItem)
        assert old.text == text
        assert old.generation == 1
        assert sub.dequeued_revision < sub.revision
        assert await sub.get() == HubSignal(opened=True)
        sub.close()
        hub.close()

    async def bounded() -> None:
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            await scenario()

    asyncio.run(bounded())


def test_late_scoped_ack_cannot_revive_its_original_attach_deadline() -> None:
    rig = recon_rig(protect=False, entry_seed="flat")

    async def scenario() -> None:
        hub = StreamHub(MemoryOpener(MemoryLink()), rig.clock)
        venue, segment = VenueId.BINANCE, ContractVenue.USD_M
        subscription = hub.subscribe_session(venue, segment)
        try:
            loop = asyncio.get_running_loop()
            hub._pending[venue] = loop.time() + OPEN_TIMEOUT_S
            hub._dispatch(*decode_relay_item(item({"attached": "BINANCE"})))
            hub._scoped_requested[venue] = loop.time()
            with pytest.raises(VerbRefusedError) as refused:
                hub._dispatch(*decode_relay_item(item({"scoped": "BINANCE"})))
            assert refused.value.args == ("SBOX_SCOPED_NOT_ASKED",)
            assert venue not in hub._scoped_attached
        finally:
            subscription.close()
            hub.close()

    asyncio.run(scenario())
