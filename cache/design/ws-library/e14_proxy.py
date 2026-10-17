"""Does websockets.asyncio.client.connect honour system proxy settings by default? (env vars here; the Windows registry is read the same way
through urllib.request.getproxies().)  No external network: the proxy address is a closed loopback port."""
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common
import ts
import urllib.request
from websockets.asyncio.client import connect


async def attempt(label, uri, **kw):
    t0 = time.monotonic()
    try:
        ws = await asyncio.wait_for(connect(uri, compression=None, ping_interval=None, **kw), 8)
        ws.transport.abort()
        return {label: "connected directly", "s": round(time.monotonic() - t0, 2)}
    except BaseException as e:  # noqa: BLE001
        return {label: f"{type(e).__name__}: {str(e)[:110]}", "s": round(time.monotonic() - t0, 2)}


async def main():
    async def h(ws):
        await asyncio.sleep(0.5)

    s, port = await ts.start(h)
    out = {"loop": type(asyncio.get_running_loop()).__name__, "results": []}
    uri = f"ws://localhost:{port}/"
    out["getproxies_before"] = urllib.request.getproxies()
    out["results"].append(await attempt("no proxy env, proxy=True (default)", uri))
    os.environ["HTTPS_PROXY"] = "http://127.0.0.1:1"          # a closed port: if used, connect must fail at the proxy
    out["getproxies_with_HTTPS_PROXY"] = urllib.request.getproxies()
    out["results"].append(await attempt("HTTPS_PROXY set, proxy=True (default)", f"ws://127.0.0.1:{port}/"))
    out["results"].append(await attempt("HTTPS_PROXY set, proxy=None", f"ws://127.0.0.1:{port}/", proxy=None))
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    out["results"].append(await attempt("HTTPS_PROXY + NO_PROXY=127.0.0.1, proxy=True", f"ws://127.0.0.1:{port}/"))
    del os.environ["NO_PROXY"]
    os.environ["HTTPS_PROXY"] = "socks5://127.0.0.1:1"
    out["results"].append(await attempt("HTTPS_PROXY=socks5://..., proxy=True (python-socks not installed)", f"ws://127.0.0.1:{port}/"))
    os.environ["HTTPS_PROXY"] = "http://127.0.0.1:1"
    os.environ["WSS_PROXY"] = "http://127.0.0.1:1"
    # wss:// to a (closed) local port: which proxy variable names matter for wss
    out["results"].append(await attempt("wss:// with HTTPS_PROXY, proxy=True", "wss://127.0.0.1:2/"))
    s.close()
    print(json.dumps(out, indent=1))


common.run(main, sys.argv[1])
