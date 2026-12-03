"""The loopback fault-injecting server of AR-D-06 (AR-RV-06): raw sockets, scripted behaviours.

Everything an exchange or a network can do to a client that the contract suite needs: answer,
drop the connection straight after accept, drop in the middle of a body, stay silent, reset the
connection after the request was read, speak garbage, trickle bytes, redirect, answer with an
oversized or compressed body, speak plaintext to a TLS client. A behaviour is a function of one
accepted connection. The server records every request it parsed, so a test can state exactly what
reached the wire and how often.

The scripted bodies are SYNTHETIC: their wording follows the documented error texts of
research/binance.md (BX-ERR-01..06); no byte of them was captured from the exchange.

All sockets have timeouts and every thread is joined with a timeout at stop(): a broken test
cannot hang the run.
"""

import contextlib
import socket
import ssl
import struct
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Self

HOST = "127.0.0.1"
IO_TIMEOUT_S = 5.0
ACCEPT_POLL_S = 0.05
JOIN_TIMEOUT_S = 10.0
HEAD_END = b"\r\n\r\n"
MAX_HEAD_BYTES = 65_536
LINGER_RESET = struct.pack("ii", 1, 0)


@dataclass(frozen=True)
class RecordedRequest:
    """One request head as the server parsed it."""

    connection: int
    raw_head: bytes
    method: str
    target: str
    version: str
    headers: tuple[tuple[str, str], ...]

    def header(self, name: str) -> str | None:
        """First value of header ``name`` (case-insensitive)."""
        lowered = name.lower()
        for key, value in self.headers:
            if key.lower() == lowered:
                return value
        return None

    @property
    def header_names(self) -> frozenset[str]:
        """Lower-case names of all headers."""
        return frozenset(key.lower() for key, _ in self.headers)


class Conn:
    """One accepted connection, as a behaviour sees it."""

    def __init__(self, sock: socket.socket, number: int, server: "LoopbackServer") -> None:
        self.sock = sock
        self.number = number
        self.server = server
        sock.settimeout(IO_TIMEOUT_S)

    def read_head(self) -> RecordedRequest | None:
        """Read and record one request head; None if the peer closed first."""
        data = b""
        while HEAD_END not in data:
            if len(data) > MAX_HEAD_BYTES:
                return None
            try:
                piece = self.sock.recv(4096)
            except OSError:
                return None
            if not piece:
                return None
            data += piece
        raw_head = data.split(HEAD_END, 1)[0] + HEAD_END
        lines = raw_head.decode("latin-1").split("\r\n")
        method, target, version = lines[0].split(" ", 2)
        headers = tuple(
            (line.split(":", 1)[0], line.split(":", 1)[1].strip())
            for line in lines[1:]
            if ":" in line
        )
        request = RecordedRequest(self.number, raw_head, method, target, version, headers)
        self.server.record(request)
        return request

    def send(self, data: bytes) -> None:
        """Send bytes; a peer that is gone ends the behaviour quietly."""
        try:
            self.sock.sendall(data)
        except OSError:
            return

    def close(self) -> None:
        """Close gracefully (FIN)."""
        with contextlib.suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)
        self.sock.close()

    def reset(self) -> None:
        """Close with a TCP RST (SO_LINGER 0)."""
        with contextlib.suppress(OSError):
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, LINGER_RESET)
        self.sock.close()

    def wait_for_stop(self, seconds: float) -> bool:
        """Wait up to ``seconds`` for the server to stop; True if it stopped."""
        return self.server.stopping.wait(seconds)


Behaviour = Callable[[Conn], None]


def http_response(
    status: int,
    reason: str,
    body: bytes,
    headers: Sequence[tuple[str, str]] = (),
    *,
    content_length: int | None = None,
    connection: str = "close",
) -> bytes:
    """A complete HTTP/1.1 response with a Content-Length."""
    length = len(body) if content_length is None else content_length
    lines = [
        f"HTTP/1.1 {status} {reason}",
        f"Content-Length: {length}",
        f"Connection: {connection}",
    ]
    lines += [f"{name}: {value}" for name, value in headers]
    return ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + body


def respond(
    status: int = 200,
    reason: str = "OK",
    body: bytes = b'{"ok":true}',
    headers: Sequence[tuple[str, str]] = (),
) -> Behaviour:
    """Read the request, answer once, close."""

    def behave(conn: Conn) -> None:
        if conn.read_head() is not None:
            conn.send(
                http_response(
                    status, reason, body, [("Content-Type", "application/json"), *headers]
                )
            )
        conn.close()

    return behave


def respond_raw(data: bytes) -> Behaviour:
    """Read the request, send ``data`` exactly as given (any head, framed or not), close."""

    def behave(conn: Conn) -> None:
        if conn.read_head() is not None:
            conn.send(data)
        conn.close()

    return behave


