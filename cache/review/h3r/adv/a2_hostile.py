"""H3-A2: hostile servers against the REAL WebSocketStreamTransport (loopback only).

Each scenario prints what happened: fault, elapsed time, whether the server saw the client end,
loop stall (a 5 ms ticker), and memory (tracemalloc) where it matters.
"""

import asyncio
import base64
import gc
import hashlib
import pathlib
import sys
import time
import tracemalloc
import warnings
import zlib

_WORK = pathlib.Path(__file__).resolve().parents[1] / "work"
sys.path[:0] = [str(_WORK / "src"), str(_WORK)]

from tests.contract.stream.loopback_kit import loopback, settings_for, subscribe  # noqa: E402
from tests.contract.stream.scripted_server import (  # noqa: E402
    OP_CLOSE,
    OP_CONT,
    OP_PING,
    OP_PONG,
    OP_TEXT,
    WS_GUID,
    ScriptedWsServer,
    raw_frame,
)
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport  # noqa: E402
from trader_domain.clock import ManualClock, SystemClock  # noqa: E402
from trader_domain.stream_seam import (  # noqa: E402
    StreamClosedError,
    StreamDeadlines,
    StreamFault,
    StreamRefusedError,
    StreamRoute,
    StreamTarget,
)

LOOP = "127.0.0.1"
WAIT_S = 90
ONLY = set(sys.argv[1:])


class Ticker:
    """Measures the worst loop stall with a 5 ms ticker."""

    def __init__(self) -> None:
        self.worst = 0.0
        self._task: asyncio.Task | None = None

    async def _run(self) -> None:
        last = time.perf_counter()
        while True:
            await asyncio.sleep(0.005)
            now = time.perf_counter()
            self.worst = max(self.worst, now - last)
            last = now

    def __enter__(self) -> "Ticker":
        self._task = asyncio.ensure_future(self._run())
        return self

    def __exit__(self, *exc: object) -> None:
        assert self._task is not None
        self._task.cancel()


class RawServer:
    """An asyncio stream server; ``handler(reader, writer, upgrade)`` drives one connection."""

    def __init__(self, handler) -> None:  # type: ignore[no-untyped-def]
        self.handler = handler
        self.ended = asyncio.Event()
        self.accepted = 0
        self.ended_count = 0
        self.port = 0
        self._server: asyncio.base_events.Server | None = None

    @property
    def origin(self) -> str:
        return f"ws://{LOOP}:{self.port}"

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, LOOP, 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        assert self._server is not None
        self._server.close()
        self._server.close_clients()
        async with asyncio.timeout(5):
            await self._server.wait_closed()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.accepted += 1
        try:
            request = await reader.readuntil(b"\r\n\r\n")
            key = next(
                line.split(b":", 1)[1].strip()
                for line in request.split(b"\r\n")
                if line.lower().startswith(b"sec-websocket-key")
            )
            accept = base64.b64encode(hashlib.sha1(key + WS_GUID).digest())
            upgrade = (
                b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                b"Sec-WebSocket-Accept: " + accept + b"\r\n\r\n"
            )
            await self.handler(reader, writer, upgrade, request)
            # drain until the client ends the TCP connection
            while await reader.read(65536):
                pass
        except (ConnectionError, asyncio.IncompleteReadError, OSError):
            pass
        finally:
            self.ended_count += 1
            self.ended.set()
            writer.close()


async def connect_to(origin: str, deadlines: StreamDeadlines, **options: object):  # type: ignore[no-untyped-def]
    transport = WebSocketStreamTransport(
        settings_for(origin, **options), ManualClock(1_000_000, start_monotonic_ns=1)
    )
    return transport, transport.connect(StreamTarget(origin, StreamRoute.PUBLIC), deadlines)


async def until(cond, within: float) -> bool:  # type: ignore[no-untyped-def]
    end = time.perf_counter() + within
    while time.perf_counter() < end:
        if cond():
            return True
        await asyncio.sleep(0.01)
    return cond()


# ----------------------------------------------------------------------------------------------
# 1. slow loris on the upgrade
# ----------------------------------------------------------------------------------------------


