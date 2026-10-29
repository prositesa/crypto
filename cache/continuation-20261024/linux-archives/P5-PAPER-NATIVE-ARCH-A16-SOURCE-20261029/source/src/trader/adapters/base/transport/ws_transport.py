"""The WebSocket implementation of the stream seam: the ONLY module that imports ``websockets``.

Owner document: ARCHITECTURE.md AR-D-06 (the seam), AR-T-05 (the library, pinned ``websockets``
    17.2) and AR-L-01; research/binance.md BX-RL-06 (10 incoming messages per second); the Phase 3
    design of 2026-10-10 (decisions D3 to D8, D17) with the library behaviour measured on this PC.
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Public streams only: a connection goes to an origin
    of the allow-list and one of the two ``StreamRoute`` paths, nothing else; the session can
    receive text frames and send three kinds of control message (subscribe, unsubscribe, list). No
    private route, no key, no signature, no user-data stream exists here.

What this module decides, and why (LIVE 2026-10-10 on Windows 11 and CPython 3.14.6; the facts
that depend on the operating system re-measured on 2026-10-15 on Linux, the product's only
platform: kernel 6.6, CPython 3.14.8, the default selector loop, in the x86_64 runner):

* EVERY option of ``connect`` is explicit. ``proxy=None`` because the library otherwise reads
  ``HTTPS_PROXY`` and the other proxy variables silently; ``ssl`` is the project context of
  ``tls.build_tls_context`` (this module imports no TLS module); no extra header, origin or
  sub-protocol; ``compression`` follows the settings; ``ping_interval=None`` and
  ``ping_timeout=None`` because the library closes with 1011 when OUR consumer is slow and does not
  count data as a pong (decision D6): a silent peer is found by the canary watchdog of the market
  data hub, not here. The one exception is a route whose dialect pings at the WebSocket protocol
  level (Kraken plan KR4: Kraken closes a connection that sent no ping for 60 s):
  ``ping_interval`` is then ``stream_policy.keepalive_interval_s`` (the settings'
  ``protocol_ping_s``, 30 s by default), so the library's keepalive sends an empty Ping frame at
  that interval, and ``ping_timeout`` stays None, so a slow consumer or a late Pong never closes
  the connection (the Kraken heartbeat feed proves it alive, for the hub's watchdog). No method
  of a session sends a Ping; ``max_size`` bounds the inflated message (a zip bomb ends the session);
  ``max_queue`` is bounded (a stalled consumer buffered 100 MB in a second with ``None``; with
  ``MAX_QUEUE_HIGH`` the library stops reading at 65 to 74 queued 16 KiB messages on Linux);
  ``happy_eyeballs_delay=None``: the addresses of a name are tried one after the other, never
  raced (``asyncio.staggered``: when a raced connect is cancelled, or the open timeout fires, a few
  loop turns after a TCP connection was made, the connected socket is dropped without being
  closed and the peer keeps an idle connection; on Windows reproduced at 4 of 10 cancel points and
  by a loop stall of 150 ms or more under a 100 ms open timeout; on Linux at the cancel turns 5 to
  8 of test_ws_transport_cancel.py, 12 of 12 for ws and for wss, but not by a loop stall; none
  with ``None``). The price: a dead first address of a name costs the OS refusal before the next
  address is tried, on Linux 0.03 to 0.16 ms for a closed loopback port (0.4 to 1.1 ms through
  this transport for ``localhost``, whose ::1 is refused first; Windows took 2.03 s). The
  reconnect supervisor backs off anyway and the production hosts are single names that answer;
  ``proto`` is the TCP protocol number, because asyncio sets ``TCP_NODELAY`` only when the address
  carries it: glibc ``getaddrinfo`` answers 6 for a name (Linux: no-delay 1 with and without
  it), but a resolver that answers 0 (Windows did: no-delay 0 without it, 1 with it) would leave
  no-delay off.
* A redirect is never followed: ``process_redirect`` hands the 3xx answer back as the error, which
  becomes the fault REDIRECT_REFUSED. The library's own redirect rules would follow it.
* A frame is stamped with the injected clock right after ``recv`` returns, public API only
  (decision D4). The cost is 71 to 86 microseconds idle on loopback against a clock uncertainty of
  about 147 ms; consumer lag is measured elsewhere.
* ``close`` sends Close 1000, waits at most ``close_ms`` and ALWAYS aborts the socket afterwards:
  a cancelled or timed-out close leaves the connection in CLOSING with the TCP socket open and
  nothing in the library ever ends it (LIVE), and the exchange keeps TCP open for 4.8 to 5.9 s
  after echoing Close.
* Nothing is retried, followed, reconnected or interpreted here. The library's reconnect
  iterator, ``recv_streaming`` and the ``async with`` form of ``connect`` (whose exit sends 1011 on
  any exception) are not used, and neither is any private hook of the library.
* Faults carry fixed ASCII words and codes, never the library message (it can hold a URL). The
  library logs every frame and the full request line at DEBUG, which would show a query string; it
  receives the pinned logger of ``ws_logger`` (level WARNING of its own), so a ``DEBUG`` root logger
  elsewhere in the program cannot switch that on. This module logs nothing itself.
* One reader: a second ``receive`` while one is waiting is refused with ``REFUSED_SINGLE_READER``
  (the library would raise its own ``ConcurrencyError`` out of the seam).
* ``aclose`` also ends the connects that are still under way: each is a task that ``aclose``
  cancels, and the caller of that connect gets ``StreamClosedError``, not a late open timeout.

Known limits.

* When the PEER sends Close and then keeps the TCP connection open, ``recv`` ends only when the TCP
  connection ends, because the library has no deadline for that case. ``receive`` then raises the
  SERVER_CLOSE fault late (measured on loopback: 8 s with the library defaults, review of
  2026-10-10); the hub's canary watchdog aborts a session that is silent for longer than its limit,
  which ends it at once. The watchdog must cover "Close frame received, TCP kept open, no data".
* A ping flood (LIVE-style test: 200,000 empty pings, 400 KB on the wire, sent in 0.09 s) kept the
  event loop busy for up to 2.8 s on Windows and 0.95 s in the Linux x86_64 runner (the router's
  cores are slower; not measured there), because the library parses every ping and writes a pong
  inside its ``data_received`` callback. Nothing in this module can bound it through the public
  API. It is an accepted limit of a peer that is already authenticated by TLS; the loop-lag
  monitor of the hub reports a multi-second lag as a feed fault (rule MD-08).
* ``send_control`` has no deadline of its own and a cancelled call is indeterminate: with a peer
  that stops reading it blocked after about 245 KB unread on Windows and 4.2 MB on Linux (the
  loopback buffers of the kernel grow to several MB), and when the blocked call is cancelled the
  frame is nevertheless delivered in full. The caller wraps it in ``asyncio.timeout`` and aborts
  the session or repeats the request idempotently.
* A fragmented message is held as a list of fragments until it is complete: 1-byte continuation
  frames cost about 65 times the size cap of client memory per session (tracemalloc, review of
  2026-10-10), so the cap is 1 MiB and at most 8 sessions exist.
"""

