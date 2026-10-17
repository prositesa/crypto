"""The stream seam: what the rest of the program may know about a WebSocket connection (AR-D-06).

"A target and deadlines in, a session out; frames and control messages through the session; a
fault when the connection fails." This is the vocabulary of the seam, at L0, so that the market
data hub (``trader.marketdata``) can run on it without importing ``websockets``, a socket, TLS or
anything under ``trader.adapters`` (contracts AR-D-08-MD and AR-D-06-WS). The implementation that
speaks WebSocket lives in ``trader.adapters.base.transport`` (``ws_transport.py``, task T3 of the
phase); a fake that obeys the same behavioural suite lives in ``tests/contract/stream``.

Owner document: ARCHITECTURE.md AR-D-06 (the seam), AR-T-05 (the WebSocket library) and AR-L-01
    (ports at L0); research/binance.md BX-RL-06 (10 incoming messages per second, 1024 streams per
    connection) and BX-ENV (hosts); the Phase 3 design of 2026-10-10 (decisions D3, D4, D6, D8,
    D17).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. PUBLIC streams only: there is no private route, no
    free path, no raw "send this text" method, and a control message can only subscribe,
    unsubscribe or list. Nothing here opens a socket, reads the host clock or sleeps.

Design facts (LIVE 2026-10-10 unless marked; Phase 3 design, stream investigators):

* The URL carries no stream list: a connection is made to ``origin`` + a ROUTE path, and the
  streams are chosen afterwards by SUBSCRIBE (decision D8). ``StreamRoute`` has exactly the two
  routes of the Futures hosts, so ``/private``, the order WebSocket API and the legacy ``/ws``
  and ``/stream`` paths cannot be written down.
* The server acknowledges a SUBSCRIBE for ANY string (invalid names, a wrong route, upper case, an
  expired contract), so an acknowledgement proves nothing (decision D17); an empty SUBSCRIBE gets
  error code 2 and the server drops the connection, and a non-string parameter closes the
  connection without an error frame. A control message is therefore validated HERE, before any
  I/O: 1..50 parameters per frame (engineering bound; the document states none), each a
  non-empty string of at most 128 characters with no whitespace, control character, double quote
  or backslash. Non-ASCII letters are kept as they are: five TRADING symbols are Chinese-named and
  a raw UTF-8 parameter worked live.
* At most 4 control messages per second per connection (the document limit is 10 incoming messages
  per second, BX-RL-06; the engineering bound keeps a wide margin). The limiter REFUSES the fifth
  message; it never queues and never sleeps. The caller spaces its frames.
* A frame is stamped with the injected ``Clock`` immediately after it is received (decision D4),
  and numbered 1, 2, 3, ... with no gap per connection, so a frame dropped anywhere in the
  consumer is visible as a hole in the sequence.
* Faults are a closed vocabulary (phase, class, reason) with one text per fault that is short,
  ASCII and never carries a library exception text, which can contain a URL.

Fault vocabulary (each reason belongs to exactly one class; the table is ``_FAULT_RULES``):

========================  ===============  ================================  =============
reason                    class            phase                             carries
========================  ===============  ================================  =============
OPEN_TIMEOUT              TIMEOUT          CONNECT, HANDSHAKE
TCP_REFUSED               RESET            CONNECT
TLS_VERIFY                TLS              CONNECT, HANDSHAKE
HTTP_STATUS               REFUSED          HANDSHAKE                         http_status
REDIRECT_REFUSED          REFUSED          HANDSHAKE                         http_status
PEER_EOF, PEER_RESET      RESET            any
SERVER_CLOSE_CODE         SERVER_CLOSE     LIVE                              close_code
BAD_FRAME                 PROTOCOL         LIVE
FRAME_TOO_LARGE           PROTOCOL         LIVE
PROTOCOL_ERROR            PROTOCOL         HANDSHAKE, LIVE
LOCAL_CLOSE               RESET            CLOSE
========================  ===============  ================================  =============

Behavioural contract of a session (proved for every implementation by the shared suite in
``tests/contract/stream/suite.py``):

* ``receive`` returns frames in order; a fault ends the session. After a PEER-side end or a frame
  fault, every later ``receive`` raises the same fault again. After the CALLER's ``close`` or
  ``abort``, a ``receive`` that was already waiting ends with ``StreamFault(LOCAL_CLOSE)`` and a
  new ``receive`` raises ``StreamClosedError``. A cancelled ``receive`` loses and duplicates
  nothing.
* ``send_control`` on a session that has ended, for any reason, raises ``StreamClosedError``. It
  has NO deadline of its own: with a peer that stops reading it waits for the socket buffer (LIVE
  work of the transport review: blocked after about 245 KB unread), so the caller bounds it with a
  timeout of its own and treats a timed out or cancelled send as INDETERMINATE (the frame may have
  been delivered in full): it aborts the session or repeats the request idempotently.
* One task reads. A second ``receive`` while one is waiting raises
  ``StreamRefusedError(REFUSED_SINGLE_READER)`` on every implementation and does not disturb the
  first (the library would raise its own ``ConcurrencyError``, which is not part of the seam).
* ``close`` is idempotent and returns the same ``CloseInfo``; ``abort`` is synchronous and
  idempotent and never raises.
"""

