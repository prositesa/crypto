"""The WebSocket protocol ping of a Kraken connection (Kraken plan .cache/kr-design/PLAN.md, KR4).

Kraken Derivatives closes a connection that sent no ping for 60 s (DOC exchange/guides/futures/
websockets, "Keeping the connection alive"). The stream transport therefore lets the WebSocket
library send an empty Ping frame every ``StreamSettings.protocol_ping_s`` (the class C key
``venue.kraken.ws_ping_s``, 30 s by default) on a connection whose route speaks the KRAKEN dialect,
with NO pong deadline (a slow consumer never closes the connection; decision D6), and only there:
every other route keeps the library keepalive off. No session method sends a Ping (the static
checks of tests/unit/stream/test_no_raw_send.py hold the one-way-to-send rule).

Every server is on 127.0.0.1; every scenario runs in a fresh event loop. The live check uses a
library server whose connections count the Ping frames they receive.
"""

import asyncio

import pytest
from websockets.asyncio.server import ServerConnection, serve
from websockets.frames import Frame, Opcode
from websockets.protocol import Event

from tests.contract.stream.loopback_kit import (
    LOOPBACK_DEADLINES,
    START_MONO_NS,
    START_UTC_NS,
    library_keepalive,
    loopback,
    run,
    settings_for,
)
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader_domain.clock import ManualClock
from trader_domain.stream_seam import StreamRoute, StreamTarget

PING_GUARD_S = 10.0
"""A ping that has not arrived by now is missing (the interval under test is 1 s)."""


@pytest.mark.parametrize("route", list(StreamRoute))
def test_only_a_kraken_route_runs_the_library_keepalive(route: StreamRoute) -> None:
    """KR4: (30 s, no pong deadline, running) on the Kraken route; off on every other route."""
    expected = (30.0, None, True) if route is StreamRoute.KRAKEN_PUBLIC else (None, None, False)

    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect(route)
            assert kit.server.latest.request.path == route.path
            assert library_keepalive(session) == expected

    run(scenario())


@pytest.mark.parametrize("seconds", [7, 50])  # 50: the longest interval (review of KR4)
def test_the_kraken_keepalive_interval_is_the_setting(seconds: int) -> None:
    async def scenario() -> None:
        async with loopback(protocol_ping_s=seconds) as kit:
            kraken = await kit.connect(StreamRoute.KRAKEN_PUBLIC)
            binance = await kit.connect(StreamRoute.PUBLIC)
            assert library_keepalive(kraken) == (float(seconds), None, True)
            assert library_keepalive(binance) == (None, None, False)

    run(scenario())


class _PingCounter:
    """A loopback server whose connections count the Ping frames the client sends."""

    def __init__(self) -> None:
        self.pings = 0
        self.changed = asyncio.Event()

    def connection_class(self) -> type[ServerConnection]:
        counter = self

        class Counting(ServerConnection):
            def process_event(self, event: Event) -> None:
                if isinstance(event, Frame) and event.opcode is Opcode.PING:
                    counter.pings += 1
                    counter.changed.set()
                super().process_event(event)

        return Counting

    async def wait_pings(self, count: int) -> None:
        async with asyncio.timeout(PING_GUARD_S):
            while self.pings < count:
                self.changed.clear()
                await self.changed.wait()


async def _drain(connection: ServerConnection) -> None:
    async for _ in connection:
        pass


def test_a_kraken_connection_really_sends_ping_frames_at_its_interval() -> None:
    """Two Ping frames at a 1 s interval reach the server, and the library answers its Pongs; the
    session itself sends nothing."""

    async def scenario() -> None:
        counter = _PingCounter()
        server = await serve(
            _drain,
            "127.0.0.1",
            0,
            create_connection=counter.connection_class(),
            ping_interval=None,
            ping_timeout=None,
        )
        origin = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        clock = ManualClock(START_UTC_NS, start_monotonic_ns=START_MONO_NS)
        transport = WebSocketStreamTransport(settings_for(origin, protocol_ping_s=1), clock)
        try:
            session = await transport.connect(
                StreamTarget(origin, StreamRoute.KRAKEN_PUBLIC), LOOPBACK_DEADLINES
            )
            await counter.wait_pings(2)
            assert session.frames_received == 0  # the Pongs are the library's, never frames
            assert not session.ended
        finally:
            await transport.aclose()
            server.close()
            await server.wait_closed()

    run(scenario())
