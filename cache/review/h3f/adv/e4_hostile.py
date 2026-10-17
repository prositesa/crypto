"""E4: hostile servers against the real transport (loopback only).

Each scenario prints: the outcome of connect/receive, the time it took, the longest loop stall seen
by a 5 ms ticker, and (where it matters) the tracemalloc peak.
"""

import asyncio
import sys
import time
import tracemalloc
import zlib

from common import (
    OP_CLOSE,
    OP_CONT,
    OP_PING,
    OP_TEXT,
    StreamDeadlines,
    StreamFault,
    StreamRoute,
    StreamTarget,
    WebSocketStreamTransport,
    drain_warnings,
    raw_frame,
    run,
    settings_for,
)
from rawsrv import RawServer, read_until_eof, upgrade_answer
from trader_domain.clock import ManualClock

DEADLINES = StreamDeadlines(connect_ms=2_000, close_ms=500)


class Ticker:
    def __init__(self) -> None:
        self.max_gap = 0.0
        self._task: asyncio.Task[None] | None = None

    async def _run(self) -> None:
        last = time.perf_counter()
        while True:
            await asyncio.sleep(0.005)
            now = time.perf_counter()
            self.max_gap = max(self.max_gap, now - last)
            last = now

    def __enter__(self) -> "Ticker":
        self._task = asyncio.create_task(self._run())
        return self

    def __exit__(self, *exc: object) -> None:
        assert self._task is not None
        self._task.cancel()


def transport_for(origin: str, **options: object) -> WebSocketStreamTransport:
    clock = ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5_000_000_000)
    return WebSocketStreamTransport(settings_for(origin, **options), clock)


def describe(exc: BaseException) -> str:
    if isinstance(exc, StreamFault):
        return (
            f"StreamFault {exc.phase.value}/{exc.fault_class.value}/{exc.reason.value} "
            f"close={exc.close_code} http={exc.http_status} retry_after={exc.retry_after_s}"
        )
    return f"{type(exc).__name__}: {str(exc)[:80]}"


async def connect_scenario(name: str, handler, guard_s: float = 15.0, **options: object) -> str:  # type: ignore[no-untyped-def]
    server = RawServer(handler)
    await server.start()
    transport = transport_for(server.origin, **options)
    start = time.perf_counter()
    with Ticker() as ticker:
        try:
            async with asyncio.timeout(guard_s):
                session = await transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), DEADLINES)
            outcome = "CONNECTED"
            session.abort()
        except BaseException as exc:  # noqa: BLE001
            outcome = describe(exc)
    took = time.perf_counter() - start
    await asyncio.sleep(0.2)
    ended = server.ended
    await transport.aclose()
    await server.stop()
    return f"[{name}] {outcome} after {took:.2f}s stall={ticker.max_gap * 1000:.0f}ms server_saw_end={ended}/{server.connections}"


async def slow_loris(reader, writer, request):  # type: ignore[no-untyped-def]
    for byte in upgrade_answer(request):
        writer.write(bytes([byte]))
        await asyncio.sleep(0.1)
    await read_until_eof(reader, 30)


async def never_answer(reader, writer, request):  # type: ignore[no-untyped-def]
    await read_until_eof(reader, 30)


async def endless_headers(reader, writer, request):  # type: ignore[no-untyped-def]
    writer.write(b"HTTP/1.1 101 Switching Protocols\r\n")
    for i in range(100_000):
        writer.write(b"X-Pad-%d: %s\r\n" % (i, b"a" * 50))
        if i % 100 == 0:
            await asyncio.sleep(0.001)
            if writer.is_closing():
                return
    await read_until_eof(reader, 30)


def refusal_with_body(status: int, body_bytes: int):  # type: ignore[no-untyped-def]
    async def handler(reader, writer, request):  # type: ignore[no-untyped-def]
        writer.write(
            b"HTTP/1.1 %d Refused\r\nRetry-After: 120\r\nContent-Length: %d\r\n\r\n"
            % (status, body_bytes)
        )
        chunk = b"x" * 65536
        sent = 0
        while sent < body_bytes:
            writer.write(chunk[: body_bytes - sent])
            sent += min(len(chunk), body_bytes - sent)
            await writer.drain()
        await read_until_eof(reader, 30)

    return handler


async def refusal_no_length(reader, writer, request):  # type: ignore[no-untyped-def]
    writer.write(b"HTTP/1.1 429 Too Many\r\nRetry-After: 120\r\n\r\nslow body")
    await read_until_eof(reader, 30)


async def frame_scenario(name: str, frames_after_upgrade, guard_s: float = 25.0, *, measure: bool = False, reads: int = 1, **options: object) -> str:  # type: ignore[no-untyped-def]
    """Upgrade, then call ``frames_after_upgrade(writer)``, then receive ``reads`` times."""
    extra = options.pop("_extra", b"")

    async def handler(reader, writer, request):  # type: ignore[no-untyped-def]
        writer.write(upgrade_answer(request, extra=extra))  # type: ignore[arg-type]
        await writer.drain()
        await frames_after_upgrade(writer)
        server_state["saw_eof"] = await read_until_eof(reader, guard_s + 5)

    server_state: dict[str, object] = {}
    server = RawServer(handler)
    await server.start()
    transport = transport_for(server.origin, **options)
    session = await transport.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), DEADLINES)
    if measure:
        tracemalloc.start()
    start = time.perf_counter()
    results = []
    with Ticker() as ticker:
        for _ in range(reads):
            try:
                async with asyncio.timeout(guard_s):
                    frame = await session.receive()
                results.append(f"frame {len(frame.text)}B")
            except TimeoutError:
                results.append(f"NO END within {guard_s:.0f}s (ended={session.ended} state={session._connection.protocol.state.name} parser_exc={session._connection.protocol.parser_exc!r})")
                break
            except BaseException as exc:  # noqa: BLE001
                results.append(describe(exc))
                break
    took = time.perf_counter() - start
    peak = ""
    if measure:
        _, top = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peak = f" peak={top / 2**20:.1f}MiB"
    session.abort()
    await transport.aclose()
    await asyncio.sleep(0.1)
    await server.stop()
    return f"[{name}] {results[-1] if results else '-'} ({len(results)} reads) after {took:.2f}s stall={ticker.max_gap * 1000:.0f}ms{peak}"


