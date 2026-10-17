"""End to end on loopback: a forged StreamControl subclass reaches the wire through send_control."""

import asyncio
import sys
from types import SimpleNamespace

from tests.contract.stream.loopback_kit import loopback, run
from tests.contract.stream.scripted_server import ScriptedWsServer
from trader_domain.stream_seam import ControlMethod, StreamControl


class EvilControl(StreamControl):
    def __post_init__(self) -> None:  # the subclass skips every check of the constructor
        return None


async def main() -> None:
    server = ScriptedWsServer()
    async with loopback(server) as kit:
        session = await kit.connect()
        peer = server.latest
        evil = EvilControl(SimpleNamespace(value="order.place"), ("x" * 500,), 1)  # type: ignore[arg-type]
        await session.send_control(evil)
        forged = StreamControl(ControlMethod.SUBSCRIBE, ("a@x",), 2)
        object.__setattr__(forged, "params", tuple(f"s{i}@x" for i in range(300)))
        kit.clock.advance_ns(2_000_000_000)
        await session.send_control(forged)
        await asyncio.wait_for(peer.wait_received(2), 3)
        print("server received:")
        for message in peer.received:
            print("  ", message[:90], "... (len", len(message), ")")
        session.abort()


run(main())
sys.stdout.flush()
