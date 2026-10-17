"""The stdlib implementation of the seam: ``http.client`` on a worker thread (AR-D-06 fallback).

It adds no dependency and it separates the three phases of EX-41 by construction: ``connect()``
is CONNECT (DNS, TCP and TLS), ``putrequest`` to ``endheaders`` is WRITE, ``getresponse`` and the
body reads are READ (AR-RV-06). One connection per request, ``Connection: close``, no redirect
handling (``http.client`` has none), no retry, TLS verification from ``build_tls_context``, and no
proxy support at all (``http.client`` never reads ``HTTP_PROXY`` and friends).

Threads. ``send`` is a coroutine; the blocking work runs in a thread pool of
``max_concurrent_requests`` threads. The asynchronous side owns the total deadline: when it
expires, or the awaiting task is cancelled, the job is ABORTED: its socket is shut down so the
worker wakes at once, and a worker that finished connecting after the abort never writes a byte.
A name lookup cannot be interrupted, so such a worker may linger until the lookup returns, but it
sends nothing.
"""

import asyncio
import http.client
import socket
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress

from trader.adapters.base.transport.common import FaultFactory, log_outcome
from trader.adapters.base.transport.constants import (
    MS_PER_S,
    READ_CHUNK_BYTES,
    SCHEME_HTTPS,
)
from trader.adapters.base.transport.faults import (
    FaultClass,
    FaultPhase,
    FaultReason,
    TransportClosedError,
    TransportFault,
    classify_connect_error,
    classify_stream_error,
)
from trader.adapters.base.transport.model import (
    Deadlines,
    HttpRequest,
    HttpResponse,
    TransportSettings,
)
from trader.adapters.base.transport.scrub import PatternScrubber, Scrubber
from trader.adapters.base.transport.tls import build_tls_context
from trader.adapters.base.transport.wire import (
    PreparedRequest,
    ResponseHead,
    ascii_reason,
    check_body_length,
    check_response_head,
    is_ignored_interim,
    oversize_fault,
    prepare_request,
    unfold_header_value,
)
from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock


class _WireResponse(http.client.HTTPResponse):
    """``HTTPResponse`` that keeps what the peer wrote and reads past interim responses.

    ``http.client`` turns the version token into 10 or 11 (``HTTP/1.2`` becomes 11, ``HTTP/0.9``
    becomes 10) and returns the first interim response other than 100 as the final one, which is
    not what ``httpx2`` does. Both are decided in ``_read_status``, the one place that sees the
    status line, so the shared head check judges the token the peer sent and the response it is
    given is the final one. ``_read_status`` is an undocumented hook of ``http.client`` and
    typeshed does not know it: if a Python release renames it, every request ends in a fault (the
    ``super()`` call fails) and the contract suite (``test_response_heads.py``) fails, so the
    change cannot pass unnoticed.
    """

    wire_version: str = ""

    def _read_status(self) -> tuple[str, int, str]:
        while True:
            version, status, reason = super()._read_status()  # type: ignore[misc]
            if not is_ignored_interim(status):
                self.wire_version = version
                return version, status, reason
            http.client.parse_headers(self.fp)


def _version_token(response: http.client.HTTPResponse) -> str:
    """The version token the peer wrote, or empty if ``response`` did not keep it.

    Empty is refused by the head check (it is not HTTP/1.0 or HTTP/1.1), so a response object that
    is not a ``_WireResponse`` fails closed instead of passing as whatever ``http.client`` made
    of the token.
    """
    return response.wire_version if isinstance(response, _WireResponse) else ""


class _Job:
    """One request in flight: shared between the awaiting coroutine and its worker thread.

    The two sides meet at ``begin_write`` and ``abort``, which take one lock. Whoever comes first
    wins, and the loser sees it: if the abort wins, the worker is refused the right to write and
    the phase the caller reads is CONNECT (nothing was sent, which is therefore true); if the
    worker wins, the phase the caller reads is already WRITE. Without the lock the caller could
    report "not sent" while the worker was writing.
    """

    def __init__(self, prepared: PreparedRequest, deadlines: Deadlines, start_ns: int) -> None:
        self.prepared = prepared
        self.deadlines = deadlines
        self.start_ns = start_ns
        self.deadline_ns = start_ns + deadlines.total_ms * NS_PER_MS
        self.phase = FaultPhase.CONNECT
        self.aborted = threading.Event()
        self.sock: socket.socket | None = None
        self._lock = threading.Lock()

    def begin_write(self) -> bool:
        """Worker: claim the right to write. False if the job was aborted first."""
        with self._lock:
            if self.aborted.is_set():
                return False
            self.phase = FaultPhase.WRITE
            return True

    def abort(self) -> FaultPhase:
        """Caller: forbid further writes, wake the worker, and return the phase reached."""
        with self._lock:
            self.aborted.set()
            phase = self.phase
        sock = self.sock
        if sock is not None:
            # socket.socket.shutdown, not SSLSocket.shutdown: the latter also drops the SSL object
            # that the worker thread is reading from.
            with suppress(OSError):
                socket.socket.shutdown(sock, socket.SHUT_RDWR)
        return phase


