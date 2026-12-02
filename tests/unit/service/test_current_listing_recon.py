"""Component witness: the listing producer is not wired into production yet.

The relay and listing inputs are scripted; no venue liveness is claimed.
"""

import asyncio
from unittest.mock import patch

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_user_stream import MemoryOpener
from tests.unit.marketdata import hubrig
from tests.unit.recon.e13_support import recon_rig
from tests.unit.service.test_native_venue_stream import ScopedMemoryLink
from trader.adapters.base.sbox_verbs import StreamHub
from trader.adapters.binance.user_stream import BinanceUserStream
from trader.sys.service.native_listing_attribution import (
    CurrentBinanceAttribution,
    NativeAttributionRecheck,
)
from trader.sys.service.native_venue_stream import NativeVenueStreams
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import Listing
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import StreamState
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId


@pytest.mark.parametrize("restore_listing", [False, True])
def test_current_listing_loss_holds_stable_recon_without_a_user_frame(  # noqa: PLR0915 -- One causal lifetime.
    restore_listing: bool,
) -> None:
    rig = recon_rig()
    # Supply the same existing Recon clock to all market-fixture constructors.
    with patch.object(hubrig, "ManualClock", return_value=rig.clock):
        market = hubrig.make_hub()
    assert market.clock is rig.clock
    assert market.parts.clock is rig.clock
    usd, coin = ContractVenue.USD_M, ContractVenue.COIN_M
    segments = (usd, coin)
    tracker = market.hub._tracker  # The tracker actually owned by this MarketHub.
    for segment in segments:
        tracker.update(market.rest.listings[segment], rig.clock.monotonic_ns())
    usd_listing = market.hub.listing(usd)
    coin_listing = market.hub.listing(coin)
    assert usd_listing is not None
    assert coin_listing is not None
    assert any(record.symbol == "BTCUSDT" for record in usd_listing.records)
    assert all(record.symbol != "BTCUSDT" for record in coin_listing.records)
    assert "BTCUSDT" not in coin_listing.skipped_symbols

    async def scenario() -> None:  # noqa: PLR0915 -- Preserve one original stream lifetime.
        async with market.hub:
            source = CurrentBinanceAttribution(market.hub)
            attribution = source()
            assert attribution is not None
            link = ScopedMemoryLink()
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
            # Constructor wiring is tested separately; use the actual fixture actors.
            rig.recon._streams = dict(streams)
            recheck = NativeAttributionRecheck(streams, required=frozenset(segments))
            rig.recon._attribution_recheck = recheck
            lost = {segment: asyncio.Event() for segment in segments}
            reopened = {segment: asyncio.Event() for segment in segments}
            original = rig.recon.on_event

            def observe(event: object) -> None:
                original(event)
                if isinstance(event, StreamState):
                    segment = event.stamp.scope.segment
                    if not event.connected:
                        lost[segment].set()
                    elif lost[segment].is_set():
                        reopened[segment].set()

            rig.recon.on_event = observe
            failures: list[BaseException] = []
            owner = NativeVenueStreams(
                {scopes[segment]: streams[segment] for segment in segments},
                on_failure=failures.append,
            )
            for segment in segments:
                owner.bind(scopes[segment], rig.recon)
            try:
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    assert await owner.open()
                    first = await rig.recon.full("TEST", boot=True)
                    assert first is not None
                    assert first.consistent
                    assert set(rig.recon.release_streams()) == set(segments)
                    rig.advance_s(1)
                    second = await rig.recon.full("TEST")
                    assert second is not None
                    assert second.consistent
                    assert rig.recon.stable()
                    assert rig.recon.entries_allowed(rig.key)
                    assert rig.recon.entries_allowed()
                    epochs = {segment: streams[segment].epoch for segment in segments}

                    tracker.update(coin_listing, rig.clock.monotonic_ns())
                    assert rig.recon.entries_allowed(rig.key)
                    assert rig.recon.entries_allowed()
                    assert all(streams[s].epoch == epochs[s] for s in segments)

                    tracker.update(
                        Listing(
                            venue=coin,
                            records=coin_listing.records,
                            fetched_utc_ns=rig.clock.now_utc_ns(),
                            skipped_symbols=(*coin_listing.skipped_symbols, "BTCUSDT"),
                        ),
                        rig.clock.monotonic_ns(),
                    )
                    assert not rig.recon.entries_allowed(rig.key)
                    assert not rig.recon.entries_allowed()
                    await asyncio.gather(*(reopened[s].wait() for s in segments))
                    assert all(lost[s].is_set() for s in segments)
                    assert all(streams[s].epoch > epochs[s] for s in segments)

                    if restore_listing:
                        for segment in segments:
                            lost[segment].clear()
                            reopened[segment].clear()
                        tracker.update(coin_listing, rig.clock.monotonic_ns())
                        assert not recheck(None)
                        await asyncio.gather(*(reopened[s].wait() for s in segments))
                    current_epochs = {s: streams[s].epoch for s in segments}
                    passes = await rig.recon.tick()
                    assert passes
                    assert passes[-1].consistent
                    assert all(streams[s].epoch == current_epochs[s] for s in segments)
                    assert not rig.recon.entries_allowed(rig.key)  # Original recovery hold.
                    rig.advance_s(rig.recon.keys.net_recover_hold_s)
                    final = await rig.recon.full("TEST")
                    assert final is not None
                    assert final.consistent
                    assert rig.recon.stable()
                    assert rig.recon.entries_allowed(rig.key) is restore_listing
            finally:
                await owner.close()
                await hub.reap()
            assert owner.release_ready
            assert hub.release_ready
            assert failures == []

    asyncio.run(scenario())
