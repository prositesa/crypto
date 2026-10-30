"""Private E6 payload/lifecycle model bridged to the retained stream test engines.

The native StreamTarget remains PUBLIC-only. The in-memory engine uses an explicit
synthetic public carrier, NOT a private native route; the loopback server accepts
only its one synthetic listenKey. E7/E8 must provide the production private seam.
No exchange sequence number is invented; a native frame sequence is transport metadata.
"""

import copy
from dataclasses import dataclass
from http import HTTPStatus

from websockets.asyncio.server import ServerConnection
from websockets.http11 import Request, Response

from tests.contract.stream.fakes import FakeStreamSession, FakeStreamTransport
from tests.contract.stream.scripted_server import ScriptedWsServer
from tests.contract.venue.binance_venue import FakeBinance
from tests.contract.venue.faults import FaultKind
from tests.contract.venue.wire_facts import ModelRefusalError, json_bytes
from trader_domain.stream_seam import StreamDeadlines, StreamRoute, StreamTarget

HOUR_NS = 3_600_000_000_000
DAY_NS = 24 * HOUR_NS


class PrivateFeed:
    def __init__(self, venue: FakeBinance, segment: str, listen_key: str) -> None:
        now = venue.clock.monotonic_ns()
        row = venue.listenkeys.get(listen_key)
        if row is None or row[0] != segment or now - row[1] >= HOUR_NS:
            raise ModelRefusalError(-1125, "This listenKey does not exist")
        self.venue, self.segment, self.listen_key = venue, segment, listen_key
        self.connected_ns = now
        self.cursor = len(venue.events[segment])
        self.closed = False
        self.expired = False
        self._delayed: list[tuple[int, dict[str, object]]] = []

    def __repr__(self) -> str:
        return "PrivateFeed(SYNTHETIC, key=***)"

    @property
    def path(self) -> str:
        return "/ws/" + self.listen_key

    def poll(self) -> tuple[dict[str, object], ...]:
        if self.closed:
            return ()
        now = self.venue.clock.monotonic_ns()
        fault = self.venue.faults.take("STREAM", self.path)
        if now - self.connected_ns >= DAY_NS or (
            fault is not None and fault.kind is FaultKind.DISCONNECT_24H
        ):
            self.closed = True
            return ()
        row = self.venue.listenkeys.get(self.listen_key)
        if fault is not None and fault.kind is FaultKind.LISTENKEY_EXPIRE:
            self.venue.listenkeys.pop(self.listen_key, None)
            row = None
        expired = row is None or now - row[1] >= HOUR_NS
        if expired:
            if self.expired:
                return ()
            self.expired = True
            return ({"e": "listenKeyExpired", "E": self.venue.clock.now_utc_ns() // 1_000_000},)
        batch = copy.deepcopy(self.venue.events[self.segment][self.cursor :])
        self.cursor = len(self.venue.events[self.segment])
        due = [event for due_ns, event in self._delayed if due_ns <= now]
        self._delayed = [(due_ns, event) for due_ns, event in self._delayed if due_ns > now]
        if fault is not None:
            if fault.kind is FaultKind.STREAM_DROP:
                batch = batch[1:]
            elif fault.kind is FaultKind.STREAM_DUP and batch:
                batch.insert(0, copy.deepcopy(batch[0]))
            elif fault.kind is FaultKind.STREAM_REORDER:
                batch.reverse()
            elif fault.kind is FaultKind.STREAM_DELAY:
                if fault.value <= 0:
                    raise ValueError("positive scripted delay milliseconds required")
                self._delayed.extend((now + fault.value * 1_000_000, event) for event in batch)
                batch = []
        return tuple(due + batch)

    async def open_fake(self) -> "FakeFeed":
        # Explicit public carrier is a test engine detail; no private StreamTarget bypass.
        target = StreamTarget("wss://synthetic.invalid", StreamRoute.PUBLIC)
        engine = FakeStreamTransport(self.venue.clock)
        engine.endpoint(target)
        session = await engine.connect(target, StreamDeadlines(connect_ms=1000, close_ms=1000))
        return FakeFeed(self, engine, session, target)

    def server(self) -> ScriptedWsServer:
        def upgrade(connection: ServerConnection, request: Request) -> Response | None:
            if request.path != self.path or self.closed:
                return connection.respond(HTTPStatus.FORBIDDEN, "synthetic private route refused")
            return None

        return ScriptedWsServer(script=upgrade)

    async def flush_server(self, server: ScriptedWsServer) -> None:
        for event in self.poll():
            await server.latest.send_text(json_bytes(event).decode("utf-8"))
        if self.closed:
            await server.latest.close(1001)


@dataclass(slots=True)
class FakeFeed:
    feed: PrivateFeed
    engine: FakeStreamTransport
    session: FakeStreamSession
    target: StreamTarget

    def pump(self) -> None:
        endpoint = self.engine.endpoint(self.target)
        for event in self.feed.poll():
            endpoint.push_text(json_bytes(event).decode("utf-8"))
        if self.feed.closed and not self.session.ended:
            endpoint.close_peer(1001)

    async def close(self) -> None:
        await self.engine.aclose()