async def slow_loris_status_line() -> None:
    async def handler(reader, writer, upgrade, request):  # type: ignore[no-untyped-def]
        for byte in upgrade[:-2]:  # never the final CRLF
            writer.write(bytes([byte]))
            await writer.drain()
            await asyncio.sleep(0.1)

    server = RawServer(handler)
    await server.start()
    transport, coro = await connect_to(server.origin, StreamDeadlines(connect_ms=2000, close_ms=500))
    t0 = time.perf_counter()
    try:
        await coro
        outcome = "session!"
    except StreamFault as fault:
        outcome = f"{fault.reason.value} phase={fault.phase.value}"
    elapsed = time.perf_counter() - t0
    ended = await until(lambda: server.ended_count >= 1, 2.0)
    print(f"[1a slow loris 1 byte/100ms] outcome={outcome} after {elapsed:.2f}s server_saw_end={ended}")
    await transport.aclose()
    await server.stop()


async def slow_loris_endless_headers() -> None:
    async def handler(reader, writer, upgrade, request):  # type: ignore[no-untyped-def]
        writer.write(upgrade[:-2])
        for n in range(100_000):
            writer.write(f"X-H{n}: v\r\n".encode())
            await writer.drain()
            await asyncio.sleep(0.01)

    server = RawServer(handler)
    await server.start()
    transport, coro = await connect_to(server.origin, StreamDeadlines(connect_ms=5000, close_ms=500))
    t0 = time.perf_counter()
    try:
        await coro
        outcome = "session!"
    except StreamFault as fault:
        outcome = f"{fault.reason.value} phase={fault.phase.value}"
    elapsed = time.perf_counter() - t0
    ended = await until(lambda: server.ended_count >= 1, 2.0)
    print(f"[1b endless headers] outcome={outcome} after {elapsed:.2f}s server_saw_end={ended}")
    await transport.aclose()
    await server.stop()


async def tls_never_answers() -> None:
    accepted = asyncio.Event()
    ended = asyncio.Event()

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        accepted.set()
        try:
            while await reader.read(65536):
                pass
        finally:
            ended.set()
            writer.close()

    server = await asyncio.start_server(handle, LOOP, 0)
    port = server.sockets[0].getsockname()[1]
    origin = f"wss://{LOOP}:{port}"
    transport = WebSocketStreamTransport(
        settings_for(origin, allow_plaintext_loopback=False), ManualClock(1, start_monotonic_ns=1)
    )
    t0 = time.perf_counter()
    try:
        await transport.connect(
            StreamTarget(origin, StreamRoute.PUBLIC), StreamDeadlines(connect_ms=1500, close_ms=500)
        )
        outcome = "session!"
    except (StreamFault, StreamRefusedError) as fault:
        outcome = f"{type(fault).__name__} {getattr(fault, 'reason', getattr(fault, 'rule', ''))}"
    elapsed = time.perf_counter() - t0
    saw_end = await until(ended.is_set, 2.0)
    print(f"[1c TLS server never answers] outcome={outcome} after {elapsed:.2f}s server_saw_end={saw_end}")
    await transport.aclose()
    server.close()
    server.close_clients()
    await server.wait_closed()


async def huge_refusal_body() -> None:
    async def handler(reader, writer, upgrade, request):  # type: ignore[no-untyped-def]
        writer.write(
            b"HTTP/1.1 429 Too Many Requests\r\nRetry-After: 30\r\nContent-Length: 2000000\r\n\r\n"
            + b"x" * 2_000_000
        )
        await writer.drain()

    server = RawServer(handler)
    await server.start()
    transport, coro = await connect_to(server.origin, StreamDeadlines(connect_ms=5000, close_ms=500))
    try:
        await coro
        outcome = "session!"
    except StreamFault as fault:
        outcome = (f"{fault.reason.value} class={fault.fault_class.value} http={fault.http_status} "
                   f"retry_after={fault.retry_after_s}")
    print(f"[1d 429 with a 2 MB body] outcome={outcome}")
    await transport.aclose()
    await server.stop()


