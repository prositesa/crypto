"""Does the library's own open_timeout hit the staggered_race window? Block the loop 250 ms right after connect starts."""
import asyncio, time
from adv.common import *

async def scenario(block_s, connect_ms):
    server = ScriptedWsServer()
    await server.start()
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(server.origin), clock)
    loop = asyncio.get_running_loop()
    task = asyncio.create_task(transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), StreamDeadlines(connect_ms=connect_ms, close_ms=500)))
    # let the connect task start and issue the TCP connect, then block the loop (a busy hub / a loaded PC)
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    time.sleep(block_s)
    try:
        s = await task
        out = "connected"
        await s.close()
    except StreamFault as exc:
        out = f"fault:{exc.reason.name}"
    unfinished = 0
    for p in server.peers:
        try:
            await asyncio.wait_for(p.finished.wait(), 3)
        except TimeoutError:
            unfinished += 1
    stop_timeout = False
    await transport.aclose()
    try:
        await server.stop()
    except TimeoutError:
        stop_timeout = True
    return out, unfinished, stop_timeout

run_isolated(lambda: scenario(0.0, 5000), name="warm")
for block in (0.0, 0.15, 0.25, 0.4):
    for turns in (1,):
        out = run_isolated(lambda: scenario(block, 100), name="x")
        print("block", block, "->", out.get("result"), [w[:70] for w in out.get("warnings", [])][:1])
