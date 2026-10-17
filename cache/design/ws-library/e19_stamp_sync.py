"""Is the parallel stamp deque always in step with recv()? Random fragmentation, interleaved pings, compression on/off, random cancellations."""
import asyncio
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
from proto_link import make_connection_class
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed


class Clock:
    def monotonic_ns(self):
        import time
        return time.monotonic_ns()


async def one(compression, seed):
    rng = random.Random(seed)
    N = 4000

    async def h(ws):
        for i in range(N):
            body = f"{i}:" + "y" * rng.randint(0, 300)
            parts = rng.randint(1, 4)
            if parts == 1 or len(body) < 4:
                await ws.send(body)
            else:
                cut = sorted(rng.sample(range(1, len(body)), min(parts - 1, len(body) - 1)))
                chunks = [body[a:b] for a, b in zip([0] + cut, cut + [len(body)])]
                await ws.send(iter(chunks))        # fragmented message
            if rng.random() < 0.05:
                await ws.ping()
            if rng.random() < 0.02:
                await asyncio.sleep(0)
        await ws.close()

    s, port = await ts.start(h, compression=compression)
    ws = await connect(f"ws://127.0.0.1:{port}/", create_connection=make_connection_class(Clock()), compression=compression, ping_interval=None, proxy=None)
    got = []
    mismatches = 0
    cancels = 0
    try:
        while True:
            try:
                if rng.random() < 0.3:
                    async with asyncio.timeout(0.0005):
                        data = await ws.recv(decode=False)
                else:
                    data = await ws.recv(decode=False)
            except TimeoutError:
                cancels += 1
                continue
            if not ws.stamps:
                mismatches += 1
            else:
                ws.stamps.popleft()
            got.append(int(bytes(data).split(b":", 1)[0]))
    except ConnectionClosed:
        pass
    s.close()
    return {"compression": compression, "received": len(got), "complete_in_order": got == list(range(N)), "stamp_underflow": mismatches,
            "stamps_left": len(ws.stamps), "cancelled_recvs": cancels}


async def main():
    out = [await one(c, 11 + k) for k, c in enumerate((None, "deflate", None, "deflate"))]
    print(json.dumps(out, indent=1))


common.run(main, sys.argv[1])
