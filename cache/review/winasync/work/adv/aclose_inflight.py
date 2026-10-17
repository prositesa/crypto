import asyncio, time
from adv.common import *

async def main():
    server = ScriptedWsServer(hold_upgrade=True)  # never answers until released
    await server.start()
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(server.origin), clock)
    t0 = time.monotonic()
    task = asyncio.create_task(transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), StreamDeadlines(connect_ms=4000, close_ms=500)))
    await server.wait_requests(1)
    await transport.aclose()
    t_aclose = time.monotonic() - t0
    print(f"aclose returned after {t_aclose:.2f}s; connect task done={task.done()} live={transport.live_session_count}")
    try:
        await asyncio.wait_for(asyncio.shield(task), 8)
    except BaseException as exc:
        print(f"connect ended after {time.monotonic()-t0:.2f}s with {type(exc).__name__}: {getattr(exc, 'reason', exc)}")
    # server-side view: was the TCP connection open all that time?
    server.release()
    await server.stop()

asyncio.run(main())
