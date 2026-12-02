"""The scoped attach response uses the original stream attach bound."""

from __future__ import annotations

import asyncio
import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_user_stream import MemoryLink, MemoryOpener
from tests.unit.recon.e13_support import recon_rig
from trader.adapters.base.sbox_verbs import (
    OPEN_TIMEOUT_S,
    LinkEnd,
    StreamHub,
    StreamItem,
    StreamItemKind,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.venues import VenueId


def test_scoped_attach_without_ack_ends_with_original_attach_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = recon_rig(protect=False, entry_seed="flat")

    async def scenario() -> None:
        class NoScopedAck(MemoryLink):
            session_liveness_allowed = True

            def __init__(self) -> None:
                super().__init__()
                self.requested = asyncio.Event()
                self.heartbeat = asyncio.Event()
                self.venue_attaches = 0

            async def send(self, body: bytes) -> None:
                await super().send(body)
                payload = json.loads(body)["payload"]
                if set(payload) == {"venue", "scoped_frames"}:
                    self.requested.set()
                elif set(payload) == {"venue"}:
                    self.venue_attaches += 1
                    if self.venue_attaches > 1:
                        self.heartbeat.set()

        loop = asyncio.get_running_loop()
        real_time = loop.time
        advanced = 0.0
        monkeypatch.setattr(loop, "time", lambda: real_time() + advanced)
        link = NoScopedAck()
        hub = StreamHub(MemoryOpener(link), rig.clock)
        subscription = hub.subscribe_session(VenueId.BINANCE, ContractVenue.USD_M)
        ping_seen = asyncio.Event()
        dispatch = hub._dispatch

        def observe_dispatch(venue: VenueId | None, item: StreamItem) -> None:
            dispatch(venue, item)
            if item.kind is StreamItemKind.PING:
                ping_seen.set()

        monkeypatch.setattr(hub, "_dispatch", observe_dispatch)
        hub.start()
        try:
            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                await link.requested.wait()
                ended = hub._ended
                assert ended is not None
                advanced = OPEN_TIMEOUT_S + hub._ping_s + 1
                link.push({"ping": 1})
                await ping_seen.wait()
                hub._wake.set()

                async def heartbeat_seen() -> LinkEnd:
                    await link.heartbeat.wait()
                    return LinkEnd.SILENCE

                heartbeat = asyncio.create_task(heartbeat_seen())
                try:
                    done, _ = await asyncio.wait(
                        {ended, heartbeat}, return_when=asyncio.FIRST_COMPLETED
                    )
                    assert ended in done
                    assert ended.result() is LinkEnd.DISCONNECTED
                    assert not link.heartbeat.is_set()
                finally:
                    heartbeat.cancel()
                    await asyncio.gather(heartbeat, return_exceptions=True)
        finally:
            subscription.close()
            await hub.reap()
        assert hub.release_ready
        assert link.closed

    asyncio.run(scenario())
