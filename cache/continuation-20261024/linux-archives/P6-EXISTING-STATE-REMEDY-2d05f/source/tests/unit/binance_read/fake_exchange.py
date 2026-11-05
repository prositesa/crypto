"""A loopback fake of the Binance REST hosts for the read-adapter tests (plaintext, 127.0.0.1).

It speaks just enough HTTP/1.1 to be a real peer of the stdlib transport: it parses the request
line and headers, answers with ``Content-Length`` and ``Connection: close``, and can misbehave on
request (reset the connection, close it without an answer, truncate the body, stay silent). It
records every request it saw. Its bodies are SYNTHETIC (``fixtures.py``).

What makes it a contract rather than a stub: on the SIGNED paths it enforces the documented
rules of the real exchange before it routes the request, and answers with the documented error
codes when a rule is broken (research/binance.md BX-SEC-01, BX-SEC-02, BX-SEC-07, BX-TIME-01,
BX-TIME-02):

* the key header ``X-MBX-APIKEY`` must be present and equal to the key the server was given
  (otherwise ``-2014`` or ``-2015``);
* ``signature`` must be the LAST query parameter and must verify, with the PUBLIC key, over the
  query string exactly as it was transmitted, as a base64 Ed25519 signature (otherwise ``-1022``);
* ``timestamp`` must be present, below the server time plus 1000 ms and no older than
  ``recvWindow`` (otherwise ``-1021``).

Any request whose method is not GET is answered with 405 and recorded, so a test can assert that
nothing but GET ever arrived. Nothing here is a model of fills, prices or the matching engine.
"""

import base64
import contextlib
import socket
import struct
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Final, Self
from urllib.parse import parse_qsl, unquote

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from tests.unit.binance_read import fixtures
from trader_domain.clock import NS_PER_MS, Clock

HOST: Final = "127.0.0.1"
JOIN_TIMEOUT_S: Final = 10.0
POLL_INTERVAL_S: Final = 0.05
SILENCE_MAX_S: Final = 20.0
LINGER_RESET: Final = struct.pack("ii", 1, 0)
WEIGHT_HEADER: Final = "X-MBX-USED-WEIGHT-1M"
API_KEY_HEADER_LOWER: Final = "x-mbx-apikey"
TIMESTAMP_AHEAD_LIMIT_MS: Final = 1000
RECV_WINDOW_MAX_MS: Final = 60_000
RECV_WINDOW_DEFAULT_MS: Final = 5_000


class Fault(StrEnum):
    """How the fake misbehaves instead of answering."""

    RESET = "reset"  # TCP RST after the request was read
    CLOSE = "close"  # orderly close with no answer
    SILENCE = "silence"  # read and say nothing
    TRUNCATE = "truncate"  # announce more body than is sent, then close


@dataclass(frozen=True)
class Recorded:
    """One request as the server saw it."""

    method: str
    path: str
    raw_query: str
    query: dict[str, str]
    headers: dict[str, str]

    @property
    def has_api_key_header(self) -> bool:
        """True if the key header was present."""
        return API_KEY_HEADER_LOWER in self.headers


@dataclass(frozen=True)
class Reply:
    """What the fake sends back."""

    status: int = 200
    body: bytes = b"{}"
    headers: tuple[tuple[str, str], ...] = ()
    fault: Fault | None = None


Route = Callable[[Recorded], Reply]


def json_reply(
    payload: object, status: int = 200, headers: tuple[tuple[str, str], ...] = ()
) -> Reply:
    """A JSON answer."""
    return Reply(status=status, body=fixtures.encode(payload), headers=headers)


def error_reply(
    status: int, code: int, message: str = "SYNTHETIC error text", **extra: Any
) -> Reply:
    """A Binance-shaped error answer (CAPTURED shape)."""
    return json_reply(fixtures.error_body(code, message), status=status, **extra)


