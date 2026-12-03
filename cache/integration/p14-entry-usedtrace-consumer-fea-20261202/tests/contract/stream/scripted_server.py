"""Loopback servers for the stream transport contract (Phase 3, T3). Nothing here leaves 127.0.0.1.

``ScriptedWsServer`` runs inside the test's own event loop on ``websockets.asyncio.server.serve``
(port 0, ping off). It records every upgrade request and every accepted connection, receives control
messages without ever answering them (the suite counts frames), and gives the test the server side
of each connection (``ScriptedPeer``): send text, send binary, write raw bytes (malformed frames),
close with a code, end the TCP connection with a FIN without a Close frame, abort it.

``RawWsServer`` is a blocking-socket server in a thread, for what the library server cannot do: a
real TCP reset (``SO_LINGER`` 0; ``transport.abort()`` gives only a FIN, on the Linux selector loop
as on the Windows Proactor loop: 10 of 10 aborts read as PEER_EOF on 2026-10-15, and Linux sends a
reset only when unread data waits in the receive queue), a peer that completes the handshake and
then never answers a Close frame, and upgrade answers that are broken in different ways.

Rules learned the hard way (G5 of the Phase 3 plan): a handler ends when its connection ends (a
handler that sleeps hangs ``serve()`` shutdown for a minute), teardown is ``server.close()`` then
``await server.wait_closed()``, and a thread is always joined. Frame builders follow RFC 6455
section 5.2; every test text here is SYNTHETIC.
"""

import asyncio
import base64
import hashlib
import socket
import struct
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from http import HTTPStatus

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Request, Response

from tests.contract.transport.tls_material import TlsMaterial

OP_CONT, OP_TEXT, OP_BINARY, OP_CLOSE, OP_PING, OP_PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA
WS_GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
LOOPBACK = "127.0.0.1"
SERVER_CLOSE_TIMEOUT_S = 1.0
SERVER_GUARD_S = 5.0
"""A server-side wait that has not finished by now is a hang."""
RAW_SOCKET_TIMEOUT_S = 5.0
RAW_PAUSE_S = 0.1
THREAD_JOIN_S = 10.0
RSV1_BIT = 4
LINGER_RESET = struct.pack("ii", 1, 0)
"""``struct linger`` of Linux, on and 0 seconds: ``close`` then sends a reset."""

UpgradeScript = Callable[[ServerConnection, Request], Response | None]


def raw_frame(
    opcode: int,
    payload: bytes = b"",
    *,
    fin: bool = True,
    rsv: int = 0,
    length_override: int | None = None,
) -> bytes:
    """Hand-built server-to-client frame bytes (unmasked, as a correct server sends them)."""
    first = (0x80 if fin else 0) | (rsv << 4) | opcode
    length = len(payload) if length_override is None else length_override
    if length < 126:
        header = bytes([first, length])
    elif length < 65536:
        header = bytes([first, 126]) + length.to_bytes(2, "big")
    else:
        header = bytes([first, 127]) + length.to_bytes(8, "big")
    return header + payload


def refusal(status: int, **headers: str) -> UpgradeScript:
    """An upgrade script that answers every request with ``status`` (Retry_After -> Retry-After)."""

    def script(connection: ServerConnection, request: Request) -> Response | None:
        del request
        response = connection.respond(HTTPStatus(status), "refused\n")
        for name, value in headers.items():
            response.headers[name.replace("_", "-")] = value
        return response

    return script


def redirect_from(path: str, location: str) -> UpgradeScript:
    """An upgrade script that answers requests for ``path`` with a 301 to ``location``."""

    def script(connection: ServerConnection, request: Request) -> Response | None:
        if request.path != path:
            return None
        response = connection.respond(HTTPStatus.MOVED_PERMANENTLY, "moved\n")
        response.headers["Location"] = location
        return response

    return script


@dataclass(frozen=True)
class ScriptedRequest:
    """One upgrade request as the server saw it (header names in lower case)."""

    path: str
    headers: dict[str, str]


