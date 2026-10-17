import asyncio
from adv.common import *

async def scenario(k):
    server = ScriptedWsServer(hold_upgrade=True, accept_after_hold=True)
    await server.start()
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(server.origin), clock)
    task = asyncio.create_task(transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES))
    await server.wait_requests(1)
    await transport.aclose()
    server.release()
    for _ in range(k):
        await asyncio.sleep(0)
    task.cancel()
    try:
        await task
        out = "completed?!"
    except asyncio.CancelledError:
        out = "cancelled"
    except StreamClosedError:
        out = "StreamClosedError"
    except StreamFault as e:
        out = f"fault:{e.reason.name}"
    unfinished = 0
    for p in server.peers:
        try:
            await asyncio.wait_for(p.finished.wait(), 3)
        except TimeoutError:
            unfinished += 1
    await server.stop()
    return out, unfinished, transport.live_session_count

run_isolated(lambda: scenario(0), name="warm")
bad = 0; seen = {}
for k in range(0, 40):
    out = run_isolated(lambda: scenario(k), name=str(k))
    res = out.get("result")
    seen[res[0] if res else None] = seen.get(res[0] if res else None, 0) + 1
    if dirty(out) or (res and (res[1] or res[2])) or out.get("socks_delta"):
        bad += 1
        print("BAD", k, res, [w[:80] for w in out.get("warnings", [])][:2], out.get("exc"))
print("outcomes", seen, "bad", bad)