# ----------------------------------------------------------------------------------------------
# 2. giant frames, fragments, compressed bombs
# ----------------------------------------------------------------------------------------------


async def raw_after_upgrade(payload: bytes, label: str, cap: int | None = None) -> None:
    async def handler(reader, writer, upgrade, request):  # type: ignore[no-untyped-def]
        writer.write(upgrade)
        writer.write(payload)
        await writer.drain()

    server = RawServer(handler)
    await server.start()
    options = {} if cap is None else {"max_frame_bytes": cap}
    transport, coro = await connect_to(server.origin, StreamDeadlines(connect_ms=5000, close_ms=500), **options)
    session = await coro
    tracemalloc.start()
    t0 = time.perf_counter()
    with Ticker() as ticker:
        try:
            async with asyncio.timeout(WAIT_S):
                while True:
                    await session.receive()
        except StreamFault as fault:
            outcome = f"{fault.reason.value} close={fault.close_code}"
        except TimeoutError:
            outcome = f"no fault in {WAIT_S} s; session.ended={session.ended} state={session._connection.protocol.state.name} parser_exc={session._connection.protocol.parser_exc!r}"
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    ended = await until(lambda: server.ended_count >= 1, 2.0)
    print(f"[{label}] outcome={outcome} after {time.perf_counter() - t0:.2f}s "
          f"peak={peak / 2**20:.1f}MiB stall={ticker.worst * 1000:.0f}ms server_saw_end={ended}")
    await transport.aclose()
    await server.stop()


async def compressed_server(sender, label: str, stalled: bool = False) -> None:  # type: ignore[no-untyped-def]
    server = ScriptedWsServer(compression=True, max_size=None)
    async with loopback(server) as kit:
        session = await kit.connect()
        tracemalloc.start()
        t0 = time.perf_counter()
        send_task = asyncio.ensure_future(sender(server.latest))
        outcome = ""
        with Ticker() as ticker:
            if stalled:
                await asyncio.sleep(3.0)
                current, peak = tracemalloc.get_traced_memory()
                queued = len(session._connection.recv_messages.frames)
                outcome = f"stalled consumer: queued frames={queued}"
            else:
                try:
                    async with asyncio.timeout(20):
                        n = 0
                        while True:
                            await session.receive()
                            n += 1
                except StreamFault as fault:
                    outcome = f"{fault.reason.value} close={fault.close_code} after {n} frames"
                except TimeoutError:
                    outcome = f"no fault in 20 s ({n} frames)"
                current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        send_task.cancel()
        await asyncio.gather(send_task, return_exceptions=True)
        print(f"[{label}] {outcome} t={time.perf_counter() - t0:.2f}s peak={peak / 2**20:.1f}MiB "
              f"current={current / 2**20:.1f}MiB stall={ticker.worst * 1000:.0f}ms")
        session.abort()


async def fragmented_bomb(peer) -> None:  # type: ignore[no-untyped-def]
    async def fragments():  # type: ignore[no-untyped-def]
        for _ in range(200):
            yield "0" * 100_000

    await peer.connection.send(fragments())


async def many_large_messages(peer) -> None:  # type: ignore[no-untyped-def]
    for _ in range(300):
        await peer.connection.send("0" * (1024 * 1024 - 64))


async def many_large_messages_fast(peer) -> None:  # type: ignore[no-untyped-def]
    for _ in range(2000):
        await peer.connection.send("0" * (1024 * 1024 - 64))


# ----------------------------------------------------------------------------------------------
# 3. pings
# ----------------------------------------------------------------------------------------------


async def ping_burst(count: int, payload: bytes, label: str) -> None:
    server = ScriptedWsServer()
    async with loopback(server) as kit:
        session = await kit.connect()
        peer = server.latest
        with Ticker() as ticker:
            t0 = time.perf_counter()
            data = b"".join(raw_frame(OP_PING, payload) for _ in range(count))
            peer.write_raw(data)
            peer.write_raw(raw_frame(OP_TEXT, b'{"after":"pings"}'))
            async with asyncio.timeout(10):
                frame = await session.receive()
            elapsed = time.perf_counter() - t0
        print(f"[{label}] text after pings: {frame.text!r} in {elapsed * 1000:.0f}ms "
              f"stall={ticker.worst * 1000:.0f}ms ended={session.ended}")
        await session.close()


