import asyncio
import random
import sys

from adv.common import *  # noqa: F403


async def case(compression: bool, fragmented: bool, seed: int, count: int = 150):
    rng = random.Random(seed)
    server = ScriptedWsServer(compression=compression)
    await server.start()
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(server.origin, compression=compression), clock)
    got = []
    cancels = 0
    try:
        session = await transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
        peer = server.latest

        async def feed():
            for n in range(count):
                text = f"{n:05d}" + "y" * rng.randrange(0, 3000)
                if fragmented:
                    cut = sorted(rng.sample(range(1, len(text)), 2))
                    parts = [text[: cut[0]], text[cut[0] : cut[1]], text[cut[1] :]]
                    await peer.connection.send(iter(parts))
                else:
                    await peer.connection.send(text)
                if rng.random() < 0.3:
                    await asyncio.sleep(0)
            return None

        feeder = asyncio.create_task(feed())
        while len(got) < count:
            task = asyncio.create_task(session.receive())
            for _ in range(rng.randrange(0, 7)):
                await asyncio.sleep(0)
            task.cancel()
            try:
                got.append(int((await task).text[:5]))
            except asyncio.CancelledError:
                cancels += 1
        await feeder
        assert got == list(range(count)), (got[:10], len(got))
        assert session.frames_received == count
    finally:
        await transport.aclose()
        await server.stop()
    return cancels


def main() -> None:
    run_isolated(lambda: case(False, False, 0, 5), name="warm")
    for compression in (False, True):
        for fragmented in (False, True):
            bad = 0
            cancels = 0
            for seed in range(6):
                out = run_isolated(lambda: case(compression, fragmented, seed), name=f"{compression}/{fragmented}/{seed}")
                if dirty(out) or out.get("socks_delta"):
                    bad += 1
                    print("  BAD", compression, fragmented, seed, str({x: out[x] for x in ("exc", "warnings", "unraisables", "tasks_left", "logs") if out.get(x)})[:300])
                cancels += out.get("result", 0) or 0
            print("compression", compression, "fragmented", fragmented, "bad", bad, "cancels", cancels)


main()
