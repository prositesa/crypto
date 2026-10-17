"""E2: cancel close() after k loop turns; then: is the socket gone, does the server see the end,
what do receive/send/close/abort do afterwards, and does the transport still count the session?

Servers: the library server (answers Close at once) and a raw thread server that never answers
Close (the exchange keeps TCP open 4.8-5.9 s after echoing Close, LIVE).
"""

import asyncio
import sys

from common import ScriptedWsServer, StreamDeadlines, drain_warnings, loopback, run
from tests.contract.stream.loopback_kit import transport_closing
from tests.contract.stream.scripted_server import RawMode, RawWsServer

DEADLINES = StreamDeadlines(connect_ms=5_000, close_ms=1_000)


async def case(k: int, raw: bool) -> str:
    if raw:
        server = RawWsServer(RawMode.NEVER_ANSWER_CLOSE)
        server.start()
        origin = server.origin
        scripted = ScriptedWsServer()
        ctx = loopback(scripted, origin=origin, start=False)
    else:
        scripted = ScriptedWsServer()
        ctx = loopback(scripted)
    async with ctx as kit:
        session = await kit.connect(deadlines=DEADLINES, origin=origin if raw else None)
        closer = asyncio.create_task(session.close())
        for _ in range(k):
            await asyncio.sleep(0)
        closer.cancel()
        try:
            info = await closer
            outcome = f"returned {info}"
        except asyncio.CancelledError:
            outcome = "cancelled"
        aborted_now = transport_closing(session)
        await asyncio.sleep(0.3)
        if raw:
            server_end = None
        else:
            server_end = bool(scripted.peers and scripted.latest.finished.is_set())
        try:
            async with asyncio.timeout(1.5):
                await session.receive()
            after = "receive returned a frame"
        except TimeoutError:
            after = "receive HANGS"
        except BaseException as exc:  # noqa: BLE001
            after = f"receive -> {type(exc).__name__}"
        live = kit.transport.live_session_count
        second = await session.close()
        session.abort()
        result = (
            f"k={k:2d} {'raw' if raw else 'lib'} close->{outcome:9s} aborted_at_cancel={aborted_now} "
            f"server_saw_end={server_end} {after} live_count={live} second_close={second}"
        )
    if raw:
        await asyncio.to_thread(server.join)
        result += f" raw_saw_close={server.observed.saw_close_frame} raw_saw_end={server.observed.saw_end}"
    return result


def main() -> int:
    selector = "--selector" in sys.argv
    for raw in (False, True):
        for k in range(0, 10):
            print(run(case(k, raw), selector=selector), drain_warnings()[:2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