async def pong_flood(count: int) -> None:
    server = ScriptedWsServer()
    async with loopback(server) as kit:
        session = await kit.connect()
        peer = server.latest
        with Ticker() as ticker:
            peer.write_raw(b"".join(raw_frame(OP_PONG, b"x" * 125) for _ in range(count)))
            peer.write_raw(raw_frame(OP_TEXT, b'{"after":"pongs"}'))
            async with asyncio.timeout(10):
                frame = await session.receive()
        print(f"[3c {count} unsolicited pongs] {frame.text!r} stall={ticker.worst * 1000:.0f}ms")
        await session.close()


# ----------------------------------------------------------------------------------------------
# 4. close storms
# ----------------------------------------------------------------------------------------------


async def close_then_keep_tcp(close_ms: int) -> None:
    async def handler(reader, writer, upgrade, request):  # type: ignore[no-untyped-def]
        writer.write(upgrade)
        writer.write(raw_frame(OP_CLOSE, (1001).to_bytes(2, "big") + b"going away"))
        await writer.drain()
        await asyncio.sleep(30)  # keep TCP open, read nothing

    server = RawServer(handler)
    await server.start()
    transport, coro = await connect_to(server.origin, StreamDeadlines(connect_ms=5000, close_ms=close_ms))
    session = await coro
    t0 = time.perf_counter()
    try:
        async with asyncio.timeout(40):
            await session.receive()
        outcome = "frame?"
    except StreamFault as fault:
        outcome = f"{fault.reason.value} close={fault.close_code}"
    except TimeoutError:
        outcome = "no end in 40 s"
    print(f"[4a Close then TCP kept open, close_ms={close_ms}] receive -> {outcome} "
          f"after {time.perf_counter() - t0:.2f}s")
    await transport.aclose()
    await server.stop()


async def double_close_and_data_after_close() -> None:
    async def handler(reader, writer, upgrade, request):  # type: ignore[no-untyped-def]
        writer.write(upgrade)
        writer.write(raw_frame(OP_TEXT, b'{"a":1}'))
        writer.write(raw_frame(OP_CLOSE, (1000).to_bytes(2, "big")))
        writer.write(raw_frame(OP_TEXT, b'{"after":"close"}'))
        writer.write(raw_frame(OP_CLOSE, (1011).to_bytes(2, "big")))
        await writer.drain()
        writer.close()

    server = RawServer(handler)
    await server.start()
    transport, coro = await connect_to(server.origin, StreamDeadlines(connect_ms=5000, close_ms=500))
    session = await coro
    seen = []
    try:
        async with asyncio.timeout(10):
            while True:
                seen.append((await session.receive()).text)
    except StreamFault as fault:
        seen.append(f"fault {fault.reason.value} close={fault.close_code}")
    print(f"[4b close, data, close] {seen}")
    await transport.aclose()
    await server.stop()


async def bad_close_codes() -> None:
    for code_bytes, label in (
        ((1005).to_bytes(2, "big"), "1005 on the wire"),
        ((999).to_bytes(2, "big"), "999"),
        ((5000).to_bytes(2, "big"), "5000"),
        (b"\x03", "1-byte payload"),
        ((1000).to_bytes(2, "big") + b"\xff\xfe", "invalid utf-8 reason"),
        ((4000).to_bytes(2, "big") + "x\u0000\u001b[31mâ€®".encode(), "control chars reason"),
    ):

        async def handler(reader, writer, upgrade, request, payload=code_bytes):  # type: ignore[no-untyped-def]
            writer.write(upgrade)
            writer.write(raw_frame(OP_CLOSE, payload))
            await writer.drain()
            writer.close()

        server = RawServer(handler)
        await server.start()
        transport, coro = await connect_to(server.origin, StreamDeadlines(connect_ms=5000, close_ms=500))
        session = await coro
        try:
            async with asyncio.timeout(10):
                await session.receive()
            outcome = "frame?"
        except StreamFault as fault:
            outcome = f"{fault.reason.value} close={fault.close_code} detail={fault.detail!r}"
        print(f"[4c close {label}] {outcome}")
        await transport.aclose()
        await server.stop()


