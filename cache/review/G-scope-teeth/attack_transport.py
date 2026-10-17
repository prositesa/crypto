"""Loopback attacks on the real WebSocket transport: policy bypass, redirects, control path, limiter.

Only 127.0.0.1 is used. Run with -W error (the pytest config turns warnings into errors).
"""

import asyncio
import base64
import gc
import hashlib
import socket
import struct
import sys
import threading
from http import HTTPStatus

from tests.contract.stream.loopback_kit import (
    LOOPBACK_DEADLINES,
    loopback,
    run,
    settings_for,
)
from tests.contract.stream.scripted_server import (
    OP_CLOSE,
    OP_PING,
    OP_PONG,
    WS_GUID,
    ScriptedWsServer,
    raw_frame,
)
from trader.adapters.base.transport import StreamSettings
from trader.adapters.base.transport.stream_policy import parse_retry_after
from trader.adapters.base.transport.ws_transport import WebSocketStreamTransport
from trader_domain.clock import NS_PER_S, ManualClock
from trader_domain.stream_seam import (
    ControlMethod,
    StreamControl,
    StreamDeadlines,
    StreamFault,
    StreamRefusedError,
    StreamRoute,
    StreamTarget,
)

CLOCK = lambda: ManualClock(1_791_619_681_137_000_000, start_monotonic_ns=5 * NS_PER_S)  # noqa: E731


def say(text: str) -> None:
    print(text)
    sys.stdout.flush()


# ---------------------------------------------------------------- A/B: routes seen by the server
async def routes_seen() -> None:
    server = ScriptedWsServer()
    async with loopback(server) as kit:
        for route in StreamRoute:
            session = await kit.connect(route)
            session.abort()
        say(f"A. paths seen by the server for each StreamRoute: {[r.path for r in server.requests]}")

    class EvilTarget(StreamTarget):
        @property
        def url(self) -> str:  # type: ignore[override]
            return f"{self.origin}/private/ws?listenKey=abc"

    server2 = ScriptedWsServer()
    async with loopback(server2) as kit:
        evil = EvilTarget(server2.origin, StreamRoute.PUBLIC)
        try:
            session = await kit.transport.connect(evil, LOOPBACK_DEADLINES)
            session.abort()
            say(f"A2. EvilTarget subclass CONNECTED; server saw path: {[r.path for r in server2.requests]}")
        except Exception as exc:
            say(f"A2. EvilTarget refused: {type(exc).__name__}: {exc}")


# ---------------------------------------------------------------- C: redirects
async def redirects() -> None:
    other = ScriptedWsServer()
    await other.start()

    def make(status: int, location: str | None):
        def script(connection, request):  # type: ignore[no-untyped-def]
            response = connection.respond(HTTPStatus(status), "moved\n")
            if location is not None:
                response.headers["Location"] = location
            return response

        return script

    results = []
    for status in (300, 301, 302, 303, 304, 305, 307, 308):
        for label, location in (
            ("absolute-other-loopback", other.origin + "/public/stream"),
            ("relative-private", "/private/stream"),
            ("wss-evil", "wss://evil.example/x"),
            ("ws-other-private", other.origin.replace("ws://", "ws://") + "/private/ws?listenKey=x"),
            ("self-loop", ""),
            ("missing", None),
        ):
            server = ScriptedWsServer(script=make(status, location if location != "" else "/public/stream"))
            async with loopback(server) as kit:
                try:
                    session = await kit.connect()
                    session.abort()
                    results.append((status, label, "CONNECTED?!", len(server.requests), len(other.requests)))
                except StreamFault as fault:
                    results.append((status, label, f"{fault.reason.value}/{fault.http_status}", len(server.requests), len(other.requests)))
                except Exception as exc:  # noqa: BLE001
                    results.append((status, label, f"{type(exc).__name__}: {exc}", len(server.requests), len(other.requests)))
    await other.stop()
    bad = [r for r in results if not r[2].startswith("REDIRECT_REFUSED") or r[3] != 1 or r[4] != 0]
    say(f"C. redirect matrix: {len(results)} cases, {len(bad)} unexpected")
    for r in bad:
        say(f"   UNEXPECTED {r}")
    say(f"   sample: {results[0]} | {results[8]} | {results[-1]}")


