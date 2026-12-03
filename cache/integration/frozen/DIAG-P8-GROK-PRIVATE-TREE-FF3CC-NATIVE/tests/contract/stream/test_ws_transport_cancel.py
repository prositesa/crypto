"""A connect that is cancelled or times out leaves no TCP connection open (Phase 3, task T3).

Why this exists (review of 2026-10-10, CPython 3.14.6, Windows 11, Proactor loop): with asyncio's
happy-eyeballs race (``happy_eyeballs_delay`` set), cancelling ``connect`` a few loop turns AFTER
the TCP connection was made, or letting the open timeout fire after a stall of the loop, drops the
connected socket without closing it: the exchange would keep an idle connection until the garbage
collector found the socket, and ``-W error`` fails whichever test the collector interrupts. The
transport therefore tries the addresses one after the other. No other test cancels a connect at an
arbitrary step, so these tests do it at every one of the first twelve loop turns and under a
stalled loop. The window was turns 3 to 6 on a plain connection on Windows. Re-measured on Linux
(2026-10-15, CPython 3.14.8, the selector loop, counted as in the first test below): the upgrade
request reaches the server at turn 7 (ws) or 9 (wss) and ``connect`` returns at turn 14 (ws) or
after 15 (wss); a raced connect (delay 0.25 s) leaked its socket at turns 5 to 8 on ws and on wss,
3 of 3 runs at each, and the sequential connect at none of turns 0 to 15. With the raced connect
put back into the transport, the first test fails at exactly turns 5 to 8 (ws and wss); the
loop-stall test does not reproduce the leak on Linux, so the turn sweep is what guards it there.

Detection: the server counts the TCP connections it has accepted and not seen end
(``ScriptedWsServer.open_connections``), including a connection that never sent its upgrade
request; after the cancel the count must fall to zero within a few seconds. Every server is on
127.0.0.1 and every scenario runs in a fresh event loop. Texts are SYNTHETIC.
"""

import asyncio
import threading
from typing import Any

import pytest
from websockets.asyncio.server import ServerConnection
from websockets.http11 import Request, Response

from tests.contract.stream.loopback_kit import loopback, run
from tests.contract.stream.scripted_server import ScriptedWsServer
from tests.contract.transport.tls_material import TlsMaterial
from trader.adapters.base.transport import ws_transport
from trader_domain.stream_seam import StreamDeadlines, StreamFault, StreamFaultReason

CANCEL_TURNS = range(12)
ACCEPTED_TURNS = range(8)
"""Loop turns after the server accepted the upgrade (the reviewer saw the leak at turn 3; on Linux,
without the fix of H3-F2, turn 3 leaks on ws and on wss as well, 2026-10-15)."""
SETTLE_S = 0.1
"""Idle time that lets the loop see an accepted connection before the server is asked (the accept
completes within a loop turn or two; a count read earlier could be zero for the wrong reason)."""
POLL_S = 0.02
POLLS = 150
"""Three seconds in all: a closed client socket reaches the server within a few milliseconds."""
STALL_SHORT_CONNECT = StreamDeadlines(connect_ms=100, close_ms=500)
STALLS_S = (0.15, 0.25, 0.4)
"""Loop stalls longer than the 100 ms connect deadline (the reviewer saw the leak at all three)."""


async def every_server_connection_ends(server: ScriptedWsServer) -> None:
    """Fail, naming the count, if the server still holds an accepted connection after the guard."""
    await asyncio.sleep(SETTLE_S)
    for _ in range(POLLS):
        if not server.open_connections:
            return
        await asyncio.sleep(POLL_S)
    pytest.fail(f"{server.open_connections} accepted connection(s) never ended: a socket leaked")