import json
import re
import unicodedata
from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol
from urllib.parse import urlsplit

from trader_domain.clock import NS_PER_S, Clock

# ---------------------------------------------------------------------------------------------
# Engineering bounds (no document id unless stated)
# ---------------------------------------------------------------------------------------------

MAX_PARAMS_PER_FRAME: Final = 50
"""Engineering bound, no document id: stream names in one SUBSCRIBE or UNSUBSCRIBE frame (the
document states no limit; LIVE 2026-10-10 a batch that brought the connection to 1050 streams was
refused with error code 4 and the connection was closed)."""

MAX_PARAM_CHARS: Final = 128
"""Engineering bound, no document id: characters in one stream name (LIVE 2026-10-10: the longest
symbol is 17 characters, the longest name used is about 40)."""

CONTROL_FRAMES_PER_SECOND: Final = 4
"""Engineering bound, no document id: control messages per second per connection that this program
sends. The exchange accepts 10 incoming messages per second (BX-RL-06)."""

MAX_CONTROL_FRAMES_PER_SECOND: Final = 10
"""BX-RL-06: the exchange limit of incoming messages per second on one connection. A limiter that
is configured above it is a bug and is refused."""

MIN_REQUEST_ID: Final = 1
MAX_REQUEST_ID: Final = 2**53 - 1
"""Engineering bound, no document id: the largest integer that every JSON parser keeps exactly."""

MAX_DETAIL_CHARS: Final = 120
"""Engineering bound: characters of the short text that a fault carries."""

MAX_ORIGIN_CHARS: Final = 255
MIN_DEADLINE_MS: Final = 100
"""Engineering bound: event loop timers are quantised to about 15.6 ms on Windows (LIVE
2026-10-10), so a deadline below 0.1 s means nothing."""
MAX_DEADLINE_MS: Final = 120_000
"""Engineering bound: two minutes; a larger value is a mistake or a disabled timeout."""
DEFAULT_CONNECT_MS: Final = 10_000
"""Engineering bound: the open timeout (LIVE 2026-10-10: a handshake took 0.6 to 1.4 s)."""
DEFAULT_CLOSE_MS: Final = 2_000
"""Engineering bound: how long a close waits for the peer's Close frame before the socket is
aborted (LIVE 2026-10-10: Binance echoes Close in 0.2 to 0.3 s)."""

MIN_HTTP_STATUS: Final = 100
MAX_HTTP_STATUS: Final = 599
MIN_REDIRECT_STATUS: Final = 300
MAX_REDIRECT_STATUS: Final = 399

CLOSE_CODE_NORMAL: Final = 1000
CLOSE_CODE_ABNORMAL: Final = 1006
"""RFC 6455 section 7.4.1: never sent on the wire; the client reports it when the connection ended
without a Close frame."""
MIN_CLOSE_CODE: Final = 1000
MAX_CLOSE_CODE: Final = 4999

