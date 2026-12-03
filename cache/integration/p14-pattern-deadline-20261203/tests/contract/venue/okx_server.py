"""MV11/MV16 loopback bridges for FakeOKX: HTTP/TLS REST and WebSocket, on 127.0.0.1 only.

REST runs on the retained transport harness (tests/contract/transport/fake_server.py). The RAW
query of the request target is kept exactly as the client sent it: OKX signs the requestPath
WITH its query (DOC L1872), so the model verifies the bytes on the wire, not a re-encoding. The
bridge reads the head and a bounded Content-Length body itself. FIRST, before any parse or check,
every /api/v5/asset path (any method, any body, any query, any spelling) goes to the model's
FORBIDDEN_CALLED recorder (PLAN MV11). MV16: a POST to one of the model's write paths carries its
JSON body (with its headers: Content-Type, expTime) to the model; any other request carrying a
body is refused before the model sees it: the read side has none.

WebSocket runs on websockets' asyncio server inside the test's event loop. Each connection is one
``OkxWsSession``; ``tick`` applies the model clock (the DOC L1904 idle cut, delayed frames) with
no sleep, and a session the model closed is closed with its code.
"""

import asyncio
import contextlib
import ssl
import threading
from http import HTTPStatus
from typing import Self
from urllib.parse import urlsplit

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Request, Response

from tests.contract.transport.fake_server import (
    HEAD_END,
    MAX_HEAD_BYTES,
    Conn,
    LoopbackServer,
    RecordedRequest,
    http_response,
)
from tests.contract.venue.faults import WireFaultError
from tests.contract.venue.okx_venue import WRITE_ROUTES, WS_ROUTES, FakeOKX, OkxWsSession
from tests.contract.venue.okx_wire_facts import OkxRequest
from tests.contract.venue.wire_facts import json_bytes

LOOPBACK = "127.0.0.1"
MAX_TARGET_CHARS = 8192
CLOSE_TIMEOUT_S = 1.0
GUARD_S = 5.0
WS_MAX_MESSAGE_BYTES = 2**20
MAX_BODY_BYTES = 65_536


def _read_request(conn: Conn) -> tuple[RecordedRequest, bytes, bool] | None:  # noqa: PLR0911
    """One request head (recorded like ``Conn.read_head``), its Content-Length body, and whether a
    declared body was left unread (not a length, or over ``MAX_BODY_BYTES``)."""
    data = b""
    while HEAD_END not in data:
        if len(data) > MAX_HEAD_BYTES:
            return None
        try:
            piece = conn.sock.recv(4096)
        except OSError:
            return None
        if not piece:
            return None
        data += piece
    raw_head, rest = data.split(HEAD_END, 1)
    raw_head += HEAD_END
    lines = raw_head.decode("latin-1").split("\r\n")
    request_line = lines[0].split(" ", 2)
    if len(request_line) != 3:
        return None
    method, target, version = request_line
    headers = tuple(
        (line.split(":", 1)[0], line.split(":", 1)[1].strip()) for line in lines[1:] if ":" in line
    )
    head = RecordedRequest(conn.number, raw_head, method, target, version, headers)
    conn.server.record(head)
    length_text = head.header("content-length") or "0"
    if not length_text.isascii() or not length_text.isdigit() or int(length_text) > MAX_BODY_BYTES:
        return head, b"", True
    length = int(length_text)
    while len(rest) < length:
        try:
            piece = conn.sock.recv(4096)
        except OSError:
            return None
        if not piece:
            return None
        rest += piece
    return head, rest[:length], False


def target_parts(target: str) -> tuple[str, str]:
    """(path, raw query) of a request target as sent: origin-form, or the path of absolute-form."""
    text = target.split("#", 1)[0]
    path, _, query = text.partition("?")
    if not path.startswith("/"):
        with contextlib.suppress(ValueError):
            path = urlsplit(text).path
    return path, query


