"""localhost resolves to [::1, 127.0.0.1]; the server listens on IPv4 only. Windows takes ~2 s to report a refused connect,
so a sequential address walk pays 2 s. happy_eyeballs_delay is passed through connect() to loop.create_connection."""
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
from websockets.asyncio.client import connect


async def main():
    async def h(ws):
        await ws.send("hi")
        await ws.close()

    s, port = await ts.start(h)
    out = {"loop": type(asyncio.get_running_loop()).__name__}
    for label, kw in (("sequential_default", {}), ("happy_eyeballs_0.25", {"happy_eyeballs_delay": 0.25}),
                      ("family_AF_INET", {"family": __import__("socket").AF_INET})):
        t0 = time.monotonic()
        ws = await connect(f"ws://localhost:{port}/", compression=None, ping_interval=None, proxy=None, **kw)
        out[label + "_connect_s"] = round(time.monotonic() - t0, 3)
        await ws.close()
    s.close()
    print(json.dumps(out))


common.run(main, sys.argv[1])