# Local refusals: ``StreamRefusedError.rule`` values shared by every implementation and the suite.
REFUSED_CONTROL_RATE: Final = "control-rate"
REFUSED_ORIGIN: Final = "origin-not-allowed"
REFUSED_SESSION_CEILING: Final = "session-ceiling"
REFUSED_SINGLE_READER: Final = "single-reader"

STREAM_SCHEME_WS: Final = "ws"
STREAM_SCHEME_WSS: Final = "wss"
DEFAULT_STREAM_PORTS: Final = MappingProxyType({STREAM_SCHEME_WS: 80, STREAM_SCHEME_WSS: 443})

_FORBIDDEN_ORIGIN_CHARS: Final = re.compile(r"[\s\\@?#\x00-\x1f\x7f]")
_HOST: Final = re.compile(
    r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$"
)
_IPV6_LITERAL: Final = re.compile(r"^[0-9a-f:.]+$")
_FORBIDDEN_PARAM_CHARS: Final = frozenset({'"', "\\"})
# Unicode general categories whose characters never belong in a stream name: C* (control, format,
# surrogate, private use, unassigned) and Z* (separators, which includes every kind of space).
_FORBIDDEN_PARAM_CATEGORIES: Final = frozenset({"C", "Z"})
_PRINTABLE_ASCII_FIRST: Final = 0x20
_PRINTABLE_ASCII_LAST: Final = 0x7E


# ---------------------------------------------------------------------------------------------
# Route, access, target
# ---------------------------------------------------------------------------------------------


class StreamAccess(StrEnum):
    """What the connection is allowed to see. Phase 3: public market data only.

    Phase 5 adds ``PRIVATE`` together with its own settings and its own contract case; until then
    no value exists that could name a private stream.
    """

    PUBLIC = "PUBLIC"


class StreamRoute(StrEnum):
    """The route of a Futures stream host (LIVE 2026-10-10, decision D8).

    ``PUBLIC`` carries book streams (bookTicker, !bookTicker, depth); ``MARKET`` carries mark
    price, kline and trading-session streams. The Futures production host ENFORCES the split: a
    stream asked for on the wrong route is acknowledged and silent. There is no free path string
    anywhere in the seam: a route is one of these two members.
    """

    PUBLIC = "PUBLIC"
    MARKET = "MARKET"

    @property
    def path(self) -> str:
        """The URL path of the combined-stream endpoint of this route."""
        return _ROUTE_PATHS[self]

    @property
    def access(self) -> StreamAccess:
        """Both routes carry public data only (PUBLIC in a route name says which streams)."""
        return StreamAccess.PUBLIC


_ROUTE_PATHS: Final = MappingProxyType(
    {StreamRoute.PUBLIC: "/public/stream", StreamRoute.MARKET: "/market/stream"}
)


def normalize_stream_origin(text: str) -> str:
    """The canonical ``scheme://host[:port]`` of a stream origin, or a ValueError.

    Canonical means lower-case scheme and host and the default port of the scheme left out (443
    for ``wss``, 80 for ``ws``), with no trailing slash. An origin with credentials, a path other
    than ``/``, a query or a fragment is refused, as is any character that URL parsers disagree
    about. ``ws`` (plaintext) is accepted HERE only so that the transport settings can refuse it or
    allow it for loopback; this function allows nothing.
    """
    if not text or len(text) > MAX_ORIGIN_CHARS or _FORBIDDEN_ORIGIN_CHARS.search(text):
        raise ValueError("origin is empty, too long or holds a forbidden character")
    parts = urlsplit(text)
    scheme = parts.scheme.lower()
    if scheme not in DEFAULT_STREAM_PORTS:
        raise ValueError("origin scheme must be wss (or ws for a loopback test host)")
    if (
        parts.path not in ("", "/")
        or parts.username
        or parts.password
        or parts.netloc.endswith(":")
    ):
        raise ValueError("origin must be scheme://host[:port] only")
    host = (parts.hostname or "").lower()
    if not host:
        raise ValueError("origin has no host")
    try:
        port = parts.port
    except ValueError:
        raise ValueError("origin port is not a number from 1 to 65535") from None
    if port == 0:
        raise ValueError("origin port 0 is not a port")
    if ":" in host:
        if not _IPV6_LITERAL.fullmatch(host):
            raise ValueError("origin host is not a valid IPv6 literal")
        host = f"[{host}]"
    elif not _HOST.fullmatch(host):
        raise ValueError("origin host is not a valid host name")
    suffix = "" if port is None or port == DEFAULT_STREAM_PORTS[scheme] else f":{port}"
    return f"{scheme}://{host}{suffix}"


