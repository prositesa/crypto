"""Loopback bridges of FakeBybit: HTTP/TLS, the public WebSocket, and an in-memory GET seam.

* ``BybitServer``: the retained loopback harness answering every request from the truth model. The
  query string and the body reach the model EXACTLY as sent (the Bybit signature covers them as
  sent), so this bridge reads the head and a bounded Content-Length body itself.
* ``BybitStreamServer``: a loopback WebSocket on ``/v5/public/linear`` (DOC v5/ws/connect) whose
  sessions are ``PublicStream`` models; ``pump`` pushes data frames and applies the idle cut.
* ``BybitPrivateStreamServer`` (MV16): a loopback WebSocket on ``/v5/private`` whose sessions are
  ``PrivateStream`` models (auth, the private topics, the private pong); ``pump`` pushes the
  venue's order, execution, position and wallet frames.
* ``BybitTransport``: the native ``HttpTransport`` GET seam without I/O, so the product's read
  client runs against the model in memory; it grants no write and no production origin.
"""

import contextlib
import ssl
from http import HTTPStatus
from typing import Final, Self
from urllib.parse import quote, urlsplit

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
from tests.contract.transport.tls_material import TlsMaterial
from tests.contract.venue.bybit_venue import FakeBybit, PrivateStream, PublicStream
from tests.contract.venue.bybit_wire_facts import PRIVATE_PATH, PUBLIC_LINEAR_PATH, BybitRequest
from tests.contract.venue.faults import WireFaultError
from trader.adapters.base.transport import Deadlines, HttpRequest, HttpResponse
from trader.adapters.base.transport.faults import (
    FaultClass,
    FaultPhase,
    FaultReason,
    RequestRefusedError,
    TransportClosedError,
    TransportFault,
)
from trader.adapters.base.transport.secret import Secret

LOOPBACK: Final = "127.0.0.1"
MAX_BODY_BYTES: Final = 65_536
ORIGIN: Final = "https://bybit.synthetic.invalid"


def _read_request(conn: Conn) -> tuple[RecordedRequest, bytes] | None:  # noqa: PLR0911
    """One request head (recorded like ``Conn.read_head``) and its Content-Length body."""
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
    if not length_text.isdigit() or int(length_text) > MAX_BODY_BYTES:
        return head, b"\0" * (MAX_BODY_BYTES + 1)
    length = int(length_text)
    while len(rest) < length:
        try:
            piece = conn.sock.recv(4096)
        except OSError:
            return None
        if not piece:
            return None
        rest += piece
    return head, rest[:length]


def target_parts(target: str) -> tuple[str, str]:
    """(path, raw query) of a request target as sent: origin-form, or the path of absolute-form."""
    text = target.split("#", 1)[0]
    path, _, query = text.partition("?")
    if not path.startswith("/"):
        with contextlib.suppress(ValueError):
            path = urlsplit(text).path
    return path, query


class BybitServer:
    """Loopback HTTP (or HTTPS) in front of one FakeBybit. FIRST, before any parse or check, a
    forbidden path (PLAN MV11: any method, any body, any query, any spelling) goes to the model's
    FORBIDDEN_CALLED recorder."""

    def __init__(self, venue: FakeBybit, *, tls: ssl.SSLContext | None = None) -> None:
        self.venue = venue
        self.server = LoopbackServer(self._serve, tls=tls)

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
        head, body = found
        path, query = target_parts(head.target)
        try:
            reply = self.venue.forbidden_call(head.method, path, query, body)
            if reply is None:
                reply = self.venue.handle(self._parse(head, body))
            status, payload, headers = reply.status, reply.body, reply.headers
        except WireFaultError:
            conn.server.end_request()
            conn.close()
            return
        except (ValueError, UnicodeError):
            status, payload, headers = 400, b"", ()
        conn.server.end_request()
        conn.send(http_response(status, "Synthetic", payload, headers))

    @staticmethod
    def _parse(head: RecordedRequest, body: bytes) -> BybitRequest:
        parts = urlsplit(head.target)
        if (
            parts.scheme
            or parts.netloc
            or parts.fragment
            or len(head.target) > 8192
            or head.header("transfer-encoding") is not None
        ):
            raise ValueError("origin-form local request required")
        return BybitRequest(head.method, parts.path, parts.query, body, head.headers)

    def __enter__(self) -> Self:
        self.server.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.server.stop()