class ScriptedPeer:
    """The server side of one accepted connection."""

    def __init__(self, connection: ServerConnection, request: ScriptedRequest) -> None:
        self.connection = connection
        self.request = request
        self.received: list[str | bytes] = []
        """Messages from the client, in order (control messages: text)."""
        self.finished = asyncio.Event()
        """Set when the connection is over and the handler has ended."""
        self.end: ConnectionClosed | None = None
        self._changed = asyncio.Event()

    def record(self, message: str | bytes) -> None:
        self.received.append(message)
        self._changed.set()

    def finish(self, end: ConnectionClosed | None) -> None:
        self.end = end
        self.finished.set()
        self._changed.set()

    async def wait_received(self, count: int) -> list[str]:
        """Wait until ``count`` text messages arrived; return all of them."""
        async with asyncio.timeout(SERVER_GUARD_S):
            while len(self.received) < count:
                self._changed.clear()
                await self._changed.wait()
        return [message for message in self.received if isinstance(message, str)]

    async def send_text(self, text: str) -> None:
        await self.connection.send(text)

    async def send_binary(self, data: bytes) -> None:
        await self.connection.send(data)

    def write_raw(self, data: bytes) -> None:
        """Write bytes straight to the socket, bypassing the library (malformed frames)."""
        self.connection.transport.write(data)

    async def close(self, code: int = 1000) -> None:
        """Send Close with ``code``; return when the closing handshake is over (bounded)."""
        async with asyncio.timeout(SERVER_GUARD_S):
            await self.connection.close(code)

    def abort(self) -> None:
        """End the TCP connection at once, without a Close frame."""
        self.connection.transport.abort()

    def fin(self) -> None:
        """End the TCP connection in an orderly way (FIN), without a Close frame."""
        self.connection.transport.close()

    async def wait_finished(self) -> None:
        async with asyncio.timeout(SERVER_GUARD_S):
            await self.finished.wait()


class ScriptedWsServer:
    """A WebSocket server on 127.0.0.1 inside the running event loop."""

    def __init__(
        self,
        *,
        compression: bool = False,
        tls: TlsMaterial | None = None,
        max_size: int | None = 2**20,
        script: UpgradeScript | None = None,
        hold_upgrade: bool = False,
        accept_after_hold: bool = False,
    ) -> None:
        self._compression = compression
        self._tls = tls
        self._max_size = max_size
        self._script = script
        self._hold = hold_upgrade
        self._accept_after_hold = accept_after_hold
        self._release = asyncio.Event()
        self._requested = asyncio.Event()
        self._server: Server | None = None
        self._by_connection: dict[ServerConnection, ScriptedPeer] = {}
        self.port = 0
        self.requests: list[ScriptedRequest] = []
        """Every upgrade request, accepted or refused."""
        self.peers: list[ScriptedPeer] = []
        """Every accepted connection, in order."""

    @property
    def origin(self) -> str:
        scheme = "wss" if self._tls is not None else "ws"
        return f"{scheme}://{LOOPBACK}:{self.port}"

    async def start(self) -> None:
        self._server = await serve(
            self._handle,
            LOOPBACK,
            0,
            process_request=self._process_request,
            compression="deflate" if self._compression else None,
            ping_interval=None,
            ping_timeout=None,
            close_timeout=SERVER_CLOSE_TIMEOUT_S,
            max_size=self._max_size,
            ssl=self._tls.server_context() if self._tls is not None else None,
        )
        self.port = self._server.sockets[0].getsockname()[1]

    async def wait_requests(self, count: int) -> None:
        """Wait (bounded) until ``count`` upgrade requests have arrived."""
        async with asyncio.timeout(SERVER_GUARD_S):
            while len(self.requests) < count:
                self._requested.clear()
                await self._requested.wait()

    def hold_upgrades(self) -> None:
        """From now on every upgrade request is held until ``release`` (or ``stop``)."""
        self._release.clear()
        self._hold = True

    def release(self) -> None:
        """Let the held upgrade requests go on (they are refused unless ``accept_after_hold``)."""
        self._release.set()

    async def stop(self) -> None:
        self._release.set()
        if self._server is not None:
            self._server.close()
            async with asyncio.timeout(SERVER_GUARD_S):
                await self._server.wait_closed()
            self._server = None

    @property
    def open_connections(self) -> int:
        """TCP connections the server accepted and has not seen end, even one that never sent its
        upgrade request (``peers`` lists only the connections whose upgrade was accepted)."""
        return 0 if self._server is None else len(self._server.all_connections)

    @property
    def latest(self) -> ScriptedPeer:
        if not self.peers:
            raise RuntimeError("no connection has been accepted yet")
        return self.peers[-1]

    async def _process_request(
        self, connection: ServerConnection, request: Request
    ) -> Response | None:
        headers = {name.lower(): value for name, value in request.headers.items()}
        scripted = ScriptedRequest(request.path, headers)
        self.requests.append(scripted)
        self._requested.set()
        if self._script is not None:
            response = self._script(connection, request)
            if response is not None:
                return response
        if self._hold:
            await self._release.wait()
            if not self._accept_after_hold:
                return connection.respond(HTTPStatus.SERVICE_UNAVAILABLE, "held\n")
        peer = ScriptedPeer(connection, scripted)
        self.peers.append(peer)
        self._by_connection[connection] = peer
        return None

    async def _handle(self, connection: ServerConnection) -> None:
        peer = self._by_connection[connection]
        end: ConnectionClosed | None = None
        try:
            async for message in connection:
                peer.record(message)
        except ConnectionClosed as exc:
            end = exc
        finally:
            peer.finish(end)