@dataclass(frozen=True, slots=True)
class StreamTarget:
    """Where to connect: an origin and a ROUTE. The origin is normalised on construction.

    The route is a ``StreamRoute`` member, never a string, so no path of the caller's choosing can
    reach the connection. Two targets that differ only in spelling (case, default port) are equal.
    """

    origin: str
    route: StreamRoute

    def __post_init__(self) -> None:
        """Normalise the origin; refuse a route that is not a ``StreamRoute`` member."""
        route: object = self.route
        if not isinstance(route, StreamRoute):
            raise TypeError("route must be a StreamRoute member, never a path string")
        object.__setattr__(self, "origin", normalize_stream_origin(self.origin))

    @property
    def url(self) -> str:
        """``origin`` + the route path: the only URL the transport will connect to."""
        return f"{self.origin}{self.route.path}"


# ---------------------------------------------------------------------------------------------
# Control messages
# ---------------------------------------------------------------------------------------------


class ControlMethod(StrEnum):
    """The only control methods the seam can send (exactly three)."""

    SUBSCRIBE = "SUBSCRIBE"
    UNSUBSCRIBE = "UNSUBSCRIBE"
    LIST_SUBSCRIPTIONS = "LIST_SUBSCRIPTIONS"


def _require_int(value: object, name: str, minimum: int, maximum: int | None = None) -> None:
    """``value`` is exactly an int (a bool is refused) within ``[minimum, maximum]``."""
    if type(value) is not int:
        raise ValueError(f"{name} must be an int")
    if value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f"{name} is out of range")


def _check_stream_name(name: object, index: int) -> None:
    if type(name) is not str:
        raise ValueError(f"parameter {index} is not a string")
    if not 1 <= len(name) <= MAX_PARAM_CHARS:
        raise ValueError(f"parameter {index} is empty or longer than {MAX_PARAM_CHARS} characters")
    for character in name:
        if (
            character in _FORBIDDEN_PARAM_CHARS
            or unicodedata.category(character)[0] in _FORBIDDEN_PARAM_CATEGORIES
        ):
            raise ValueError(
                f"parameter {index} holds a space, control character, quote or backslash"
            )


@dataclass(frozen=True, slots=True)
class StreamControl:
    """One control message: ``method``, stream names and a request id. Validated on construction.

    SUBSCRIBE and UNSUBSCRIBE carry 1 to ``MAX_PARAMS_PER_FRAME`` stream names, each 1 to
    ``MAX_PARAM_CHARS`` characters with no whitespace, control character, double quote or
    backslash (Unicode letters are allowed). LIST_SUBSCRIPTIONS carries none. ``request_id`` is an
    int from 1 (a bool is refused); the exchange echoes it in its reply, and a caller keeps its
    ids unique per connection. An empty SUBSCRIBE is refused here because the server answers it
    with error code 2 and drops the connection (LIVE 2026-10-10).
    """

    method: ControlMethod
    params: tuple[str, ...]
    request_id: int

    def __post_init__(self) -> None:
        """Refuse a message that the server would reject or answer by closing the connection."""
        method: object = self.method
        if not isinstance(method, ControlMethod):
            raise TypeError("method must be a ControlMethod member")
        _require_int(self.request_id, "request_id", MIN_REQUEST_ID, MAX_REQUEST_ID)
        params: object = self.params
        if type(params) is not tuple:
            raise ValueError("params must be a tuple of stream names")
        if self.method is ControlMethod.LIST_SUBSCRIPTIONS:
            if self.params:
                raise ValueError("LIST_SUBSCRIPTIONS carries no parameters")
            return
        if not 1 <= len(self.params) <= MAX_PARAMS_PER_FRAME:
            raise ValueError(f"a frame carries 1 to {MAX_PARAMS_PER_FRAME} stream names")
        for index, name in enumerate(self.params):
            _check_stream_name(name, index)


