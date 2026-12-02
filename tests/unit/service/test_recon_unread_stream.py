"""A stream without its own segment read is not covered by a Recon FULL.

This component constructs the explicitly incomplete read map over simulated
venue data and a scripted relay. It does not assert that production wires it.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_user_stream import ATTRIBUTION, MemoryOpener
from tests.unit.recon.e13_support import recon_rig
from tests.unit.service.test_native_venue_stream import ScopedMemoryLink
from trader.adapters.base.sbox_verbs import StreamHub
from trader.adapters.binance.user_stream import BinanceUserStream
from trader.recon.recon import Recon
from trader.sys.service.native_venue_stream import NativeVenueStreams
from trader_domain.contract_family import ContractVenue
from trader_domain.recon_model import ReconKind
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    import pytest


def test_unread_coin_stream_is_not_released_by_usd_only_full(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = recon_rig()

    async def scenario() -> None:
        usd, coin = ContractVenue.USD_M, ContractVenue.COIN_M
        segments = (usd, coin)
        link = ScopedMemoryLink()
        hub = StreamHub(MemoryOpener(link), rig.clock)
        scopes = {
            segment: VenueScope(book=RiskBook.SIMULATION, venue_id=VenueId.BINANCE, segment=segment)
            for segment in segments
        }
        streams = {
            segment: BinanceUserStream(
                scopes[segment], hub=hub, clock=rig.clock, attribution=ATTRIBUTION
            )
            for segment in segments
        }
        recon = Recon(
            book=RiskBook.SIMULATION,
            venue_id=VenueId.BINANCE,
            reads={usd: rig.recon._reads[usd]},
            clock=rig.clock,
            corrected=rig.corrected,
            local=rig.local,
            keys=rig.recon.keys,
            boot_id="boot-recon-1",
            repairs=rig.executor,
            reports=rig.reports,
            permissions=rig.perms,
            streams=streams,
            rate=rig.rate,
            account=rig.account,
            terms=rig.terms,
        )
        coin_releases: list[int] = []
        original_release = streams[coin].release

        def observe_coin_release(epoch: int) -> bool:
            coin_releases.append(epoch)
            return original_release(epoch)

        monkeypatch.setattr(streams[coin], "release", observe_coin_release)
        failures: list[BaseException] = []
        owner = NativeVenueStreams(
            {scopes[segment]: streams[segment] for segment in segments},
            on_failure=failures.append,
        )
        for segment in segments:
            owner.bind(scopes[segment], recon)
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                assert await owner.open()
                coin_epoch = streams[coin].epoch
                assert coin_epoch > 0
                result = await recon.full("USD_ONLY", boot=True)
                assert result is not None
                assert result.read.full
                assert {row.scope.segment for row in result.read.segments} == {usd}
                assert any(
                    verdict.kind is ReconKind.UNKNOWN
                    and verdict.table_row == "RC-02:missing-segment"
                    for verdict in result.verdicts.verdicts
                )
                assert not result.consistent
                assert not recon.entries_allowed()
                released = recon.release_streams()  # The existing S10 operation.
                assert coin not in released
                assert coin_releases == []
                assert streams[coin].epoch == coin_epoch
                assert streams[coin]._held  # The original epoch still buffers frames.
        finally:
            try:
                await owner.close()
            finally:
                await hub.reap()
        assert owner.release_ready
        assert hub.release_ready
        assert failures == []

    asyncio.run(scenario())