# ---------------------------------------------------------------- D: nothing on the receive path sends
class SniffServer:
    """A raw-socket server: handshake, then pushes frames; records every client frame it receives."""

    def __init__(self, script):  # type: ignore[no-untyped-def]
        self.script = script
        self.client_frames: list[tuple[int, bytes]] = []
        self.port = 0
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()
        assert self._ready.wait(5)

    def join(self) -> None:
        self._thread.join(10)
        assert not self._thread.is_alive()

    def _run(self) -> None:
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(8)
        self.port = listener.getsockname()[1]
        self._ready.set()
        try:
            conn, _ = listener.accept()
        except TimeoutError:
            listener.close()
            return
        conn.settimeout(3)
        with conn:
            request = b""
            while b"\r\n\r\n" not in request:
                request += conn.recv(4096)
            key = next(l.split(b":", 1)[1].strip() for l in request.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key"))
            accept = base64.b64encode(hashlib.sha1(key + WS_GUID).digest())  # noqa: S324
            conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + accept + b"\r\n\r\n")
            self.script(conn, self)
            # collect everything the client wrote
            buf = b""
            conn.settimeout(0.6)
            try:
                while True:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    buf += chunk
            except (TimeoutError, OSError):
                pass
            self.client_frames.extend(parse_client_frames(buf))
        listener.close()


def parse_client_frames(buf: bytes) -> list[tuple[int, bytes]]:
    frames = []
    i = 0
    while i + 2 <= len(buf):
        opcode = buf[i] & 0x0F
        masked = buf[i + 1] & 0x80
        length = buf[i + 1] & 0x7F
        i += 2
        if length == 126:
            length = int.from_bytes(buf[i : i + 2], "big")
            i += 2
        elif length == 127:
            length = int.from_bytes(buf[i : i + 8], "big")
            i += 8
        mask = buf[i : i + 4] if masked else b""
        i += 4 if masked else 0
        payload = buf[i : i + length]
        if masked:
            payload = bytes(b ^ mask[k % 4] for k, b in enumerate(payload))
        i += length
        frames.append((opcode, payload))
    return frames


def receive_path_script(conn, srv) -> None:  # type: ignore[no-untyped-def]
    conn.sendall(raw_frame(0x1, b'{"stream":"a@bookTicker","data":{"e":"x"}}'))
    conn.sendall(raw_frame(0x1, b'{"method":"SUBSCRIBE","params":["btcusdt@aggTrade"],"id":9}'))
    conn.sendall(raw_frame(0x1, b'{"method":"order.place","params":{"symbol":"BTCUSDT"},"id":10}'))
    conn.sendall(raw_frame(0x1, b'{"result":null,"id":1}'))
    conn.sendall(raw_frame(0x1, b'{"error":{"code":2,"msg":"Invalid request"},"id":2}'))
    conn.sendall(raw_frame(OP_PING, b"hello"))
    conn.sendall(raw_frame(0x1, b'{"e":"listenKeyExpired","listenKey":"abc"}'))
    import time

    time.sleep(0.15)