def encode_control(control: StreamControl) -> str:
    """The exact text that goes on the wire: compact JSON, keys in the order method, params, id.

    ``ensure_ascii`` is off because raw UTF-8 parameters were verified live (a Chinese symbol
    delivered frames). LIST_SUBSCRIPTIONS has no ``params`` key.
    """
    payload: dict[str, object] = {"method": control.method.value}
    if control.method is not ControlMethod.LIST_SUBSCRIPTIONS:
        payload["params"] = list(control.params)
    payload["id"] = control.request_id
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


class ControlRateLimiter:
    """At most ``max_per_second`` grants in any sliding one-second window of the monotonic clock.

    ``try_acquire`` answers True and records the grant, or False; it never queues and never
    sleeps (the caller spaces its frames and a refusal is a fault of the caller). A grant at time
    ``t`` stops counting at exactly ``t + 1 s``. A monotonic reading that goes backwards makes
    grants count longer, never shorter (fail closed).
    """

    def __init__(self, clock: Clock, max_per_second: int) -> None:
        """Create a limiter; ``max_per_second`` is 1 to ``MAX_CONTROL_FRAMES_PER_SECOND``."""
        _require_int(max_per_second, "max_per_second", 1, MAX_CONTROL_FRAMES_PER_SECOND)
        self._clock = clock
        self._max = max_per_second
        self._grants: deque[int] = deque(maxlen=max_per_second)

    @property
    def max_per_second(self) -> int:
        """The limit in force."""
        return self._max

    def try_acquire(self) -> bool:
        """True (and the grant is recorded) if a frame may go now; False if the window is full."""
        now = self._clock.monotonic_ns()
        while self._grants and now - self._grants[0] >= NS_PER_S:
            self._grants.popleft()
        if len(self._grants) >= self._max:
            return False
        self._grants.append(now)
        return True


# ---------------------------------------------------------------------------------------------
# Frames
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class StreamFrame:
    """One text frame, stamped when it was received.

    ``received_mono_ns`` and ``received_utc_ns`` are read from the injected ``Clock`` back to back,
    immediately after the frame was received (decision D4). ``sequence`` starts at 1 and has no
    gap per connection. ``size_bytes`` is the length of ``text`` in UTF-8, which the constructor
    checks, so the byte counters of a session cannot drift from the frames it handed out.
    """

    text: str
    received_mono_ns: int
    received_utc_ns: int
    sequence: int
    size_bytes: int

    def __post_init__(self) -> None:
        """Refuse a frame no honest receiver could have produced."""
        text: object = self.text
        if type(text) is not str:
            raise ValueError("a frame holds text; binary frames are faults, never frames")
        _require_int(self.received_mono_ns, "received_mono_ns", 0)
        _require_int(self.received_utc_ns, "received_utc_ns", 0)
        _require_int(self.sequence, "sequence", 1)
        _require_int(self.size_bytes, "size_bytes", 0)
        if len(self.text.encode("utf-8")) != self.size_bytes:
            raise ValueError("size_bytes is not the UTF-8 length of the text")


# ---------------------------------------------------------------------------------------------
# Faults and refusals
# ---------------------------------------------------------------------------------------------


class StreamFaultPhase(StrEnum):
    """How far the connection got when it failed."""

    CONNECT = "CONNECT"  # DNS, TCP or TLS, before the upgrade request was answered
    HANDSHAKE = "HANDSHAKE"  # the upgrade request was answered with something else than 101
    LIVE = "LIVE"  # the connection was up
    CLOSE = "CLOSE"  # the caller closed or aborted it


