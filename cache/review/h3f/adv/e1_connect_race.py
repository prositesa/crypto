"""E1: cancel the caller of connect() at every loop turn around the end of the handshake.

Trigger: the server, once it has accepted the upgrade, schedules ``caller.cancel()`` N loop turns
later (what a stop(), a rotation reap or a set_plans removal does when it fires in that turn).
Observation: does the server still hold an established connection after the cancel, after one
second, and after transport.aclose()? A client connection that nobody can abort is a leak.
"""

import asyncio
import gc
import sys

from common import ScriptedWsServer, drain_warnings, loopback, run

TURNS = range(0, 16)


async def sweep_case(turns: int, tls_material: object | None) -> tuple[str, int, int, int, int]:
    server = ScriptedWsServer(tls=tls_material)  # type: ignore[arg-type]
    loop = asyncio.get_running_loop()
    box: list[asyncio.Task] = []
    original = server._process_request

    async def hooked(connection, request):  # type: ignore[no-untyped-def]
        result = await original(connection, request)

        def hop(n: int) -> None:
            if n == 0:
                box[0].cancel()
            else:
                loop.call_soon(hop, n - 1)

        loop.call_soon(hop, turns)
        return result

    server._process_request = hooked  # type: ignore[method-assign]
    options = {"trust_anchor_file": tls_material.ca_file} if tls_material else {}  # type: ignore[attr-defined]
    async with loopback(server, **options) as kit:
        caller = asyncio.create_task(kit.connect())
        box.append(caller)
        try:
            session = await caller
            outcome = "session"
            await session.close()
        except asyncio.CancelledError:
            outcome = "cancelled"
        await asyncio.sleep(1.0)
        held_1s = server.open_connections
        live = kit.transport.live_session_count
        await kit.transport.aclose()
        await asyncio.sleep(0.5)
        held_after_aclose = server.open_connections
        # client side: transports that are still open in this process
        open_transports = sum(
            1
            for obj in gc.get_objects()
            if type(obj).__name__ in ("_ProactorSocketTransport", "_SelectorSocketTransport", "_SSLProtocolTransport")
            and not obj.is_closing()
        )
    return outcome, held_1s, live, held_after_aclose, open_transports


def main() -> int:
    selector = "--selector" in sys.argv
    secure = "--wss" in sys.argv
    material = None
    if secure:
        import pathlib
        import tempfile

        from tests.contract.transport.tls_material import loopback_names, make_ca, make_server_certificate

        directory = pathlib.Path(tempfile.mkdtemp(dir=str(pathlib.Path(__file__).parents[1] / "out")))
        material = make_server_certificate(directory, "good", make_ca(directory, "good"), loopback_names())
    leaks = []
    for turns in TURNS:
        outcome, held, live, after, open_t = run(sweep_case(turns, material), selector=selector)
        warn = drain_warnings()
        tag = "LEAK" if outcome == "cancelled" and (held or after) else ""
        if tag:
            leaks.append(turns)
        print(
            f"turns={turns:2d} outcome={outcome:9s} server_open_1s={held} live_sessions={live} "
            f"server_open_after_aclose={after} client_open_transports={open_t} {tag} warnings={warn[:2]}"
        )
    print("leaked at turns:", leaks, "selector" if selector else "proactor", "wss" if secure else "ws")
    return 0


if __name__ == "__main__":
    sys.exit(main())
