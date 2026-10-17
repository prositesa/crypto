"""H3-A4: control frames interleaved inside a fragmented message (RFC 6455 5.4 allows it).

The server writes TEXT(fin=0) "x", then N pings, then CONT(fin=1) "y", then TEXT "z". The client
should receive "xy" then "z". Uses the library server's raw write (ScriptedWsServer) and the raw
asyncio server, to tell the two apart.
"""

import asyncio
import gc
import pathlib
import sys
import time

_WORK = pathlib.Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from tests.contract.stream.loopback_kit import loopback  # noqa: E402
from tests.contract.stream.scripted_server import (  # noqa: E402
    OP_CONT,
    OP_PING,
    OP_TEXT,
    ScriptedWsServer,
    raw_frame,
)
from trader_domain.stream_seam import StreamFault  # noqa: E402


async def scripted(n: int, payload: bytes) -> str:
    server = ScriptedWsServer()
    async with loopback(server) as kit:
        session = await kit.connect()
        peer = server.latest
        data = raw_frame(OP_TEXT, b"x", fin=False) + b"".join(
            raw_frame(OP_PING, payload) for _ in range(n)
        ) + raw_frame(OP_CONT, b"y", fin=True) + raw_frame(OP_TEXT, b"z")
        peer.write_raw(data)
        got = []
        t0 = time.perf_counter()
        try:
            async with asyncio.timeout(10):
                got.append((await session.receive()).text)
                got.append((await session.receive()).text)
        except StreamFault as fault:
            got.append(f"fault {fault.reason.value}")
        except TimeoutError:
            proto = session._connection.protocol
            got.append(f"TIMEOUT state={proto.state.name} queue={len(session._connection.recv_messages.frames)} "
                       f"paused={session._connection.recv_messages.paused}")
        session.abort()
        return f"{got} in {time.perf_counter() - t0:.2f}s"


async def main() -> None:
    for n in (0, 1, 10, 63, 64, 65, 100, 1000, 50_000):
        print(f"pings={n:6d} -> {await scripted(n, b'p')}")
        gc.collect()


asyncio.run(main())
gc.collect()
