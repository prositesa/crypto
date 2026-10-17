"""Does the client end the TCP connection itself after a protocol failure, or only when the peer does?

And: the cancel race of recv() on a fragmented message (library Assembler.get), reproduced
deterministically through the library's own data_received.
"""

import asyncio
import struct
import sys
import time

import hk
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader_domain.clock import SystemClock
from trader_domain.stream_seam import StreamDeadlines, StreamFault


async def failure_close(label: str, payload: bytes) -> None:
    async def handler(reader, writer, obs):
        headers = await hk.read_request(reader)
        writer.write(hk.accept_response(headers))
        await writer.drain()
        t0 = time.monotonic()
        task = asyncio.ensure_future(hk.watch_eof(reader, obs))
        writer.write(payload)
        await writer.drain()
        await asyncio.sleep(20)  # the hostile server never closes
        task.cancel()
        obs.accepted_at = t0

    server = await hk.Raw(handler).start()
    transport = WebSocketStreamTransport(hk.settings_for(server.origin), SystemClock())
    session = await transport.connect(hk.target(server.origin), StreamDeadlines(3000, 500))
    t0 = time.monotonic()
    try:
        await asyncio.wait_for(session.receive(), 8)
        print(label, "receive returned a frame?!")
    except StreamFault as fault:
        print(f"{label:30s} receive raised {fault.reason.name} after {time.monotonic() - t0:.2f}s")
    except TimeoutError:
        obs = server.seen[0]
        closed = None if obs.eof_at is None else round(obs.eof_at - t0, 2)
        print(
            f"{label:30s} receive STILL BLOCKED after 8 s; peer saw client EOF at {closed}; "
            f"session.ended={session.ended} alive={session.alive}"
        )
    await session.close()
    await transport.aclose()
    await server.stop()


async def cancel_race() -> None:
    """Fragmented message, second+third fragment arrive in the same step as the cancel."""

    async def handler(reader, writer, obs):
        headers = await hk.read_request(reader)
        writer.write(hk.accept_response(headers))
        await writer.drain()
        writer.write(hk.frame(1, b'{"a":', fin=False))  # first fragment only
        await writer.drain()
        await hk.watch_eof(reader, obs)

    server = await hk.Raw(handler).start()
    transport = WebSocketStreamTransport(hk.settings_for(server.origin), SystemClock())
    session = await transport.connect(hk.target(server.origin), StreamDeadlines(3000, 500))
    task = asyncio.ensure_future(session.receive())
    await asyncio.sleep(0.3)  # first fragment is in, receive waits for the next one
    connection = session._connection
    # the next two fragments arrive (the library's own callback) and, in the same step, the caller cancels
    connection.data_received(hk.frame(0, b'1,', fin=False) + hk.frame(0, b'"b":2}', fin=True))
    task.cancel()
    try:
        await task
        print("cancel race: receive returned")
    except asyncio.CancelledError:
        print("cancel race: CancelledError (correct)")
    except BaseException as error:  # noqa: BLE001
        print(f"cancel race: {type(error).__name__}: {error}   <-- escapes the seam")
    # what is left of the message?
    try:
        frame = await asyncio.wait_for(session.receive(), 1)
        print("after the race, the next receive gives:", frame.text)
    except Exception as error:  # noqa: BLE001
        print("after the race, next receive:", type(error).__name__, error)
    await session.close()
    await transport.aclose()
    await server.stop()


async def main() -> None:
    await failure_close("giant length", hk.header_only(1, 2**63 - 1))
    await failure_close("reserved bit", hk.frame(1, b"{}", rsv=2))
    await failure_close("close 1001 then silence", hk.frame(8, struct.pack("!H", 1001)))
    await failure_close("invalid utf8", hk.frame(1, b"\xff\xfe"))
    await cancel_race()


if __name__ == "__main__":
    hk.run(main(), selector="selector" in sys.argv)