def check_signature(raw_query: str, public_key: Ed25519PublicKey) -> str | None:
    """None if ``signature`` is last and verifies over the rest of the transmitted query."""
    parts = raw_query.split("&")
    if not parts or not parts[-1].startswith("signature="):
        return "signature is not the last parameter"
    payload = "&".join(parts[:-1]).encode("ascii")
    try:
        raw_signature = base64.b64decode(
            unquote(parts[-1].removeprefix("signature=")), validate=True
        )
        public_key.verify(raw_signature, payload)
    except (ValueError, InvalidSignature):
        return "signature does not verify"
    return None


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: "_Server"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        """No log lines."""

    def do_GET(self) -> None:
        self.server.exchange.serve(self)

    def _refuse(self) -> None:
        self.server.exchange.refuse_method(self)

    do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = _refuse  # noqa: N815


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    exchange: "FakeExchange"


@dataclass
class FakeExchange:
    """One fake host. ``start`` it, point a settings origin at ``origin``, ``stop`` it."""

    clock: Clock
    api_key: str | None = None
    public_key: Ed25519PublicKey | None = None
    server_offset_ms: int = 0
    signed_paths: set[str] = field(default_factory=set)
    weights: dict[str, tuple[int, int]] = field(
        default_factory=lambda: dict(fixtures.DOCUMENTED_WEIGHTS)
    )
    requests: list[Recorded] = field(default_factory=list)
    used_weight: int = 0
    routes: dict[str, Route] = field(default_factory=dict)
    stopping: threading.Event = field(default_factory=threading.Event)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _server: _Server | None = None
    _thread: threading.Thread | None = None

    # -- lifecycle ---------------------------------------------------------------------------

    def start(self) -> Self:
        """Bind a free port and serve on a thread."""
        server = _Server((HOST, 0), _Handler)
        server.exchange = self
        self._server = server
        self._thread = threading.Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": POLL_INTERVAL_S},
            name="fake-exchange",
            daemon=True,
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        """Stop serving; every thread is joined with a timeout."""
        self.stopping.set()
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
        if self._thread is not None:
            self._thread.join(JOIN_TIMEOUT_S)

    @property
    def origin(self) -> str:
        """``http://127.0.0.1:<port>``."""
        assert self._server is not None
        return f"http://{HOST}:{self._server.server_address[1]}"

    # -- scripting ---------------------------------------------------------------------------

    def server_time_ms(self) -> int:
        """The fake's clock: the injected clock plus ``server_offset_ms``."""
        return self.clock.now_utc_ns() // NS_PER_MS + self.server_offset_ms

    def route(self, path: str, handler: Route, *, signed: bool | None = None) -> None:
        """Serve ``path`` with ``handler``; ``signed`` marks it as needing auth (default: keep)."""
        self.routes[path] = handler
        if signed is True:
            self.signed_paths.add(path)
        elif signed is False:
            self.signed_paths.discard(path)

    def respond(
        self, path: str, payload: object, *, status: int = 200, signed: bool | None = None
    ) -> None:
        """Serve a fixed JSON answer on ``path``."""
        self.route(path, lambda _: json_reply(payload, status=status), signed=signed)

    def fail(self, path: str, reply: Reply) -> None:
        """Serve a fixed ``Reply`` (an error answer or a fault) on ``path``."""
        self.route(path, lambda _: reply)

    def requests_for(self, path: str) -> list[Recorded]:
        """Every recorded request for ``path``."""
        with self._lock:
            return [item for item in self.requests if item.path == path]

    def methods_seen(self) -> set[str]:
        """The distinct HTTP methods that reached the server."""
        with self._lock:
            return {item.method for item in self.requests}

    # -- serving -----------------------------------------------------------------------------

    def _record(self, handler: BaseHTTPRequestHandler) -> Recorded:
        path, _, raw_query = handler.path.partition("?")
        recorded = Recorded(
            method=handler.command,
            path=path,
            raw_query=raw_query,
            query=dict(parse_qsl(raw_query, keep_blank_values=True)),
            headers={name.lower(): value for name, value in handler.headers.items()},
        )
        with self._lock:
            self.requests.append(recorded)
        return recorded

    def refuse_method(self, handler: BaseHTTPRequestHandler) -> None:
        """Record and answer 405: no method but GET is served."""
        self._record(handler)
        self._write(handler, Reply(status=405, body=fixtures.encode(fixtures.error_body(-1000))))

    def serve(self, handler: BaseHTTPRequestHandler) -> None:
        """Answer one GET."""
        recorded = self._record(handler)
        reply = self._reply_for(recorded)
        self._write(handler, reply, path=recorded.path, with_symbol="symbol" in recorded.query)

    def _reply_for(self, recorded: Recorded) -> Reply:
        route = self.routes.get(recorded.path)
        if route is None:
            return error_reply(404, -1000, "SYNTHETIC: no such route")
        if recorded.path in self.signed_paths:
            refusal = self._authentication_refusal(recorded)
            if refusal is not None:
                return refusal
        return route(recorded)

    def _authentication_refusal(self, recorded: Recorded) -> Reply | None:
        supplied_key = recorded.headers.get(API_KEY_HEADER_LOWER)
        if supplied_key is None:
            return error_reply(401, -2014, "API-key format invalid.")
        if self.api_key is not None and supplied_key != self.api_key:
            return error_reply(401, -2015, "Invalid API-key, IP, or permissions for action.")
        if self.public_key is not None:
            problem = check_signature(recorded.raw_query, self.public_key)
            if problem is not None:
                return error_reply(400, -1022, "Signature for this request is not valid.")
        timestamp = recorded.query.get("timestamp")
        if timestamp is None or not timestamp.isdigit():
            return error_reply(400, -1102, "Mandatory parameter 'timestamp' was not sent.")
        recv_window = int(recorded.query.get("recvWindow", str(RECV_WINDOW_DEFAULT_MS)))
        now = self.server_time_ms()
        sent = int(timestamp)
        if sent >= now + TIMESTAMP_AHEAD_LIMIT_MS or now - sent > min(
            recv_window, RECV_WINDOW_MAX_MS
        ):
            return error_reply(
                400, -1021, "Timestamp for this request is outside of the recvWindow."
            )
        return None

    def _write(
        self,
        handler: BaseHTTPRequestHandler,
        reply: Reply,
        *,
        path: str = "",
        with_symbol: bool = False,
    ) -> None:
        handler.close_connection = True
        if reply.fault is not None:
            self._misbehave(handler, reply)
            return
        weight = self.weights.get(path, (1, 1))[0 if with_symbol else 1]
        with self._lock:
            self.used_weight += weight
            used = self.used_weight
        handler.send_response(reply.status)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(reply.body)))
        handler.send_header("Connection", "close")
        handler.send_header(WEIGHT_HEADER, str(used))
        for name, value in reply.headers:
            handler.send_header(name, value)
        handler.end_headers()
        handler.wfile.write(reply.body)

    def _misbehave(self, handler: BaseHTTPRequestHandler, reply: Reply) -> None:
        connection: socket.socket = handler.connection
        if reply.fault is Fault.RESET:
            with contextlib.suppress(OSError):
                connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, LINGER_RESET)
            connection.close()
        elif reply.fault is Fault.CLOSE:
            with contextlib.suppress(OSError):
                connection.shutdown(socket.SHUT_RDWR)
            connection.close()
        elif reply.fault is Fault.SILENCE:
            self.stopping.wait(SILENCE_MAX_S)
        elif reply.fault is Fault.TRUNCATE:
            handler.send_response(200)
            handler.send_header("Content-Length", str(len(reply.body) + 1000))
            handler.send_header("Connection", "close")
            handler.end_headers()
            handler.wfile.write(reply.body)
            handler.wfile.flush()
            with contextlib.suppress(OSError):
                connection.shutdown(socket.SHUT_RDWR)
