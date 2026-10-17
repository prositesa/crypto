"""E3: cancellation safety of receive().

Part A: 200 single-frame messages, the reader cancelled at random points (wait_for with a tiny
timeout) -> every message exactly once, in order.
Part B: a fragmented message (first fragment, then continuation); the receive is cancelled in the
loop turn in which the continuation frame is queued -> what does the cancelled call raise, and
what do later receives return?
"""

import asyncio
import random
import sys

from common import OP_CONT, OP_TEXT, ScriptedWsServer, drain_warnings, loopback, raw_frame, run


async def part_a() -> str:
    async with loopback() as kit:
        session = await kit.connect()
        peer = kit.server.latest
        got: list[str] = []
        sent = [f'{{"n":{i}}}' for i in range(200)]

        async def producer() -> None:
            rnd = random.Random(7)
            for text in sent:
                await peer.send_text(text)
                if rnd.random() < 0.3:
                    await asyncio.sleep(0)

        prod = asyncio.create_task(producer())
        cancels = 0
        rnd = random.Random(11)
        seqs: list[int] = []
        while len(got) < len(sent):
            reader = asyncio.create_task(session.receive())
            for _ in range(rnd.randint(0, 4)):
                await asyncio.sleep(0)
            if not reader.done():
                reader.cancel()
            try:
                frame = await reader
                got.append(frame.text)
                seqs.append(frame.sequence)
            except asyncio.CancelledError:
                cancels += 1
            if cancels > 50000:
                break
        await prod
        await session.close()
        ok = got == sent
        seqs_ok = seqs == list(range(1, len(seqs) + 1))
        return f"part A: cancels={cancels} received={len(got)} in_order_no_dup={ok} seqs_ok={seqs_ok}"


async def part_b(turns_after_put: int, selector: bool) -> str:
    server = ScriptedWsServer()
    async with loopback(server) as kit:
        session = await kit.connect()
        peer = server.latest
        peer.write_raw(raw_frame(OP_TEXT, b'{"a":', fin=False))
        reader = asyncio.create_task(session.receive())
        for _ in range(5):
            await asyncio.sleep(0)
        loop = asyncio.get_running_loop()
        # the continuation goes on the wire; cancel the reader N turns after it was written
        peer.write_raw(raw_frame(OP_CONT, b'"b"}', fin=True))

        def hop(n: int) -> None:
            if n == 0:
                reader.cancel()
            else:
                loop.call_soon(hop, n - 1)

        loop.call_soon(hop, turns_after_put)
        try:
            frame = await reader
            first = f"returned {frame.text!r}"
        except asyncio.CancelledError:
            first = "CancelledError"
        except BaseException as exc:  # noqa: BLE001
            first = f"{type(exc).__module__}.{type(exc).__name__}: {exc}"
        later = []
        await peer.send_text('{"next":1}')
        for _ in range(2):
            try:
                async with asyncio.timeout(1.0):
                    frame = await session.receive()
                later.append(f"returned {frame.text!r} seq={frame.sequence}")
            except BaseException as exc:  # noqa: BLE001
                later.append(f"{type(exc).__name__}: {str(exc)[:60]}")
        state = (session.ended, session.alive)
        await session.close()
        return f"part B turns={turns_after_put}: cancelled call -> {first}; later -> {later}; ended,alive={state}"


def main() -> int:
    selector = "--selector" in sys.argv
    print(run(part_a(), selector=selector), drain_warnings())
    for turns in range(0, 8):
        print(run(part_b(turns, selector), selector=selector), drain_warnings()[:2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
