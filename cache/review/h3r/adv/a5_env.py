"""H3-A5: redirects, proxies and environment variables against the real stream transport.

1. Proxy variables in the environment and urllib.request.getproxies() made to raise: a loopback
   connect must still go straight to the server (proxy=None means the library never asks).
2. Every 3xx with a Location to a second loopback server (path /private/stream): REDIRECT_REFUSED and
   the second server sees nothing.
3. (subprocess) WEBSOCKETS_* variables that the library reads at import: what happens.
"""

import asyncio
import gc
import os
import pathlib
import subprocess
import sys
import urllib.request

_WORK = pathlib.Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from http import HTTPStatus  # noqa: E402

from tests.contract.stream.loopback_kit import loopback  # noqa: E402
from tests.contract.stream.scripted_server import ScriptedWsServer  # noqa: E402
from trader_domain.stream_seam import StreamFault  # noqa: E402


def boom() -> dict:  # type: ignore[type-arg]
    raise RuntimeError("getproxies was called")


async def proxies() -> None:
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "WS_PROXY", "WSS_PROXY", "SOCKS_PROXY",
                 "http_proxy", "https_proxy", "all_proxy"):
        os.environ[name] = "http://127.0.0.1:9"
    os.environ["NO_PROXY"] = ""
    original = urllib.request.getproxies
    urllib.request.getproxies = boom  # type: ignore[assignment]
    try:
        server = ScriptedWsServer()
        async with loopback(server) as kit:
            session = await kit.connect()
            print(f"[proxy] connected directly: server requests={len(server.requests)}")
            await session.close()
    finally:
        urllib.request.getproxies = original  # type: ignore[assignment]


async def redirects() -> None:
    other = ScriptedWsServer()
    await other.start()
    try:
        for status in (300, 301, 302, 303, 304, 305, 307, 308, 399):

            def script(connection, request, status=status):  # type: ignore[no-untyped-def]
                response = connection.respond(HTTPStatus.OK if status == 399 else HTTPStatus(status), "x\n")
                if status == 399:
                    response.status_code = 399
                response.headers["Location"] = f"{other.origin}/private/stream?listenKey=abc"
                return response

            server = ScriptedWsServer(script=script)
            async with loopback(server) as kit:
                try:
                    await kit.connect()
                    outcome = "CONNECTED (followed?)"
                except StreamFault as fault:
                    outcome = f"{fault.reason.value} http={fault.http_status}"
            print(f"[redirect {status}] {outcome}; other server requests={len(other.requests)}")
    finally:
        await other.stop()


def env_import(name: str, value: str) -> None:
    code = (
        "import sys; sys.path[:0]=[r'%s', r'%s'];\n"
        "try:\n"
        "    from trader.adapters.base.transport.factory import create_stream_transport\n"
        "    from trader.adapters.base.transport import StreamSettings\n"
        "    from trader_domain.clock import SystemClock\n"
        "    import asyncio\n"
        "    async def m():\n"
        "        create_stream_transport(StreamSettings(), SystemClock())\n"
        "    asyncio.run(m())\n"
        "    import websockets.http11 as h\n"
        "    print('ok', h.MAX_LINE_LENGTH, h.MAX_NUM_HEADERS, h.MAX_BODY_SIZE)\n"
        "except BaseException as e:\n"
        "    print('raised', type(e).__name__, str(e)[:80])\n"
    ) % (str(_WORK / "src"), str(_WORK))
    env = dict(os.environ)
    env[name] = value
    result = subprocess.run(
        [sys.executable, "-I", "-X", "utf8", "-c", code], env=env, capture_output=True, text=True,
        timeout=60, check=False,
    )
    print(f"[env {name}={value}] {result.stdout.strip()} {result.stderr.strip()[-200:]}")


async def main() -> None:
    await redirects()
    await proxies()


asyncio.run(main())
gc.collect()
for var, val in (("WEBSOCKETS_MAX_BODY_SIZE", "abc"), ("WEBSOCKETS_MAX_LINE_LENGTH", "100000000"),
                 ("WEBSOCKETS_MAX_NUM_HEADERS", "1000000"), ("WEBSOCKETS_MAX_BODY_SIZE", "10000000000")):
    env_import(var, val)
