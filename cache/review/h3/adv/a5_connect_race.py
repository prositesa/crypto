"""Deterministic repro: the caller of connect() is cancelled in the same loop turn in which the
tracked open task finishes. The finished ClientConnection is dropped and its socket stays open."""

import asyncio
import gc
import sys
import warnings

import hk
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader_domain.clock import SystemClock
from trader_domain.stream_seam import StreamDeadlines


async def ok_server(reader, writer, obs):
    headers = await hk.read_request(reader)
    writer.write(hk.accept_response(headers))
    await writer.drain()
    await hk.watch_eof(reader, obs)


async def main() -> None:
    server = await hk.Raw(ok_server).start()
    transport = WebSocketStreamTransport(hk.settings_for(server.origin), SystemClock())
    loop = asyncio.get_running_loop()
    original = transport._open
    holder: dict[str, asyncio.Task] = {}

    async def wrapped(*args):
        connection = await original(*args)
        # schedule the caller's cancellation in the very turn in which this task finishes
        loop.call_soon(holder["outer"].cancel)
        return connection

    transport._open = wrapped  # type: ignore[method-assign]
    outer = asyncio.ensure_future(transport.connect(hk.target(server.origin), StreamDeadlines(3000, 500)))
    holder["outer"] = outer
    try:
        await outer
        print("connect returned a session (race not hit)")
    except asyncio.CancelledError:
        print("connect cancelled")
    await asyncio.sleep(0.2)
    print("transport.live_session_count =", transport.live_session_count)
    seen = server.seen[0]
    print("server still sees the connection open 0.2 s later:", not seen.done.is_set())
    await transport.aclose()  # the documented way to end everything
    await asyncio.sleep(0.5)
    print("after transport.aclose(), server still sees it open:", not seen.done.is_set())
    gc.collect()
    await asyncio.sleep(0.2)
    print("after gc.collect(), server still sees it open:", not seen.done.is_set())
    await server.stop()


if __name__ == "__main__":
    warnings.simplefilter("always", ResourceWarning)
    hk.run(main())
