"""H3-A3: a cancelled receive() in the middle of a fragmented message.

websockets 17.2 Assembler.get() puts the fragments it already took back with SimpleQueue.reset(),
which asserts that the queue is empty. When the cancel lands in the loop turn in which the next
fragment was queued, the assertion fails: AssertionError replaces CancelledError (the cancellation
is lost) and the fragments already taken are dropped.

Part 1 (deterministic): the library queue's put() of the 2nd fragment cancels the reader.
Part 2 (natural): the server writes the 2nd fragment and schedules reader.cancel() N turns later.
Then: what does the NEXT receive() return?
"""

import asyncio
import gc
import pathlib
import sys

_WORK = pathlib.Path(__file__).resolve().parents[2] / "fixcopy"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from tests.contract.stream.loopback_kit import loopback  # noqa: E402
from tests.contract.stream.scripted_server import OP_CONT, OP_TEXT, ScriptedWsServer, raw_frame  # noqa: E402
from trader_domain.stream_seam import StreamFault  # noqa: E402


async def outcome_of(task: asyncio.Task) -> str:  # type: ignore[type-arg]
    try:
        frame = await task
        return f"frame {frame.text!r} seq={frame.sequence}"
    except asyncio.CancelledError:
        return "CancelledError"
    except Exception as exc:  # noqa: BLE001
        return f"{type(exc).__module__}.{type(exc).__name__}: {exc}"


async def deterministic() -> None:
    server = ScriptedWsServer()
    async with loopback(server) as kit:
        session = await kit.connect()
        peer = server.latest
        reader = asyncio.create_task(session.receive())
        peer.write_raw(raw_frame(OP_TEXT, b'{"part":"A', fin=False))
        await asyncio.sleep(0.1)
        queue = session._connection.recv_messages.frames
        original = queue.put
        fired = []

        def put(item):  # type: ignore[no-untyped-def]
            original(item)
            if not fired:
                fired.append(1)
                reader.cancel()

        queue.put = put  # type: ignore[method-assign]
        peer.write_raw(raw_frame(OP_CONT, b'BBB', fin=False))
        first = await outcome_of(reader)
        print(f"[part1] cancelled receive -> {first}")
        peer.write_raw(raw_frame(OP_CONT, b'CCC"}', fin=True))
        peer.write_raw(raw_frame(OP_TEXT, b'{"next":1}'))
        for k in range(2):
            try:
                async with asyncio.timeout(2):
                    nxt = await outcome_of(asyncio.create_task(session.receive()))
            except TimeoutError:
                nxt = "timeout"
            print(f"[part1] next receive #{k + 1} -> {nxt}")
        print(f"[part1] session.ended={session.ended} frames_received={session.frames_received}")
        session.abort()


async def natural(turns: int) -> str:
    server = ScriptedWsServer()
    loop = asyncio.get_running_loop()
    async with loopback(server) as kit:
        session = await kit.connect()
        peer = server.latest
        reader = asyncio.create_task(session.receive())
        peer.write_raw(raw_frame(OP_TEXT, b'{"part":"A', fin=False))
        await asyncio.sleep(0.05)

        def hop(n: int) -> None:
            if n == 0:
                reader.cancel()
            else:
                loop.call_soon(hop, n - 1)

        peer.write_raw(raw_frame(OP_CONT, b'BBB', fin=False))
        loop.call_soon(hop, turns)
        result = await outcome_of(reader)
        session.abort()
        return result


def main() -> int:
    asyncio.run(deterministic())
    gc.collect()
    results = {}
    for turns in range(0, 12):
        results[turns] = asyncio.run(natural(turns))
        gc.collect()
    for turns, result in results.items():
        print(f"[part2] cancel {turns:2d} turns after the 2nd fragment was written -> {result}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