@pytest.mark.parametrize("secure", [False, True], ids=["ws", "wss"])
@pytest.mark.parametrize("turns", CANCEL_TURNS)
def test_a_connect_cancelled_after_n_loop_turns_leaves_no_connection_open(
    turns: int, secure: bool, tls_materials: dict[str, TlsMaterial]
) -> None:
    good = tls_materials["good"]

    async def scenario() -> None:
        server = ScriptedWsServer(tls=good if secure else None)
        options: dict[str, Any] = {"trust_anchor_file": good.ca_file} if secure else {}
        async with loopback(server, **options) as kit:
            task = asyncio.create_task(kit.connect())
            for _ in range(turns):
                await asyncio.sleep(0)
            task.cancel()
            try:
                session = await task
            except asyncio.CancelledError:
                assert kit.transport.live_session_count == 0
            else:  # the connect was already over when the cancel arrived: an ordinary session
                await session.close()
            await every_server_connection_ends(server)

    run(scenario())


@pytest.mark.parametrize("secure", [False, True], ids=["ws", "wss"])
@pytest.mark.parametrize("turns", ACCEPTED_TURNS)
def test_a_cancel_n_turns_after_the_server_accepted_the_upgrade_leaves_no_connection(
    turns: int, secure: bool, tls_materials: dict[str, TlsMaterial]
) -> None:
    """Hardening finding H3-F2: the cancel is timed from the SERVER side, ``turns`` loop turns after
    it accepted the upgrade. In one of these turns the handshake task of the transport has finished
    while its caller has not resumed yet; the cancel then cannot reach that task, and before the fix
    its open connection was dropped with no owner (turn 3 leaked on ws and wss). The test above
    times its cancel from the connect call and never reaches that turn."""
    good = tls_materials["good"]

    async def scenario() -> None:
        loop = asyncio.get_running_loop()
        callers: list[asyncio.Task[object]] = []

        def hop(remaining: int) -> None:
            if remaining:
                loop.call_soon(hop, remaining - 1)
            else:
                callers[0].cancel()

        def accept_then_cancel(connection: ServerConnection, request: Request) -> Response | None:
            del connection, request
            loop.call_soon(hop, turns)
            return None  # the upgrade is accepted

        server = ScriptedWsServer(tls=good if secure else None, script=accept_then_cancel)
        options: dict[str, Any] = {"trust_anchor_file": good.ca_file} if secure else {}
        async with loopback(server, **options) as kit:
            callers.append(asyncio.create_task(kit.connect()))
            try:
                session = await callers[0]
            except asyncio.CancelledError:
                assert kit.transport.live_session_count == 0
            else:  # the connect had already resumed when the cancel arrived
                assert isinstance(session, ws_transport.WebSocketStreamSession)
                await session.close()
            await every_server_connection_ends(server)

    run(scenario())


@pytest.mark.parametrize("stall_s", STALLS_S)
def test_a_connect_that_times_out_during_a_loop_stall_leaves_no_connection_open(
    stall_s: float,
) -> None:
    """The loop is blocked longer than the connect deadline right after the connect started (a busy
    hub): the open timeout and the finished TCP connect become ready together."""

    async def scenario() -> None:
        async with loopback() as kit:
            task = asyncio.create_task(kit.connect(deadlines=STALL_SHORT_CONNECT))
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            threading.Event().wait(stall_s)  # blocks the whole loop; asyncio's clock goes on
            [outcome] = await asyncio.gather(task, return_exceptions=True)
            if isinstance(outcome, StreamFault):
                assert outcome.reason is StreamFaultReason.OPEN_TIMEOUT
                assert kit.transport.live_session_count == 0
            else:  # the handshake won the race: an ordinary session
                assert not isinstance(outcome, BaseException), outcome
                await outcome.close()
            await every_server_connection_ends(kit.server)

    run(scenario())


def test_the_addresses_of_a_name_are_tried_in_turn_not_raced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The root cause is pinned too: no happy-eyeballs delay reaches the library connect."""
    options: dict[str, Any] = {}

    class Spy(ws_transport._NoRedirectConnect):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            options.update(kwargs)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(ws_transport, "_NoRedirectConnect", Spy)

    async def scenario() -> None:
        async with loopback() as kit:
            session = await kit.connect()
            await session.close()

    run(scenario())
    assert "happy_eyeballs_delay" in options
    assert options["happy_eyeballs_delay"] is None