class BybitStreamServer:
    """A loopback WebSocket of the public linear stream; one ``PublicStream`` per connection."""

    def __init__(self, venue: FakeBybit, *, tls: TlsMaterial | None = None) -> None:
        self.venue = venue
        self._tls = tls
        self._server: Server | None = None
        self.port = 0
        self.sessions: list[tuple[PublicStream, ServerConnection]] = []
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
            process_request=self._process,
            compression=None,
            ping_interval=None,
            ping_timeout=None,
            close_timeout=1.0,
            max_size=2**20,
            ssl=self._tls.server_context() if self._tls is not None else None,
        )
        self.port = self._server.sockets[0].getsockname()[1]

    def _process(self, connection: ServerConnection, request: Request) -> Response | None:
        if request.path != PUBLIC_LINEAR_PATH:
            self.refused_paths.append(request.path)
            return connection.respond(HTTPStatus.NOT_FOUND, "synthetic route refused\n")
        return None

    async def _handle(self, connection: ServerConnection) -> None:
        stream = self.venue.connect()
        self.sessions.append((stream, connection))
        with contextlib.suppress(ConnectionClosed):
            async for message in connection:
                if not isinstance(message, str):
                    continue
                for reply in stream.receive(message):
                    await connection.send(reply)
                if stream.closed:
                    await connection.close(stream.close_code or 1000)
                    return

    async def pump(self) -> None:
        """Push every pending data frame; close the sessions the model has cut (idle, fault)."""
        for stream, connection in self.sessions:
            with contextlib.suppress(ConnectionClosed):
                for frame in stream.poll():
                    await connection.send(frame)
                if stream.closed:
                    await connection.close(stream.close_code or 1000)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None


class BybitPrivateStreamServer:
    """A loopback WebSocket of the private stream (MV16); one ``PrivateStream`` per connection."""

    def __init__(self, venue: FakeBybit, *, tls: TlsMaterial | None = None) -> None:
        self.venue = venue
        self._tls = tls
        self._server: Server | None = None
        self.port = 0
        self.sessions: list[tuple[PrivateStream, ServerConnection]] = []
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
            process_request=self._process,
            compression=None,
            ping_interval=None,
            ping_timeout=None,
            close_timeout=1.0,
            max_size=2**20,
            ssl=self._tls.server_context() if self._tls is not None else None,
        )
        self.port = self._server.sockets[0].getsockname()[1]

    def _process(self, connection: ServerConnection, request: Request) -> Response | None:
        if request.path != PRIVATE_PATH:
            self.refused_paths.append(request.path)
            return connection.respond(HTTPStatus.NOT_FOUND, "synthetic route refused\n")
        return None

    async def _handle(self, connection: ServerConnection) -> None:
        stream = self.venue.connect_private()
        self.sessions.append((stream, connection))
        with contextlib.suppress(ConnectionClosed):
            async for message in connection:
                if not isinstance(message, str):
                    continue
                for reply in stream.receive(message):
                    await connection.send(reply)
                if stream.closed:
                    await connection.close(stream.close_code or 1000)
                    return

    async def pump(self) -> None:
        """Push every pending private frame; close the sessions the model has cut."""
        for stream, connection in self.sessions:
            with contextlib.suppress(ConnectionClosed):
                for frame in stream.poll():
                    await connection.send(frame)
                if stream.closed:
                    await connection.close(stream.close_code or 1000)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None


def _wire(value: str | Secret) -> str:
    if type(value) is str:
        return value
    if type(value) is Secret:
        raw = value.reveal()
        if not raw.startswith("SYNTHETIC_"):
            raise RequestRefusedError("only synthetic secrets belong in this test adapter")
        return raw
    raise RequestRefusedError("native wire text required")


class BybitTransport:
    """The native ``HttpTransport`` GET seam over FakeBybit, without I/O or retries."""

    def __init__(self, venue: FakeBybit, origin: str = ORIGIN) -> None:
        self.venue = venue
        self.origin = origin
        self.closed = False
        self.sent: list[BybitRequest] = []

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        if self.closed:
            raise TransportClosedError("synthetic transport closed")
        if type(request) is not HttpRequest or type(deadlines) is not Deadlines:
            raise RequestRefusedError("native request and deadlines required")
        if request.origin != self.origin or request.method.value != "GET":
            raise RequestRefusedError("synthetic GET origin only")
        query = "&".join(
            quote(name, safe="") + "=" + quote(_wire(value), safe="")
            for name, value in request.query
        )
        raw = BybitRequest(
            "GET", request.path, query, b"", tuple((k, _wire(v)) for k, v in request.headers)
        )
        self.sent.append(raw)
        try:
            reply = self.venue.handle(raw)
        except WireFaultError as error:
            phase = FaultPhase(error.phase)
            reason = (
                FaultReason.CONNECTION_REFUSED
                if phase is FaultPhase.CONNECT
                else FaultReason.PEER_CLOSED
            )
            raise TransportFault(phase, FaultClass.RESET, reason, "synthetic wire fault") from None
        if request.max_response_bytes is not None and len(reply.body) > request.max_response_bytes:
            raise TransportFault(
                FaultPhase.READ,
                FaultClass.PROTOCOL,
                FaultReason.RESPONSE_TOO_LARGE,
                "synthetic response cap exceeded",
            )
        return HttpResponse(
            status=reply.status,
            reason="Synthetic",
            http_version="HTTP/1.1",
            headers=reply.headers,
            body=reply.body,
            elapsed_ms=0,
            body_available_mono_ns=self.venue.clock.monotonic_ns(),
        )

    async def aclose(self) -> None:
        self.closed = True
