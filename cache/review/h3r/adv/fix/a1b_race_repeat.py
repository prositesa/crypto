"""H3-A1b: repeat the natural form of the race (cancel N loop turns after the server wrote 101),
plain and TLS, and hold the leaked connection for 10 s to show that nothing ends it."""

import asyncio
import gc
import pathlib
import sys
import tempfile

_WORK = pathlib.Path(__file__).resolve().parents[2] / "fixcopy"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from tests.contract.stream.loopback_kit import loopback  # noqa: E402
from tests.contract.stream.scripted_server import ScriptedWsServer  # noqa: E402
from tests.contract.transport.tls_material import (  # noqa: E402
    loopback_names,
    make_ca,
    make_server_certificate,
)


async def once(turns: int, tls, hold_s: float) -> tuple[str, int, int]:  # type: ignore[no-untyped-def]
    server = ScriptedWsServer(tls=tls)
    outer_box: list[asyncio.Task] = []
    loop = asyncio.get_running_loop()
    original = server._process_request

    async def hooked(connection, request):  # type: ignore[no-untyped-def]
        result = await original(connection, request)

        def hop(n: int) -> None:
            if n == 0:
                outer_box[0].cancel()
            else:
                loop.call_soon(hop, n - 1)

        loop.call_soon(hop, turns)
        return result

    server._process_request = hooked  # type: ignore[method-assign]
    options = {"trust_anchor_file": tls.ca_file} if tls is not None else {}
    async with loopback(server, **options) as kit:
        outer = asyncio.create_task(kit.connect())
        outer_box.append(outer)
        try:
            session = await outer
            outcome = "session"
            await session.close()
        except asyncio.CancelledError:
            outcome = "cancelled"
        await asyncio.sleep(hold_s)
        held = server.open_connections
        await kit.transport.aclose()
        await asyncio.sleep(0.2)
        held_after = server.open_connections
    return outcome, held, held_after


def main() -> int:
    directory = pathlib.Path(tempfile.mkdtemp(prefix="h3r-tls-", dir=_WORK.parent / "out"))
    ca = make_ca(directory, "good")
    good = make_server_certificate(directory, "good", ca, loopback_names())
    for label, tls in (("ws", None), ("wss", good)):
        hits = {}
        for turns in range(0, 12):
            count = 0
            for _ in range(5):
                outcome, held, _after = asyncio.run(once(turns, tls, 0.2))
                gc.collect()
                if outcome == "cancelled" and held:
                    count += 1
            hits[turns] = count
        print(label, "leaks per turn (of 5):", hits)
    # one long hold
    turns_ws = 3
    outcome, held, after = asyncio.run(once(turns_ws, None, 10.0))
    gc.collect()
    print(f"hold 10 s: outcome={outcome} server_open={held} after transport.aclose()={after}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

