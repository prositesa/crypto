"""E7: proxy environment variables and redirects against the real transport (loopback only)."""

import asyncio
import os
import sys

from common import ScriptedWsServer, StreamRoute, StreamTarget, drain_warnings, loopback, run
from tests.contract.stream.scripted_server import redirect_from
from websockets.asyncio.client import connect as library_connect


async def proxy_case() -> str:
    hits: list[bytes] = []

    async def fake_proxy(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            hits.append(await asyncio.wait_for(reader.read(200), 2))
        except (TimeoutError, ConnectionError):
            hits.append(b"")
        writer.transport.abort()

    proxy = await asyncio.start_server(fake_proxy, "127.0.0.1", 0)
    port = proxy.sockets[0].getsockname()[1]
    names = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "WS_PROXY", "WSS_PROXY", "http_proxy", "https_proxy", "all_proxy", "ws_proxy", "wss_proxy")
    for name in names:
        os.environ[name] = f"http://127.0.0.1:{port}"
    os.environ.pop("NO_PROXY", None)
    os.environ.pop("no_proxy", None)
    try:
        async with loopback() as kit:
            session = await kit.connect()
            product = f"product transport: connected, compression={session.negotiated_compression}, proxy saw {len(hits)} connection(s)"
            await session.close()
            # control: the library with its default proxy=True goes to the env proxy
            control_hits_before = len(hits)
            try:
                async with asyncio.timeout(3):
                    ws = await library_connect(f"{kit.server.origin}/public/stream")
                    await ws.close()
                control = "library default: connected directly"
            except BaseException as exc:  # noqa: BLE001
                control = f"library default: {type(exc).__name__}"
            control += f", proxy saw {len(hits) - control_hits_before} connection(s) {hits[control_hits_before:control_hits_before+1]!r:.80}"
    finally:
        for name in names:
            os.environ.pop(name, None)
        proxy.close()
        await proxy.wait_closed()
    return product + " | " + control


async def redirect_case(status: int) -> str:
    other = ScriptedWsServer()
    await other.start()
    from tests.contract.stream.scripted_server import ScriptedWsServer as S
    from http import HTTPStatus

    def script(connection, request):  # type: ignore[no-untyped-def]
        response = connection.respond(HTTPStatus(status), "moved\n")
        response.headers["Location"] = f"{other.origin}/private/ws?listenKey=abc"
        return response

    server = S(script=script)
    await server.start()
    async with loopback(server, start=False) as kit:
        # the redirect target is ALSO on the allow-list: only the redirect rule stops it
        kit.transport._settings = kit.transport._settings.model_copy(
            update={"allowed_origins": frozenset({server.origin, other.origin})}
        )
        try:
            await kit.connect()
            outcome = "CONNECTED"
        except BaseException as exc:  # noqa: BLE001
            outcome = f"{type(exc).__name__} {getattr(exc, 'reason', '')} http={getattr(exc, 'http_status', None)} detail={getattr(exc, 'detail', '')!r}"
    await other.stop()
    return f"redirect {status}: {outcome}; requests at the redirect target: {len(other.requests)}"


async def main_async() -> None:
    print(await proxy_case())
    for status in (301, 302, 303, 307, 308):
        print(await redirect_case(status))


if __name__ == "__main__":
    run(main_async())
    print("warnings:", drain_warnings()[:5])
    sys.exit(0)
