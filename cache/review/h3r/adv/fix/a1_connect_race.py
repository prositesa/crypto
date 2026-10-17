"""H3-A1: a cancel that lands in the loop turn in which the handshake task finished.

ws_transport._open_tracked runs the library connect in an inner task and awaits it. When the outer
task is cancelled after the inner task is done but before the outer task has resumed, the outer
task sees CancelledError and the ClientConnection that the inner task returned is never aborted.

Part 1 (deterministic): a done-callback on the inner task cancels the outer task (it runs before the
outer wake-up, exactly what a timeout handler or stop() does when it fires in that turn).
Part 2 (sweep): the server schedules the cancel N loop turns after it wrote the 101 answer.
"""

import asyncio
import gc
import sys
import warnings

import pathlib

_WORK = pathlib.Path(__file__).resolve().parents[2] / "fixcopy"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from tests.contract.stream.loopback_kit import loopback
from tests.contract.stream.scripted_server import ScriptedWsServer
from trader.adapters.base.transport import ws_transport

real_create_task = asyncio.create_task


async def part1() -> tuple[int, int, int]:
    server = ScriptedWsServer()
    async with loopback(server) as kit:
        outer_holder: list[asyncio.Task] = []

        def spy(coro, **kw):  # type: ignore[no-untyped-def]
            task = real_create_task(coro, **kw)
            if getattr(coro, "__qualname__", "").endswith("WebSocketStreamTransport._open"):
                outer = asyncio.current_task()
                assert outer is not None
                task.add_done_callback(lambda _t: outer.cancel())
            return task

        ws_transport.asyncio.create_task = spy  # type: ignore[assignment]
        try:
            outer = real_create_task(kit.connect())
            outer_holder.append(outer)
            try:
                session = await outer
                outcome = "session"
                await session.close()
            except asyncio.CancelledError:
                outcome = "cancelled"
        finally:
            ws_transport.asyncio.create_task = real_create_task  # type: ignore[assignment]
        await asyncio.sleep(1.0)
        live = kit.transport.live_session_count
        held = server.open_connections
        print(f"part1 outcome={outcome} live_session_count={live} server_open_connections={held}")
        # aclose of the transport must end it if it knew it
        await kit.transport.aclose()
        await asyncio.sleep(0.5)
        held_after_aclose = server.open_connections
        print(f"part1 after transport.aclose(): server_open_connections={held_after_aclose}")
        return live, held, held_after_aclose


async def part2(turns: int) -> tuple[str, int]:
    server = ScriptedWsServer()
    outer_box: list[asyncio.Task] = []
    loop = asyncio.get_running_loop()

    original = server._process_request

    async def hooked(connection, request):  # type: ignore[no-untyped-def]
        result = await original(connection, request)

        def hop(n: int) -> None:
            if n == 0:
                outer_box[0].cancel()
            else:
                loop.call_soon(hop, n - 1)

        loop.call_soon(hop, turns)
        return result

    server._process_request = hooked  # type: ignore[method-assign]
    async with loopback(server) as kit:
        outer = real_create_task(kit.connect())
        outer_box.append(outer)
        try:
            session = await outer
            outcome = "session"
            await session.close()
        except asyncio.CancelledError:
            outcome = "cancelled"
        await asyncio.sleep(0.3)
        held = server.open_connections
        return outcome, held


def main() -> int:
    warnings.simplefilter("default")
    live, held, after = asyncio.run(part1())
    gc.collect()
    leaks = []
    for turns in range(0, 40):
        outcome, held2 = asyncio.run(part2(turns))
        gc.collect()
        if outcome == "cancelled" and held2:
            leaks.append(turns)
        print(f"part2 turns={turns:2d} outcome={outcome:9s} server_open_connections={held2}")
    print("part2 leaked at turns:", leaks)
    return 0


if __name__ == "__main__":
    sys.exit(main())

