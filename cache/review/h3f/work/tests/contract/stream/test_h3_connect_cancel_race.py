"""H3 audit (scratch, copy only): a caller cancelled in the loop turn in which the handshake task
finished must not leave the established connection open (the cancel is timed from the SERVER side,
N loop turns after it accepted the upgrade; the existing sweep times it from the connect call and
never reaches that turn)."""

import asyncio

import pytest

from tests.contract.stream.loopback_kit import loopback, run
from tests.contract.stream.scripted_server import ScriptedWsServer

GUARD_POLLS = 100
POLL_S = 0.02


@pytest.mark.parametrize("turns", range(0, 8))
def test_a_cancel_n_turns_after_the_upgrade_was_accepted_leaves_no_connection(turns: int) -> None:
    async def scenario() -> None:
        server = ScriptedWsServer()
        loop = asyncio.get_running_loop()
        box: list[asyncio.Task[object]] = []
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
        async with loopback(server) as kit:
            caller = asyncio.create_task(kit.connect())
            box.append(caller)  # type: ignore[arg-type]
            try:
                session = await caller
            except asyncio.CancelledError:
                pass
            else:
                await session.close()
            for _ in range(GUARD_POLLS):
                if not server.open_connections:
                    break
                await asyncio.sleep(POLL_S)
            held = server.open_connections
            await kit.transport.aclose()
            await asyncio.sleep(0.2)
            assert held == 0 and server.open_connections == 0, (
                f"{held} connection(s) still open after the cancel, "
                f"{server.open_connections} after aclose"
            )

    run(scenario())
