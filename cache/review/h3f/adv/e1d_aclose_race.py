"""E1d: transport.aclose() N loop turns after the server accepted the upgrade of a pending connect."""

import asyncio
import sys

from common import ScriptedWsServer, drain_warnings, loopback, run


async def case(turns: int) -> str:
    server = ScriptedWsServer()
    loop = asyncio.get_running_loop()
    box: list = []
    original = server._process_request

    async def hooked(connection, request):  # type: ignore[no-untyped-def]
        result = await original(connection, request)

        def hop(n: int) -> None:
            if n == 0:
                box.append(asyncio.ensure_future(kit_box[0].transport.aclose()))
            else:
                loop.call_soon(hop, n - 1)

        loop.call_soon(hop, turns)
        return result

    server._process_request = hooked  # type: ignore[method-assign]
    kit_box: list = []
    async with loopback(server) as kit:
        kit_box.append(kit)
        try:
            session = await kit.connect()
            outcome = f"session (ended={session.ended})"
        except BaseException as exc:  # noqa: BLE001
            outcome = type(exc).__name__
        if box:
            await box[0]
        await asyncio.sleep(0.5)
        held = server.open_connections
    return f"turns={turns:2d} connect->{outcome:28s} server_open_after_aclose={held} {'LEAK' if held else ''}"


def main() -> int:
    for turns in range(0, 12):
        print(run(case(turns)), drain_warnings()[:2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