class StreamFaultClass(StrEnum):
    """What kind of failure it was."""

    TIMEOUT = "TIMEOUT"
    RESET = "RESET"  # refused, reset, closed without a Close frame, or ended locally
    PROTOCOL = "PROTOCOL"  # a frame or a handshake that breaks the protocol or a rule of the seam
    TLS = "TLS"
    SERVER_CLOSE = "SERVER_CLOSE"  # the peer sent a Close frame
    REFUSED = "REFUSED"  # the server answered the upgrade request and did not accept it


class StreamFaultReason(StrEnum):
    """A fixed vocabulary for the cause of a fault."""

    OPEN_TIMEOUT = "OPEN_TIMEOUT"
    TCP_REFUSED = "TCP_REFUSED"
    TLS_VERIFY = "TLS_VERIFY"
    HTTP_STATUS = "HTTP_STATUS"
    REDIRECT_REFUSED = "REDIRECT_REFUSED"
    PEER_EOF = "PEER_EOF"
    PEER_RESET = "PEER_RESET"
    SERVER_CLOSE_CODE = "SERVER_CLOSE_CODE"
    BAD_FRAME = "BAD_FRAME"
    FRAME_TOO_LARGE = "FRAME_TOO_LARGE"
    PROTOCOL_ERROR = "PROTOCOL_ERROR"
    LOCAL_CLOSE = "LOCAL_CLOSE"


@dataclass(frozen=True, slots=True)
class _FaultRule:
    fault_class: StreamFaultClass
    phases: frozenset[StreamFaultPhase]
    needs_http_status: bool = False
    needs_close_code: bool = False


_ANY_PHASE: Final = frozenset(StreamFaultPhase)
_CONNECTING: Final = frozenset({StreamFaultPhase.CONNECT, StreamFaultPhase.HANDSHAKE})

_FAULT_RULES: Final = MappingProxyType(
    {
        StreamFaultReason.OPEN_TIMEOUT: _FaultRule(StreamFaultClass.TIMEOUT, _CONNECTING),
        StreamFaultReason.TCP_REFUSED: _FaultRule(
            StreamFaultClass.RESET, frozenset({StreamFaultPhase.CONNECT})
        ),
        StreamFaultReason.TLS_VERIFY: _FaultRule(StreamFaultClass.TLS, _CONNECTING),
        StreamFaultReason.HTTP_STATUS: _FaultRule(
            StreamFaultClass.REFUSED,
            frozenset({StreamFaultPhase.HANDSHAKE}),
            needs_http_status=True,
        ),
        StreamFaultReason.REDIRECT_REFUSED: _FaultRule(
            StreamFaultClass.REFUSED,
            frozenset({StreamFaultPhase.HANDSHAKE}),
            needs_http_status=True,
        ),
        StreamFaultReason.PEER_EOF: _FaultRule(StreamFaultClass.RESET, _ANY_PHASE),
        StreamFaultReason.PEER_RESET: _FaultRule(StreamFaultClass.RESET, _ANY_PHASE),
        StreamFaultReason.SERVER_CLOSE_CODE: _FaultRule(
            StreamFaultClass.SERVER_CLOSE,
            frozenset({StreamFaultPhase.LIVE}),
            needs_close_code=True,
        ),
        StreamFaultReason.BAD_FRAME: _FaultRule(
            StreamFaultClass.PROTOCOL, frozenset({StreamFaultPhase.LIVE})
        ),
        StreamFaultReason.FRAME_TOO_LARGE: _FaultRule(
            StreamFaultClass.PROTOCOL, frozenset({StreamFaultPhase.LIVE})
        ),
        StreamFaultReason.PROTOCOL_ERROR: _FaultRule(
            StreamFaultClass.PROTOCOL,
            frozenset({StreamFaultPhase.HANDSHAKE, StreamFaultPhase.LIVE}),
        ),
        StreamFaultReason.LOCAL_CLOSE: _FaultRule(
            StreamFaultClass.RESET, frozenset({StreamFaultPhase.CLOSE})
        ),
    }
)