async def storm_of_sessions() -> None:
    server = ScriptedWsServer()
    async with loopback(server) as kit:
        before = len(kit.transport._sessions)
        for _round in range(30):
            sessions = [await kit.connect() for _ in range(8)]
            try:
                await kit.connect()
                over = "ninth connect allowed!"
            except StreamRefusedError as refused:
                over = refused.rule
            for peer in list(server.peers)[-8:]:
                await peer.close(1013)
            for session in sessions:
                try:
                    async with asyncio.timeout(5):
                        await session.receive()
                except StreamFault:
                    pass
        await asyncio.sleep(0.2)
        print(f"[4d 30 rounds of 8 sessions closed by the server] tracked={len(kit.transport._sessions)} "
              f"(before {before}) live={kit.transport.live_session_count} ninth={over} "
              f"server_open={server.open_connections}")


def _bomb() -> bytes:
    deflated = zlib.compressobj(9, zlib.DEFLATED, -15)
    bomb = deflated.compress(b"0" * (50 * 2**20)) + deflated.flush(zlib.Z_SYNC_FLUSH)
    return raw_frame(OP_TEXT, bomb[:-4], rsv=4)


SCENARIOS = {
    "1a": slow_loris_status_line,
    "1b": slow_loris_endless_headers,
    "1c": tls_never_answers,
    "1d": huge_refusal_body,
    "2a": lambda: raw_after_upgrade(raw_frame(OP_TEXT, b"", length_override=2**64 - 1), "2a length 2^64-1"),
    "2a2": lambda: raw_after_upgrade(raw_frame(OP_TEXT, b"", length_override=2**20 + 1), "2a2 length cap+1, peer silent"),
    "2b": lambda: raw_after_upgrade(
        raw_frame(OP_TEXT, b"x", fin=False)
        + b"".join(raw_frame(OP_CONT, b"x", fin=False) for _ in range(1_100_000)),
        "2b 1-byte fragments past the 1 MiB cap",
    ),
    "2c": lambda: raw_after_upgrade(
        raw_frame(OP_TEXT, b"x", fin=False) + b"".join(raw_frame(OP_PING, b"p") for _ in range(50_000))
        + raw_frame(OP_CONT, b"y", fin=True),
        "2c pings interleaved inside a fragmented message",
    ),
    "2d": lambda: raw_after_upgrade(_bomb(), "2d RSV1 frame without deflate negotiated"),
    "2e": lambda: compressed_server(fragmented_bomb, "2e compressed message in 200 fragments of 100 KB (20 MB)"),
    "2f": lambda: compressed_server(many_large_messages, "2f 300 x 1 MiB compressed messages, stalled consumer", stalled=True),
    "3a": lambda: ping_burst(1000, b"", "3a 1000 empty pings"),
    "3b": lambda: ping_burst(1000, b"p" * 125, "3b 1000 pings of 125 bytes"),
    "3b2": lambda: ping_burst(20000, b"p" * 125, "3b' 20000 pings of 125 bytes"),
    "3c": lambda: pong_flood(1000),
    "4a": lambda: close_then_keep_tcp(500),
    "4a2": lambda: close_then_keep_tcp(2000),
    "4b": double_close_and_data_after_close,
    "4c": bad_close_codes,
    "4d": storm_of_sessions,
}


async def main() -> None:
    for name, scenario in SCENARIOS.items():
        if ONLY and name not in ONLY:
            continue
        try:
            await scenario()
        except BaseException as exc:  # noqa: BLE001
            print(f"[{name}] SCRIPT/SEAM ERROR {type(exc).__module__}.{type(exc).__name__}: {exc}")
        gc.collect()


if __name__ == "__main__":
    warnings.simplefilter("default")
    asyncio.run(main())
    gc.collect()
    print("done")

