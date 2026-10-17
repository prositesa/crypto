"""E8: a name that resolves to [blackholed address, good address] (fstream/dstream resolve to 8 A
records each). With happy_eyeballs_delay=None the addresses are tried one after the other inside ONE
open timeout; a SYN that is dropped (no RST) takes ~21 s on Windows, so the good address is never
tried. Loopback only: the 'blackholed' address is simulated by a sock_connect that never completes.
"""

import asyncio
import socket
import sys
import time

from common import ScriptedWsServer, StreamDeadlines, StreamRoute, StreamTarget, drain_warnings, run
from tests.contract.stream.loopback_kit import settings_for
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader_domain.clock import ManualClock

BLACKHOLE = "127.0.0.9"


async def case(happy_eyeballs: float | None) -> str:
    server = ScriptedWsServer()
    await server.start()
    loop = asyncio.get_running_loop()
    real_getaddrinfo = loop.getaddrinfo
    real_sock_connect = loop.sock_connect

    async def fake_getaddrinfo(host, port, *args, **kwargs):  # type: ignore[no-untyped-def]
        if host == "localhost":
            return [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", (BLACKHOLE, port)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port)),
            ]
        return await real_getaddrinfo(host, port, *args, **kwargs)

    async def fake_sock_connect(sock, address):  # type: ignore[no-untyped-def]
        if address[0] == BLACKHOLE:
            await asyncio.Event().wait()  # the SYN is dropped: nothing ever answers
        return await real_sock_connect(sock, address)

    loop.getaddrinfo = fake_getaddrinfo  # type: ignore[method-assign]
    loop.sock_connect = fake_sock_connect  # type: ignore[method-assign]
    origin = f"ws://localhost:{server.port}"
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    settings = settings_for(origin)
    transport = WebSocketStreamTransport.__new__(WebSocketStreamTransport)
    WebSocketStreamTransport.__init__(transport, settings, clock)
    import trader.adapters.base.transport.ws_transport as wt

    original_kwargs = {}
    if happy_eyeballs is not None:  # what the plan of T3 had: race the addresses
        real_connect = wt._NoRedirectConnect

        class Racing(real_connect):  # type: ignore[misc,valid-type]
            def __init__(self, *args, **kwargs):  # type: ignore[no-untyped-def]
                kwargs["happy_eyeballs_delay"] = happy_eyeballs
                super().__init__(*args, **kwargs)

        original_kwargs["cls"] = real_connect
        wt._NoRedirectConnect = Racing  # type: ignore[misc]
    started = time.perf_counter()
    try:
        session = await transport.connect(
            StreamTarget(origin, StreamRoute.PUBLIC), StreamDeadlines(connect_ms=10_000, close_ms=500)
        )
        outcome = "CONNECTED"
        await session.close()
    except BaseException as exc:  # noqa: BLE001
        outcome = f"{type(exc).__name__} {getattr(exc, 'reason', '')}"
    finally:
        if "cls" in original_kwargs:
            wt._NoRedirectConnect = original_kwargs["cls"]  # type: ignore[misc]
    took = time.perf_counter() - started
    await transport.aclose()
    await server.stop()
    return f"happy_eyeballs_delay={happy_eyeballs}: {outcome} after {took:.2f}s (server saw {len(server.requests)} upgrade request(s))"


def main() -> int:
    print(run(case(None)), drain_warnings()[:2])
    print(run(case(0.25)), drain_warnings()[:2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
