"""A virtual-time event loop (Selector based): library timers (open_timeout, ping_interval/ping_timeout, close_timeout)
run on a fake clock while real loopback sockets still work. How reliable is it?

The loop jumps virtual time to the next timer only when no I/O is ready after a short real grace wait.
"""
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ts
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

REAL_GRACE_S = float(os.environ.get("REAL_GRACE_S", "0.003"))


class VirtualTimeLoop(asyncio.SelectorEventLoop):
    def __init__(self):
        super().__init__()
        self._virtual_now = 1000.0
        real = self._selector
        outer = self

        class Gate:
            def __getattr__(self, name):
                return getattr(real, name)

            def select(self, timeout=None):
                ready = real.select(0)
                if ready or timeout is None or timeout <= 0:
                    return ready if (ready or timeout is not None) else real.select(None)
                ready = real.select(min(timeout, REAL_GRACE_S))       # real I/O gets a brief chance first
                if ready:
                    return ready
                outer._virtual_now += timeout                          # nothing in flight: jump to the next timer
                return []

        self._selector = Gate()

    def time(self):
        return self._virtual_now


async def silent_server_keepalive(ping_interval, ping_timeout):
    async def h(ws):
        ts.stop_answering_pings(ws)
        await asyncio.sleep(10_000)

    s, port = await ts.start(h)
    loop = asyncio.get_running_loop()
    ws = await connect(f"ws://127.0.0.1:{port}/", compression=None, ping_interval=ping_interval, ping_timeout=ping_timeout, proxy=None)
    t0 = loop.time()
    r = time.monotonic()
    try:
        await ws.recv()
    except ConnectionClosed as e:
        res = {"closed_after_virtual_s": round(loop.time() - t0, 2), "sent": str(e.sent), "real_s": round(time.monotonic() - r, 3)}
    s.close()
    return res


async def handshake_timeout(open_timeout, server_delay):
    async def h(ws):
        pass

    s, port = await ts.start(h, process_request=ts.delay_handshake(server_delay))
    loop = asyncio.get_running_loop()
    t0 = loop.time()
    r = time.monotonic()
    try:
        await connect(f"ws://127.0.0.1:{port}/", compression=None, ping_interval=None, proxy=None, open_timeout=open_timeout)
        res = {"connected": True}
    except TimeoutError as e:
        res = {"timeout_after_virtual_s": round(loop.time() - t0, 2), "msg": str(e), "real_s": round(time.monotonic() - r, 3)}
    s.close()
    return res


async def quiet_stream_watchdog():
    """Data arrives for 5 virtual seconds, then stops; a watchdog task flags 'no frame for 30 s'."""
    async def h(ws):
        for i in range(5):
            await ws.send(f"m{i}")
            await asyncio.sleep(1.0)
        await asyncio.sleep(10_000)

    s, port = await ts.start(h)
    loop = asyncio.get_running_loop()
    ws = await connect(f"ws://127.0.0.1:{port}/", compression=None, ping_interval=None, proxy=None)
    last = loop.time()
    got = 0
    flagged_at = None
    t0 = loop.time()
    while flagged_at is None:
        try:
            async with asyncio.timeout(1.0):
                await ws.recv()
                got += 1
                last = loop.time()
        except TimeoutError:
            if loop.time() - last >= 30.0:
                flagged_at = loop.time() - t0
    s.close()
    ws.transport.abort()
    return {"messages": got, "stall_flagged_at_virtual_s": round(flagged_at, 1)}


async def main():
    out = {"loop": type(asyncio.get_running_loop()).__name__, "grace_s": REAL_GRACE_S}
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    keep, hs, wd = [], [], []
    for _ in range(runs):
        keep.append(await silent_server_keepalive(20, 20))
        hs.append(await handshake_timeout(10, 300))
        wd.append(await quiet_stream_watchdog())
    out["keepalive_20_20_silent_server"] = keep[0]
    out["open_timeout_10_server_delay_300"] = hs[0]
    out["watchdog_30s"] = wd[0]
    ok_keep = sum(1 for r in keep if 39.9 <= r["closed_after_virtual_s"] <= 41.0 and "keepalive ping timeout" in r["sent"])
    ok_hs = sum(1 for r in hs if r.get("timeout_after_virtual_s") is not None and 9.9 <= r["timeout_after_virtual_s"] <= 10.5)
    ok_wd = sum(1 for r in wd if r["messages"] == 5 and 33.5 <= r["stall_flagged_at_virtual_s"] <= 36.5)
    out["runs"] = runs
    out["ok_counts"] = {"keepalive": ok_keep, "open_timeout": ok_hs, "watchdog": ok_wd}
    out["max_real_s_keepalive"] = max(r["real_s"] for r in keep)
    print(json.dumps(out, indent=1))


t = time.monotonic()
loop = VirtualTimeLoop()
try:
    loop.run_until_complete(main())
finally:
    loop.close()
print("total real seconds:", round(time.monotonic() - t, 2))
