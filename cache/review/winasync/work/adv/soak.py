import asyncio, gc, tracemalloc, time
from adv.common import *

async def main(compression):
    server = ScriptedWsServer(compression=compression)
    await server.start()
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(server.origin, compression=compression), clock)
    session = await transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
    peer = server.latest
    text = '{"stream":"btcusdt@bookTicker","data":{"e":"bookTicker","u":1,"s":"BTCUSDT","b":"82784.30","B":"6.401","a":"82784.40","A":"5.654","T":1791619681137,"E":1791619681137}}' * 6
    async def feed(n):
        for i in range(n):
            await peer.connection.send(text)
    async def eat(n):
        for i in range(n):
            await session.receive()
    tracemalloc.start(8)
    for n in (3000,):
        f = asyncio.create_task(feed(n)); await eat(n); await f
    gc.collect(); s1 = tracemalloc.take_snapshot()
    t0 = time.perf_counter()
    f = asyncio.create_task(feed(30000)); await eat(30000); await f
    el = time.perf_counter() - t0
    gc.collect(); s2 = tracemalloc.take_snapshot()
    stats = s2.compare_to(s1, "filename")
    mine = [st for st in stats if ("trader" in str(st.traceback) or "websockets" in str(st.traceback))]
    total = sum(st.size_diff for st in stats)
    print(f"compression={compression}: 30000 frames in {el:.1f}s ({30000/el:.0f}/s); total traced growth {total/1024:.0f} KiB; top:", [(str(st.traceback)[-60:], round(st.size_diff/1024)) for st in stats[:3]])
    print("   frames_received", session.frames_received, "bytes", session.bytes_received)
    await transport.aclose(); await server.stop()
    tracemalloc.stop()

for c in (False, True):
    out = run_isolated(lambda: main(c), name="soak", debug=False)
    if dirty(out): print("DIRTY", {x: out[x] for x in ("exc","warnings","unraisables") if out.get(x)})
