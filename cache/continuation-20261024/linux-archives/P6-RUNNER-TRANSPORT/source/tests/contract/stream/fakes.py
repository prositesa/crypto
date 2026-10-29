"""FakeStreamTransport: the stream seam without a network (Phase 3, tasks T2, T3, T11 to T15).

An in-memory implementation of ``StreamTransport`` and ``StreamSession`` (trader_domain.stream_seam)
that obeys the same behavioural suite as the real WebSocket transport (suite.py). Hub tests use it
instead of a socket: a test SCRIPTS an endpoint for each ``StreamTarget`` and then pushes frames,
closes or resets the connection from the server side. Every text here is SYNTHETIC (worded after the
captured control replies of 2026-10-10, Appendix C of the Phase 3 plan); the fake generates no
market data of its own.

Conventions:

* The set of scripted endpoints IS the allow-list of the fake: a target without an endpoint is
  refused with ``StreamRefusedError(REFUSED_ORIGIN)`` before anything happens (``connect_attempts``
  counts only connects that got past the policy, so it proves "before any I/O").
* A frame is stamped when ``receive`` hands it over, from the injected clock, exactly where the
  real transport stamps it (decision D4); pushing a frame does not read the clock. A test controls
  the stamps by advancing a ``ManualClock`` between a push and the receive.
* ``auto_ack`` (default on) answers SUBSCRIBE and UNSUBSCRIBE with ``{"result":null,"id":n}`` and
  LIST_SUBSCRIPTIONS with the names subscribed so far, for ANY string, invalid names included,
  exactly like the exchange (LIVE 2026-10-10): an acknowledgement proves nothing.
  ``silent_accept()`` is that mode with no data: it acknowledges everything and delivers only what
  the test pushes, the model of a misrouted or misspelled stream. ``serve_on_subscribe`` makes one
  stream name answer a SUBSCRIBE with data.
* ``max_streams`` models the server cap (LIVE 2026-10-10: a batch past 1050 streams was refused
  with error code 4 and the connection was closed): the fake replies with the error and closes
  with code 1008 at once (the real server took about 5 s).
* Single reader: one task calls ``receive`` at a time, as with the real session; a second
  concurrent ``receive`` is refused with ``REFUSED_SINGLE_READER``.
"""

import asyncio
import json
from dataclasses import dataclass
from enum import StrEnum