def _short_text(text: str) -> str:
    """``text`` as short printable ASCII: other characters become ``?``, length is bounded."""
    return "".join(
        character if _PRINTABLE_ASCII_FIRST <= ord(character) <= _PRINTABLE_ASCII_LAST else "?"
        for character in text[:MAX_DETAIL_CHARS]
    )


class StreamFault(Exception):  # noqa: N818 - the name is the vocabulary of AR-D-06, like TransportFault
    """The connection failed or ended. Nothing here is retried by the seam.

    ``detail`` is a short ASCII text written by the transport; it is never a library exception
    text, which can contain a URL (and is shortened and made printable here whatever it holds).
    ``close_code`` is the WebSocket close code (RFC 6455; 1006 when the connection ended without a
    Close frame), ``http_status`` the status of a refused upgrade, ``retry_after_s`` the integer
    seconds of its Retry-After header; the caller clamps it before it waits.
    """

    def __init__(
        self,
        phase: StreamFaultPhase,
        fault_class: StreamFaultClass,
        reason: StreamFaultReason,
        detail: str = "",
        *,
        close_code: int | None = None,
        http_status: int | None = None,
        retry_after_s: int | None = None,
    ) -> None:
        """Create the fault; a combination the vocabulary does not allow is a ValueError."""
        rule = _FAULT_RULES.get(reason)
        if rule is None or fault_class is not rule.fault_class or phase not in rule.phases:
            raise ValueError(
                f"{phase.value}/{fault_class.value}/{reason.value} is not a stream fault"
            )
        if close_code is None:
            if rule.needs_close_code:
                raise ValueError(f"{reason.value} carries a close code")
        else:
            _require_int(close_code, "close_code", MIN_CLOSE_CODE, MAX_CLOSE_CODE)
        if http_status is None:
            if rule.needs_http_status:
                raise ValueError(f"{reason.value} carries an HTTP status")
        else:
            _require_int(http_status, "http_status", MIN_HTTP_STATUS, MAX_HTTP_STATUS)
        if reason is StreamFaultReason.REDIRECT_REFUSED and not (
            http_status is not None and MIN_REDIRECT_STATUS <= http_status <= MAX_REDIRECT_STATUS
        ):
            raise ValueError("REDIRECT_REFUSED carries a 3xx status")
        if retry_after_s is not None:
            _require_int(retry_after_s, "retry_after_s", 0)
            if http_status is None:
                raise ValueError("Retry-After belongs to an HTTP answer")
        text = _short_text(detail)
        suffix = f": {text}" if text else ""
        super().__init__(f"{phase.value}/{fault_class.value}/{reason.value}{suffix}")
        self.phase = phase
        self.fault_class = fault_class
        self.reason = reason
        self.detail = text
        self.close_code = close_code
        self.http_status = http_status
        self.retry_after_s = retry_after_s


class StreamRefusedError(ValueError):
    """The seam refused locally, BEFORE any I/O: nothing was sent and nothing was connected.

    ``rule`` is a short code naming the rule that refused (``REFUSED_CONTROL_RATE``,
    ``REFUSED_ORIGIN``, ``REFUSED_SESSION_CEILING`` and the rules of the transport policy).
    """

    def __init__(self, rule: str, detail: str = "") -> None:
        """Create the refusal; ``detail`` is shortened and made printable."""
        text = _short_text(detail)
        super().__init__(f"refused by {rule}" + (f": {text}" if text else ""))
        self.rule = rule
        self.detail = text


class StreamClosedError(RuntimeError):
    """A call on a transport or a session that was closed or has ended."""


# ---------------------------------------------------------------------------------------------
# Close, deadlines, the two Protocols
# ---------------------------------------------------------------------------------------------


class CloseInitiator(StrEnum):
    """Who ended the connection."""

    LOCAL = "LOCAL"
    PEER = "PEER"