def keep_alive(
    body_for: Callable[[RecordedRequest], bytes] = lambda _request: b'{"ok":true}',
    headers: Sequence[tuple[str, str]] = (),
    *,
    serve: int | None = None,
    then: Behaviour | None = None,
) -> Behaviour:
    """Answer requests one after the other on the same connection (HTTP/1.1 keep-alive).

    ``body_for`` makes the body from the request just read. With ``serve`` set, the connection
    ends after that many answers: the last one says ``Connection: close`` and the connection is
    closed, unless ``then`` is given, in which case the last answer still advertises keep-alive and
    ``then`` takes the connection over (to drop it, reset it or stay silent on the next request).
    """

    def behave(conn: Conn) -> None:
        served = 0
        while True:
            request = conn.read_head()
            if request is None:
                break
            served += 1
            final = serve is not None and served >= serve
            say_close = final and then is None
            conn.send(
                http_response(
                    200,
                    "OK",
                    body_for(request),
                    [("Content-Type", "application/json"), *headers],
                    connection="close" if say_close else "keep-alive",
                )
            )
            if final:
                if then is not None:
                    then(conn)
                    return
                break
        conn.close()

    return behave


def read_then_close() -> Behaviour:
    """Read the next request head and close without answering (a peer that dies mid-request)."""

    def behave(conn: Conn) -> None:
        conn.read_head()
        conn.close()

    return behave


def close_when_idle(closed: threading.Event) -> Behaviour:
    """Close the connection at once, before reading a byte, and say so on ``closed``.

    Used as ``then`` of ``keep_alive``: the client has just been told "keep-alive" and the next
    thing that happens is an end of stream, as when an idle timeout fires on the server.
    """

    def behave(conn: Conn) -> None:
        conn.close()
        closed.set()

    return behave


def by_connection(first: Behaviour, rest: Behaviour) -> Behaviour:
    """``first`` for connection number 1, ``rest`` for every later connection."""

    def behave(conn: Conn) -> None:
        (first if conn.number == 1 else rest)(conn)

    return behave


def echo_head() -> Behaviour:
    """Answer 200 with the raw request head as the body."""

    def behave(conn: Conn) -> None:
        request = conn.read_head()
        if request is not None:
            conn.send(http_response(200, "OK", request.raw_head))
        conn.close()

    return behave


def chunked(parts: Sequence[bytes]) -> Behaviour:
    """Answer 200 with a chunked body made of ``parts``."""

    def behave(conn: Conn) -> None:
        if conn.read_head() is not None:
            out = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n"
            for part in parts:
                out += f"{len(part):x}\r\n".encode("ascii") + part + b"\r\n"
            conn.send(out + b"0\r\n\r\n")
        conn.close()

    return behave


def drop_after_connect() -> Behaviour:
    """Accept and close at once, before reading a byte."""

    def behave(conn: Conn) -> None:
        conn.close()

    return behave


def drop_mid_body(declared: int = 1_000, sent: int = 100) -> Behaviour:
    """Promise ``declared`` body bytes, send ``sent`` of them, close."""

    def behave(conn: Conn) -> None:
        if conn.read_head() is not None:
            conn.send(http_response(200, "OK", b"x" * sent, content_length=declared))
        conn.close()

    return behave


def silence() -> Behaviour:
    """Read the request and never answer (until the server stops)."""

    def behave(conn: Conn) -> None:
        if conn.read_head() is not None:
            conn.wait_for_stop(JOIN_TIMEOUT_S)
        conn.close()

    return behave


def slow_respond(delay_s: float, body: bytes = b"ok") -> Behaviour:
    """Read the request, wait ``delay_s`` (or until the server stops), answer 200."""

    def behave(conn: Conn) -> None:
        if conn.read_head() is not None:
            conn.wait_for_stop(delay_s)
            conn.server.end_request()
            conn.send(http_response(200, "OK", body))
        conn.close()

    return behave


def hold_until_peer_closes() -> Behaviour:
    """Read the request, wait for the client to close, then set ``server.peer_closed``."""

    def behave(conn: Conn) -> None:
        if conn.read_head() is not None:
            while not conn.server.stopping.is_set():
                try:
                    data = conn.sock.recv(4096)
                except TimeoutError:
                    continue
                except OSError:
                    data = b""
                if not data:
                    conn.server.peer_closed.set()
                    break
        conn.close()

    return behave


def reset_after_read() -> Behaviour:
    """Read the whole request, then reset the connection."""

    def behave(conn: Conn) -> None:
        conn.read_head()
        conn.reset()

    return behave


def garbage() -> Behaviour:
    """Read the request and answer with bytes that are not HTTP."""

    def behave(conn: Conn) -> None:
        if conn.read_head() is not None:
            conn.send(b"\x00\x01this is not http\r\n\r\n")
        conn.close()

    return behave