class OkxServer:
    """FakeOKX REST behind a loopback HTTP or HTTPS listener (one request per connection)."""

    def __init__(self, venue: FakeOKX, *, tls: ssl.SSLContext | None = None) -> None:
        self.venue = venue
        self.server = LoopbackServer(self._serve, tls=tls)
        self._lock = threading.Lock()

    @property
    def origin(self) -> str:
        return self.server.origin

    def _serve(self, conn: Conn) -> None:
        try:
            self._serve_request(conn)
        finally:
            conn.close()

    def _serve_request(self, conn: Conn) -> None:
        found = _read_request(conn)
        if found is None:
            return
        head, body, unread = found
        path, query = target_parts(head.target)
        try:
            with self._lock:
                reply = self.venue.forbidden_call(head.method, path, query, body)
                if reply is None:
                    request = self._parse(head, str(conn.sock.getpeername()[0]), body, unread)
                    reply = self.venue.handle(request)
            status, payload = reply.status, reply.body
        except WireFaultError:
            conn.server.end_request()
            conn.close()
            return
        except (ValueError, UnicodeError):
            status = 400
            payload = json_bytes(
                {"code": "51000", "data": [], "msg": "SYNTHETIC malformed request"}
            )
        conn.server.end_request()
        conn.send(
            http_response(status, "Synthetic", payload, (("Content-Type", "application/json"),))
        )

    @staticmethod
    def _parse(head: RecordedRequest, source_ip: str, body: bytes, unread: bool) -> OkxRequest:
        parts = urlsplit(head.target)
        write = head.method == "POST" and parts.path in WRITE_ROUTES
        if (
            parts.scheme
            or parts.netloc
            or parts.fragment
            or "#" in head.target
            or len(head.target) > MAX_TARGET_CHARS
            or head.header("transfer-encoding") is not None
            or (body and not write)
            or unread
        ):
            raise ValueError("origin-form request required (a body only on a write path)")
        return OkxRequest(head.method, parts.path, parts.query, head.headers, body, source_ip)

    def __enter__(self) -> Self:
        self.server.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.server.stop()


class OkxWsServer:
    """FakeOKX WebSocket routes (/ws/v5/public, /business, /private) inside the test's loop."""

    def __init__(self, venue: FakeOKX, *, tls: ssl.SSLContext | None = None) -> None:
        self.venue = venue
        self._tls = tls
        self._server: Server | None = None
        self.port = 0
        self.links: list[tuple[ServerConnection, OkxWsSession]] = []
        self.refused_paths: list[str] = []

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
            compression=None,
            ping_interval=None,
            ping_timeout=None,
            close_timeout=CLOSE_TIMEOUT_S,
            max_size=WS_MAX_MESSAGE_BYTES,
            ssl=self._tls,
        )
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            async with asyncio.timeout(GUARD_S):
                await self._server.wait_closed()
            self._server = None

    @property
    def open_connections(self) -> int:
        return 0 if self._server is None else len(self._server.connections)

    def _process_request(self, connection: ServerConnection, request: Request) -> Response | None:
        if request.path not in WS_ROUTES:
            self.refused_paths.append(request.path)
            return connection.respond(HTTPStatus.NOT_FOUND, "SYNTHETIC unknown OKX WS route\n")
        return None

    async def _handle(self, connection: ServerConnection) -> None:
        request = connection.request
        session = self.venue.connect_ws(request.path if request is not None else "")
        self.links.append((connection, session))
        with contextlib.suppress(ConnectionClosed):
            async for message in connection:
                if not isinstance(message, str):
                    await connection.close(1003)
                    return
                for frame in session.receive(message):
                    await connection.send(frame)
                if session.closed:
                    await connection.close(session.close_code or 1000)
                    return

    async def tick(self) -> None:
        """Apply the model clock to every live link: deliver due frames, perform the cuts."""
        for connection, session in list(self.links):
            frames = session.poll()
            with contextlib.suppress(ConnectionClosed):
                for frame in frames:
                    await connection.send(frame)
                if session.closed:
                    await connection.close(session.close_code or 1000)

    async def __aenter__(self) -> Self:
        await self.start()
        return self

    async def __aexit__(self, *args: object) -> None:
        await self.stop()