@dataclass(frozen=True, slots=True)
class CloseInfo:
    """How a session ended. ``code`` is None when no close code is known (a local abort).

    ``clean`` is True only when both sides exchanged a Close frame, so a clean close always has a
    code.
    """

    code: int | None
    initiator: CloseInitiator
    clean: bool

    def __post_init__(self) -> None:
        """Refuse an impossible combination."""
        if self.code is not None:
            _require_int(self.code, "code", MIN_CLOSE_CODE, MAX_CLOSE_CODE)
        if type(self.clean) is not bool:
            raise ValueError("clean must be a bool")
        if self.clean and self.code is None:
            raise ValueError("a clean close has a close code")


@dataclass(frozen=True, slots=True)
class StreamDeadlines:
    """The time budget of a connect and of a close, in milliseconds (no defaults here).

    ``connect_ms`` bounds TCP, TLS and the upgrade handshake together; ``close_ms`` bounds the wait
    for the peer's Close frame, after which the socket is aborted. Each is
    ``MIN_DEADLINE_MS`` to ``MAX_DEADLINE_MS``. A caller without a deadline is a bug;
    ``DEFAULT_CONNECT_MS`` and ``DEFAULT_CLOSE_MS`` are the engineering values.
    """

    connect_ms: int
    close_ms: int

    def __post_init__(self) -> None:
        """Refuse a deadline that is not a number of milliseconds within the bounds."""
        _require_int(self.connect_ms, "connect_ms", MIN_DEADLINE_MS, MAX_DEADLINE_MS)
        _require_int(self.close_ms, "close_ms", MIN_DEADLINE_MS, MAX_DEADLINE_MS)


class StreamSession(Protocol):
    """One established connection. Created by ``StreamTransport.connect``; one reader at a time."""

    @property
    def frames_received(self) -> int:
        """Frames handed out by ``receive`` so far (equals the last sequence number)."""
        ...

    @property
    def bytes_received(self) -> int:
        """Sum of ``size_bytes`` of the frames handed out so far."""
        ...

    @property
    def negotiated_compression(self) -> bool:
        """True if the server agreed to per-message compression."""
        ...

    async def receive(self) -> StreamFrame:
        """The next text frame, stamped. Cancelling the call loses and duplicates nothing.

        Raises:
            StreamFault: the connection failed or ended (see the module docstring for which
                reason each ending has); a binary or non-UTF-8 frame is BAD_FRAME and ends the
                session.
            StreamClosedError: the caller closed or aborted the session before this call.
            StreamRefusedError: another ``receive`` is already waiting
                (``REFUSED_SINGLE_READER``); one task reads a session.
        """
        ...

    async def send_control(self, control: StreamControl) -> None:
        """Put exactly ``encode_control(control)`` on the wire.

        There is no deadline inside: the caller bounds the call with a timeout of its own and
        treats a call that timed out or was cancelled as INDETERMINATE (the frame may have been
        delivered in full): it aborts the session or repeats the request idempotently.

        Raises:
            StreamRefusedError: the rate limit refused it (``REFUSED_CONTROL_RATE``) or the control
                message is not valid; nothing was sent and nothing is queued.
            StreamClosedError: the session has ended.
        """
        ...

    async def close(self) -> CloseInfo:
        """Close with code 1000, wait at most ``close_ms``, then always abort. Idempotent."""
        ...

    def abort(self) -> None:
        """End the session now without waiting. Synchronous, idempotent, never raises."""
        ...


class StreamTransport(Protocol):
    """The seam: a target and deadlines in, a session or a fault out."""

    async def connect(self, target: StreamTarget, deadlines: StreamDeadlines) -> StreamSession:
        """Connect once. No retry, no redirect, no reconnect.

        Raises:
            StreamRefusedError: a local rule refused it (origin not allowed, session ceiling);
                nothing was connected.
            StreamClosedError: the transport was closed.
            StreamFault: the connection could not be made.
        """
        ...

    async def aclose(self) -> None:
        """Abort every session and refuse later connects. Idempotent."""
        ...
