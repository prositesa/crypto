"""A relayed frame can wait through an unobserved listing A/B/A transition.

This component witness uses a scripted relay and scripted public listing data;
it does not establish a live exchange or production composition.
"""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING
from unittest.mock import patch

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_user_stream import MemoryOpener, order_frame
from tests.unit.marketdata import hubrig
from tests.unit.recon.e13_support import recon_rig
from tests.unit.service.test_native_venue_stream import ScopedMemoryLink
from trader.adapters.base.sbox_verbs import StreamHub
from trader.adapters.base.user_stream import DecodedKind
from trader.adapters.binance.user_stream import BinanceUserStream
from trader.sys.service.native_listing_attribution import (
    CurrentBinanceAttribution,
    NativeAttributionRecheck,
)
from trader.sys.service.native_venue_stream import NativeVenueStreams
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import Listing
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenuePosition, VenueResult, VenueScope
from trader_domain.venues import InstrumentKey, VenueId

if TYPE_CHECKING:
    import pytest

    from trader.adapters.base.user_stream import FrameVerdict


def test_queued_frame_during_unobserved_ambiguous_listing_is_not_attributed(  # noqa: PLR0915 -- One ordered actor lifetime.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = recon_rig()
    with patch.object(hubrig, "ManualClock", return_value=rig.clock):
        market = hubrig.make_hub(round_trip_s=0)
    assert market.clock is rig.clock
    usd, coin = ContractVenue.USD_M, ContractVenue.COIN_M
    segments = (usd, coin)
    coin_listing = market.rest.listings[coin]
    assert all(row.symbol != "BTCUSDT" for row in coin_listing.records)
    template = coin_listing.records[0]
    # This extra scripted row is validated by the actual contract schema.
    duplicate = ContractRecord.model_validate({**template.model_dump(), "symbol": "BTCUSDT"})
    ambiguous = Listing(
        venue=coin,
        records=(*coin_listing.records, duplicate),
        fetched_utc_ns=coin_listing.fetched_utc_ns,
    )

    async def scenario() -> None:  # noqa: PLR0915 -- One ordered actor lifetime.
        refresher = market.hub._universe
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            for segment in segments:
                assert await refresher.read_once(segment)
        async with market.hub:
            source = CurrentBinanceAttribution(market.hub)
            attribution = source()
            assert attribution is not None
            assert attribution.symbols["BTCUSDT"] is usd
            received_frame, release_frame = asyncio.Event(), asyncio.Event()

            class HeldFrameLink(ScopedMemoryLink):
                async def receive(self) -> bytes:
                    item = await super().receive()
                    if "frame" in json.loads(item)["payload"]:
                        received_frame.set()
                        await release_frame.wait()
                    return item

            link = HeldFrameLink()
            hub = StreamHub(MemoryOpener(link), rig.clock)
            scopes = {
                segment: VenueScope(
                    book=RiskBook.SIMULATION, venue_id=VenueId.BINANCE, segment=segment
                )
                for segment in segments
            }
            streams = {
                segment: BinanceUserStream(
                    scopes[segment],
                    hub=hub,
                    clock=rig.clock,
                    attribution=attribution,
                    attribution_source=source,
                )
                for segment in segments
            }
            rig.recon._streams = dict(streams)
            rig.recon._attribution_recheck = NativeAttributionRecheck(
                streams, required=frozenset(segments)
            )
            failures: list[BaseException] = []
            owner = NativeVenueStreams(
                {scopes[segment]: streams[segment] for segment in segments},
                on_failure=failures.append,
            )
            for segment in segments:
                owner.bind(scopes[segment], rig.recon)
            decoded, reached, resume = asyncio.Event(), asyncio.Event(), asyncio.Event()
            verdicts: list[DecodedKind] = []
            original_decode = streams[usd].decode
            original_positions = rig.recon._reads[usd].positions

            def record_decode(
                text: str, *, received_mono_ns: int, received_utc_ns: int
            ) -> FrameVerdict:
                result = original_decode(
                    text, received_mono_ns=received_mono_ns, received_utc_ns=received_utc_ns
                )
                verdicts.append(result.kind)
                decoded.set()
                return result

            async def delayed_positions(
                key: InstrumentKey | None, *, deadline_ns: int
            ) -> VenueResult[tuple[VenuePosition, ...]]:
                result = await original_positions(key, deadline_ns=deadline_ns)
                reached.set()
                await resume.wait()
                return result

            monkeypatch.setattr(streams[usd], "decode", record_decode)
            pending: asyncio.Task[object] | None = None
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    assert await owner.open()
                    initial = await rig.recon.full("TEST", boot=True)
                    assert initial is not None
                    assert initial.consistent
                    assert set(rig.recon.release_streams()) == set(segments)
                    monkeypatch.setattr(rig.recon._reads[usd], "positions", delayed_positions)
                    pending = asyncio.create_task(rig.recon.full("LISTING_ABA"))
                    await reached.wait()

                    # The original public reader and MarketHub hook process both
                    # changes, while the actual relay receive holds this frame.
                    market.rest.listings[coin] = ambiguous
                    assert await refresher.read_once(coin)
                    observed = market.hub.listing(coin)
                    assert observed is not None
                    assert any(row.symbol == "BTCUSDT" for row in observed.records)
                    link.frame(order_frame(1))
                    await received_frame.wait()
                    assert not decoded.is_set()

                    market.rest.listings[coin] = coin_listing
                    assert await refresher.read_once(coin)
                    restored = market.hub.listing(coin)
                    assert restored is not None
                    assert all(row.symbol != "BTCUSDT" for row in restored.records)
                    assert not decoded.is_set()
                    release_frame.set()

                    await decoded.wait()
                    assert verdicts == [DecodedKind.UNATTRIBUTED]
            finally:
                release_frame.set()
                resume.set()
                if pending is not None:
                    await asyncio.gather(pending, return_exceptions=True)
                try:
                    await owner.close()
                finally:
                    await hub.reap()
            assert owner.release_ready
            assert hub.release_ready
            assert failures == []

    asyncio.run(scenario())