import asyncio
import contextlib
from typing import Any, Final

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import (
    ConnectionClosed,
    InvalidHandshake,
    InvalidMessage,
    InvalidStatus,
    PayloadTooBig,
    WebSocketException,
)
from websockets.frames import CloseCode
from websockets.protocol import State

from trader.adapters.base.transport.constants import MS_PER_S
from trader.adapters.base.transport.faults import (
    RequestRefusedError,
    classify_stream_open_error,
    is_peer_reset,
)
from trader.adapters.base.transport.scrub import PatternScrubber, Scrubber
from trader.adapters.base.transport.stream_model import StreamSettings
from trader.adapters.base.transport.stream_policy import (
    REFUSED_TLS_CONTEXT,
    check_session_ceiling,
    check_target,
    is_secure,
    keepalive_interval_s,
    parse_retry_after,
    require_control,
)
from trader.adapters.base.transport.tls import build_tls_context
from trader.adapters.base.transport.ws_logger import library_logger
from trader_domain.clock import Clock
from trader_domain.stream_seam import (
    CLOSE_CODE_ABNORMAL,
    MAX_REDIRECT_STATUS,
    MIN_REDIRECT_STATUS,
    REFUSED_CONTROL_RATE,
    REFUSED_SINGLE_READER,
    CloseInfo,
    CloseInitiator,
    ControlRateLimiter,
    StreamClosedError,
    StreamControl,
    StreamDeadlines,
    StreamFault,
    StreamFaultClass,
    StreamFaultPhase,
    StreamFaultReason,
    StreamFrame,
    StreamRefusedError,
    StreamTarget,
    encode_control,
)