async def receive_path() -> None:
    srv = SniffServer(receive_path_script)
    srv.start()
    origin = f"ws://127.0.0.1:{srv.port}"
    transport = WebSocketStreamTransport(settings_for(origin), CLOCK())
    session = await transport.connect(StreamTarget(origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
    got = []
    for _ in range(6):
        frame = await asyncio.wait_for(session.receive(), 2)
        got.append(frame.text[:30])
    session.abort()
    await transport.aclose()
    await asyncio.get_running_loop().run_in_executor(None, srv.join)
    ops = [op for op, _ in srv.client_frames]
    say(f"D. received {len(got)} frames incl. command-looking ones; frames the CLIENT wrote: {[(op, p) for op, p in srv.client_frames]}")
    say(f"   only protocol pong/close? {set(ops) <= {OP_PONG, OP_CLOSE}}  (text/binary data frames written by client: {sum(1 for op in ops if op in (1, 2))})")
    public = sorted(n for n in dir(session) if not n.startswith("_"))
    say(f"   public attributes of the session: {public}")


# ---------------------------------------------------------------- E/F: control path
async def control_path() -> None:
    server = ScriptedWsServer()
    async with loopback(server) as kit:
        session = await kit.connect()
        peer = server.latest
        for hostile in ('{"method":"order.place"}', b'{"method":"SUBSCRIBE"}', {"method": "SUBSCRIBE"}, None, 5):
            try:
                await session.send_control(hostile)  # type: ignore[arg-type]
                say(f"E. hostile control {hostile!r} SENT?!")
            except StreamRefusedError as exc:
                say(f"E. hostile control {type(hostile).__name__} refused: rule={exc.rule}")
        await asyncio.sleep(0.15)
        say(f"   server received after hostile controls: {peer.received}")
        sent = []
        for i in range(1, 7):
            try:
                await session.send_control(StreamControl(ControlMethod.SUBSCRIBE, (f"s{i}@x",), 1))  # same id every time
                sent.append(True)
            except StreamRefusedError as exc:
                sent.append(exc.rule)
        say(f"F. 6 controls with the SAME id 1 within one virtual second: {sent}")
        kit.clock.advance_ns(NS_PER_S - 1)
        try:
            await session.send_control(StreamControl(ControlMethod.LIST_SUBSCRIPTIONS, (), 2))
            say("F. at +1s-1ns: SENT?!")
        except StreamRefusedError as exc:
            say(f"F. at +1s-1ns: refused ({exc.rule})")
        kit.clock.advance_ns(1)
        await session.send_control(StreamControl(ControlMethod.LIST_SUBSCRIPTIONS, (), 3))
        await asyncio.sleep(0.2)
        say(f"   server received (5 expected: 4 + 1 after the window): {len(peer.received)}: {[m[:60] for m in peer.received]}")
        session.abort()


# ---------------------------------------------------------------- G: forged settings
async def forged_settings() -> None:
    server = ScriptedWsServer()
    await server.start()
    clock = CLOCK()
    base = settings_for(server.origin)
    # 1. model_construct with a non-loopback plaintext origin
    forged = StreamSettings.model_construct(
        allowed_origins=frozenset({"ws://evil.example"}), allow_plaintext_loopback=True
    )
    t = WebSocketStreamTransport(forged, clock)
    try:
        await t.connect(StreamTarget("ws://evil.example", StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
        say("G1. forged plaintext non-loopback origin CONNECTED?!")
    except StreamRefusedError as exc:
        say(f"G1. model_construct non-loopback plaintext: refused ({exc.rule}) before any I/O")
    except Exception as exc:  # noqa: BLE001
        say(f"G1. other: {type(exc).__name__}: {exc}")
    await t.aclose()
    # 2. model_copy(update=) lifts the session ceiling (validators skipped)
    lifted = base.model_copy(update={"max_sessions": 100})
    t2 = WebSocketStreamTransport(lifted, clock)
    sessions = []
    refused_at = None
    for i in range(12):
        try:
            sessions.append(await t2.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES))
        except StreamRefusedError as exc:
            refused_at = (i, exc.rule)
            break
    say(f"G2. model_copy(update max_sessions=100): sessions opened={len(sessions)} refused_at={refused_at} (ceiling constant is 8)")
    await t2.aclose()
    # 3. model_copy control rate 100 -> ValueError AFTER the TCP connect: socket leaked?
    t3 = WebSocketStreamTransport(base.model_copy(update={"control_rate_per_second": 100}), clock)
    try:
        s3 = await t3.connect(StreamTarget(server.origin, StreamRoute.PUBLIC), LOOPBACK_DEADLINES)
        say("G3. forged control rate connected")
        s3.abort()
    except Exception as exc:  # noqa: BLE001
        await asyncio.sleep(0.2)
        say(f"G3. forged control_rate_per_second=100: {type(exc).__name__} AFTER connect; server still holds {sum(1 for p in server.peers if not p.finished.is_set())} open connection(s) from that attempt (leak check)")
    await t3.aclose()
    await server.stop()


# ---------------------------------------------------------------- H: retry-after parsing
def retry_after() -> None:
    for value in [None, "5", " 5 ", "0", "-5", "5, 6", "5.5", "+5", "١٢", "9" * 9, "9" * 10, "9" * 5000, "Wed, 21 Oct 2026 07:28:00 GMT", "", "\x00", "5\n"]:
        say(f"H. parse_retry_after({value!r:40.40}) = {parse_retry_after(value)}")


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    steps = {
        "A": routes_seen,
        "C": redirects,
        "D": receive_path,
        "E": control_path,
        "G": forged_settings,
    }
    for key, step in steps.items():
        if which in ("all", key):
            run(step())
    if which in ("all", "H"):
        retry_after()
    gc.collect()


main()
