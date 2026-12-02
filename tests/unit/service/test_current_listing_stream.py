"""A current listing projection prevents stale stream attribution.

These component tests are not production stage wiring or venue-session liveness.
"""

import asyncio

from tests.unit.adapters.binance.test_user_stream import MemoryLink, MemoryOpener, order_frame
from tests.unit.marketdata.hubrig import make_hub
from trader.adapters.base.sbox_verbs import StreamHub
from trader.adapters.base.user_stream import DecodedKind
from trader.adapters.binance.user_stream import Attribution, BinanceUserStream
from trader.sys.service.native_listing_attribution import (
    CurrentBinanceAttribution,
    NativeAttributionRecheck,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import Listing
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import InstrumentKey, VenueId


async def _current_listing_scenario() -> None:
    rig = make_hub()
    usd, coin = ContractVenue.USD_M, ContractVenue.COIN_M
    tracker = rig.hub._tracker  # The real MarketHub owns this listing tracker.
    for segment in (usd, coin):
        tracker.update(rig.rest.listings[segment], rig.clock.monotonic_ns())
    async with rig.hub:
        usd_listing = rig.hub.listing(usd)
        coin_listing = rig.hub.listing(coin)
        assert usd_listing is not None
        assert coin_listing is not None
        assert any(record.symbol == "BTCUSDT" for record in usd_listing.records)
        assert all(record.symbol != "BTCUSDT" for record in coin_listing.records)
        assert "BTCUSDT" not in coin_listing.skipped_symbols
        source = CurrentBinanceAttribution(rig.hub)
        attribution = source()
        assert attribution == Attribution.from_listing(
            InstrumentKey(record.venue, record.symbol)
            for listing in (usd_listing, coin_listing)
            for record in listing.records
        )
        assert attribution is not None
        hub = StreamHub(MemoryOpener(MemoryLink()), rig.clock)
        stream = BinanceUserStream(
            VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=usd),
            hub=hub,
            clock=rig.clock,
            attribution=attribution,
            attribution_source=source,
        )
        try:
            frame = order_frame(1)
            first = stream.decode(
                frame,
                received_mono_ns=rig.clock.monotonic_ns(),
                received_utc_ns=rig.clock.now_utc_ns(),
            )
            assert first.kind is DecodedKind.EVENT
            tracker.update(coin_listing, rig.clock.monotonic_ns())
            refreshed = stream.decode(
                order_frame(2),
                received_mono_ns=rig.clock.monotonic_ns(),
                received_utc_ns=rig.clock.now_utc_ns(),
            )
            assert refreshed.kind is DecodedKind.EVENT
            tracker.update(
                Listing(
                    venue=coin,
                    records=coin_listing.records,
                    fetched_utc_ns=rig.clock.now_utc_ns(),
                    skipped_symbols=(*coin_listing.skipped_symbols, "BTCUSDT"),
                ),
                rig.clock.monotonic_ns(),
            )
            current = rig.hub.listing(coin)
            assert current is not None
            assert "BTCUSDT" in current.skipped_symbols
            assert rig.hub.listing(usd) is usd_listing
            second = stream.decode(
                frame,
                received_mono_ns=rig.clock.monotonic_ns(),
                received_utc_ns=rig.clock.now_utc_ns(),
            )
            assert second.kind is DecodedKind.UNATTRIBUTED
            assert not second.usable
            assert second.reason == "LISTING_CHANGED"
            third = stream.decode(
                frame,
                received_mono_ns=rig.clock.monotonic_ns(),
                received_utc_ns=rig.clock.now_utc_ns(),
            )
            assert third.kind is DecodedKind.UNATTRIBUTED
        finally:
            stream.close()
            hub.close()


def test_stream_refuses_symbol_skipped_by_current_other_segment_listing() -> None:
    asyncio.run(_current_listing_scenario())


def test_attribution_requires_both_current_listing_readings() -> None:
    async def scenario() -> None:
        rig = make_hub()
        source = CurrentBinanceAttribution(rig.hub)
        assert source() is None  # The original hub is not running.
        async with rig.hub:
            tracker = rig.hub._tracker
            assert source() is None
            tracker.update(rig.rest.listings[ContractVenue.USD_M], rig.clock.monotonic_ns())
            assert source() is None
            tracker.update(rig.rest.listings[ContractVenue.COIN_M], rig.clock.monotonic_ns())
            assert source() is not None
            rig.clock.advance_ns(tracker.listing_max_age_ns)
            assert source() is not None
            rig.clock.advance_ns(1)
            assert source() is None
            tracker.update(rig.rest.listings[ContractVenue.USD_M], rig.clock.monotonic_ns())
            assert source() is None  # The other segment is still stale.
            tracker.update(rig.rest.listings[ContractVenue.COIN_M], rig.clock.monotonic_ns())
            assert source() is not None
        assert source() is None

    asyncio.run(scenario())


def test_recheck_uses_the_requested_segment_and_requires_all_for_keyless() -> None:
    async def scenario() -> None:
        rig = make_hub()
        tracker = rig.hub._tracker
        usd, coin = ContractVenue.USD_M, ContractVenue.COIN_M
        for segment in (usd, coin):
            tracker.update(rig.rest.listings[segment], rig.clock.monotonic_ns())
        async with rig.hub:
            source = CurrentBinanceAttribution(rig.hub)
            attribution = source()
            assert attribution is not None
            hub = StreamHub(MemoryOpener(MemoryLink()), rig.clock)
            stream = BinanceUserStream(
                VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=usd),
                hub=hub,
                clock=rig.clock,
                attribution=attribution,
                attribution_source=source,
            )
            try:
                check = NativeAttributionRecheck({usd: stream}, required=frozenset({usd, coin}))
                assert check(InstrumentKey(usd, "BTCUSDT"))
                assert not check(InstrumentKey(coin, "BTCUSD_PERP"))
                assert not check(InstrumentKey(ContractVenue.BYBIT_LINEAR, "BTCUSDT"))
                assert not check(None)
            finally:
                stream.close()
                hub.close()

    asyncio.run(scenario())