TCP_PROTOCOL_NUMBER: Final = 6
"""IANA protocol number of TCP (the value of ``socket.IPPROTO_TCP``, written out so that this
module needs no ``socket`` import). Passed as ``proto`` so that asyncio sets ``TCP_NODELAY``."""

MAX_QUEUE_HIGH: Final = 64
MAX_QUEUE_LOW: Final = 16
"""Engineering bound, no document id: messages the library keeps unread before it stops reading the
socket, and the level at which it starts again. The library default of 16 with overshoot is too
tight for the burst rate of ``!bookTicker`` (about 100 messages a second); ``None`` is unbounded."""

SETTLE_S: Final = 1.0
"""Engineering bound, no document id: how long a close or ``aclose`` waits, after the socket was
aborted, for the library to see the connection end (it is one loop turn in practice)."""

COMPRESSION_DEFLATE: Final = "deflate"
PERMESSAGE_DEFLATE: Final = "permessage-deflate"
RETRY_AFTER_HEADER: Final = "Retry-After"


class _NoRedirectConnect(connect):
    """``connect`` that never follows a redirect: the 3xx answer is raised as the error."""

    def process_redirect(self, exc: Exception) -> Exception | str:
        """Hand the answer back as the error; the library then re-raises it."""
        return exc


def _abort_when_opened(task: asyncio.Task[ClientConnection]) -> None:
    """Abort the connection of a connect task whose caller went away (hardening finding H3-F2).

    A finished task that opened a connection has it aborted now; a task that is still running gets
    a callback that does the same when it ends. A task that failed or was cancelled has nothing to
    close: its error is read so that asyncio does not report it as never retrieved.
    """
    if not task.done():
        task.add_done_callback(_abort_when_opened)
        return
    if task.cancelled() or task.exception() is not None:
        return
    with contextlib.suppress(OSError, RuntimeError):
        task.result().transport.abort()


class _FaultBuilder:
    """Builds the faults of the transport; every text goes through the scrubber first."""

    def __init__(self, scrubber: Scrubber) -> None:
        self._scrubber = scrubber

    def build(
        self,
        phase: StreamFaultPhase,
        fault_class: StreamFaultClass,
        reason: StreamFaultReason,
        detail: str,
        *,
        close_code: int | None = None,
        http_status: int | None = None,
        retry_after_s: int | None = None,
    ) -> StreamFault:
        """A fault with a scrubbed text."""
        return StreamFault(
            phase,
            fault_class,
            reason,
            self._scrubber.scrub(detail),
            close_code=close_code,
            http_status=http_status,
            retry_after_s=retry_after_s,
        )

    def replay(self, fault: StreamFault) -> StreamFault:
        """A fresh fault equal to ``fault``, so a traceback does not grow when it is re-raised."""
        return StreamFault(
            fault.phase,
            fault.fault_class,
            fault.reason,
            fault.detail,
            close_code=fault.close_code,
            http_status=fault.http_status,
            retry_after_s=fault.retry_after_s,
        )


