"""What does websockets log on a client connection, at which level, and what does DEBUG cost?"""
import asyncio
import io
import json
import logging
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
from websockets.asyncio.client import connect


async def session(n):
    async def h(ws):
        for i in range(n):
            await ws.send(f"message {i} " + "x" * 150)
        await ws.close()

    s, port = await ts.start(h)
    t0 = time.perf_counter()
    async with connect(f"ws://127.0.0.1:{port}/?listenKey=SECRETKEYVALUE", compression=None, ping_interval=None, proxy=None) as ws:
        k = 0
        try:
            while True:
                await ws.recv()
                k += 1
        except Exception:
            pass
    dt = time.perf_counter() - t0
    s.close()
    return k, dt


async def main():
    out = {}
    for level in (logging.INFO, logging.DEBUG):
        buf = io.StringIO()
        handler = logging.StreamHandler(buf)
        handler.setFormatter(logging.Formatter("%(name)s %(levelname)s %(message)s"))
        root = logging.getLogger("websockets")
        root.handlers[:] = [handler]
        root.setLevel(level)
        root.propagate = False
        k, dt = await session(2000)
        lines = buf.getvalue().splitlines()
        client_lines = [l for l in lines if l.startswith("websockets.client")]
        out[logging.getLevelName(level)] = {"messages": k, "seconds": round(dt, 3), "log_lines_total": len(lines), "client_log_lines": len(client_lines),
                                            "sample_client_lines": client_lines[:3] + client_lines[-2:],
                                            "secret_visible_in_log": any("SECRETKEYVALUE" in l for l in lines)}
    print(json.dumps(out, indent=1))


common.run(main, sys.argv[1])
