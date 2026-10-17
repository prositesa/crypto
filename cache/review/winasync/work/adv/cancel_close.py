import asyncio
import sys

from adv.common import *  # noqa: F403

LONG = LONG_CLOSE_DEADLINES


async def close_case(mode: str, k: int):
    raw = None
    if mode == "never":
        raw = RawWsServer(RawMode.NEVER_ANSWER_CLOSE)
        raw.start()
        server = ScriptedWsServer()
        origin = raw.origin
    else:
        server = ScriptedWsServer()
        origin = None
    await server.start()
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    transport = WebSocketStreamTransport(settings_for(origin or server.origin, server.origin), clock)
    info = {}
    try:
        session = await transport.connect(StreamTarget(origin or server.origin, StreamRoute.PUBLIC), LONG)
        task = asyncio.create_task(session.close())
        for _ in range(k):
            await asyncio.sleep(0)
        task.cancel()
        try:
            await task
            info["outcome"] = "completed"
        except asyncio.CancelledError:
            info["outcome"] = "cancelled"
        info["closing"] = transport_closing(session)
        info["ended"] = session.ended
        info["closed"] = session.closed
        try:
            async with asyncio.timeout(1):
                await session.receive()
            info["receive"] = "returned?!"
        except TimeoutError:
            info["receive"] = "STILL OPEN (receive waits)"
        except StreamClosedError:
            info["receive"] = "StreamClosedError"
        except StreamFault as exc:
            info["receive"] = f"fault:{exc.reason}"
        # a second close must return promptly
        try:
            async with asyncio.timeout(3):
                info["second_close"] = repr(await session.close())
        except TimeoutError:
            info["second_close"] = "TIMEOUT"
        info["live"] = transport.live_session_count
    finally:
        await transport.aclose()
        await server.stop()
    return info, raw


def main() -> None:
    run_isolated(lambda: close_case("coop", 3), name="warm")
    for mode in sys.argv[1].split(","):
        stats = {}
        notes = []
        for k in range(0, int(sys.argv[2]) if len(sys.argv) > 2 else 40):
            holder = {}

            async def factory():
                res, raw = await close_case(mode, k)
                holder["raw"] = raw
                return res

            out = run_isolated(factory, name=f"{mode}/{k}")
            if holder.get("raw") is not None:
                holder["raw"].join()
            res = out.get("result", {})
            key = (res.get("outcome"), res.get("closing"), res.get("receive"))
            stats[key] = stats.get(key, 0) + 1
            if dirty(out) or out.get("socks_delta", 0) > 0 or res.get("second_close") == "TIMEOUT" or (
                res.get("outcome") == "cancelled" and not res.get("closing")
            ):
                notes.append((k, {x: out[x] for x in ("exc", "warnings", "unraisables", "tasks_left", "logs", "open_transports") if out.get(x)}, res))
        print(mode, stats)
        for n in notes[:6]:
            print("   NOTE", str(n)[:300])


main()
