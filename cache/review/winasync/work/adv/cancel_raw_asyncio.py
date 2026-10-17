"""Does cancelling loop.create_connection leak on this CPython/Proactor, without any project code?"""
import asyncio
import sys

from adv.common import *  # noqa: F403


class P(asyncio.Protocol):
    pass


async def scenario(k: int, delay, host_kind: str, via: str):
    got = []

    async def handler(r, w):
        got.append(1)
        try:
            await r.read()
        except Exception:
            pass
        w.close()

    srv = await asyncio.start_server(handler, "127.0.0.1", 0)
    port = srv.sockets[0].getsockname()[1]
    host = "127.0.0.1" if host_kind == "ip" else "localhost"
    loop = asyncio.get_running_loop()
    if via == "raw":
        coro = loop.create_connection(P, host, port, happy_eyeballs_delay=delay, proto=6)
    else:
        from websockets.asyncio.client import connect
        coro = connect(f"ws://{host}:{port}/x", happy_eyeballs_delay=delay, proto=6, proxy=None, open_timeout=5)
    async def go():
        return await coro
    task = asyncio.create_task(go())
    for _ in range(k):
        await asyncio.sleep(0)
    task.cancel()
    outcome = "?"
    try:
        r = await task
        outcome = "completed"
        if via == "raw":
            r[0].abort()
        else:
            r.transport.abort()
    except asyncio.CancelledError:
        outcome = "cancelled"
    except Exception as e:  # noqa: BLE001
        outcome = f"exc:{type(e).__name__}"
    for _ in range(20):
        await asyncio.sleep(0)
    srv.close()
    try:
        async with asyncio.timeout(3):
            await srv.wait_closed()
    except TimeoutError:
        outcome += "+srv_wait_closed_timeout"
    return outcome


def main() -> None:
    via = sys.argv[1]
    delay = None if sys.argv[2] == "none" else float(sys.argv[2])
    host_kind = sys.argv[3]
    leaks = []
    outcomes = {}
    for k in range(0, 14):
        out = run_isolated(lambda: scenario(k, delay, host_kind, via), name=str(k))
        res = out.get("result", "?") if "exc" not in out else out["exc"]
        outcomes.setdefault(res, 0)
        outcomes[res] += 1
        if out.get("warnings") or out.get("unraisables") or out.get("open_transports") or "timeout" in res:
            leaks.append((k, res, [w[:90] for w in out.get("warnings", [])], out.get("open_transports")))
    print(via, delay, host_kind, outcomes)
    for lk in leaks:
        print("  LEAK", lk)


main()