from trader_domain.clock import Clock
from trader_domain.stream_seam import (
    CLOSE_CODE_ABNORMAL,
    CLOSE_CODE_NORMAL,
    CONTROL_FRAMES_PER_SECOND,
    MAX_REDIRECT_STATUS,
    MIN_REDIRECT_STATUS,
    REFUSED_CONTROL_RATE,
    REFUSED_ORIGIN,
    REFUSED_SESSION_CEILING,
    REFUSED_SINGLE_READER,
    CloseInfo,
    CloseInitiator,
    ControlMethod,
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

DEFAULT_MAX_SESSIONS = 8
"""Engineering bound of the real transport (max_sessions <= 8); the fake uses it as its default."""
INVALID_UTF8_BYTES = b"\xff\xfe\xfd"
CLOSE_CODE_INVALID_PAYLOAD = 1007
CLOSE_CODE_POLICY_VIOLATION = 1008
ERROR_CODE_TOO_MANY_SUBSCRIPTIONS = 4


class _Kind(StrEnum):
    TEXT = "TEXT"
    BINARY = "BINARY"
    INVALID_UTF8 = "INVALID_UTF8"
    CLOSE = "CLOSE"
    EOF = "EOF"
    RESET = "RESET"
    LOCAL_CLOSE = "LOCAL_CLOSE"


@dataclass(frozen=True, slots=True)
class _Inbound:
    kind: _Kind
    text: str = ""
    data: bytes = b""
    code: int | None = None


_TERMINAL_KINDS = frozenset({_Kind.CLOSE, _Kind.EOF, _Kind.RESET})


def _replay(fault: StreamFault) -> StreamFault:
    """A fresh fault equal to ``fault``, so a traceback does not grow when it is raised again."""
    return StreamFault(
        fault.phase,
        fault.fault_class,
        fault.reason,
        fault.detail,
        close_code=fault.close_code,
        http_status=fault.http_status,
        retry_after_s=fault.retry_after_s,
    )


def _terminal_fault(item: _Inbound) -> StreamFault:
    if item.kind is _Kind.CLOSE:
        return StreamFault(
            StreamFaultPhase.LIVE,
            StreamFaultClass.SERVER_CLOSE,
            StreamFaultReason.SERVER_CLOSE_CODE,
            "the server closed the connection",
            close_code=item.code,
        )
    reason = StreamFaultReason.PEER_EOF if item.kind is _Kind.EOF else StreamFaultReason.PEER_RESET
    return StreamFault(
        StreamFaultPhase.LIVE,
        StreamFaultClass.RESET,
        reason,
        "the connection ended without a close frame",
        close_code=CLOSE_CODE_ABNORMAL,
    )


def _terminal_info(item: _Inbound) -> CloseInfo:
    if item.kind is _Kind.CLOSE:
        return CloseInfo(item.code, CloseInitiator.PEER, clean=True)
    return CloseInfo(CLOSE_CODE_ABNORMAL, CloseInitiator.PEER, clean=False)


class FakePeer:
    """The server side of one accepted connection. A test scripts it; the session reads from it."""

    def __init__(self, endpoint: "FakeEndpoint") -> None:
        self.endpoint = endpoint
        self.controls: list[StreamControl] = []
        """Control messages that reached the server, in order."""
        self.wire: list[str] = []
        """The exact text of each (``encode_control``)."""
        self.subscriptions: list[str] = []
        """The names the server holds as subscribed, in the order they were added."""
        self.dropped_pushes = 0
        """Pushes that arrived after the CLIENT closed the connection (the server loses them)."""
        self.terminal: _Inbound | None = None
        self.closed = False
        self._inbound: asyncio.Queue[_Inbound] = asyncio.Queue()

    # --- what a test scripts ---------------------------------------------------------------

    def push_text(self, text: str) -> None:
        """Send a text frame."""
        self._put(_Inbound(_Kind.TEXT, text=text))

    def push_binary(self, data: bytes) -> None:
        """Send a binary frame (the session must treat it as a fault)."""
        self._put(_Inbound(_Kind.BINARY, data=data))

    def push_invalid_utf8(self) -> None:
        """Send a text frame whose payload is not valid UTF-8 (a fault as well)."""
        self._put(_Inbound(_Kind.INVALID_UTF8, data=INVALID_UTF8_BYTES))

    def close_peer(self, code: int = CLOSE_CODE_NORMAL) -> None:
        """Send a Close frame with ``code``; later pushes are an error of the test."""
        self._terminate(_Inbound(_Kind.CLOSE, code=code))

    def reset_peer(self) -> None:
        """End the connection with a TCP reset (no Close frame)."""
        self._terminate(_Inbound(_Kind.RESET))

    def eof_peer(self) -> None:
        """End the connection with an orderly TCP shutdown but no Close frame."""
        self._terminate(_Inbound(_Kind.EOF))

    # --- internals used by the session ------------------------------------------------------

    @property
    def inbound(self) -> "asyncio.Queue[_Inbound]":
        return self._inbound

    def _put(self, item: _Inbound) -> None:
        if self.terminal is not None:
            raise RuntimeError("the server has already ended this connection")
        if self.closed:
            self.dropped_pushes += 1
            return
        self._inbound.put_nowait(item)

    def _terminate(self, item: _Inbound) -> None:
        self._put(item)
        if not self.closed:
            self.terminal = item
            self.closed = True

    def accept_control(self, control: StreamControl, text: str) -> None:
        """A control message arrived: record it and answer like the exchange (if ``auto_ack``)."""
        self.controls.append(control)
        self.wire.append(text)
        if not self.endpoint.auto_ack:
            return
        if control.method is ControlMethod.SUBSCRIBE:
            self._subscribe(control)
        elif control.method is ControlMethod.UNSUBSCRIBE:
            self.subscriptions = [name for name in self.subscriptions if name not in control.params]
            self.push_text(_reply(None, control.request_id))
        else:
            self.push_text(_reply(list(self.subscriptions), control.request_id))

    def _subscribe(self, control: StreamControl) -> None:
        added = [name for name in dict.fromkeys(control.params) if name not in self.subscriptions]
        cap = self.endpoint.max_streams
        if cap is not None and len(self.subscriptions) + len(added) > cap:
            error = {
                "error": {
                    "code": ERROR_CODE_TOO_MANY_SUBSCRIPTIONS,
                    "msg": "Too many subscriptions",
                },
                "id": control.request_id,
            }
            self.push_text(json.dumps(error, separators=(",", ":")))
            self.close_peer(CLOSE_CODE_POLICY_VIOLATION)
            return
        self.subscriptions.extend(added)
        self.push_text(_reply(None, control.request_id))
        for name in control.params:
            for text in self.endpoint.served.get(name, ()):
                self.push_text(text)


def _reply(result: list[str] | None, request_id: int) -> str:
    return json.dumps({"result": result, "id": request_id}, separators=(",", ":"))


@dataclass(slots=True)
class _ScriptedFailure:
    fault: StreamFault
    remaining: int | None  # None: until the script is cleared


class FakeEndpoint:
    """The scripted behaviour of one ``StreamTarget``; shared by every connection to it."""

    def __init__(self, target: StreamTarget) -> None:
        self.target = target
        self.auto_ack = True
        """Answer control messages like the exchange does (default). Off: the server stays mute."""
        self.compression = False
        """What ``negotiated_compression`` of the next sessions reports."""
        self.max_streams: int | None = None
        """Server cap on subscribed streams per connection (None: no cap)."""
        self.served: dict[str, tuple[str, ...]] = {}
        """Frames pushed after the acknowledgement of a SUBSCRIBE of the key."""
        self.peers: list[FakePeer] = []
        """Every connection accepted so far, in order."""
        self.connect_attempts = 0
        """Connects that got past the policy (a refused origin never counts)."""
        self._failures: list[_ScriptedFailure] = []
        self._stalled = False
        self._released = asyncio.Event()

    # --- connect-time scripts ---------------------------------------------------------------

    def refuse_handshake(
        self, status: int, *, retry_after_s: int | None = None, times: int | None = 1
    ) -> None:
        """The next ``times`` connects fail like an upgrade answered with HTTP ``status``.

        A 3xx status is a redirect (REDIRECT_REFUSED), any other a refusal (HTTP_STATUS).
        ``times=None`` refuses every connect until ``clear_failures``.
        """
        redirect = MIN_REDIRECT_STATUS <= status <= MAX_REDIRECT_STATUS
        reason = StreamFaultReason.REDIRECT_REFUSED if redirect else StreamFaultReason.HTTP_STATUS
        self.fail_connect(
            StreamFault(
                StreamFaultPhase.HANDSHAKE,
                StreamFaultClass.REFUSED,
                reason,
                f"upgrade answered with {status}",
                http_status=status,
                retry_after_s=retry_after_s,
            ),
            times=times,
        )

    def fail_connect(self, fault: StreamFault, *, times: int | None = 1) -> None:
        """The next ``times`` connects raise ``fault`` (a fresh equal fault each time)."""
        self._failures.append(_ScriptedFailure(fault, times))

    def clear_failures(self) -> None:
        """Forget every scripted connect failure."""
        self._failures.clear()

    def stall(self) -> None:
        """Connects hang (the upgrade is never answered) until ``release`` or ``aclose``."""
        self._stalled = True
        self._released.clear()

    def release(self) -> None:
        """Let the connects that ``stall`` holds go on."""
        self._stalled = False
        self._released.set()

    # --- session-time scripts ---------------------------------------------------------------

    def silent_accept(self) -> None:
        """Acknowledge every control message and deliver only what the test pushes."""
        self.auto_ack = True
        self.served.clear()

    def serve_on_subscribe(self, stream: str, *texts: str) -> None:
        """Push ``texts`` after the acknowledgement of a SUBSCRIBE that names ``stream``."""
        self.served[stream] = texts

    @property
    def latest(self) -> FakePeer:
        """The newest accepted connection."""
        if not self.peers:
            raise RuntimeError("no connection has been accepted yet")
        return self.peers[-1]

    def push_text(self, text: str) -> None:
        """Send a text frame on the newest connection."""
        self.latest.push_text(text)

    def push_binary(self, data: bytes) -> None:
        """Send a binary frame on the newest connection."""
        self.latest.push_binary(data)

    def close_peer(self, code: int = CLOSE_CODE_NORMAL) -> None:
        """Send a Close frame on the newest connection."""
        self.latest.close_peer(code)

    def reset_peer(self) -> None:
        """Reset the newest connection."""
        self.latest.reset_peer()

    @property
    def control_log(self) -> list[StreamControl]:
        """Every control message that reached this endpoint, over all connections, in order."""
        return [control for peer in self.peers for control in peer.controls]

    # --- used by the transport --------------------------------------------------------------

    def next_failure(self) -> StreamFault | None:
        for entry in list(self._failures):
            if entry.remaining is not None:
                entry.remaining -= 1
                if entry.remaining <= 0:
                    self._failures.remove(entry)
            return _replay(entry.fault)
        return None

    async def wait_unstalled(self) -> None:
        while self._stalled:
            await self._released.wait()


class FakeStreamSession:
    """The client side of one connection (implements ``StreamSession``)."""

    def __init__(
        self,
        transport: "FakeStreamTransport",
        endpoint: FakeEndpoint,
        peer: FakePeer,
        limiter: ControlRateLimiter,
    ) -> None:
        self._transport = transport
        self._endpoint = endpoint
        self._peer = peer
        self._limiter = limiter
        self._compression = endpoint.compression
        self._frames = 0
        self._bytes = 0
        self._fault: StreamFault | None = None
        self._info: CloseInfo | None = None
        self._closed_by_caller = False
        self._reading = False

    @property
    def peer(self) -> FakePeer:
        """The server side of this connection."""
        return self._peer

    @property
    def frames_received(self) -> int:
        return self._frames

    @property
    def bytes_received(self) -> int:
        return self._bytes

    @property
    def negotiated_compression(self) -> bool:
        return self._compression

    @property
    def ended(self) -> bool:
        """True once the connection is over for any reason (even if not yet observed)."""
        return self._info is not None or self._peer.closed

    async def receive(self) -> StreamFrame:
        if self._closed_by_caller:
            raise StreamClosedError("the session was closed")
        if self._fault is not None:
            raise _replay(self._fault)
        if self._reading:
            raise StreamRefusedError(REFUSED_SINGLE_READER, "another receive is already waiting")
        self._reading = True
        try:
            item = await self._peer.inbound.get()
        finally:
            self._reading = False
        # No await below: a cancellation cannot land between taking the item and returning it.
        return self._handle(item)

    def _handle(self, item: _Inbound) -> StreamFrame:
        if item.kind is _Kind.TEXT:
            return self._stamp(item.text)
        if item.kind is _Kind.LOCAL_CLOSE:
            raise StreamFault(
                StreamFaultPhase.CLOSE,
                StreamFaultClass.RESET,
                StreamFaultReason.LOCAL_CLOSE,
                "the session was closed locally",
            )
        if item.kind in _TERMINAL_KINDS:
            raise self._fail(_terminal_fault(item), _terminal_info(item))
        invalid = item.kind is _Kind.INVALID_UTF8
        fault = StreamFault(
            StreamFaultPhase.LIVE,
            StreamFaultClass.PROTOCOL,
            StreamFaultReason.BAD_FRAME,
            "text frame is not valid UTF-8" if invalid else "binary frame",
            close_code=CLOSE_CODE_INVALID_PAYLOAD if invalid else None,
        )
        raise self._fail(fault, CloseInfo(fault.close_code, CloseInitiator.LOCAL, clean=False))

    def _stamp(self, text: str) -> StreamFrame:
        mono_ns = self._transport.clock.monotonic_ns()
        utc_ns = self._transport.clock.now_utc_ns()
        size = len(text.encode("utf-8"))
        frame = StreamFrame(text, mono_ns, utc_ns, self._frames + 1, size)
        self._frames += 1
        self._bytes += size
        return frame

    def _fail(self, fault: StreamFault, info: CloseInfo) -> StreamFault:
        """The session ends with ``fault`` (sticky); the connection is closed on our side too."""
        self._fault = fault
        self._info = info
        self._peer.closed = True
        self._transport.forget(self)
        return fault

    async def send_control(self, control: StreamControl) -> None:
        if self.ended:
            raise StreamClosedError("the session has ended")
        if not self._limiter.try_acquire():
            raise StreamRefusedError(REFUSED_CONTROL_RATE, "control frame rate exceeded")
        self._peer.accept_control(control, encode_control(control))

    async def close(self) -> CloseInfo:
        if self._info is not None:
            return self._info
        terminal = self._peer.terminal
        if terminal is not None:
            self._info = _terminal_info(terminal)
            self._transport.forget(self)
            return self._info
        return self._end_by_caller(CloseInfo(CLOSE_CODE_NORMAL, CloseInitiator.LOCAL, clean=True))

    def abort(self) -> None:
        if self._info is not None:
            return
        terminal = self._peer.terminal
        if terminal is not None:
            self._info = _terminal_info(terminal)
            self._transport.forget(self)
            return
        self._end_by_caller(CloseInfo(None, CloseInitiator.LOCAL, clean=False))

    def _end_by_caller(self, info: CloseInfo) -> CloseInfo:
        self._info = info
        self._closed_by_caller = True
        self._peer.closed = True
        queue = self._peer.inbound
        while not queue.empty():
            queue.get_nowait()
        queue.put_nowait(_Inbound(_Kind.LOCAL_CLOSE))
        self._transport.forget(self)
        return info


class FakeStreamTransport:
    """Implements ``StreamTransport`` on scripted endpoints and an injected clock."""

    def __init__(
        self,
        clock: Clock,
        *,
        control_rate_per_second: int = CONTROL_FRAMES_PER_SECOND,
        max_sessions: int = DEFAULT_MAX_SESSIONS,
    ) -> None:
        self.clock = clock
        self._rate = control_rate_per_second
        self._max_sessions = max_sessions
        self._endpoints: dict[StreamTarget, FakeEndpoint] = {}
        self._live: list[FakeStreamSession] = []
        self.sessions: list[FakeStreamSession] = []
        """Every session ever accepted, in order."""
        self.connect_attempts = 0
        """Connects that got past the policy, over all endpoints."""
        self.closed = False

    def endpoint(self, target: StreamTarget) -> FakeEndpoint:
        """The scripted endpoint of ``target``; creating it is what allows the target."""
        found = self._endpoints.get(target)
        if found is None:
            found = FakeEndpoint(target)
            self._endpoints[target] = found
        return found

    @property
    def live_sessions(self) -> tuple[FakeStreamSession, ...]:
        """Sessions that have not ended through the caller (close, abort) or a fault."""
        return tuple(self._live)

    def forget(self, session: FakeStreamSession) -> None:
        """A session ended: it no longer counts against the session ceiling."""
        if session in self._live:
            self._live.remove(session)

    async def connect(self, target: StreamTarget, deadlines: StreamDeadlines) -> FakeStreamSession:
        """Connect to a scripted endpoint; ``deadlines`` are ignored (no time passes)."""
        del deadlines
        if self.closed:
            raise StreamClosedError("the transport is closed")
        endpoint = self._endpoints.get(target)
        if endpoint is None:
            raise StreamRefusedError(REFUSED_ORIGIN, "no endpoint is scripted for this target")
        if len(self._live) >= self._max_sessions:
            raise StreamRefusedError(REFUSED_SESSION_CEILING, "too many sessions")
        self.connect_attempts += 1
        endpoint.connect_attempts += 1
        await endpoint.wait_unstalled()
        if self.closed:
            raise StreamClosedError("the transport is closed")
        failure = endpoint.next_failure()
        if failure is not None:
            raise failure
        peer = FakePeer(endpoint)
        endpoint.peers.append(peer)
        session = FakeStreamSession(
            self, endpoint, peer, ControlRateLimiter(self.clock, self._rate)
        )
        self._live.append(session)
        self.sessions.append(session)
        return session

    async def aclose(self) -> None:
        """Abort every session, wake stalled connects and refuse later connects. Idempotent."""
        self.closed = True
        for session in list(self._live):
            session.abort()
        for endpoint in self._endpoints.values():
            endpoint.release()