class StdlibHttpTransport:
    """``HttpTransport`` on ``http.client`` and a thread pool."""

    def __init__(
        self,
        settings: TransportSettings,
        clock: Clock,
        scrubber: Scrubber | None = None,
    ) -> None:
        """Create the transport. ``clock`` supplies the monotonic readings for deadlines."""
        self._settings = settings
        self._clock = clock
        self._scrubber: Scrubber = scrubber if scrubber is not None else PatternScrubber()
        self._faults = FaultFactory(self._scrubber)
        self._context = build_tls_context(settings.trust_anchor_file)
        self._executor = ThreadPoolExecutor(
            max_workers=settings.max_concurrent_requests, thread_name_prefix="http-transport"
        )
        self._slots = asyncio.Semaphore(settings.max_concurrent_requests)
        self._jobs: set[_Job] = set()
        self._closed = False

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        """Send ``request`` once; see ``HttpTransport.send``."""
        if self._closed:
            raise TransportClosedError("the transport is closed")
        prepared = prepare_request(request, self._settings)
        job = _Job(prepared, deadlines, self._clock.monotonic_ns())
        guard = asyncio.timeout(deadlines.total_ms / MS_PER_S)
        self._jobs.add(job)
        try:
            async with guard, self._slots:
                loop = asyncio.get_running_loop()
                response = await loop.run_in_executor(self._executor, self._execute, job)
        except TimeoutError:
            if not guard.expired():
                raise
            raise self._faults.build(
                job.abort(), FaultClass.TIMEOUT, FaultReason.DEADLINE_EXPIRED, prepared.description
            ) from None
        finally:
            job.abort()
            self._jobs.discard(job)
        log_outcome(
            self._scrubber,
            prepared.description,
            response.status,
            len(response.body),
            response.elapsed_ms,
        )
        return response

    async def aclose(self) -> None:
        """Abort every job in flight and stop the worker threads. Idempotent."""
        self._closed = True
        for job in tuple(self._jobs):
            job.abort()
        await asyncio.to_thread(self._executor.shutdown, wait=True)

    # --- worker thread -----------------------------------------------------------------------

    def _execute(self, job: _Job) -> HttpResponse:
        prepared = job.prepared
        connection = self._new_connection(prepared, job)
        try:
            self._connect(connection, job)
            self._write(connection, job)
            return self._read(connection, job)
        except TransportFault as fault:
            raise self._faults.rescrub(fault) from None
        finally:
            job.sock = None
            connection.close()

    def _new_connection(self, prepared: PreparedRequest, job: _Job) -> http.client.HTTPConnection:
        host = prepared.host.strip("[]")
        timeout = job.deadlines.connect_ms / MS_PER_S
        connection: http.client.HTTPConnection
        if prepared.scheme == SCHEME_HTTPS:
            connection = http.client.HTTPSConnection(
                host, prepared.port, timeout=timeout, context=self._context
            )
        else:
            connection = http.client.HTTPConnection(host, prepared.port, timeout=timeout)
        connection.response_class = _WireResponse
        return connection

    def _remaining_s(self, job: _Job) -> float:
        left_ns = job.deadline_ns - self._clock.monotonic_ns()
        if left_ns <= 0 or job.aborted.is_set():
            raise self._faults.build(
                job.phase,
                FaultClass.TIMEOUT,
                FaultReason.DEADLINE_EXPIRED,
                job.prepared.description,
            )
        return left_ns / NS_PER_S

    def _connect(self, connection: http.client.HTTPConnection, job: _Job) -> None:
        job.phase = FaultPhase.CONNECT
        self._remaining_s(job)
        try:
            connection.connect()
        except Exception as exc:  # noqa: BLE001 - every error becomes a CONNECT fault
            raise self._connect_fault(exc, job) from None
        job.sock = connection.sock
        self._remaining_s(job)

    def _write(self, connection: http.client.HTTPConnection, job: _Job) -> None:
        prepared = job.prepared
        # The last point at which nothing has left: from here on the first byte may leave.
        if not job.begin_write():
            raise self._faults.build(
                FaultPhase.CONNECT,
                FaultClass.TIMEOUT,
                FaultReason.DEADLINE_EXPIRED,
                prepared.description,
            )
        sock = connection.sock
        try:
            sock.settimeout(min(job.deadlines.write_ms / MS_PER_S, self._remaining_s(job)))
            connection.putrequest("GET", prepared.target, skip_accept_encoding=True)
            for name, value in prepared.headers:
                connection.putheader(name, value)
            connection.endheaders()
        except TransportFault:
            raise
        except Exception as exc:  # noqa: BLE001 - every error becomes a WRITE fault
            raise self._stream_fault(FaultPhase.WRITE, exc, job) from None

    def _read(self, connection: http.client.HTTPConnection, job: _Job) -> HttpResponse:
        job.phase = FaultPhase.READ
        try:
            return self._receive(connection, job)
        except TransportFault:
            raise
        except Exception as exc:  # noqa: BLE001 - every error becomes a READ fault
            raise self._stream_fault(FaultPhase.READ, exc, job) from None

    def _receive(self, connection: http.client.HTTPConnection, job: _Job) -> HttpResponse:
        sock = connection.sock
        read_s = job.deadlines.read_ms / MS_PER_S
        sock.settimeout(min(read_s, self._remaining_s(job)))
        response = connection.getresponse()
        try:
            return self._collect(response, job, sock, read_s)
        finally:
            # Releases the file object that keeps the socket's last reference on every path.
            response.close()

    def _collect(
        self, response: http.client.HTTPResponse, job: _Job, sock: socket.socket, read_s: float
    ) -> HttpResponse:
        prepared = job.prepared
        head = ResponseHead(
            http_version=_version_token(response),
            status=response.status,
            reason=ascii_reason(response.reason),
            headers=tuple(
                (name, unfold_header_value(value)) for name, value in response.getheaders()
            ),
        )
        declared = check_response_head(head, prepared.max_response_bytes, prepared.description)
        body = bytearray()
        # The response closes its file (and with it the socket) after the last byte, so the
        # socket is touched only while the response is open.
        while not response.isclosed():
            sock.settimeout(min(read_s, self._remaining_s(job)))
            chunk = response.read1(READ_CHUNK_BYTES)
            if not chunk:
                break
            body += chunk
            if len(body) > prepared.max_response_bytes:
                raise oversize_fault(prepared.description)
        check_body_length(declared, len(body), prepared.description)
        return HttpResponse(
            status=head.status,
            reason=head.reason,
            http_version=head.http_version,
            headers=head.headers,
            body=bytes(body),
            elapsed_ms=(self._clock.monotonic_ns() - job.start_ns) // NS_PER_MS,
        )

    # --- fault mapping -----------------------------------------------------------------------

    def _connect_fault(self, exc: Exception, job: _Job) -> TransportFault:
        description = job.prepared.description
        if isinstance(exc, TimeoutError):
            return self._faults.build(
                FaultPhase.CONNECT,
                FaultClass.TIMEOUT,
                FaultReason.DEADLINE_EXPIRED,
                description,
                exc,
            )
        fault_class, reason = classify_connect_error(exc)
        return self._faults.build(FaultPhase.CONNECT, fault_class, reason, description, exc)

    def _stream_fault(self, phase: FaultPhase, exc: Exception, job: _Job) -> TransportFault:
        return self._faults.build(phase, *map_stream_exception(exc), job.prepared.description, exc)


def map_stream_exception(exc: BaseException) -> tuple[FaultClass, FaultReason]:
    """Class and reason of an ``http.client`` or socket error after the connection was made.

    The PHASE is not decided here: it is the stage of the worker that raised.
    """
    if isinstance(exc, TimeoutError):
        return FaultClass.TIMEOUT, FaultReason.DEADLINE_EXPIRED
    if isinstance(exc, http.client.RemoteDisconnected | http.client.IncompleteRead):
        return FaultClass.RESET, FaultReason.PEER_CLOSED
    if isinstance(exc, OSError):
        return classify_stream_error(exc)
    if isinstance(exc, http.client.HTTPException):
        return FaultClass.PROTOCOL, FaultReason.MALFORMED_RESPONSE
    return FaultClass.PROTOCOL, FaultReason.UNEXPECTED_ERROR
