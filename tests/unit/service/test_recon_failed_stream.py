"""A failed segment read cannot authorize releasing that segment's stream.

The segment readers are simulated and the relay is scripted. No LIVE claim.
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
from trader.adapters.sim.scripts import Fault, FaultKind, FaultScript
from trader.recon.recon import Recon
from trader.sys.service.native_venue_stream import NativeVenueStreams
from trader_domain.contract_family import ContractVenue
from trader_domain.recon_model import ReconKind
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    import pytest


def test_failed_coin_positions_do_not_release_coin_while_usd_can_drain(  # noqa: PLR0915 -- One original read/release lifetime.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = recon_rig()
    rig.coin.faults = FaultScript((Fault(FaultKind.REFUSE_503, "positions", 0, None),))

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
            reads=dict(rig.recon._reads),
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
                result = await recon.full("PARTIAL_POSITIONS", boot=True)
                assert result is not None
                assert result.read.full
                assert {row.scope.segment for row in result.read.segments} == set(segments)
                coin_read = result.read.segment(scopes[coin])
                assert coin_read is not None
                assert coin_read.positions is not None
                assert not coin_read.positions.result.outcome.data_trustworthy
                assert coin_read.positions.result.snapshot is None
                assert any(
                    verdict.kind is ReconKind.UNKNOWN
                    and verdict.scope.segment is coin
                    and verdict.table_row == "RC-02:required-read"
                    for verdict in result.verdicts.verdicts
                )
                assert not result.consistent
                assert not recon.entries_allowed()
                released = recon.release_streams()  # The existing S10 operation.
                assert usd in released  # A different segment's UNKNOWN does not block it.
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
