"""Pre-bind session observation uses the original owner and buffered stream.

The scoped relay is scripted; this component witness does not establish venue
liveness, account connection, production stage wiring or entry authority.
"""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_user_stream import (
    ATTRIBUTION,
    BTC_UM,
    MemoryLink,
    MemoryOpener,
    order_frame,
)
from tests.unit.recon.e13_support import recon_rig
from tests.unit.service.test_native_venue_stream import ScopedMemoryLink
from trader.adapters.base.sbox_verbs import STREAM_VERB, StreamHub
from trader.adapters.binance.user_stream import BinanceUserStream
from trader.sys.service.native_venue_stream import NativeVenueStreams
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import OrderEvent, StreamState
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.adapters.base.user_stream import FrameVerdict


def test_scoped_stream_is_observed_before_recon_bind_and_keeps_its_events(  # noqa: PLR0915 -- One causal lifetime.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Its Recon is not bound or used before the scripted session is observed.
    rig = recon_rig(protect=False, entry_seed="flat")

    async def scenario() -> None:  # noqa: PLR0915 -- One original stream lifetime.
        link = ScopedMemoryLink()
        hub = StreamHub(MemoryOpener(link), rig.clock)
        scope = VenueScope(
            book=RiskBook.SIMULATION, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        stream = BinanceUserStream(scope, hub=hub, clock=rig.clock, attribution=ATTRIBUTION)
        failures: list[BaseException] = []
        owner = NativeVenueStreams({scope: stream}, on_failure=failures.append)
        decoded, opened, received = asyncio.Event(), asyncio.Event(), asyncio.Event()
        original_decode, original_event = stream.decode_scoped, rig.recon.on_event

        def observe_decode(
            text: str, *, received_mono_ns: int, received_utc_ns: int
        ) -> FrameVerdict:
            verdict = original_decode(
                text, received_mono_ns=received_mono_ns, received_utc_ns=received_utc_ns
            )
            decoded.set()
            return verdict

        def observe_event(event: object) -> None:
            original_event(event)
            if isinstance(event, StreamState) and event.connected:
                opened.set()
            if isinstance(event, OrderEvent):
                received.set()

        monkeypatch.setattr(stream, "decode_scoped", observe_decode)
        monkeypatch.setattr(rig.recon, "on_event", observe_event)
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                # Observe only the original relay before a Recon actor is bound.
                await owner.observe()
                initial = owner.current(scope)
                assert initial is not None
                assert initial.connected
                assert link.sent
                assert all(json.loads(frame)["verb"] == STREAM_VERB for frame in link.sent)
                assert rig.reads() == 0
                epoch = stream.epoch
                assert epoch > 0
                link.frame(order_frame(1))
                await decoded.wait()
                assert not received.is_set()

                rig.recon._streams = {ContractVenue.USD_M: stream}
                owner.bind(scope, rig.recon)
                assert await owner.open()
                await opened.wait()
                assert stream.epoch == epoch
                assert rig.recon._gap_epochs[ContractVenue.USD_M] == epoch
                full = await rig.recon.full("TEST", boot=True)
                assert full is not None
                assert full.consistent
                assert rig.recon.release_streams() == (ContractVenue.USD_M,)
                await received.wait()
                assert BTC_UM in rig.recon._quick_keys
        finally:
            try:
                await owner.close()
            finally:
                await hub.reap()
        assert owner.release_ready
        assert hub.release_ready
        assert failures == []

    asyncio.run(scenario())


def test_prebound_down_session_survives_s4_cancel_and_recovers_on_original_live(  # noqa: PLR0915 -- One owned source lifetime and recovery.
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = recon_rig(protect=False, entry_seed="flat")

    async def scenario() -> None:  # noqa: PLR0915 -- One owned source lifetime and recovery.
        class InitiallyDown(ScopedMemoryLink):
            async def send(self, body: bytes) -> None:
                await MemoryLink.send(self, body)
                payload = json.loads(body)["payload"]
                if set(payload) == {"venue", "scoped_frames"}:
                    self.push({"scoped": payload["venue"]})
                elif set(payload) == {"venue", "segment"}:
                    self.seq += 1
                    self.push(
                        {
                            "venue": payload["venue"],
                            "segment": payload["segment"],
                            "state": "DOWN",
                            "generation": 1,
                            "seq": self.seq,
                        }
                    )

        link = InitiallyDown()
        hub = StreamHub(MemoryOpener(link), rig.clock)
        scope = VenueScope(
            book=RiskBook.SIMULATION, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        stream = BinanceUserStream(scope, hub=hub, clock=rig.clock, attribution=ATTRIBUTION)
        failures: list[BaseException] = []
        owner = NativeVenueStreams({scope: stream}, on_failure=failures.append)
        waiting, reopened = asyncio.Event(), asyncio.Event()
        original_wait = owner._changed.wait
        original_event = rig.recon.on_event

        async def notice_wait() -> bool:
            waiting.set()
            return await original_wait()

        def observe_event(event: object) -> None:
            original_event(event)
            if isinstance(event, StreamState) and event.connected:
                reopened.set()

        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await owner.observe()
                initial = owner.current(scope)
                assert initial is not None
                assert not initial.connected
                assert rig.reads() == 0
                task = owner._tasks[scope]
                rig.recon._streams = {ContractVenue.USD_M: stream}
                monkeypatch.setattr(rig.recon, "on_event", observe_event)
                owner.bind(scope, rig.recon)
                monkeypatch.setattr(owner._changed, "wait", notice_wait)
                opened = asyncio.create_task(owner.open())
                await waiting.wait()
                opened.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await opened
                assert owner._tasks[scope] is task
                assert not task.done()
                assert not bool(owner.release_ready)
                assert rig.reads() == 0
                link.seq += 1
                link.push(
                    {
                        "venue": "BINANCE",
                        "segment": "USD_M",
                        "state": "LIVE",
                        "generation": 2,
                        "seq": link.seq,
                    }
                )
                await reopened.wait()
                current = owner.current(scope)
                assert current is not None
                assert current.connected
                assert owner._tasks[scope] is task
                assert rig.reads() == 0
                full = await rig.recon.full("S4_RECOVERY", boot=True)
                assert full is not None
                assert full.consistent
                assert not rig.recon.entries_allowed()
                assert failures == []
        finally:
            try:
                await owner.close()
            finally:
                await hub.reap()
        assert owner.release_ready
        assert hub.release_ready

    asyncio.run(scenario())
