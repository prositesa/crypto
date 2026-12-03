"""Helpers shared by the real-transport tests of the stream seam (Phase 3, task T3).

``loopback`` starts a ``ScriptedWsServer``, builds a ``WebSocketStreamTransport`` that is allowed to
connect to it, and tears both down in the right order (transport first, so no handler waits for a
client that is gone). ``run`` runs one scenario in a fresh event loop and collects garbage, because
a leaked socket or a never-awaited coroutine fails whichever test the collector interrupts (G5).
"""

import asyncio
import contextlib
import gc
import socket
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import pytest
from websockets.asyncio.server import ServerConnection

from tests.contract.stream.scripted_server import ScriptedWsServer
from trader.adapters.base.transport import StreamSettings
from trader.adapters.base.transport.ws_transport import (
    WebSocketStreamSession,
    WebSocketStreamTransport,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock
from trader_domain.stream_seam import (
    ControlMethod,
    StreamControl,
    StreamDeadlines,
    StreamFault,
    StreamRoute,
    StreamSession,
    StreamTarget,
)

START_UTC_NS = 1_791_619_681_137 * NS_PER_MS
START_MONO_NS = 5 * NS_PER_S
LOOPBACK_DEADLINES = StreamDeadlines(connect_ms=5_000, close_ms=1_000)
SHORT_CLOSE_DEADLINES = StreamDeadlines(connect_ms=5_000, close_ms=300)
SHORT_CONNECT_DEADLINES = StreamDeadlines(connect_ms=300, close_ms=300)
LONG_CLOSE_DEADLINES = StreamDeadlines(connect_ms=5_000, close_ms=5_000)


POLL_S = 0.01


async def holds_within(condition: Callable[[], bool], within_s: float) -> bool:
    """True if ``condition`` becomes true within ``within_s`` seconds (polled; for a state that has
    no event to wait on, such as the number of TCP connections a server still holds)."""
    for _ in range(round(within_s / POLL_S)):
        if condition():
            return True
        await asyncio.sleep(POLL_S)
    return condition()


QUIET_POLLS = 3
QUIET_GUARD_S = 10.0


async def settled_value(read: Callable[[], int], poll_s: float = 0.1) -> int:
    """The value of ``read()`` once it has not changed for ``QUIET_POLLS`` polls in a row.

    A count that grows while something is being buffered has no fixed time at which it stops: a
    slow machine takes longer. The tests that bound a buffer wait for the count to settle instead
    of sleeping for a guessed time (review finding F3: a 0.3 s sleep failed 6 of 6 runs under
    ``python -X dev -X tracemalloc=10``). A count that never settles within ``QUIET_GUARD_S`` is a
    failure.
    """
    previous = read()
    steady = 0
    for _ in range(round(QUIET_GUARD_S / poll_s)):
        await asyncio.sleep(poll_s)
        current = read()
        steady = steady + 1 if current == previous else 0
        previous = current
        if steady >= QUIET_POLLS:
            return current
    raise AssertionError("the count never settled")


def run[T](coroutine: Awaitable[T]) -> T:
    """Run a coroutine to completion in a fresh event loop, then collect garbage (G5)."""

    async def wrapper() -> T:
        return await coroutine

    result = asyncio.run(wrapper())
    gc.collect()
    return result


def settings_for(*origins: str, **options: object) -> StreamSettings:
    """Settings that allow ``origins`` (loopback plaintext permitted); ``options`` set the rest."""
    values: dict[str, object] = {
        "allowed_origins": frozenset(origins),
        "allow_plaintext_loopback": True,
    }
    values.update(options)
    return StreamSettings.model_validate(values)


def subscribe(name: str, request_id: int) -> StreamControl:
    """A one-stream SUBSCRIBE."""
    return StreamControl(ControlMethod.SUBSCRIBE, (name,), request_id)


@dataclass
class Loopback:
    """One server, one real transport and its clock."""

    server: ScriptedWsServer
    transport: WebSocketStreamTransport
    clock: ManualClock

    async def connect(
        self,
        route: StreamRoute = StreamRoute.PUBLIC,
        deadlines: StreamDeadlines = LOOPBACK_DEADLINES,
        origin: str | None = None,
    ) -> WebSocketStreamSession:
        """Connect to the server (or to ``origin``, which the settings must allow)."""
        target = StreamTarget(origin or self.server.origin, route)
        return await self.transport.connect(target, deadlines)


@contextlib.asynccontextmanager
async def loopback(
    server: ScriptedWsServer | None = None,
    *,
    origin: str | None = None,
    start: bool = True,
    **options: object,
) -> AsyncIterator[Loopback]:
    """A started server and a transport that may connect to ``origin`` (default: the server).

    ``options`` are fields of ``StreamSettings``. Pass ``start=False`` when the server was started
    by the caller (to learn its port first).
    """
    scripted = server if server is not None else ScriptedWsServer()
    if start:
        await scripted.start()
    clock = ManualClock(START_UTC_NS, start_monotonic_ns=START_MONO_NS)
    transport = WebSocketStreamTransport(settings_for(origin or scripted.origin, **options), clock)
    try:
        yield Loopback(scripted, transport, clock)
    finally:
        await transport.aclose()
        await scripted.stop()


async def fault_of_connect(kit: Loopback, **connect_options: Any) -> StreamFault:
    """The fault that a connect raises."""
    with pytest.raises(StreamFault) as caught:
        await kit.connect(**connect_options)
    return caught.value


async def fault_of_receive(session: StreamSession) -> StreamFault:
    """The fault that the next ``receive`` raises."""
    with pytest.raises(StreamFault) as caught:
        await session.receive()
    return caught.value


# --- looking inside the library connection (tests only; the product code never does) -------------


def raw_socket(session: WebSocketStreamSession) -> Any:
    """The socket under the session (a TransportSocket), or None."""
    return session._connection.transport.get_extra_info("socket")


def uses_tls(session: WebSocketStreamSession) -> bool:
    """True if the connection runs over TLS."""
    return session._connection.transport.get_extra_info("ssl_object") is not None


def transport_closing(session: WebSocketStreamSession) -> bool:
    """True if the TCP transport under the session is closing or closed."""
    return bool(session._connection.transport.is_closing())


def library_debug_logging(session: WebSocketStreamSession) -> bool:
    """True if the library connection logs at DEBUG (it would log every frame and the request)."""
    return bool(session._connection.debug)


def library_keepalive(session: WebSocketStreamSession) -> tuple[float | None, float | None, bool]:
    """The library's ping interval, ping timeout and whether a keepalive task is running."""
    connection = session._connection
    return connection.ping_interval, connection.ping_timeout, connection.keepalive_task is not None


def library_queue(session: WebSocketStreamSession) -> tuple[int, bool]:
    """Messages the library holds unread, and whether it has stopped reading the socket."""
    assembler = session._connection.recv_messages
    return len(assembler.frames), bool(assembler.paused)


def pin_kernel_buffers(
    session: WebSocketStreamSession, server_side: ServerConnection, size: int
) -> None:
    """Fix the client's receive buffer and the server's send buffer at ``size`` bytes. Linux
    doubles the number for its bookkeeping and no longer grows a buffer that was set."""
    client = raw_socket(session)
    server = server_side.transport.get_extra_info("socket")
    if client is None or server is None:
        raise AssertionError("both ends must have a socket")
    client.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, size)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, size)


def library_limits(
    session: WebSocketStreamSession,
) -> tuple[int | None, tuple[int | None, int | None]]:
    """The library's message size cap and its (high, low) queue marks."""
    connection = session._connection
    cap = connection.protocol.max_message_size
    return cap, (connection.max_queue_high, connection.max_queue_low)
