import asyncio, time
from adv.common import *

async def concurrent_connects():
    server = ScriptedWsServer()
    await server.start()
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(server.origin, max_sessions=2), clock)
    res = await asyncio.gather(*[transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES) for _ in range(6)], return_exceptions=True)
    ok = [r for r in res if not isinstance(r, BaseException)]
    refused = [r for r in res if isinstance(r, StreamRefusedError)]
    other = [r for r in res if isinstance(r, BaseException) and not isinstance(r, StreamRefusedError)]
    out = {"sessions": len(ok), "refused": len(refused), "other": [repr(o) for o in other], "live": transport.live_session_count, "server_peers": len(server.peers)}
    await transport.aclose(); await server.stop()
    return out

async def double_aclose_and_close_after():
    server = ScriptedWsServer()
    await server.start()
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(server.origin), clock)
    s1 = await transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
    s2 = await transport.connect(StreamTarget(server.origin, StreamRoute.MARKET), LOOPBACK_DEADLINES)
    r1 = asyncio.create_task(s1.receive())
    await asyncio.sleep(0.01)
    await asyncio.gather(transport.aclose(), transport.aclose(), s1.close(), s2.close())
    out = {}
    try:
        await r1
    except StreamFault as exc:
        out["waiting_receive"] = f"fault:{exc.reason.name}"
    except StreamClosedError:
        out["waiting_receive"] = "StreamClosedError"
    out["infos"] = [repr(await s1.close()), repr(await s2.close())]
    await server.stop()
    return out

async def abort_storm_during_flow():
    # many frames in flight while abort() is called from another task; no exception may escape
    server = ScriptedWsServer()
    await server.start()
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(server.origin), clock)
    s = await transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
    peer = server.latest
    async def blast():
        try:
            for i in range(2000):
                await peer.connection.send(f"{i}" + "q" * 500)
        except Exception:
            pass
    b = asyncio.create_task(blast())
    got = 0
    async def reader():
        nonlocal got
        try:
            while True:
                await s.receive(); got += 1
        except (StreamFault, StreamClosedError) as e:
            return type(e).__name__ + (":" + e.reason.name if isinstance(e, StreamFault) else "")
    r = asyncio.create_task(reader())
    await asyncio.sleep(0.05)
    s.abort()
    res = await asyncio.wait_for(r, 5)
    await b
    await transport.aclose(); await server.stop()
    return {"reader_ended_with": res, "frames_before_abort": got}

for f in (concurrent_connects, double_aclose_and_close_after, abort_storm_during_flow):
    out = run_isolated(f, name=f.__name__)
    print(f.__name__, out.get("result"), {x: out[x] for x in ("exc", "warnings", "unraisables", "tasks_left", "logs", "open_transports") if out.get(x)}, "socks", out.get("socks_delta"))
