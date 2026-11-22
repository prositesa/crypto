"""The default implementation of the seam: ``httpx2`` (AR-T-05, AR-D-06).

``httpx2`` is a young library (AR-T-05), so INV-08 must not depend on its exception classes: the
phase of a fault is taken from the trace events of the HTTP/1.1 layer (``httpcore2``), which say
when the first request byte was about to leave and when the request was fully written, and the
exception is only used for the class (and for the phase only where its name says it: a connect
or write timeout). The phase moves to WRITE BEFORE the first byte is written and to READ only when
the request is completely written, so it errs toward INDETERMINATE. ``httpcore2`` swallows a write
error and goes on to read the response; the phase is still WRITE then, because it never reached
READ.

Settings that matter, all explicit: ``trust_env=False`` (no proxy, ``.netrc`` or CA variable from
the environment), ``follow_redirects=False``, HTTP/1.1 only, a client (and so a connection and a
cookie jar) per request, no keep-alive, the TLS context of ``build_tls_context``, ``Accept-Encoding:
identity`` and the raw body stream (nothing is decoded). The ``httpx2`` logger prints the full URL
of every request at INFO; a scrubbing filter is attached to it for the life of the transport.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Mapping
from contextlib import suppress
from types import FunctionType, MethodType
from typing import Final, cast

import httpx2

from trader.adapters.base.transport.common import FaultFactory, log_outcome
from trader.adapters.base.transport.constants import MS_PER_S, SESSION_KEEPALIVE_EXPIRY_S
from trader.adapters.base.transport.faults import (
    FaultClass,
    FaultPhase,
    FaultReason,
    RequestRefusedError,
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
from trader.adapters.base.transport.protocol import HttpSession
from trader.adapters.base.transport.scrub import PatternScrubber, Scrubber, ScrubbingLogFilter
from trader.adapters.base.transport.tls import build_tls_context
from trader.adapters.base.transport.wire import (
    PreparedRequest,
    ResponseHead,
    ascii_reason,
    check_body_length,
    check_response_head,
    check_session_origin,
    oversize_fault,
    prepare_request,
    session_origin,
)
from trader_domain.clock import NS_PER_MS, Clock

_HTTPX2_LOGGER: Final = "httpx2"
_LATIN1: Final = "latin-1"
# Words in the message of an httpx2 or h11 RemoteProtocolError that mean "the peer closed the
# connection" and not "the peer sent something that is not HTTP". Only the CLASS depends on them;
# the phase never does. If a release changes the wording the contract suite fails.
_PEER_CLOSED_MARKERS: Final = ("disconnected", "closed connection", "incomplete")
# The trace events that open and end the establishment of a connection: the TCP connect and the
# TLS handshake. Inside them the new stream is held only by a local of the library (anyio's
# connect_tcp and httpcore2's start_tls), so a cancellation delivered there leaves it open.
_ESTABLISHMENT_STARTED: Final = frozenset(
    {"connection.connect_tcp.started", "connection.start_tls.started"}
)
_ESTABLISHMENT_ENDED: Final = frozenset(
    {
        "connection.connect_tcp.complete",
        "connection.connect_tcp.failed",
        "connection.start_tls.complete",
        "connection.start_tls.failed",
    }
)


class PhaseTracker:
    """Follows the trace events of one request and says how far it got."""

    def __init__(self) -> None:
        """Start in CONNECT: nothing has been written."""
        self.phase = FaultPhase.CONNECT
        self.connect_attempts = 0
        self._establishing = asyncio.Event()  # set while no TCP connect or TLS handshake runs
        self._establishing.set()

    async def on_event(self, name: str, info: Mapping[str, object]) -> None:
        """The ``trace`` extension callback of httpcore: called with the event name and details.

        It must be a coroutine function because the asynchronous interface awaits it.
        """
        del info
        if name in _ESTABLISHMENT_STARTED:
            self._establishing.clear()
        elif name in _ESTABLISHMENT_ENDED:
            self._establishing.set()
        if name == "connection.connect_tcp.started":
            self.connect_attempts += 1
        elif name == "http11.send_request_headers.started":
            self.phase = FaultPhase.WRITE
        elif name == "http11.send_request_body.complete":
            self.phase = FaultPhase.READ

    def fault_phase(self) -> FaultPhase:
        """The phase reached: CONNECT until the first write attempt, WRITE until the request has
        been written completely, then READ.

        A failed write never reaches READ, because READ is entered only by the event that says the
        request body was sent completely; ``httpcore2`` swallowing a write error and reading on
        therefore still leaves the phase at WRITE.
        """
        return self.phase

    async def establishment_settled(self) -> None:
        """Return once no TCP connect or TLS handshake of this request is running."""
        while not self._establishing.is_set():
            await self._establishing.wait()


def map_httpx2_exception(
    exc: BaseException, tracker: PhaseTracker
) -> tuple[FaultPhase, FaultClass, FaultReason]:
    """Phase, class and reason for an exception of ``httpx2`` (or the loop) during one request."""
    phase = tracker.fault_phase()
    if isinstance(exc, httpx2.WriteTimeout):
        return FaultPhase.WRITE, FaultClass.TIMEOUT, FaultReason.DEADLINE_EXPIRED
    if isinstance(exc, httpx2.TimeoutException | TimeoutError):
        return phase, FaultClass.TIMEOUT, FaultReason.DEADLINE_EXPIRED
    if phase is FaultPhase.CONNECT:
        # Nothing was written: whatever the exception class, this is a connection failure.
        return (FaultPhase.CONNECT, *classify_connect_error(exc))
    return (phase, *_classify_after_connect(exc))


def _classify_after_connect(exc: BaseException) -> tuple[FaultClass, FaultReason]:
    if isinstance(exc, httpx2.RemoteProtocolError):
        text = str(exc).lower()
        if any(marker in text for marker in _PEER_CLOSED_MARKERS):
            return FaultClass.RESET, FaultReason.PEER_CLOSED
        return FaultClass.PROTOCOL, FaultReason.MALFORMED_RESPONSE
    if isinstance(exc, httpx2.NetworkError | OSError):
        return classify_stream_error(exc)
    return FaultClass.PROTOCOL, FaultReason.UNEXPECTED_ERROR


async def _send_settling_establishment(
    client: httpx2.AsyncClient, request: httpx2.Request, tracker: PhaseTracker
) -> httpx2.Response:
    """``client.send`` of ``request``, never cancelled inside the establishment of its connection.

    anyio's ``connect_tcp`` drops a socket it has already connected when its task is cancelled
    before it returns (measured DIAG-LEAKOWNER-4c22b653-B: the market marks job, cancelled while
    its mark poll was in ``connect_tcp``, left the connected socket open until garbage
    collection), and httpcore2's ``start_tls`` closes its stream only on an ``Exception``. The
    send therefore runs in its own task: a cancellation or deadline of the caller waits until no
    connect or handshake runs (each is bounded by the request's connect deadline), then cancels
    the send, which closes the connection, and is raised unchanged.
    """
    sending = asyncio.create_task(client.send(request, stream=True, follow_redirects=False))
    try:
        return await asyncio.shield(sending)
    except BaseException:
        retiring = asyncio.create_task(_retire_send(sending, tracker))
        while not retiring.done():
            # A repeated cancellation of the caller must not leave the send unretired.
            with suppress(asyncio.CancelledError):
                await asyncio.shield(retiring)
        raise


async def _retire_send(sending: asyncio.Task[httpx2.Response], tracker: PhaseTracker) -> None:
    """Cancel ``sending`` outside an establishment, wait for its end, close what it returned."""
    if not sending.done():
        await tracker.establishment_settled()
        sending.cancel()
    await asyncio.wait((sending,))
    if sending.cancelled() or sending.exception() is not None:
        return
    with suppress(Exception):  # closing must not hide the cause of the retirement
        await sending.result().aclose()


class _Holder:
    """What a session keeps between its requests: its origin and its client (and connection)."""

    def __init__(self, origin: str) -> None:
        self.origin = origin
        self.client: httpx2.AsyncClient | None = None
        self.busy = False
        self.closed = False


class _Httpx2Session:
    """``HttpSession`` on ``httpx2``: the transport does the work, this holds the state."""

    def __init__(self, transport: "Httpx2Transport", holder: _Holder) -> None:
        self._transport = transport
        self._holder = holder

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        """Send ``request`` on the session's connection; see ``HttpSession.send``."""
        return await self._transport.send_in_session(self._holder, request, deadlines)

    async def aclose(self) -> None:
        """End the session; see ``HttpSession.aclose``."""
        await self._transport.close_session(self._holder)


class Httpx2Transport:
    """``HttpTransport`` on ``httpx2``."""

    def __init__(
        self,
        settings: TransportSettings,
        clock: Clock,
        scrubber: Scrubber | None = None,
    ) -> None:
        """Create the transport. ``clock`` supplies the monotonic readings for ``elapsed_ms``."""
        self._settings = settings
        self._clock = clock
        self._scrubber: Scrubber = scrubber if scrubber is not None else PatternScrubber()
        self._faults = FaultFactory(self._scrubber)
        self._context = build_tls_context(settings.trust_anchor_file)
        self._slots = asyncio.Semaphore(settings.max_concurrent_requests)
        self._log_filter = ScrubbingLogFilter(self._scrubber)
        logging.getLogger(_HTTPX2_LOGGER).addFilter(self._log_filter)
        self._in_flight = 0
        self._idle = asyncio.Event()
        self._idle.set()
        self._holders: set[_Holder] = set()
        self._closed = False

    async def send(self, request: HttpRequest, deadlines: Deadlines) -> HttpResponse:
        """Send ``request`` once; see ``HttpTransport.send``."""
        if self._closed:
            raise TransportClosedError("the transport is closed")
        prepared = prepare_request(request, self._settings)

        def exchange(tracker: PhaseTracker, start_ns: int) -> Awaitable[HttpResponse]:
            return self._exchange(prepared, deadlines, tracker, start_ns)

        return await self._guarded(prepared, deadlines, exchange)

    def open_session(self, origin: str) -> HttpSession:
        """A session to ``origin``: sequential GETs on one kept-alive connection."""
        if self._closed:
            raise TransportClosedError("the transport is closed")
        holder = _Holder(session_origin(origin, self._settings))
        self._holders.add(holder)
        return _Httpx2Session(self, holder)

    async def send_in_session(
        self, holder: _Holder, request: HttpRequest, deadlines: Deadlines
    ) -> HttpResponse:
        """One request of a session. Called by ``_Httpx2Session``; the checks are made here."""
        if self._closed or holder.closed:
            raise TransportClosedError("the session is closed")
        check_session_origin(request, holder.origin)
        if holder.busy:
            raise RequestRefusedError("a session carries one request at a time")
        prepared = prepare_request(request, self._settings, keep_alive=True)

        async def exchange(tracker: PhaseTracker, start_ns: int) -> HttpResponse:
            client = holder.client
            if client is None:
                client = holder.client = self._new_client(keep_alive=True)
            try:
                return await self._send_on(client, prepared, deadlines, tracker, start_ns)
            except BaseException:
                # A fault, a deadline or a cancellation: this connection is never used again.
                await self._drop_client(holder)
                raise
            finally:
                client.cookies.clear()

        holder.busy = True
        try:
            return await self._guarded(prepared, deadlines, exchange)
        finally:
            holder.busy = False

    async def close_session(self, holder: _Holder) -> None:
        """End a session: close its client, which aborts a request in flight. Idempotent."""
        holder.closed = True
        self._holders.discard(holder)
        await self._drop_client(holder)

    @staticmethod
    async def _drop_client(holder: _Holder) -> None:
        client, holder.client = holder.client, None
        if client is not None:
            with suppress(Exception):  # closing must not hide the fault that caused it
                await client.aclose()

    async def aclose(self) -> None:
        """Refuse new requests, let those in flight end within their deadlines. Idempotent."""
        self._closed = True
        await self._idle.wait()
        for holder in tuple(self._holders):
            await self.close_session(holder)
        logging.getLogger(_HTTPX2_LOGGER).removeFilter(self._log_filter)

    async def _guarded(
        self,
        prepared: PreparedRequest,
        deadlines: Deadlines,
        exchange: Callable[[PhaseTracker, int], Awaitable[HttpResponse]],
    ) -> HttpResponse:
        """Run ``exchange`` under the total deadline; the body of every ``send``."""
        tracker = PhaseTracker()
        start_ns = self._clock.monotonic_ns()
        guard = asyncio.timeout(deadlines.total_ms / MS_PER_S)
        self._in_flight += 1
        self._idle.clear()
        try:
            async with guard, self._slots:
                response = await exchange(tracker, start_ns)
        except TransportFault as fault:
            raise self._faults.rescrub(fault) from None
        except Exception as exc:  # noqa: BLE001 - every error becomes a fault
            expired = isinstance(exc, TimeoutError) and guard.expired()
            raise self._to_fault(exc, tracker, prepared, expired=expired) from None
        finally:
            self._in_flight -= 1
            if self._in_flight == 0:
                self._idle.set()
        log_outcome(
            self._scrubber,
            prepared.description,
            response.status,
            len(response.body),
            response.elapsed_ms,
        )
        return response

    def _new_client(self, *, keep_alive: bool) -> httpx2.AsyncClient:
        """A client that follows nothing, trusts nothing from the environment and pools one
        connection: kept for a session (``keep_alive``), dropped after one request otherwise."""
        return httpx2.AsyncClient(
            verify=self._context,
            trust_env=False,
            http1=True,
            http2=False,
            follow_redirects=False,
            limits=httpx2.Limits(
                max_connections=1,
                max_keepalive_connections=1 if keep_alive else 0,
                keepalive_expiry=SESSION_KEEPALIVE_EXPIRY_S,
            ),
        )

    async def _exchange(
        self,
        prepared: PreparedRequest,
        deadlines: Deadlines,
        tracker: PhaseTracker,
        start_ns: int,
    ) -> HttpResponse:
        async with self._new_client(keep_alive=False) as client:
            return await self._send_on(client, prepared, deadlines, tracker, start_ns)

    async def _send_on(
        self,
        client: httpx2.AsyncClient,
        prepared: PreparedRequest,
        deadlines: Deadlines,
        tracker: PhaseTracker,
        start_ns: int,
    ) -> HttpResponse:
        timeout = httpx2.Timeout(
            connect=deadlines.connect_ms / MS_PER_S,
            read=deadlines.read_ms / MS_PER_S,
            write=deadlines.write_ms / MS_PER_S,
            pool=None,
        )
        request = client.build_request(
            "GET",
            prepared.url,
            headers=list(prepared.headers),
            timeout=timeout,
            extensions={"trace": tracker.on_event},
        )
        response = await _send_settling_establishment(client, request, tracker)
        try:
            return await self._collect(response, prepared, start_ns)
        finally:
            await response.aclose()

    async def _collect(
        self, response: httpx2.Response, prepared: PreparedRequest, start_ns: int
    ) -> HttpResponse:
        headers = tuple(
            (name.decode(_LATIN1), value.decode(_LATIN1)) for name, value in response.headers.raw
        )
        # h11 has already refused most hostile heads and unfolded obsolete line folds; the shared
        # check judges what is left in the same way as it does for the stdlib implementation.
        head = ResponseHead(
            http_version=response.http_version,
            status=response.status_code,
            reason=ascii_reason(response.reason_phrase),
            headers=headers,
        )
        declared = check_response_head(head, prepared.max_response_bytes, prepared.description)
        body = bytearray()
        async for chunk in response.aiter_raw():
            body += chunk
            if len(body) > prepared.max_response_bytes:
                raise oversize_fault(prepared.description)
        check_body_length(declared, len(body), prepared.description)
        frozen_body = bytes(body)
        body_available_mono_ns = self._clock.monotonic_ns()
        return HttpResponse(
            status=head.status,
            reason=head.reason,
            http_version=head.http_version,
            headers=head.headers,
            body=frozen_body,
            elapsed_ms=(body_available_mono_ns - start_ns) // NS_PER_MS,
            body_available_mono_ns=body_available_mono_ns,
        )

    def _to_fault(
        self, exc: Exception, tracker: PhaseTracker, prepared: PreparedRequest, *, expired: bool
    ) -> TransportFault:
        if expired:
            return self._faults.build(
                tracker.fault_phase(),
                FaultClass.TIMEOUT,
                FaultReason.DEADLINE_EXPIRED,
                prepared.description,
            )
        phase, fault_class, reason = map_httpx2_exception(exc, tracker)
        return self._faults.build(phase, fault_class, reason, prepared.description, exc)


# Original shared-clock public read transport; no connection is opened here.
_PAPER_FUNDING_TRANSPORT_METHODS = tuple(
    (name, vars(Httpx2Transport)[name])
    for name in (
        "__init__",
        "send",
        "_guarded",
        "_new_client",
        "_exchange",
        "_send_on",
        "_collect",
        "_to_fault",
    )
)


# Capture at the implementation's completion, before any consumer can replace a
# class alias or method. These witnesses describe originals; they create no
# transport and grant no Source, financial or request permission.
_PAPER_FUNDING_TRANSPORT_CLASS: Final = Httpx2Transport
_PAPER_FUNDING_TRANSPORT_ANNOTATIONS: Final = frozenset(
    {"__annotations__", "__annotate__", "__annotate_func__"}
)
_PAPER_FUNDING_TRANSPORT_NAMESPACE: Final = tuple(
    (name, value)
    for name, value in vars(Httpx2Transport).items()
    if name not in _PAPER_FUNDING_TRANSPORT_ANNOTATIONS
)
_PAPER_FUNDING_TRANSPORT_FUNCTIONS: Final = tuple(
    (
        name,
        value,
        value.__code__,
        value.__globals__,
        value.__defaults__,
        value.__kwdefaults__,
        value.__closure__,
    )
    for name, value in vars(Httpx2Transport).items()
    if type(value) is FunctionType
)


def _original_paper_funding_transport_state(owner: object) -> tuple[Clock, bool]:
    """Read original transport metadata after its defining witnesses, without I/O."""
    kind = _PAPER_FUNDING_TRANSPORT_CLASS
    if Httpx2Transport is not kind or type(owner) is not kind:
        raise TypeError("PAPER_TRANSPORT_ORIGINAL_KIND_REQUIRED")
    namespace = vars(kind)
    actual_names = set(namespace) - _PAPER_FUNDING_TRANSPORT_ANNOTATIONS
    if actual_names != {name for name, _value in _PAPER_FUNDING_TRANSPORT_NAMESPACE} or any(
        namespace.get(name) is not value for name, value in _PAPER_FUNDING_TRANSPORT_NAMESPACE
    ):
        raise ValueError("PAPER_TRANSPORT_ORIGINAL_METHOD_CHANGED")
    for (
        name,
        function,
        code,
        globals_,
        defaults,
        kwdefaults,
        closure,
    ) in _PAPER_FUNDING_TRANSPORT_FUNCTIONS:
        if (
            function.__code__ is not code
            or function.__globals__ is not globals_
            or function.__defaults__ is not defaults
            or function.__kwdefaults__ is not kwdefaults
            or function.__closure__ is not closure
        ):
            raise ValueError("PAPER_TRANSPORT_ORIGINAL_METHOD_CHANGED")
        bound = getattr(owner, name)
        if (
            type(bound) is not MethodType
            or bound.__self__ is not owner
            or bound.__func__ is not function
        ):
            raise ValueError("PAPER_TRANSPORT_ORIGINAL_METHOD_CHANGED")
    try:
        clock = object.__getattribute__(owner, "_clock")
        closed = object.__getattribute__(owner, "_closed")
    except AttributeError as error:
        raise ValueError("PAPER_TRANSPORT_ORIGINAL_STATE_CHANGED") from error
    if type(closed) is not bool:
        raise ValueError("PAPER_TRANSPORT_ORIGINAL_STATE_CHANGED")
    return cast("Clock", clock), closed


_PAPER_FUNDING_TRANSPORT_STATE_ROLE: Final = (
    _original_paper_funding_transport_state,
    _original_paper_funding_transport_state.__code__,
    _original_paper_funding_transport_state.__globals__,
)
