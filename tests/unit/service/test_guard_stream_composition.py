"""The native StreamHub must multiplex guard facts with its existing venue stream."""

import asyncio
import gc
import json
import threading
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.safebox.consent.support import book
from tests.safebox.gate.test_verbs import world as gate_fixture  # noqa: F401 - pytest fixture
from tests.safebox.gate.wirepeer import lease_for
from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.service.test_app import settings_at
from trader.adapters.base.sbox_verbs import (
    HubSignal,
    LinkEnd,
    SboxGateReader,
    StreamHub,
    StreamItem,
    StreamItemKind,
    StreamLink,
)
from trader.sys.service.gate_timeouts import GateTimeouts
from trader.sys.service.guard_stream import NativeGuardFacts
from trader_domain.guard_wire import CeilingView, GuardFacts, decode
from trader_domain.risk_ports import GuardUnavailable
from trader_domain.venues import VenueId
from trader_safebox import sbx, wire
from trader_safebox.gate.relay import Relay, serve_sbox
from trader_safebox.gate.stops import UnstableLatch
from trader_safebox.gate.venueio import VenueIo

if TYPE_CHECKING:
    from trader_safebox.guard.backstops import SqliteStars


def test_single_native_stream_carries_actual_guard_and_venue(  # noqa: C901, PLR0915 -- One actual socket and owner lifetime.
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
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
        sbx.bind_guard(consent.consent, shell)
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
        read_links = []

        class RequestOpener:
            def __init__(self) -> None:
                self.calls = 0
                self.second_entered = asyncio.Event()
                self.release = asyncio.Event()

            async def open(self, *, deadline_ns: int) -> StreamLink:
                assert deadline_ns > 0
                self.calls += 1
                if self.calls == 2:
                    self.second_entered.set()
                    await self.release.wait()
                client, accepted = lease_for("sbox.sock", "core")
                worker = threading.Thread(target=handler, args=(accepted,), daemon=True)
                worker.start()
                client.setblocking(False)  # noqa: FBT003 -- socket API takes a positional boolean
                reader, writer = await asyncio.open_connection(sock=client)
                read_links.append((client, accepted, worker, writer))
                return StreamLink(reader, writer)

        class SocketOpener:
            def __init__(self) -> None:
                self.writer: asyncio.StreamWriter | None = None

            async def open(self, *, deadline_ns: int) -> StreamLink:
                assert deadline_ns > 0
                peer.setblocking(False)  # noqa: FBT003 -- socket API uses a positional boolean
                reader, writer = await asyncio.open_connection(sock=peer)
                self.writer = writer
                return StreamLink(reader, writer)

        async def scenario() -> None:  # noqa: PLR0915 -- One connection and protection lifecycle.
            opener = SocketOpener()
            hub = StreamHub(opener, gw.clock)
            guard = hub.subscribe_guard()
            venue = hub.subscribe(VenueId.BINANCE)
            request_opener = RequestOpener()
            reader = SboxGateReader(request_opener, gw.clock, ceilings_opener=request_opener)
            timeouts = GateTimeouts.from_settings(settings_at(tmp_path), gw.clock)
            source = NativeGuardFacts(hub, reader=reader, timeouts=timeouts)
            receipt = asyncio.Event()
            ceiling_errors: list[BaseException] = []
            original_ceiling_view = reader.ceiling_view

            async def observe_ceiling(*, deadline_ns: int) -> CeilingView:
                try:
                    view = await original_ceiling_view(deadline_ns=deadline_ns)
                except BaseException as error:
                    ceiling_errors.append(error)
                    receipt.set()
                    raise
                asyncio.get_running_loop().call_soon(receipt.set)
                return view

            monkeypatch.setattr(reader, "ceiling_view", observe_ceiling)
            try:
                source.start()
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    assert await guard.get() == HubSignal(opened=True)
                    assert await venue.get() == HubSignal(opened=True)
                    received_at = gw.clock.monotonic_ns()
                    published = shell.tick()
                    item = await guard.get()
                    assert isinstance(item, StreamItem)
                    assert item.kind is StreamItemKind.FRAME
                    assert item.text is not None
                    assert json.loads(item.text) == {
                        "facts": json.loads(published.raw),
                        "sha256": published.sha256,
                    }
                    assert source.facts() == decode(GuardFacts, published.raw)
                    observed, received_mono_ns = source.facts_with_receipt()
                    assert observed == source.facts()
                    assert received_mono_ns == received_at
                    assert source._subscription is not None
                    source._subscription.put(StreamItem(StreamItemKind.GAP))
                    with pytest.raises(GuardUnavailable):
                        source.facts_with_receipt()
                    recovered_receipt = shell.tick()
                    recovered_frame = await guard.get()
                    assert isinstance(recovered_frame, StreamItem)
                    assert source.facts_with_receipt()[0] == decode(
                        GuardFacts, recovered_receipt.raw
                    )
                    await receipt.wait()
                    numbers_document = consent.consent.ceilings.view_document()["numbers"]
                    assert isinstance(numbers_document, dict)
                    assert numbers_document["brain_charter_max_bytes"] == 3072
                    assert not ceiling_errors, ceiling_errors
                    original = consent.consent.ceilings.current()
                    assert source.ceilings() == decode(CeilingView, wire.encode(original))
                    gw.clock.advance(1_000_000_000)
                    refreshed = shell.tick()
                    next_item = await guard.get()
                    assert isinstance(next_item, StreamItem)
                    assert next_item.kind is StreamItemKind.FRAME
                    assert refreshed.facts.as_of_ns > published.facts.as_of_ns
                    assert source.facts() == decode(GuardFacts, refreshed.raw)
                    with shell.runtime.locked():
                        shell.runtime.switches.halt = True
                    stopped = shell.tick()
                    stopped_item = await guard.get()
                    assert isinstance(stopped_item, StreamItem)
                    assert stopped_item.kind is StreamItemKind.FRAME
                    assert source.facts() == decode(GuardFacts, stopped.raw)
                    assert source.facts().halt
                    assert hub.connections_opened == 1
                    # A real HUMAN Save changes the hash while the original reader is held.
                    receipt.clear()
                    numbers = consent.consent.ceilings.numbers()
                    saved = consent.consent.save_ceilings(
                        replace(numbers, gap_budget_on=not numbers.gap_budget_on), peer="sbweb"
                    )
                    assert saved.new.sha256 != original.sha256
                    changed = shell.tick()
                    changed_item = await guard.get()
                    assert isinstance(changed_item, StreamItem)
                    assert changed_item.kind is StreamItemKind.FRAME
                    assert source.facts() == decode(GuardFacts, changed.raw)
                    await request_opener.second_entered.wait()
                    with pytest.raises(GuardUnavailable):
                        source.ceilings()
                    request_opener.release.set()
                    await receipt.wait()
                    assert source.ceilings() == decode(CeilingView, wire.encode(saved.new))
                    original = saved.new
                    # GAP admission revokes before the consumer task can run again.
                    assert source._subscription is not None
                    source._subscription.put(StreamItem(StreamItemKind.GAP))
                    with pytest.raises(GuardUnavailable):
                        source.facts()
                    with pytest.raises(GuardUnavailable):
                        source.facts_with_receipt()
                    with pytest.raises(GuardUnavailable):
                        source.ceilings()
                    recovered = shell.tick()
                    recovered_item = await guard.get()
                    assert isinstance(recovered_item, StreamItem)
                    assert recovered_item.kind is StreamItemKind.FRAME
                    assert source.facts() == decode(GuardFacts, recovered.raw)
                    assert source.ceilings() == decode(CeilingView, wire.encode(original))
                    relay._offer(
                        None, json.dumps({"facts": json.loads(recovered.raw), "sha256": "0" * 64})
                    )
                    assert await guard.get() == HubSignal(opened=False, end=LinkEnd.DISCONNECTED)
                    with pytest.raises(GuardUnavailable):
                        source.facts()
                    with pytest.raises(GuardUnavailable):
                        source.facts_with_receipt()
            finally:
                request_opener.release.set()
                await source.close()
                assert source.release_ready
                guard.close()
                venue.close()
                await hub.reap()
                assert hub.release_ready
                assert opener.writer is not None
                assert opener.writer.is_closing()
                await opener.writer.wait_closed()
                for _client, _accepted, _worker, writer in read_links:
                    assert writer.is_closing()
                    await writer.wait_closed()

        try:
            asyncio.run(scenario())
        finally:
            peer.close()
            thread.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            if not lease.closed:
                lease.close()
            for client, accepted, worker, _writer in read_links:
                client.close()
                worker.join(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                if not accepted.closed:
                    accepted.close()
                assert not worker.is_alive()
            cast("SqliteStars", shell.b1.stars()).close()
        assert not thread.is_alive()
        gc.collect()  # Surface a leaked socket/transport in the test that owns it.


def test_legacy_stream_keeps_venue_while_guard_topic_is_unavailable() -> None:
    from tests.unit.adapters.stream_support import LinkOpener, VenueLink, hub_of  # noqa: PLC0415

    async def scenario() -> None:
        link = VenueLink(VenueId.BINANCE)
        link.guard_facts_allowed = False
        hub = hub_of(LinkOpener(link))
        guard = hub.subscribe_guard()
        venue = hub.subscribe(VenueId.BINANCE)
        try:
            hub.start()
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                assert await guard.get() == HubSignal(opened=False, end=LinkEnd.DISCONNECTED)
                assert await venue.get() == HubSignal(opened=True)
                link.frame("actual venue frame")
                frame = await venue.get()
                assert isinstance(frame, StreamItem)
                assert frame.kind is StreamItemKind.FRAME
                assert frame.text == "actual venue frame"
                assert all(b"guard.facts" not in sent for sent in link.sent)
        finally:
            guard.close()
            venue.close()
            await hub.reap()
        assert link.closed
        assert hub.release_ready

    asyncio.run(scenario())
