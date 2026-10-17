"""E1b: what the caller drops when it is cancelled in the turn the handshake task finished."""

import asyncio
import gc

from common import ScriptedWsServer, loopback, run
from websockets.asyncio.client import ClientConnection


async def case() -> None:
    server = ScriptedWsServer()
    loop = asyncio.get_running_loop()
    box: list[asyncio.Task] = []
    original = server._process_request

    async def hooked(connection, request):  # type: ignore[no-untyped-def]
        result = await original(connection, request)

        def hop(n: int) -> None:
            if n == 0:
                box[0].cancel()
            else:
                loop.call_soon(hop, n - 1)

        loop.call_soon(hop, 3)
        return result

    server._process_request = hooked  # type: ignore[method-assign]
    async with loopback(server) as kit:
        caller = asyncio.create_task(kit.connect())
        box.append(caller)
        await asyncio.sleep(0)
        inner = list(kit.transport._connects)
        try:
            await caller
            print("session")
        except asyncio.CancelledError:
            print(
                "caller cancelled; inner done:",
                [t.done() for t in inner],
                "inner cancelled:",
                [t.cancelled() for t in inner],
                "inner result:",
                [
                    type(t.result()).__name__
                    if t.done() and not t.cancelled() and t.exception() is None
                    else None
                    for t in inner
                ],
            )
        conns = [o for o in gc.get_objects() if isinstance(o, ClientConnection)]
        print("ClientConnection objects:", [(c.protocol.state.name, c.transport.is_closing()) for c in conns])
        await asyncio.sleep(2)
        server.latest.connection.transport  # the server side exists
        await server.latest.send_text('{"still":"flowing"}')
        await asyncio.sleep(0.1)
        print(
            "after 2 s: server_open", server.open_connections,
            "client states", [c.protocol.state.name for c in conns],
            "client queued messages", [len(c.recv_messages.frames.queue) for c in conns],
            "transport live_session_count", kit.transport.live_session_count,
        )
        for c in conns:
            c.transport.abort()
        await asyncio.sleep(0.2)


run(case())
