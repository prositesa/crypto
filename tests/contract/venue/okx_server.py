"""MV11 loopback bridges for FakeOKX: HTTP/TLS REST and WebSocket, on 127.0.0.1 only.

REST runs on the retained transport harness (tests/contract/transport/fake_server.py). The RAW
query of the request target is kept exactly as the client sent it: OKX signs the requestPath
WITH its query (DOC L1872), so the model verifies the bytes on the wire, not a re-encoding. The
read side has no body: a request with one is refused before the model sees it.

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
    Conn,
    LoopbackServer,
    RecordedRequest,
    http_response,
)
from tests.contract.venue.faults import WireFaultError
from tests.contract.venue.okx_venue import WS_ROUTES, FakeOKX, OkxWsSession
from tests.contract.venue.okx_wire_facts import OkxRequest
from tests.contract.venue.wire_facts import json_bytes

LOOPBACK = "127.0.0.1"
MAX_TARGET_CHARS = 8192
CLOSE_TIMEOUT_S = 1.0
GUARD_S = 5.0
WS_MAX_MESSAGE_BYTES = 2**20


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
        head = conn.read_head()
        if head is None:
            return
        try:
            request = self._parse(head, str(conn.sock.getpeername()[0]))
            with self._lock:
                reply = self.venue.handle(request)
            status, body = reply.status, reply.body
        except WireFaultError:
            conn.server.end_request()
            conn.close()
            return
        except (ValueError, UnicodeError):
            status = 400
            body = json_bytes({"code": "51000", "data": [], "msg": "SYNTHETIC malformed request"})
        conn.server.end_request()
        conn.send(http_response(status, "Synthetic", body, (("Content-Type", "application/json"),)))

    @staticmethod
    def _parse(head: RecordedRequest, source_ip: str) -> OkxRequest:
        parts = urlsplit(head.target)
        if (
            parts.scheme
            or parts.netloc
            or parts.fragment
            or "#" in head.target
            or len(head.target) > MAX_TARGET_CHARS
            or head.header("transfer-encoding") is not None
            or head.header("content-length") not in {None, "0"}
        ):
            raise ValueError("bodiless origin-form read request required")
        return OkxRequest(head.method, parts.path, parts.query, head.headers, b"", source_ip)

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