class WebSocketStreamSession:
    """One established connection (implements ``trader_domain.stream_seam.StreamSession``).

    One task reads (``receive``); any task may send control messages, close or abort. The state
    machine is: running, then ended by the PEER or the protocol (a fault, sticky, replayed by every
    later ``receive``) or ended by the CALLER (``close`` or ``abort``: a ``receive`` that was
    already waiting raises LOCAL_CLOSE once, a later one raises ``StreamClosedError``).
    """

    def __init__(
        self,
        connection: ClientConnection,
        clock: Clock,
        limiter: ControlRateLimiter,
        faults: _FaultBuilder,
        close_s: float,
    ) -> None:
        self._connection = connection
        self._clock = clock
        self._limiter = limiter
        self._faults = faults
        self._close_s = close_s
        self._frames = 0
        self._bytes = 0
        self._fault: StreamFault | None = None
        self._info: CloseInfo | None = None
        self._closed_by_caller = False
        self._reading = False
        self._close_lock = asyncio.Lock()
        self._compression = any(
            extension.name == PERMESSAGE_DEFLATE for extension in connection.protocol.extensions
        )

    # --- state --------------------------------------------------------------------------------

    @property
    def frames_received(self) -> int:
        """Frames handed out by ``receive`` so far (equals the last sequence number)."""
        return self._frames

    @property
    def bytes_received(self) -> int:
        """Sum of ``size_bytes`` of the frames handed out so far."""
        return self._bytes

    @property
    def negotiated_compression(self) -> bool:
        """True if the server agreed to permessage-deflate."""
        return self._compression

    @property
    def ended(self) -> bool:
        """True once the connection is over for any reason, even if ``receive`` has not seen it."""
        return (
            self._info is not None
            or self._fault is not None
            or self._connection.protocol.state is not State.OPEN
        )

    @property
    def closed(self) -> bool:
        """True once the session has a final ``CloseInfo`` (it no longer counts as live)."""
        return self._info is not None

    @property
    def alive(self) -> bool:
        """False once the library has seen the connection end (the transport forgets it then)."""
        return self._connection.protocol.state is not State.CLOSED

    # --- receiving ----------------------------------------------------------------------------

    async def receive(self) -> StreamFrame:
        """The next text frame, stamped immediately after it was received.

        Cancelling the call loses and duplicates nothing (``recv`` is cancel-safe and nothing is
        awaited after it returns). A binary frame, invalid UTF-8, an oversize message, a protocol
        violation, a Close frame or the end of the TCP connection ends the session with a fault.
        """
        if self._closed_by_caller:
            raise StreamClosedError("the session was closed")
        if self._fault is not None:
            raise self._faults.replay(self._fault)
        if self._reading:
            raise StreamRefusedError(REFUSED_SINGLE_READER, "another receive is already waiting")
        self._reading = True
        try:
            message = await self._connection.recv()
        except ConnectionClosed as exc:
            raise self._end_by_closed(exc) from None
        finally:
            self._reading = False
        mono_ns = self._clock.monotonic_ns()
        utc_ns = self._clock.now_utc_ns()
        if isinstance(message, bytes):
            raise self._end_by_fault(
                self._faults.build(
                    StreamFaultPhase.LIVE,
                    StreamFaultClass.PROTOCOL,
                    StreamFaultReason.BAD_FRAME,
                    "binary frame",
                ),
                CloseInfo(None, CloseInitiator.LOCAL, clean=False),
            )
        size = len(message.encode("utf-8"))
        frame = StreamFrame(message, mono_ns, utc_ns, self._frames + 1, size)
        self._frames += 1
        self._bytes += size
        return frame

    def _end_by_fault(self, fault: StreamFault, info: CloseInfo) -> StreamFault:
        """Remember the sticky fault and the close info, and end the connection for good."""
        self._fault = fault
        if self._info is None:
            self._info = info
        self._abort_transport()
        return fault

    def _end_by_closed(self, exc: ConnectionClosed) -> StreamFault:
        """The fault for a ``recv`` that raised ``ConnectionClosed``."""
        if self._closed_by_caller:
            return self._faults.build(
                StreamFaultPhase.CLOSE,
                StreamFaultClass.RESET,
                StreamFaultReason.LOCAL_CLOSE,
                "the session was closed locally",
            )
        parser_exc = self._connection.protocol.parser_exc
        sent = exc.sent
        build = self._faults.build
        if exc.rcvd is not None:
            fault = build(
                StreamFaultPhase.LIVE,
                StreamFaultClass.SERVER_CLOSE,
                StreamFaultReason.SERVER_CLOSE_CODE,
                "the server closed the connection",
                close_code=int(exc.rcvd.code),
            )
        elif isinstance(parser_exc, PayloadTooBig):
            fault = build(
                StreamFaultPhase.LIVE,
                StreamFaultClass.PROTOCOL,
                StreamFaultReason.FRAME_TOO_LARGE,
                "message exceeds the size cap",
                close_code=int(CloseCode.MESSAGE_TOO_BIG),
            )
        elif sent is not None and sent.code == CloseCode.INVALID_DATA:
            fault = build(
                StreamFaultPhase.LIVE,
                StreamFaultClass.PROTOCOL,
                StreamFaultReason.BAD_FRAME,
                "text frame is not valid UTF-8",
                close_code=int(CloseCode.INVALID_DATA),
            )
        elif parser_exc is not None and not isinstance(parser_exc, EOFError):
            fault = build(
                StreamFaultPhase.LIVE,
                StreamFaultClass.PROTOCOL,
                StreamFaultReason.PROTOCOL_ERROR,
                "the server broke the WebSocket protocol",
                close_code=int(sent.code if sent is not None else CloseCode.PROTOCOL_ERROR),
            )
        else:
            fault = build(
                StreamFaultPhase.LIVE,
                StreamFaultClass.RESET,
                (
                    StreamFaultReason.PEER_RESET
                    if is_peer_reset(exc)
                    else StreamFaultReason.PEER_EOF
                ),
                "the connection ended without a close frame",
                close_code=CLOSE_CODE_ABNORMAL,
            )
        return self._end_by_fault(fault, self._info_after_peer_end())

    # --- sending ------------------------------------------------------------------------------

    async def send_control(self, control: StreamControl) -> None:
        """Put exactly ``encode_control(control)`` on the wire, as one text frame.

        Raises:
            StreamRefusedError: ``control`` is not a ``StreamControl``, or more than the limit of
                control messages per second would go out; nothing was sent and nothing is queued.
            StreamClosedError: the session has ended.
        """
        checked = require_control(control)
        if self.ended:
            raise StreamClosedError("the session has ended")
        if not self._limiter.try_acquire():
            raise StreamRefusedError(REFUSED_CONTROL_RATE, "control frame rate exceeded")
        try:
            await self._connection.send(encode_control(checked))
        except ConnectionClosed:
            raise StreamClosedError("the session has ended") from None

    # --- ending -------------------------------------------------------------------------------

    async def close(self) -> CloseInfo:
        """Close with code 1000, wait at most ``close_ms``, then always abort. Idempotent.

        Once ``close`` has started, a cancelled call still aborts the socket before the
        cancellation propagates. A task that is cancelled before its first step never runs it, so
        a caller that cancels tasks also calls ``abort`` (synchronous) in its cleanup path.
        """
        async with self._close_lock:
            if self._info is not None:
                return self._info
            if self._peer_ended():
                self._info = self._info_after_peer_end()
                self._abort_transport()
                await self._settle()
                return self._info
            self._closed_by_caller = True
            try:
                async with asyncio.timeout(self._close_s):
                    await self._connection.close(CloseCode.NORMAL_CLOSURE)
            except (OSError, WebSocketException):
                pass  # a timeout is an OSError; nothing to report, the finally block aborts
            finally:
                if self._info is None:
                    self._info = self._info_after_caller_end()
                self._abort_transport()
            await self._settle()
            return self._info

    def abort(self) -> None:
        """End the session now without waiting. Synchronous, idempotent, never raises."""
        if self._info is None:
            if self._peer_ended():
                self._info = self._info_after_peer_end()
            else:
                self._closed_by_caller = True
                self._info = CloseInfo(None, CloseInitiator.LOCAL, clean=False)
        self._abort_transport()

    async def wait_closed(self) -> None:
        """Wait (bounded) until the library has seen the connection end. Does not abort."""
        await self._settle()

    def _peer_ended(self) -> bool:
        """True if the peer or the protocol ended the connection (not the caller)."""
        protocol = self._connection.protocol
        return (
            self._fault is not None
            or protocol.close_rcvd is not None
            or protocol.parser_exc is not None
            or protocol.state is State.CLOSED
        )

    def _info_after_peer_end(self) -> CloseInfo:
        protocol = self._connection.protocol
        received, sent = protocol.close_rcvd, protocol.close_sent
        if received is not None:
            we_closed_first = protocol.close_rcvd_then_sent is False
            initiator = CloseInitiator.LOCAL if we_closed_first else CloseInitiator.PEER
            return CloseInfo(int(received.code), initiator, clean=sent is not None)
        if sent is not None:
            return CloseInfo(int(sent.code), CloseInitiator.LOCAL, clean=False)
        return CloseInfo(CLOSE_CODE_ABNORMAL, CloseInitiator.PEER, clean=False)

    def _info_after_caller_end(self) -> CloseInfo:
        protocol = self._connection.protocol
        received, sent = protocol.close_rcvd, protocol.close_sent
        if received is not None and sent is not None:
            peer_closed_first = bool(protocol.close_rcvd_then_sent)
            initiator = CloseInitiator.PEER if peer_closed_first else CloseInitiator.LOCAL
            return CloseInfo(int(received.code), initiator, clean=True)
        return CloseInfo(None, CloseInitiator.LOCAL, clean=False)

    def _abort_transport(self) -> None:
        """Abort the TCP transport; safe to repeat, and safe when the loop is already gone."""
        with contextlib.suppress(OSError, RuntimeError):
            self._connection.transport.abort()

    async def _settle(self) -> None:
        """Wait, bounded, for the library to notice that the connection is over."""
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(SETTLE_S):
                await self._connection.wait_closed()


