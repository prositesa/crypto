"""Loopback throughput and latency of the websockets 17.2 asyncio client on this PC (no network)."""
import asyncio, json, time, statistics, warnings
from websockets.asyncio.server import serve
from websockets.asyncio.client import connect

PAYLOAD = json.dumps({"stream": "btcusdt@depth@100ms", "data": {"e": "depthUpdate", "E": 0, "s": "BTCUSDT",
        "U": 1, "u": 2, "pu": 0, "b": [[f"{100000+i*0.1:.1f}", "1.234"] for i in range(20)],
        "a": [[f"{100002+i*0.1:.1f}", "2.345"] for i in range(20)]}})
COUNT = 30000

async def handler(ws):
    # server: blast COUNT messages with a send timestamp
    for i in range(COUNT):
        await ws.send(f'{{"t":{time.time_ns()},"i":{i}}}' + PAYLOAD)
    await ws.close()

async def run(compression):
    async with serve(handler, "127.0.0.1", 0, compression=compression, max_queue=None) as server:
        port = server.sockets[0].getsockname()[1]
        lat = []
        got = 0
        t0 = time.perf_counter()
        async with connect(f"ws://127.0.0.1:{port}", compression=compression, max_queue=None, ping_interval=None) as ws:
            try:
                while True:
                    m = await ws.recv()
                    now = time.time_ns()
                    got += 1
                    if got % 50 == 0:
                        sent = int(m[5:m.index(",")])
                        lat.append((now - sent) / 1e3)
            except Exception as e:
                last = type(e).__name__
        dt = time.perf_counter() - t0
        print(f"compression={compression}: {got} msgs in {dt:.2f}s -> {got/dt:,.0f} msg/s; end={last}; "
              f"queue-delay (blast, not steady) median {statistics.median(lat):,.0f} us")

async def steady_latency():
    """Server sends one message every 20 ms; client measures time_ns(recv) - time_ns(send)."""
    async def h(ws):
        for i in range(300):
            await ws.send(str(time.time_ns()))
            await asyncio.sleep(0.02)
        await ws.close()
    async with serve(h, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        d = []
        async with connect(f"ws://127.0.0.1:{port}", ping_interval=None) as ws:
            try:
                while True:
                    m = await ws.recv()
                    d.append((time.time_ns() - int(m)) / 1e3)
            except Exception:
                pass
        d.sort()
        print(f"steady 50 Hz, same loop: n={len(d)} median {statistics.median(d):.0f} us, p95 {d[int(.95*len(d))]:.0f} us, max {d[-1]:.0f} us")

async def main():
    await run(None)
    await run("deflate")
    await steady_latency()
asyncio.run(main())