def writes(*blobs: bytes, then_sleep: float = 0.0):  # type: ignore[no-untyped-def]
    async def go(writer):  # type: ignore[no-untyped-def]
        for blob in blobs:
            writer.write(blob)
            await writer.drain()
        if then_sleep:
            await asyncio.sleep(then_sleep)

    return go


def fragments(count: int, size: int = 1):  # type: ignore[no-untyped-def]
    async def go(writer):  # type: ignore[no-untyped-def]
        writer.write(raw_frame(OP_TEXT, b"a" * size, fin=False))
        batch = []
        for i in range(count):
            batch.append(raw_frame(OP_CONT, b"a" * size, fin=False))
            if len(batch) >= 4096:
                writer.write(b"".join(batch))
                batch.clear()
                await writer.drain()
        writer.write(b"".join(batch))
        writer.write(raw_frame(OP_CONT, b"a", fin=True))
        await writer.drain()

    return go


def pings(count: int, size: int):  # type: ignore[no-untyped-def]
    async def go(writer):  # type: ignore[no-untyped-def]
        writer.write(b"".join(raw_frame(OP_PING, b"p" * size) for _ in range(count)))
        writer.write(raw_frame(OP_TEXT, b'{"after":"pings"}'))
        await writer.drain()

    return go


def deflate_message(payload: bytes) -> bytes:
    compressor = zlib.compressobj(wbits=-15)
    data = compressor.compress(payload) + compressor.flush(zlib.Z_SYNC_FLUSH)
    return data[:-4]


async def main_async(which: str) -> None:
    if which in ("all", "upgrade"):
        print(await connect_scenario("4a slow loris on the 101 answer, 1 byte/100 ms, connect_ms=2000", slow_loris))
        print(await connect_scenario("4b upgrade never answered, connect_ms=2000", never_answer))
        print(await connect_scenario("4c endless response headers", endless_headers))
        print(await connect_scenario("4d 429 Retry-After 120 with a 2 MB body", refusal_with_body(429, 2 * 2**20)))
        print(await connect_scenario("4d' 418 Retry-After 120 with a 1.1 MB body", refusal_with_body(418, 1_100_000)))
        print(await connect_scenario("4d'' 429 Retry-After 120 with a 900 KB body", refusal_with_body(429, 900_000)))
        print(await connect_scenario("4e 429 without Content-Length, body never ends", refusal_no_length))
    if which in ("all", "frames"):
        print(await frame_scenario("5a length 2^63-1 announced, peer silent", writes(bytes([0x81, 127]) + (2**63 - 1).to_bytes(8, "big")), guard_s=20))
        print(await frame_scenario("5b length cap+1 announced, peer silent", writes(bytes([0x81, 127]) + (2**20 + 1).to_bytes(8, "big")), guard_s=20))
        print(await frame_scenario("5c RSV2 bit set, peer silent", writes(raw_frame(OP_TEXT, b"x", rsv=2)), guard_s=20))
        print(await frame_scenario("5d Close 1000 then TCP kept open", writes(raw_frame(OP_CLOSE, (1000).to_bytes(2, "big"))), guard_s=20))
        print(await frame_scenario("5e invalid UTF-8, peer silent", writes(raw_frame(OP_TEXT, b"\xff\xfe")), guard_s=20))
    if which in ("all", "bombs"):
        bomb = deflate_message(b"\x00" * 10 * 2**20)
        print(await frame_scenario("6a deflate bomb 10 MB zeros in one message", writes(raw_frame(OP_TEXT, bomb, rsv=4)), measure=True, _extra=b"Sec-WebSocket-Extensions: permessage-deflate; server_no_context_takeover; client_max_window_bits=15\r\n"))
        just_under = deflate_message(b"0" * (2**20 - 16))
        print(await frame_scenario("6b deflate message just under the cap (1 MiB - 16) x 1", writes(raw_frame(OP_TEXT, just_under, rsv=4)), measure=True, _extra=b"Sec-WebSocket-Extensions: permessage-deflate; server_no_context_takeover; client_max_window_bits=15\r\n"))
    if which in ("all", "fragments"):
        for count in (100_000, 500_000, 1_048_575):
            print(await frame_scenario(f"7 {count} one-byte continuation frames (cap 1 MiB)", fragments(count), measure=True, guard_s=60))
        print(await frame_scenario("7b 1,048,577 one-byte fragments (cap+1)", fragments(2**20 + 1), measure=True, guard_s=60))
    if which in ("all", "pings"):
        print(await frame_scenario("8a 1000 empty pings then text", pings(1000, 0)))
        print(await frame_scenario("8b 1000 pings of 125 bytes then text", pings(1000, 125)))
        print(await frame_scenario("8c 100000 empty pings then text", pings(100_000, 0)))


def main() -> int:
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    selector = "--selector" in sys.argv
    run(main_async(which), selector=selector)
    print("warnings:", drain_warnings()[:5])
    return 0


if __name__ == "__main__":
    sys.exit(main())