class WebSocketStreamTransport:
    """``StreamTransport`` on ``websockets``: policy first, then one connect, no retry."""

    def __init__(
        self,
        settings: StreamSettings,
        clock: Clock,
        scrubber: Scrubber | None = None,
    ) -> None:
        """Create the transport. Call it from inside the event loop that will use it.

        ``clock`` stamps the frames and times the control rate. The TLS context is built on the
        first ``wss`` connect, not here, so a loopback-only setup never reads the CA bundle.
        The settings are validated again: a copy made with ``model_copy(update=...)`` or
        ``model_construct`` skips the validators, and a ceiling that was never checked (100
        sessions, 100 control frames a second) must not reach the connect code (review finding F4).
        """
        self._settings = StreamSettings.model_validate(settings.model_dump())
        self._clock = clock
        self._faults = _FaultBuilder(scrubber if scrubber is not None else PatternScrubber())
        self._tls: dict[str, Any] | None = None
        self._sessions: list[WebSocketStreamSession] = []
        self._connects: set[asyncio.Task[ClientConnection]] = set()
        self._opening = 0
        self._closed = False

    @property
    def live_session_count(self) -> int:
        """Sessions that have not ended through the caller or a fault, plus connects under way."""
        return sum(1 for session in self._sessions if not session.closed) + self._opening

    async def connect(
        self, target: StreamTarget, deadlines: StreamDeadlines
    ) -> WebSocketStreamSession:
        """Connect once to ``target``. No retry, no redirect, no reconnect.

        Raises:
            StreamClosedError: the transport was closed.
            StreamRefusedError: a local rule refused it (origin, scheme, route, ceiling); nothing
                was connected.
            StreamFault: the connection could not be made.
        """
        if self._is_closed():
            raise StreamClosedError("the transport is closed")
        checked = check_target(target, self._settings)
        self._sessions = [s for s in self._sessions if s.alive]
        check_session_ceiling(self.live_session_count, self._settings)
        tls = self._tls_options() if is_secure(checked) else {}
        # Everything that can fail on a value is built BEFORE the first byte is sent, so a bad
        # setting can never leave a half-made connection behind.
        limiter = ControlRateLimiter(self._clock, self._settings.control_rate_per_second)
        connection = await self._open_tracked(checked, deadlines, tls)
        session = WebSocketStreamSession(
            connection,
            self._clock,
            limiter,
            self._faults,
            deadlines.close_ms / MS_PER_S,
        )
        if self._is_closed():  # aclose ran while the handshake was under way
            session.abort()
            await session.wait_closed()
            raise StreamClosedError("the transport is closed")
        self._sessions.append(session)
        return session

    async def aclose(self) -> None:
        """End every session and every connect under way, wait (bounded), refuse later connects."""
        self._closed = True
        pending = tuple(self._connects)
        for connecting in pending:
            connecting.cancel()
        sessions = tuple(self._sessions)
        for session in sessions:
            session.abort()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        for session in sessions:
            await session.wait_closed()
        self._sessions = [s for s in self._sessions if s.alive]

    async def _open_tracked(
        self, target: StreamTarget, deadlines: StreamDeadlines, tls: dict[str, Any]
    ) -> ClientConnection:
        """``_open`` as a task that ``aclose`` can cancel.

        A caller that is cancelled cancels the task with it (awaiting a task passes the
        cancellation on). A task that ``aclose`` cancelled ends the connect with
        ``StreamClosedError``, not with a late open timeout (review finding F2).

        A cancel that reaches the caller in the loop turn in which the handshake task finished
        cannot cancel that task any more: its connection is open and would be dropped with no
        owner, receiving data until the peer gave up (hardening finding H3-F2). The connection of
        such a task is aborted here, and a task that is still running when its caller goes away is
        given a callback that does the same if it opens after all.
        """
        task = asyncio.create_task(self._open(target, deadlines, tls))
        self._connects.add(task)
        self._opening += 1
        try:
            return await task
        except asyncio.CancelledError:
            _abort_when_opened(task)
            current = asyncio.current_task()
            if self._is_closed() and current is not None and current.cancelling() == 0:
                raise StreamClosedError("the transport is closed") from None
            raise
        finally:
            self._opening -= 1
            self._connects.discard(task)

    def _is_closed(self) -> bool:
        """A method, not an attribute read: ``aclose`` can run while ``connect`` is awaiting."""
        return self._closed

    def _tls_options(self) -> dict[str, Any]:
        if self._tls is None:
            try:
                context = build_tls_context(self._settings.trust_anchor_file)
            except RequestRefusedError as exc:
                raise StreamRefusedError(REFUSED_TLS_CONTEXT, str(exc)) from None
            self._tls = {"ssl": context}
        return self._tls

    async def _open(
        self, target: StreamTarget, deadlines: StreamDeadlines, tls: dict[str, Any]
    ) -> ClientConnection:
        settings = self._settings
        try:
            return await _NoRedirectConnect(
                f"{target.origin}{target.route.path}",
                compression=COMPRESSION_DEFLATE if settings.compression else None,
                user_agent_header=settings.user_agent,
                proxy=None,
                open_timeout=deadlines.connect_ms / MS_PER_S,
                ping_interval=keepalive_interval_s(target, settings),  # None but on Kraken (KR4)
                ping_timeout=None,
                close_timeout=deadlines.close_ms / MS_PER_S,
                max_size=settings.max_frame_bytes,
                max_queue=(MAX_QUEUE_HIGH, MAX_QUEUE_LOW),
                happy_eyeballs_delay=None,  # sequential: a raced connect leaks when cancelled
                proto=TCP_PROTOCOL_NUMBER,
                logger=library_logger(),  # a level of its own: the frames never reach a log
                **tls,
            )
        except (WebSocketException, OSError) as exc:
            raise self._open_fault(exc) from None

    def _open_fault(self, exc: WebSocketException | OSError) -> StreamFault:
        """The fault for an error raised while the connection was being opened."""
        build = self._faults.build
        if isinstance(exc, InvalidStatus):
            status = exc.response.status_code
            redirect = MIN_REDIRECT_STATUS <= status <= MAX_REDIRECT_STATUS
            return build(
                StreamFaultPhase.HANDSHAKE,
                StreamFaultClass.REFUSED,
                StreamFaultReason.REDIRECT_REFUSED if redirect else StreamFaultReason.HTTP_STATUS,
                f"upgrade answered with HTTP {status}",
                http_status=status,
                retry_after_s=parse_retry_after(exc.response.headers.get(RETRY_AFTER_HEADER)),
            )
        if isinstance(exc, TimeoutError):
            return build(
                StreamFaultPhase.CONNECT,
                StreamFaultClass.TIMEOUT,
                StreamFaultReason.OPEN_TIMEOUT,
                "the connection was not open in time",
            )
        if isinstance(exc, InvalidMessage) and isinstance(exc.__cause__, EOFError | OSError):
            return build(
                StreamFaultPhase.HANDSHAKE,
                StreamFaultClass.RESET,
                StreamFaultReason.PEER_RESET if is_peer_reset(exc) else StreamFaultReason.PEER_EOF,
                "the server ended the connection before it answered the upgrade",
            )
        if isinstance(exc, WebSocketException):
            return build(
                StreamFaultPhase.HANDSHAKE,
                StreamFaultClass.PROTOCOL,
                StreamFaultReason.PROTOCOL_ERROR,
                (
                    "the server answered the upgrade with something that is not valid"
                    if isinstance(exc, InvalidHandshake)
                    else "the connection could not be opened"
                ),
            )
        fault_class, reason, detail = classify_stream_open_error(exc)
        return build(StreamFaultPhase.CONNECT, fault_class, reason, detail)
