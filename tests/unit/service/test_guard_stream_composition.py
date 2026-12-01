"""The native StreamHub must multiplex guard facts with its existing venue stream."""

import asyncio
import json
import threading
from dataclasses import replace
from pathlib import Path

import pytest

from tests.safebox.consent.support import book
from tests.safebox.gate.test_verbs import world as gate_fixture  # noqa: F401 - pytest fixture
from tests.safebox.gate.wirepeer import lease_for
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from trader.adapters.base.sbox_verbs import (
    HubSignal,
    StreamHub,
    StreamItem,
    StreamItemKind,
    StreamLink,
)
from trader_domain.venues import VenueId
from trader_safebox import sbx
from trader_safebox.gate.relay import Relay, serve_sbox
from trader_safebox.gate.stops import UnstableLatch
from trader_safebox.gate.venueio import VenueIo


def test_single_native_stream_carries_actual_guard_and_venue(
    request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    gw = request.getfixturevalue("gate_fixture")
    relay = Relay()
    (tmp_path / "consent").mkdir()
    with book(tmp_path / "consent") as consent:
        config = replace(
            sbx.production_guard_config(consent.consent.ceilings.current()),
            stars_path=tmp_path / "stars.db",
        )
        seams = sbx.guard_seams(sbx.default_seams(), config)
        io = VenueIo(
            keys=None,
            dispatcher=seams.dispatcher,
            probe=seams.probe,
            origins=seams.origins,
            context=seams.context,
            weights=gw.gate.weights,
            relay=relay,
            events=gw.ledger,
            clock=gw.clock,
        )
        shell = sbx._guard_shell(
            seams,
            journal=gw.gate.journal,
            io=io,
            clocks=gw.gate.clocks,
            weights=gw.gate.weights,
            relay=relay,
            ledger=gw.ledger,
            clock=gw.clock,
            consent=consent.consent,
        )
        assert shell is not None
        peer, lease = lease_for("sbox.sock", "core")
        table = sbx._verbs(
            journal=gw.gate.journal,
            pipeline=gw.gate.pipeline,
            reads=gw.reads,
            stops=gw.stops,
            unstable=UnstableLatch(None, gw.clock),
            word=lambda: "KEY_MISSING",
            seams=seams,
            ledger=gw.ledger,
            clock=gw.clock,
            consent=consent.consent,
            shell=shell,
        )
        handler = serve_sbox(gw.gate.pipeline, relay, gw.clock, table)
        thread = threading.Thread(target=handler, args=(lease,), daemon=True)
        thread.start()

        class SocketOpener:
            async def open(self, *, deadline_ns: int) -> StreamLink:
                assert deadline_ns > 0
                peer.setblocking(False)  # noqa: FBT003 -- socket API uses a positional boolean
                reader, writer = await asyncio.open_connection(sock=peer)
                return StreamLink(reader, writer)

        async def scenario() -> None:
            hub = StreamHub(SocketOpener(), gw.clock)
            guard = hub.subscribe_guard()
            venue = hub.subscribe(VenueId.BINANCE)
            try:
                hub.start()
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    assert await guard.get() == HubSignal(opened=True)
                    assert await venue.get() == HubSignal(opened=True)
                    published = shell.tick()
                    item = await guard.get()
                    assert isinstance(item, StreamItem)
                    assert item.kind is StreamItemKind.FRAME
                    assert json.loads(item.text) == {
                        "facts": json.loads(published.raw),
                        "sha256": published.sha256,
                    }
                    assert hub.connections_opened == 1
            finally:
                guard.close()
                venue.close()
                hub.close()
                if hub._task is not None:
                    await asyncio.gather(hub._task, return_exceptions=True)

        try:
            asyncio.run(scenario())
        finally:
            peer.close()
            thread.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            if not lease.closed:
                lease.close()
            shell.b1.stars().close()
        assert not thread.is_alive()