def trickle(interval_s: float, count: int) -> Behaviour:
    """Promise ``count`` bytes and send one every ``interval_s`` seconds."""

    def behave(conn: Conn) -> None:
        if conn.read_head() is not None:
            conn.send(http_response(200, "OK", b"", content_length=count))
            for _ in range(count):
                if conn.wait_for_stop(interval_s):
                    break
                conn.send(b"x")
        conn.close()

    return behave


def plaintext_to_tls_client() -> Behaviour:
    """Answer the first bytes (a TLS ClientHello) with a plaintext HTTP error."""

    def behave(conn: Conn) -> None:
        with contextlib.suppress(OSError):
            conn.sock.recv(4096)
        conn.send(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
        # Keep the connection open until the client closes it: closing first could race with
        # the client's read and turn a clear "wrong version number" into a reset.
        with contextlib.suppress(OSError):
            while conn.sock.recv(4096):
                pass
        conn.close()

    return behave


@dataclass
class LoopbackServer:
    """A threaded TCP server on 127.0.0.1 running ``behaviour`` for every connection."""

    behaviour: Behaviour
    tls: ssl.SSLContext | None = None
    stopping: threading.Event = field(default_factory=threading.Event)
    request_seen: threading.Event = field(default_factory=threading.Event)
    peer_closed: threading.Event = field(default_factory=threading.Event)
    requests: list[RecordedRequest] = field(default_factory=list)
    connections: int = 0
    tls_failures: int = 0
    max_concurrent: int = 0
    max_active_requests: int = 0
    _current: int = 0
    _active: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _listener: socket.socket | None = None
    _threads: list[threading.Thread] = field(default_factory=list)
    port: int = 0

    @property
    def scheme(self) -> str:
        """``https`` when the server terminates TLS, else ``http``."""
        return "https" if self.tls is not None else "http"

    @property
    def origin(self) -> str:
        """``scheme://127.0.0.1:port``."""
        return f"{self.scheme}://{HOST}:{self.port}"

    def record(self, request: RecordedRequest) -> None:
        """Remember a parsed request, and count it as active until ``end_request``."""
        with self._lock:
            self.requests.append(request)
            self._active += 1
            self.max_active_requests = max(self.max_active_requests, self._active)
        self.request_seen.set()

    def end_request(self) -> None:
        """The behaviour is about to answer: the request is no longer in progress.

        Counting on the server side between ``record`` and this call is exact, because a client
        cannot start its next request before it has the answer to this one (the connection
        counter ``max_concurrent`` is not: the client may reconnect before the old handler ends).
        """
        with self._lock:
            self._active -= 1

    def start(self) -> "LoopbackServer":
        """Bind an ephemeral port and start accepting."""
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind((HOST, 0))
        listener.listen(64)
        listener.settimeout(ACCEPT_POLL_S)
        self.port = listener.getsockname()[1]
        self._listener = listener
        thread = threading.Thread(target=self._accept_loop, name="fake-server-accept")
        thread.start()
        self._threads.append(thread)
        return self

    def stop(self) -> None:
        """Stop accepting, release silent connections, join every thread."""
        self.stopping.set()
        # The acceptor may still be publishing a worker it already started.
        # Finish that producer before taking the complete worker snapshot.
        if self._threads:
            self._threads[0].join(JOIN_TIMEOUT_S)
        for thread in list(self._threads[1:]):
            thread.join(JOIN_TIMEOUT_S)
        if self._listener is not None:
            self._listener.close()
        alive = [thread.name for thread in self._threads if thread.is_alive()]
        assert alive == [], f"server threads still alive: {alive}"

    def _accept_loop(self) -> None:
        assert self._listener is not None
        while not self.stopping.is_set():
            try:
                sock, _ = self._listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with self._lock:
                self.connections += 1
                number = self.connections
            worker = threading.Thread(
                target=self._serve, args=(sock, number), name=f"fake-server-conn-{number}"
            )
            worker.start()
            with self._lock:
                self._threads.append(worker)

    def _serve(self, sock: socket.socket, number: int) -> None:
        with self._lock:
            self._current += 1
            self.max_concurrent = max(self.max_concurrent, self._current)
        try:
            if self.tls is not None:
                sock.settimeout(IO_TIMEOUT_S)
                try:
                    sock = self.tls.wrap_socket(sock, server_side=True)
                except (ssl.SSLError, OSError):
                    with self._lock:
                        self.tls_failures += 1
                    sock.close()
                    return
            self.behaviour(Conn(sock, number, self))
        finally:
            try:
                sock.close()
            finally:
                with self._lock:
                    self._current -= 1

    def __enter__(self) -> Self:
        self.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.stop()


def closed_port() -> int:
    """A loopback port with nothing listening on it (bind, read the number, close)."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind((HOST, 0))
    port: int = probe.getsockname()[1]
    probe.close()
    return port