class RawMode(StrEnum):
    """What the raw server does."""

    RESET_AFTER_FRAME = "RESET_AFTER_FRAME"  # handshake, one text frame, then a TCP reset
    NEVER_ANSWER_CLOSE = "NEVER_ANSWER_CLOSE"  # handshake, then read and ignore everything
    CLOSE_BEFORE_UPGRADE = "CLOSE_BEFORE_UPGRADE"  # read the request, close without an answer
    GARBAGE_ANSWER = "GARBAGE_ANSWER"  # answer something that is not HTTP
    BAD_ACCEPT = "BAD_ACCEPT"  # answer 101 with a wrong Sec-WebSocket-Accept
    PLAINTEXT_ANSWER = "PLAINTEXT_ANSWER"  # answer the first bytes (a TLS hello) with plain HTTP


@dataclass
class RawObservation:
    """What the raw server saw, readable after ``join``."""

    handshake_done: threading.Event = field(default_factory=threading.Event)
    saw_close_frame: bool = False
    saw_end: bool = False
    """The client's end of the connection was seen (an orderly EOF or a reset)."""
    request: bytes = b""


class RawWsServer:
    """A blocking-socket WebSocket server in a thread, for one connection (see the module doc)."""

    def __init__(self, mode: RawMode) -> None:
        self._mode = mode
        self.observed = RawObservation()
        self.port = 0
        self._ready = threading.Event()
        self._pause = threading.Event()  # never set: a sleep that the clock rule allows
        self._thread = threading.Thread(target=self._run, name="raw-ws-server", daemon=True)

    def start(self) -> None:
        self._thread.start()
        if not self._ready.wait(THREAD_JOIN_S):
            raise RuntimeError("the raw server did not start")

    def join(self) -> None:
        self._thread.join(THREAD_JOIN_S)
        if self._thread.is_alive():
            raise RuntimeError("the raw server thread did not end")

    @property
    def origin(self) -> str:
        return f"ws://{LOOPBACK}:{self.port}"

    def _run(self) -> None:
        listener = socket.socket()
        try:
            listener.bind((LOOPBACK, 0))
            listener.listen(1)
            listener.settimeout(RAW_SOCKET_TIMEOUT_S)
            self.port = listener.getsockname()[1]
            self._ready.set()
            try:
                connection, _ = listener.accept()
            except TimeoutError:
                return
            with connection:
                self._serve(connection)
        finally:
            self._ready.set()
            listener.close()

    def _serve(self, connection: socket.socket) -> None:
        connection.settimeout(RAW_SOCKET_TIMEOUT_S)
        if self._mode is RawMode.PLAINTEXT_ANSWER:
            connection.recv(4096)
            connection.sendall(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
            self._pause.wait(RAW_PAUSE_S)
            return
        request = b""
        while b"\r\n\r\n" not in request:
            chunk = connection.recv(4096)
            if not chunk:
                return
            request += chunk
        self.observed.request = request
        if self._mode is RawMode.CLOSE_BEFORE_UPGRADE:
            return
        if self._mode is RawMode.GARBAGE_ANSWER:
            connection.sendall(b"this is not http at all\r\n\r\n")
            return
        key = next(
            line.split(b":", 1)[1].strip()
            for line in request.split(b"\r\n")
            if line.lower().startswith(b"sec-websocket-key")
        )
        accept = base64.b64encode(hashlib.sha1(key + WS_GUID).digest())  # noqa: S324 - RFC 6455
        if self._mode is RawMode.BAD_ACCEPT:
            accept = base64.b64encode(hashlib.sha1(key).digest())  # noqa: S324 - wrong on purpose
        connection.sendall(
            b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            b"Sec-WebSocket-Accept: " + accept + b"\r\n\r\n"
        )
        self.observed.handshake_done.set()
        if self._mode is RawMode.RESET_AFTER_FRAME:
            connection.sendall(raw_frame(OP_TEXT, b"hello"))
            self._pause.wait(RAW_PAUSE_S)
            # Close with SO_LINGER 0: the peer sees a TCP reset, not an orderly FIN. Linux's struct
            # linger is two ints (the Windows layout of two shorts is refused with EINVAL, and
            # the close was then an orderly FIN).
            connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, LINGER_RESET)
            return
        if self._mode is RawMode.NEVER_ANSWER_CLOSE:
            self._read_until_eof(connection)

    def _read_until_eof(self, connection: socket.socket) -> None:
        # Never answers: the client's Close frame is read and ignored until the client gives up.
        try:
            while True:
                data = connection.recv(4096)
                if not data:
                    self.observed.saw_end = True
                    return
                if data[0] & 0x0F == OP_CLOSE:
                    self.observed.saw_close_frame = True
        except TimeoutError:
            return
        except OSError:
            self.observed.saw_end = True
