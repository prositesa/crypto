"""S4 must observe the actual private session, not only a local Relay attach."""

from __future__ import annotations

import asyncio
import threading
from typing import TYPE_CHECKING

from tests.safebox.gate.test_verbs import world as gate_fixture  # noqa: F401 -- Fixture.
from tests.safebox.gate.test_websock import (
    SPEC,
    binance,  # noqa: F401 -- Actual loopback TLS/listen-key fixture.
    certs,  # noqa: F401 -- The same loopback TLS fixture.
    running,
    session,
)
from tests.safebox.gate.wirepeer import lease_for
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_user_stream import ATTRIBUTION, order_frame
from tests.unit.recon.e13_support import recon_rig
from trader.adapters.base.sbox_verbs import (
    HubSignal,
    StreamHub,
    StreamItem,
    StreamItemKind,
    StreamLink,
)
from trader.adapters.binance.user_stream import BinanceUserStream
from trader.sys.service.native_venue_stream import NativeVenueStreams
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import OrderEvent, StreamState
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId
from trader_safebox.gate.relay import Relay, serve_sbox
from trader_safebox.gate.websock import Liveness
from trader_safebox.wire import Venue

if TYPE_CHECKING:
    import pytest

    from trader.adapters.base.user_stream import FrameVerdict


def test_native_s4_never_calls_a_local_attach_a_live_private_session(  # noqa: C901, PLR0915 -- One real socket and session lifetime.
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tls_certs = request.getfixturevalue("certs")
    fake_exchange = request.getfixturevalue("binance")
    rig = recon_rig(protect=False, entry_seed="flat")
    gw = request.getfixturevalue("gate_fixture")
    relay = Relay()
    peer, lease = lease_for("sbox.sock", "core")
    handler = serve_sbox(gw.gate.pipeline, relay, gw.clock)
    socket_thread = threading.Thread(target=handler, args=(lease,), daemon=True)
    socket_thread.start()
    spec = SPEC[Venue.BINANCE]
    liveness = Liveness((spec,))
    private = session(
        tls_certs,
        spec,
        fake_exchange.ws,
        relay,
        listen=fake_exchange.listen,
        clock=fake_exchange.clock,
        liveness=liveness,
    )

    class SocketOpener:
        async def open(self, *, deadline_ns: int) -> StreamLink:
            assert deadline_ns > 0
            peer.setblocking(False)  # noqa: FBT003 -- Native socket API.
            reader, writer = await asyncio.open_connection(sock=peer)

            class ScopedLoopbackLink(StreamLink):
                # Test-only channel grant; session LIVE still comes from PrivateSession.
                session_liveness_allowed = True

            return ScopedLoopbackLink(reader, writer)

    async def scenario() -> None:  # noqa: PLR0915 -- One original session, relay, and FULL lifetime.
        hub = StreamHub(SocketOpener(), rig.clock)
        probe = hub.subscribe(VenueId.BINANCE)
        scope = VenueScope(
            book=RiskBook.SIMULATION, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
        )
        user = BinanceUserStream(scope, hub=hub, clock=rig.clock, attribution=ATTRIBUTION)
        rig.recon._streams = {ContractVenue.USD_M: user}
        original = rig.recon.on_event
        original_decode = user.decode_scoped
        original_dispatch = hub._dispatch
        premature: list[StreamState] = []
        failures: list[BaseException] = []
        decoded, recovered, delivered, gap = (asyncio.Event() for _ in range(4))

        def observe_dispatch(venue: VenueId | None, item: StreamItem) -> None:
            original_dispatch(venue, item)
            if item.kind is StreamItemKind.GAP:
                gap.set()

        def observe_open(event: object) -> None:
            if isinstance(event, StreamState) and event.connected:
                with liveness._lock:
                    if (spec.venue, spec.segment) not in liveness._live:
                        premature.append(event)
                if gap.is_set():
                    recovered.set()
            elif isinstance(event, OrderEvent):
                delivered.set()
            original(event)

        def observe_decode(
            text: str, *, received_mono_ns: int, received_utc_ns: int
        ) -> FrameVerdict:
            result = original_decode(
                text, received_mono_ns=received_mono_ns, received_utc_ns=received_utc_ns
            )
            decoded.set()
            return result

        monkeypatch.setattr(rig.recon, "on_event", observe_open)
        monkeypatch.setattr(user, "decode_scoped", observe_decode)
        monkeypatch.setattr(hub, "_dispatch", observe_dispatch)
        owner = NativeVenueStreams({scope: user}, on_failure=failures.append)
        owner.bind(scope, rig.recon)
        opened = asyncio.create_task(owner.open())
        stop: threading.Event | None = None
        session_thread: threading.Thread | None = None
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                assert await probe.get() == HubSignal(opened=True)
                # Let the real stream consumer observe the already delivered local attach.
                await asyncio.sleep(0)
                await asyncio.sleep(0)
                stop, session_thread = running(private)
                assert await asyncio.to_thread(
                    fake_exchange.ws.subscribed.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                )
                assert await opened
                await recovered.wait()
                fake_exchange.ws.push(order_frame(1))
                await decoded.wait()
                assert not delivered.is_set()
                full = await rig.recon.full("SCOPED_SOCKET", boot=True)
                assert full is not None
                assert rig.recon.release_streams() == (ContractVenue.USD_M,)
                await delivered.wait()
                assert premature == []
                assert failures == []
        finally:
            if stop is not None:
                stop.set()
            await owner.close()
            probe.close()
            await hub.reap()
            if session_thread is not None:
                await asyncio.to_thread(session_thread.join, FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                assert not session_thread.is_alive()
        assert owner.release_ready
        assert hub.release_ready

    try:
        asyncio.run(scenario())
    finally:
        peer.close()
        socket_thread.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert not socket_thread.is_alive()
