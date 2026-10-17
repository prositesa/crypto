import asyncio, time, gc
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
async def handler(ws):
    await ws.send("hello")
    await ws.wait_closed()
async def one():
    async with serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        async with connect(f"ws://127.0.0.1:{port}", ping_interval=None, proxy=None, compression=None, close_timeout=1) as ws:
            assert await ws.recv() == "hello"
def run_cycles(n):
    t0 = time.perf_counter()
    for _ in range(n):
        asyncio.run(one())      # a fresh event loop per test, as the suite does
    gc.collect()
    return (time.perf_counter() - t0) / n * 1000
print(f"server+client+handshake+1 frame+close, fresh loop each: {run_cycles(40):.1f} ms per scenario")
async def many(n):
    t0 = time.perf_counter()
    async with serve(handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        for _ in range(n):
            async with connect(f"ws://127.0.0.1:{port}", ping_interval=None, proxy=None, compression=None, close_timeout=1) as ws:
                await ws.recv()
    return (time.perf_counter() - t0) / n * 1000
print(f"one server, {40} client sessions in one loop: {asyncio.run(many(40)):.1f} ms per session")
