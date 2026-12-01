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
    unsubscribe, list (Binance) or PING (Bybit, OKX). Nothing here opens a socket, reads the host
    clock or sleeps.
    Multi-venue plan task MV5 (.cache/mv-design/PLAN.md) adds the Bybit and OKX PUBLIC routes,
    the control DIALECT of each venue (``ControlDialect``), the PING message, the per-connection
    budgets of the two venues and the decoder of their control replies. The Binance encoding is
    byte-identical to Phase 3. Private routes are task MV19's and are still not written down.
    Kraken plan task KR4 (.cache/kr-design/PLAN.md) adds the Kraken Derivatives PUBLIC route
    (``/ws/v1``), the KRAKEN dialect (its subscribe frame, its public feeds, its replies), the
    PROTOCOL ping rule and the Kraken per-connection bounds. The Binance, Bybit and OKX frames are
    unchanged. The Kraken private feeds and their challenge login are tasks KR17 and KR19 (in the
    safe box) and cannot be written down here.

Design facts (LIVE 2026-10-10 unless marked; Phase 3 design, stream investigators):

* The URL carries no stream list: a connection is made to ``origin`` + a ROUTE path, and the
  streams are chosen afterwards by SUBSCRIBE (decision D8). ``StreamRoute`` has the two routes of
  the Binance Futures hosts and the public routes of Bybit linear and OKX (MV5), so ``/private``,
  the order WebSocket API and the legacy ``/ws`` and ``/stream`` paths cannot be written down.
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

The venue dialects (MV5; frames captured keyless on 2026-10-15, .cache/mv-design/fixtures, and the
venue documents named at each constant):

* BINANCE ``{"method":"SUBSCRIBE","params":[names],"id":n}``. The server pings; the WebSocket
  library answers, so the dialect has no PING message.
* BYBIT ``{"op":"subscribe","req_id":"n","args":[topics]}`` and ``{"op":"ping"}`` every 20 s
  (acknowledged by ``{"success":true,"ret_msg":"pong",...,"op":"ping"}``). The args of one
  connection hold at most 21,000 characters; this program keeps the JSON list of the topics it
  holds at 18,000.
* OKX ``{"id":"n","op":"subscribe","args":[{"channel":c,"instId":i}]}`` and the TEXT ``ping``
  when nothing has arrived for 25 s (answered by the text ``pong``; the server cuts a connection
  that was silent for 30 s). One request holds at most 64 KB and a connection may send 480
  subscribe, unsubscribe and login requests an hour. A stream NAME of the OKX dialect is the
  canonical text of an ``OkxChannelArg`` (``channel:instId``); the encoder turns each into the
  JSON OBJECT the venue reads, never into the text.
* KRAKEN (KR4; DOC exchange/guides/futures/websockets and the keyless session of 2026-10-16,
  .cache/kr-design/kraken-api/fixtures/ws_public_session.json and ws_errors_and_book_sol.json)
  ``{"event":"subscribe","feed":F,"product_ids":[...]}``, and ``{"event":"subscribe",
  "feed":"heartbeat"}`` for the one feed without products. A frame carries no request id. A
  stream NAME of the dialect is the canonical text of a ``KrakenFeedArg`` (``book:PF_XBTUSD``,
  ``heartbeat``); the names of one frame share one feed. Only the public feeds (book, ticker,
  ticker_lite, trade, heartbeat) can be named, so a private feed cannot be subscribed through this
  seam whatever the caller writes. The client pings at the WebSocket PROTOCOL level (an empty Ping
  frame that the WebSocket library sends every ``venue.kraken.ws_ping_s``, default 30 s; Kraken
  closes a connection that sent no ping for 60 s), never with a text message, and the heartbeat
  feed is the proof that the connection is alive (the Pong is consumed by the library and never
  seen above the transport). A connection may send 100 requests a second, and a client may hold
  100 connections at once.
"""

import json
import re
import unicodedata
from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol, Self
from urllib.parse import urlsplit

from trader_domain.clock import NS_PER_MS, NS_PER_S, Clock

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

# Venue bounds of the Bybit and OKX dialects (multi-venue plan MV5).
BYBIT_MAX_ARGS_CHARS_PER_CONNECTION: Final = 21_000
"""Bybit v5 (DOC v5/ws/connect, research fv-design bybit.md section 9): the topics of one public
connection hold at most 21,000 characters."""
BYBIT_ARGS_CHARS_CEILING: Final = 18_000
"""Engineering bound (MV5): what this program keeps the args of one Bybit connection at, counted
as the compact JSON list of the topics held (``["a","b"]``: quotes, commas and brackets
included), so the venue's 21,000 holds with 3,000 to spare whether it counts the topic text or the
JSON text, however many short topics there are."""
OKX_MAX_REQUEST_BYTES: Final = 64 * 1024
"""OKX v5 (DOC "Subscribe": "the total length of multiple channels cannot exceed 64 KB"): the
UTF-8 bytes of one control request."""
OKX_MAX_REQUESTS_PER_HOUR: Final = 480
"""OKX v5 (DOC "Connect", request limit): subscribe, unsubscribe and login requests per connection
per hour."""
OKX_SERVER_IDLE_CUT_MS: Final = 30_000
"""OKX v5 (DOC "Connect"): the server breaks a connection on which nothing was pushed for more
than 30 s; the client pings after N seconds of silence, N less than 30."""
BYBIT_PING_INTERVAL_MS: Final = 20_000
"""Bybit v5 (DOC v5/ws/connect, "send the ping heartbeat packet every 20 seconds")."""
OKX_IDLE_PING_MS: Final = 25_000
"""Multi-venue plan MV5, inside the OKX rule (N less than 30 s): ping after 25 s without a
frame."""
MIN_PING_INTERVAL_MS: Final = 1_000
MAX_PING_INTERVAL_MS: Final = 60_000
"""Engineering bounds: a ping more often than once a second is a flood, a ping rarer than once a
minute keeps no venue's connection alive."""
OKX_PING_TEXT: Final = "ping"
OKX_PONG_TEXT: Final = "pong"
MAX_REPLY_CHARS: Final = 2_048
"""Engineering bound: the longest frame that ``decode_dialect_reply`` reads. Every control reply
captured on 2026-10-15 was under 300 characters; a longer frame is market data and is left to the
venue's own decoder without being parsed twice."""
MAX_OKX_FIELD_CHARS: Final = 64
"""Engineering bound: characters of one field of an OKX channel argument (the longest instrument id
of the OKX captures of 2026-10-15 has 24, ``HOME-USD_UM_XPERP-310808``)."""

# Venue bounds of the Kraken dialect (Kraken plan KR4; the DOC copies of 2026-10-16 are under
# .cache/kr-design/account-costs-history/evidence/docs).
KRAKEN_MAX_REQUESTS_PER_SECOND: Final = 100
"""Kraken Derivatives (DOC exchange/guides/futures/ratelimits, "Websocket Limits": Requests 100,
replenish period 1 second): the requests one connection may send in a second."""
KRAKEN_MAX_CONNECTIONS: Final = 100
"""Kraken Derivatives (the same DOC table: Connections 100): the connections a client may hold open
at once. One stream transport holds at most ``MAX_SESSIONS_CEILING`` (8) of its settings."""
KRAKEN_SERVER_PING_LIMIT_MS: Final = 60_000
"""Kraken Derivatives (DOC exchange/guides/futures/websockets, "Keeping the connection alive"):
the client sends a ping at least every 60 s or the connection is closed."""
KRAKEN_PING_INTERVAL_MS: Final = 30_000
"""Kraken plan KR4: the default of the class C key ``venue.kraken.ws_ping_s`` (30 s), half the
venue's limit. The interval in force is the stream setting that the key fills
(``StreamSettings.protocol_ping_s``), bounded by ``MAX_KRAKEN_PING_INTERVAL_MS``."""
KRAKEN_PING_MARGIN_MS: Final = 10_000
"""Engineering bound (review of KR4): the least time between the longest Kraken ping interval that
can be configured and the venue's 60 s. The WebSocket library sleeps the interval, then waits for
its send lock and the event loop before the Ping frame leaves, so an interval of 60 s itself would
leave no room for any delay."""
MAX_KRAKEN_PING_INTERVAL_MS: Final = KRAKEN_SERVER_PING_LIMIT_MS - KRAKEN_PING_MARGIN_MS
"""The longest Kraken ping interval a setting may hold: 50 s, strictly below the venue's 60 s
(mutation K4-2)."""
MAX_KRAKEN_PRODUCT_CHARS: Final = 64
"""Engineering bound: characters of one Kraken product id (the longest of the 229 instruments of
2026-10-16 has 16, ``PF_ANTHROPICXUSD``; an option such as ``OF_XBTUSD_261030_100000_C`` of the
FV capture of 2026-10-23 has 25)."""
KRAKEN_HEARTBEAT_FEED: Final = "heartbeat"
"""The Kraken public feed without products: a frame at timed intervals, the proof that a Kraken
connection is alive (KR4). Every other public feed names its products."""
KRAKEN_PRODUCT_FEEDS: Final = frozenset({"book", "ticker", "ticker_lite", "trade"})
"""The Kraken public feeds that are subscribed per product (DOC: the public catalogue is book,
ticker, ticker_lite, trade and heartbeat; LIVE 2026-10-16: all five answered)."""
KRAKEN_PUBLIC_FEEDS: Final = KRAKEN_PRODUCT_FEEDS | frozenset({KRAKEN_HEARTBEAT_FEED})
"""Every feed a Kraken stream name may hold. A later product family (FV plan) adds its public feed
here, never a private one."""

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
# Dialect, route, access, target
# ---------------------------------------------------------------------------------------------


class ControlDialect(StrEnum):
    """How a venue spells its control messages (multi-venue plan MV5). Members are appended only.

    The dialect is a field of every ``StreamControl`` and the key of every per-venue table of this
    module (methods, encoder, ping rule, subscribe budget, reply decoder), so a venue added later
    is one member and one row in each table. See the module docstring for the frames of each
    dialect.
    """

    BINANCE = "BINANCE"
    BYBIT = "BYBIT"
    OKX = "OKX"
    KRAKEN = "KRAKEN"  # Kraken plan KR4


class StreamAccess(StrEnum):
    """What the connection is allowed to see. Phase 3: public market data only.

    Phase 5 adds ``PRIVATE`` together with its own settings and its own contract case; until then
    no value exists that could name a private stream.
    """

    PUBLIC = "PUBLIC"


class StreamRoute(StrEnum):
    """The route of a stream host (LIVE 2026-10-10, decision D8; MV5). Members are appended only.

    Binance Futures: ``PUBLIC`` carries book streams (bookTicker, !bookTicker, depth); ``MARKET``
    carries mark price, kline and trading-session streams. The Futures production host ENFORCES
    the split: a stream asked for on the wrong route is acknowledged and silent.
    MV5: ``BYBIT_LINEAR_PUBLIC`` is the public stream of Bybit USDT linear contracts
    (``/v5/public/linear``); ``OKX_PUBLIC`` (``/ws/v5/public``) and ``OKX_BUSINESS``
    (``/ws/v5/business``, where OKX serves candles) are the two public OKX services; the business
    route also carries private algo-order channels behind a login, which this seam cannot send.
    LIVE 2026-10-15: each route answered its subscribes; ``candle1m`` on ``/ws/v5/public`` is an
    error.
    KR4: ``KRAKEN_PUBLIC`` (``/ws/v1``) is the one stream endpoint of Kraken Derivatives. It also
    serves the private feeds behind a signed challenge; this seam can name neither the challenge
    nor a private feed (``KrakenFeedArg`` admits the public feeds only). LIVE 2026-10-16: the five
    public feeds answered there without a key.
    There is no free path string anywhere in the seam: a route is one of these members, and each
    route has exactly one dialect.
    """

    PUBLIC = "PUBLIC"
    MARKET = "MARKET"
    BYBIT_LINEAR_PUBLIC = "BYBIT_LINEAR_PUBLIC"
    OKX_PUBLIC = "OKX_PUBLIC"
    OKX_BUSINESS = "OKX_BUSINESS"
    KRAKEN_PUBLIC = "KRAKEN_PUBLIC"

    @property
    def path(self) -> str:
        """The URL path of the stream endpoint of this route."""
        return _ROUTE_PATHS[self]

    @property
    def access(self) -> StreamAccess:
        """Every route carries public data only (private routes are task MV19's; the Kraken
        private feeds are KR17's, relayed by the safe box)."""
        return StreamAccess.PUBLIC

    @property
    def dialect(self) -> ControlDialect:
        """The control dialect spoken on this route."""
        return _ROUTE_DIALECTS[self]


_ROUTE_PATHS: Final = MappingProxyType(
    {
        StreamRoute.PUBLIC: "/public/stream",
        StreamRoute.MARKET: "/market/stream",
        StreamRoute.BYBIT_LINEAR_PUBLIC: "/v5/public/linear",
        StreamRoute.OKX_PUBLIC: "/ws/v5/public",
        StreamRoute.OKX_BUSINESS: "/ws/v5/business",
        StreamRoute.KRAKEN_PUBLIC: "/ws/v1",
    }
)
_ROUTE_DIALECTS: Final = MappingProxyType(
    {
        StreamRoute.PUBLIC: ControlDialect.BINANCE,
        StreamRoute.MARKET: ControlDialect.BINANCE,
        StreamRoute.BYBIT_LINEAR_PUBLIC: ControlDialect.BYBIT,
        StreamRoute.OKX_PUBLIC: ControlDialect.OKX,
        StreamRoute.OKX_BUSINESS: ControlDialect.OKX,
        StreamRoute.KRAKEN_PUBLIC: ControlDialect.KRAKEN,
    }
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
    """The only control methods the seam can send. Which ones a dialect has is
    ``DIALECT_METHODS``: Binance subscribes, unsubscribes and lists; Bybit and OKX subscribe,
    unsubscribe and PING (MV5); Kraken subscribes and unsubscribes (KR4: its ping is a WebSocket
    protocol frame that the transport's library sends, never a message of the seam). PING
    carries no parameter and is encoded per dialect."""

    SUBSCRIBE = "SUBSCRIBE"
    UNSUBSCRIBE = "UNSUBSCRIBE"
    LIST_SUBSCRIPTIONS = "LIST_SUBSCRIPTIONS"
    PING = "PING"


DIALECT_METHODS: Final = MappingProxyType(
    {
        ControlDialect.BINANCE: frozenset(
            {ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE, ControlMethod.LIST_SUBSCRIPTIONS}
        ),
        ControlDialect.BYBIT: frozenset(
            {ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE, ControlMethod.PING}
        ),
        ControlDialect.OKX: frozenset(
            {ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE, ControlMethod.PING}
        ),
        ControlDialect.KRAKEN: frozenset({ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE}),
    }
)
"""The control methods of each dialect (a total table)."""

_BARE_METHODS: Final = frozenset({ControlMethod.LIST_SUBSCRIPTIONS, ControlMethod.PING})
_VENUE_OPS: Final = MappingProxyType(
    {
        ControlMethod.SUBSCRIBE: "subscribe",
        ControlMethod.UNSUBSCRIBE: "unsubscribe",
        ControlMethod.PING: "ping",
    }
)
"""The ``op`` word of a method in the Bybit and OKX dialects, and the ``event`` word of a Kraken
SUBSCRIBE or UNSUBSCRIBE."""
_METHOD_OF_OP: Final = MappingProxyType({op: method for method, op in _VENUE_OPS.items()})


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


# The characters of an OKX channel name and of an instrument type, family or id: ASCII letters
# and digits, the CJK ideographs of the non-ASCII symbol addendum (accepted, not refused), and the
# separators that OKX uses. ``:``, ``,`` and ``=`` are never part of a field: they spell the name.
_CJK: Final = "\u3400-\u4dbf\u4e00-\u9fff"
_OKX_CHANNEL: Final = re.compile(rf"[A-Za-z0-9][A-Za-z0-9_-]{{0,{MAX_OKX_FIELD_CHARS - 1}}}")
_OKX_FIELD: Final = re.compile(
    rf"[A-Za-z0-9{_CJK}][A-Za-z0-9_.{_CJK}-]{{0,{MAX_OKX_FIELD_CHARS - 1}}}"
)
OKX_ARG_KEYS: Final = ("instType", "instFamily", "instId")
"""The selector keys of an OKX channel argument, in the order of the venue document."""
_OKX_NAME_SEPARATOR: Final = ":"
_OKX_PAIR_SEPARATOR: Final = ","
_OKX_KEY_SEPARATOR: Final = "="


@dataclass(frozen=True, slots=True)
class OkxChannelArg:
    """One OKX channel argument: a channel and its selectors (MV5).

    On the wire it is the JSON OBJECT ``{"channel": c, "instType": t, "instFamily": f,
    "instId": i}`` with the absent selectors left out (DOC "Subscribe": channel required,
    instType, instFamily and instId optional). As a stream NAME of the OKX dialect it has exactly
    one spelling, ``name``: ``channel`` alone, ``channel:instId`` when the id is the only selector
    (the common case: ``tickers:BTC-USDT-SWAP``), else ``channel:key=value,...`` in the key order
    above (``liquidation-orders:instType=SWAP``). ``parse`` reads only that spelling back.
    """

    channel: str
    inst_type: str | None = None
    inst_family: str | None = None
    inst_id: str | None = None

    def __post_init__(self) -> None:
        """Refuse a field that is not a short token, and a name longer than a stream name."""
        channel: object = self.channel
        if type(channel) is not str or not _OKX_CHANNEL.fullmatch(channel):
            raise ValueError(
                f"an OKX channel is 1 to {MAX_OKX_FIELD_CHARS} letters, digits, - or _"
            )
        for key, value in self.selectors():
            field: object = value
            if field is not None and (type(field) is not str or not _OKX_FIELD.fullmatch(field)):
                raise ValueError(f"OKX {key} is not 1 to {MAX_OKX_FIELD_CHARS} token characters")
        if len(self.name) > MAX_PARAM_CHARS:
            raise ValueError(f"an OKX stream name is longer than {MAX_PARAM_CHARS} characters")

    def selectors(self) -> tuple[tuple[str, str | None], ...]:
        """``(wire key, value or None)`` of each selector, in ``OKX_ARG_KEYS`` order."""
        return (
            ("instType", self.inst_type),
            ("instFamily", self.inst_family),
            ("instId", self.inst_id),
        )

    @property
    def name(self) -> str:
        """The one stream name of this argument (see the class docstring)."""
        if self.inst_type is None and self.inst_family is None:
            if self.inst_id is None:
                return self.channel
            return f"{self.channel}{_OKX_NAME_SEPARATOR}{self.inst_id}"
        pairs = _OKX_PAIR_SEPARATOR.join(
            f"{key}{_OKX_KEY_SEPARATOR}{value}"
            for key, value in self.selectors()
            if value is not None
        )
        return f"{self.channel}{_OKX_NAME_SEPARATOR}{pairs}"

    def wire(self) -> dict[str, str]:
        """The JSON object of the venue, keys in the document order, absent selectors left out."""
        present = {key: value for key, value in self.selectors() if value is not None}
        return {"channel": self.channel, **present}

    @classmethod
    def parse(cls, name: str) -> Self:
        """The argument whose ``name`` is exactly ``name``; any other text is a ValueError."""
        text: object = name
        if type(text) is not str:
            raise ValueError("an OKX stream name is a string")
        channel, separator, rest = name.partition(_OKX_NAME_SEPARATOR)
        if not separator:
            arg = cls(channel)
        elif _OKX_KEY_SEPARATOR not in rest:
            arg = cls(channel, inst_id=rest)
        else:
            values: dict[str, str] = {}
            for pair in rest.split(_OKX_PAIR_SEPARATOR):
                key, equals, value = pair.partition(_OKX_KEY_SEPARATOR)
                if not equals or key not in OKX_ARG_KEYS or key in values:
                    raise ValueError("an OKX selector is instType, instFamily or instId, once")
                values[key] = value
            arg = cls(
                channel,
                inst_type=values.get("instType"),
                inst_family=values.get("instFamily"),
                inst_id=values.get("instId"),
            )
        if arg.name != name:
            raise ValueError("not the one spelling of an OKX stream name")
        return arg


def _check_okx_name(name: str, index: int) -> None:
    try:
        OkxChannelArg.parse(name)
    except ValueError:
        raise ValueError(f"parameter {index} is not an OKX channel argument name") from None


# A Kraken product id: upper-case letters and digits in groups joined by single underscores
# (``PF_XBTUSD``, ``FF_XBTUSD_261225``, ``OF_XBTUSD_261030_100000_C``; every one of the 229
# instruments of 2026-10-16 and the FV option capture of 2026-10-23 has this shape).
_KRAKEN_PRODUCT: Final = re.compile(r"[A-Z0-9]+(?:_[A-Z0-9]+)*")
_KRAKEN_NAME_SEPARATOR: Final = ":"
_KRAKEN_PRODUCTS_KEY: Final = "product_ids"


@dataclass(frozen=True, slots=True)
class KrakenFeedArg:
    """One Kraken subscription argument: a PUBLIC feed and its product (Kraken plan KR4).

    ``feed`` is one of ``KRAKEN_PUBLIC_FEEDS``. ``product_id`` is None for the heartbeat feed,
    which names no product, and a product id for every other feed. As a stream NAME of the KRAKEN
    dialect it has exactly one spelling, ``name``: ``feed:product_id`` (``book:PF_XBTUSD``), or
    the feed alone (``heartbeat``). ``parse`` reads only that spelling back. On the wire the names
    of one frame become one ``feed`` and the list ``product_ids`` (``encode_control``).
    """

    feed: str
    product_id: str | None = None

    def __post_init__(self) -> None:
        """Refuse a feed that is not a public one and a product that does not fit the feed."""
        feed: object = self.feed
        if type(feed) is not str or feed not in KRAKEN_PUBLIC_FEEDS:
            raise ValueError("a Kraken feed is one of the public feeds of KRAKEN_PUBLIC_FEEDS")
        product: object = self.product_id
        if feed == KRAKEN_HEARTBEAT_FEED:
            if product is not None:
                raise ValueError("the Kraken heartbeat feed names no product")
            return
        if (
            type(product) is not str
            or len(product) > MAX_KRAKEN_PRODUCT_CHARS
            or not _KRAKEN_PRODUCT.fullmatch(product)
        ):
            raise ValueError(
                f"a Kraken product id is 1 to {MAX_KRAKEN_PRODUCT_CHARS} upper-case letters and "
                "digits joined by single underscores"
            )

    @property
    def name(self) -> str:
        """The one stream name of this argument (see the class docstring)."""
        if self.product_id is None:
            return self.feed
        return f"{self.feed}{_KRAKEN_NAME_SEPARATOR}{self.product_id}"

    @classmethod
    def parse(cls, name: str) -> Self:
        """The argument whose ``name`` is exactly ``name``; any other text is a ValueError."""
        text: object = name
        if type(text) is not str:
            raise ValueError("a Kraken stream name is a string")
        feed, separator, product = name.partition(_KRAKEN_NAME_SEPARATOR)
        arg = cls(feed, product if separator else None)
        if arg.name != name:
            raise ValueError("not the one spelling of a Kraken stream name")
        return arg


def _check_kraken_frame(params: tuple[str, ...]) -> None:
    """The names of one Kraken frame: each a ``KrakenFeedArg`` name, one feed for all and each
    product once. A feed without products (the heartbeat) is therefore alone in its frame, which
    has no ``product_ids``."""
    feeds: set[str] = set()
    for index, name in enumerate(params):
        try:
            feeds.add(KrakenFeedArg.parse(name).feed)
        except ValueError:
            raise ValueError(f"parameter {index} is not a Kraken feed name") from None
    if len(feeds) != 1:
        raise ValueError("the names of a Kraken frame share one feed")
    if len(set(params)) != len(params):
        raise ValueError("a Kraken frame names each product once")


@dataclass(frozen=True, slots=True)
class StreamControl:
    """One control message: ``method``, stream names, a request id and the venue's dialect.

    Validated on construction. SUBSCRIBE and UNSUBSCRIBE carry 1 to ``MAX_PARAMS_PER_FRAME``
    stream names, each 1 to ``MAX_PARAM_CHARS`` characters with no whitespace, control character,
    double quote or backslash (Unicode letters are allowed); an OKX name is the one spelling of an
    ``OkxChannelArg``; a Kraken name is the one spelling of a ``KrakenFeedArg``, and the names of
    one Kraken frame share one feed, name each product once and hold the heartbeat feed alone.
    LIST_SUBSCRIPTIONS and PING carry none, and each exists only in the
    dialects of ``DIALECT_METHODS``. ``request_id`` is an int from 1 (a bool is refused); the
    venue echoes it in its reply, and a caller keeps its ids unique per connection (a Kraken frame
    carries no id: its reply names the feed and the products instead). An empty
    SUBSCRIBE is refused here because the Binance server answers it with error code 2 and drops
    the connection (LIVE 2026-10-10). ``dialect`` defaults to BINANCE, so every Phase 3 control is
    unchanged.
    """

    method: ControlMethod
    params: tuple[str, ...]
    request_id: int
    dialect: ControlDialect = ControlDialect.BINANCE

    def __post_init__(self) -> None:
        """Refuse a message that the server would reject or answer by closing the connection."""
        method: object = self.method
        if not isinstance(method, ControlMethod):
            raise TypeError("method must be a ControlMethod member")
        dialect: object = self.dialect
        if not isinstance(dialect, ControlDialect):
            raise TypeError("dialect must be a ControlDialect member")
        _require_int(self.request_id, "request_id", MIN_REQUEST_ID, MAX_REQUEST_ID)
        params: object = self.params
        if type(params) is not tuple:
            raise ValueError("params must be a tuple of stream names")
        if self.method not in DIALECT_METHODS[self.dialect]:
            raise ValueError(f"the {self.dialect.value} dialect has no {self.method.value} message")
        if self.method in _BARE_METHODS:
            if self.params:
                raise ValueError(f"{self.method.value} carries no parameters")
            return
        if not 1 <= len(self.params) <= MAX_PARAMS_PER_FRAME:
            raise ValueError(f"a frame carries 1 to {MAX_PARAMS_PER_FRAME} stream names")
        for index, name in enumerate(self.params):
            _check_stream_name(name, index)
            if self.dialect is ControlDialect.OKX:
                _check_okx_name(name, index)
        if self.dialect is ControlDialect.KRAKEN:
            _check_kraken_frame(self.params)


def _compact_json(payload: dict[str, object]) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _encode_binance(control: StreamControl) -> str:
    payload: dict[str, object] = {"method": control.method.value}
    if control.method is not ControlMethod.LIST_SUBSCRIPTIONS:
        payload["params"] = list(control.params)
    payload["id"] = control.request_id
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def _encode_bybit(control: StreamControl) -> str:
    op = _VENUE_OPS[control.method]
    if control.method is ControlMethod.PING:
        return _compact_json({"op": op})
    return _compact_json(
        {"op": op, "req_id": str(control.request_id), "args": list(control.params)}
    )


def _encode_okx(control: StreamControl) -> str:
    if control.method is ControlMethod.PING:
        return OKX_PING_TEXT
    args = [OkxChannelArg.parse(name).wire() for name in control.params]
    return _compact_json(
        {"id": str(control.request_id), "op": _VENUE_OPS[control.method], "args": args}
    )


def _encode_kraken(control: StreamControl) -> str:
    args = [KrakenFeedArg.parse(name) for name in control.params]
    payload: dict[str, object] = {"event": _VENUE_OPS[control.method], "feed": args[0].feed}
    products = [arg.product_id for arg in args if arg.product_id is not None]
    if products:
        payload[_KRAKEN_PRODUCTS_KEY] = products
    return _compact_json(payload)


_ENCODERS: Final = MappingProxyType(
    {
        ControlDialect.BINANCE: _encode_binance,
        ControlDialect.BYBIT: _encode_bybit,
        ControlDialect.OKX: _encode_okx,
        ControlDialect.KRAKEN: _encode_kraken,
    }
)


def encode_control(control: StreamControl) -> str:
    """The exact text that goes on the wire for ``control``, in its dialect.

    BINANCE (byte-identical to Phase 3): compact JSON, keys in the order method, params, id;
    LIST_SUBSCRIPTIONS has no ``params`` key. BYBIT: ``{"op":..,"req_id":"n","args":[topics]}``
    and ``{"op":"ping"}``. OKX: ``{"id":"n","op":..,"args":[objects]}``, each stream name turned
    into its ``OkxChannelArg`` object, and the text ``ping``. KRAKEN:
    ``{"event":..,"feed":F,"product_ids":[products]}`` in the order of the names, and no
    ``product_ids`` key for the heartbeat feed; no request id. ``ensure_ascii`` is off in every
    dialect because raw UTF-8 parameters were verified live (a Chinese symbol delivered frames).
    """
    return _ENCODERS[control.dialect](control)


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
# Dialects: the ping rule, the per-connection budget and the control replies (MV5)
# ---------------------------------------------------------------------------------------------


class PingTrigger(StrEnum):
    """When a client sends PING on a connection of a dialect."""

    NONE = "NONE"  # the venue pings and the WebSocket library answers (Binance)
    EVERY = "EVERY"  # every interval, whatever arrived (Bybit)
    IDLE = "IDLE"  # when nothing arrived for the interval (OKX)
    # KR4: an empty WebSocket Ping frame every interval, sent by the transport's library (its
    # keepalive, without a pong deadline), never a control message of the seam; a public feed of
    # the venue proves the connection alive (Kraken: the heartbeat feed)
    PROTOCOL = "PROTOCOL"


@dataclass(frozen=True, slots=True)
class PingRule:
    """The PING schedule of a dialect: a trigger and an interval in milliseconds (None for NONE).

    An interval is ``MIN_PING_INTERVAL_MS`` to ``MAX_PING_INTERVAL_MS``.
    """

    trigger: PingTrigger
    interval_ms: int | None

    def __post_init__(self) -> None:
        """Refuse an interval that does not fit the trigger."""
        trigger: object = self.trigger
        if not isinstance(trigger, PingTrigger):
            raise TypeError("trigger must be a PingTrigger member")
        if self.trigger is PingTrigger.NONE:
            if self.interval_ms is not None:
                raise ValueError("a dialect without PING has no ping interval")
            return
        _require_int(self.interval_ms, "interval_ms", MIN_PING_INTERVAL_MS, MAX_PING_INTERVAL_MS)


PING_RULES: Final = MappingProxyType(
    {
        ControlDialect.BINANCE: PingRule(PingTrigger.NONE, None),
        ControlDialect.BYBIT: PingRule(PingTrigger.EVERY, BYBIT_PING_INTERVAL_MS),
        ControlDialect.OKX: PingRule(PingTrigger.IDLE, OKX_IDLE_PING_MS),
        ControlDialect.KRAKEN: PingRule(PingTrigger.PROTOCOL, KRAKEN_PING_INTERVAL_MS),
    }
)
"""The PING schedule of each dialect (a total table). The PROTOCOL interval here is the default;
the transport sends the Ping frames at the interval of its settings (``protocol_ping_s``)."""
_CONTROL_PING_TRIGGERS: Final = frozenset({PingTrigger.EVERY, PingTrigger.IDLE})
"""The triggers whose PING is a control message that the caller sends."""


def next_ping_due_ns(
    dialect: ControlDialect,
    *,
    connected_mono_ns: int,
    last_ping_mono_ns: int | None,
    last_frame_mono_ns: int | None,
) -> int | None:
    """The monotonic time at which the next PING of a connection is due, or None (no PING).

    EVERY (Bybit): the interval after the last PING, or after the connection was made. IDLE
    (OKX): the interval after the latest of the connection, the last frame received and the last
    PING, so a silent connection is pinged once per interval and any frame (a ``pong`` too) moves
    the time on. Whether a missing ``pong`` ends the connection is the caller's silence rule.
    NONE (Binance) and PROTOCOL (Kraken): None, the caller sends no PING message (on Kraken the
    transport's library sends the Ping frames; the heartbeat feed is what the silence rule reads).
    """
    checked: object = dialect
    if not isinstance(checked, ControlDialect):
        raise TypeError("dialect must be a ControlDialect member")
    _require_int(connected_mono_ns, "connected_mono_ns", 0)
    for name, value in (
        ("last_ping_mono_ns", last_ping_mono_ns),
        ("last_frame_mono_ns", last_frame_mono_ns),
    ):
        if value is not None:
            _require_int(value, name, 0)
    rule = PING_RULES[dialect]
    if rule.trigger not in _CONTROL_PING_TRIGGERS or rule.interval_ms is None:
        return None
    interval_ns = rule.interval_ms * NS_PER_MS
    if rule.trigger is PingTrigger.EVERY:
        base = connected_mono_ns if last_ping_mono_ns is None else last_ping_mono_ns
        return base + interval_ns
    latest = max(
        connected_mono_ns,
        0 if last_frame_mono_ns is None else last_frame_mono_ns,
        0 if last_ping_mono_ns is None else last_ping_mono_ns,
    )
    return latest + interval_ns


_NS_PER_HOUR: Final = 3_600 * NS_PER_S
_JSON_QUOTES_PER_NAME: Final = 2


class BudgetKind(StrEnum):
    """What the SUBSCRIBE and UNSUBSCRIBE messages of a connection count against (MV5)."""

    ARGS_CHARS = "ARGS_CHARS"  # the characters of the JSON list of the topics held (Bybit)
    REQUESTS_PER_HOUR = "REQUESTS_PER_HOUR"  # the messages of any sliding hour (OKX)
    REQUESTS_PER_SECOND = "REQUESTS_PER_SECOND"  # the messages of any sliding second (Kraken, KR4)


_REQUEST_WINDOWS_NS: Final = MappingProxyType(
    {BudgetKind.REQUESTS_PER_HOUR: _NS_PER_HOUR, BudgetKind.REQUESTS_PER_SECOND: NS_PER_S}
)
"""The sliding window of each kind that counts messages."""


@dataclass(frozen=True, slots=True)
class BudgetRule:
    """The subscription budget of a dialect: a kind and its limit (characters or messages)."""

    kind: BudgetKind
    limit: int

    def __post_init__(self) -> None:
        """Refuse a kind that is not a member and a limit that is not a positive int."""
        kind: object = self.kind
        if not isinstance(kind, BudgetKind):
            raise TypeError("kind must be a BudgetKind member")
        _require_int(self.limit, "limit", 1)


SUBSCRIBE_BUDGET_RULES: Final = MappingProxyType(
    {
        ControlDialect.BYBIT: BudgetRule(BudgetKind.ARGS_CHARS, BYBIT_ARGS_CHARS_CEILING),
        ControlDialect.OKX: BudgetRule(BudgetKind.REQUESTS_PER_HOUR, OKX_MAX_REQUESTS_PER_HOUR),
        ControlDialect.KRAKEN: BudgetRule(
            BudgetKind.REQUESTS_PER_SECOND, KRAKEN_MAX_REQUESTS_PER_SECOND
        ),
    }
)
"""The budget of each dialect that has one. A dialect without a row has no ``SubscribeBudget``
(BINANCE: its bounds are the catalog's stream ceiling and ``ControlRateLimiter``), so a venue
added later gets a row of its own and never another venue's numbers."""


def _json_list_chars(name_chars: int, names: int) -> int:
    """Characters of the compact JSON list of ``names`` stream names that hold ``name_chars``
    characters in all: two quotes a name, a comma between two names and the two brackets (a
    stream name holds no character that JSON escapes). An empty list counts 0: nothing is held."""
    if names == 0:
        return 0
    return name_chars + _JSON_QUOTES_PER_NAME * names + (names - 1) + 2


class SubscribeBudget:
    """The per-connection subscription budget of a connection of a budgeted dialect (MV5).

    The rule is the dialect's row of ``SUBSCRIBE_BUDGET_RULES``. ARGS_CHARS (Bybit): the topics
    subscribed on the connection, written as the compact JSON list the venue reads, hold at most
    ``limit`` characters (``BYBIT_ARGS_CHARS_CEILING``; the venue allows
    ``BYBIT_MAX_ARGS_CHARS_PER_CONNECTION``); a SUBSCRIBE that would go above it is refused, an
    UNSUBSCRIBE gives its topics back. REQUESTS_PER_HOUR (OKX): at most ``limit``
    (``OKX_MAX_REQUESTS_PER_HOUR``) SUBSCRIBE and UNSUBSCRIBE messages in any sliding hour of the
    monotonic clock (a login message of task MV19 shares the same budget). REQUESTS_PER_SECOND
    (Kraken, KR4): at most ``limit`` (``KRAKEN_MAX_REQUESTS_PER_SECOND``) SUBSCRIBE and
    UNSUBSCRIBE messages in any sliding second (the transport's control limiter, at most
    ``MAX_CONTROL_FRAMES_PER_SECOND``, is stricter still). PING is free in every kind (Kraken has
    no PING message: its Ping frames are the WebSocket library's). ``try_acquire`` answers True
    and records the message, or False and records nothing; it never queues and never sleeps.
    """

    def __init__(self, dialect: ControlDialect, clock: Clock) -> None:
        """Create the budget of one new connection of ``dialect`` (a row of the rule table)."""
        checked: object = dialect
        rule = SUBSCRIBE_BUDGET_RULES.get(dialect) if isinstance(checked, ControlDialect) else None
        if rule is None:
            budgeted = ", ".join(member.value for member in SUBSCRIBE_BUDGET_RULES)
            raise ValueError(f"a subscribe budget exists for the {budgeted} dialects only")
        self._dialect = dialect
        self._rule = rule
        self._clock = clock
        self._topics: set[str] = set()
        self._name_chars = 0
        self._requests: deque[int] = deque(maxlen=rule.limit)

    @property
    def dialect(self) -> ControlDialect:
        """The dialect of the connection."""
        return self._dialect

    @property
    def rule(self) -> BudgetRule:
        """The budget rule of the dialect (its row of ``SUBSCRIBE_BUDGET_RULES``)."""
        return self._rule

    @property
    def args_chars(self) -> int:
        """ARGS_CHARS: the characters of the JSON list of the topics held now (0 when none is
        held, and always 0 under the kinds that count messages)."""
        return _json_list_chars(self._name_chars, len(self._topics))

    def try_acquire(self, control: StreamControl) -> bool:
        """True (and the message is recorded) if ``control`` fits the budget, else False."""
        if type(control) is not StreamControl or control.dialect is not self._dialect:
            raise ValueError("the control is not a StreamControl of this connection's dialect")
        if control.method is ControlMethod.PING:
            return True
        match self._rule.kind:
            case BudgetKind.ARGS_CHARS:
                return self._args_chars(control)
            case BudgetKind.REQUESTS_PER_HOUR | BudgetKind.REQUESTS_PER_SECOND:
                return self._requests_in_window(_REQUEST_WINDOWS_NS[self._rule.kind])

    def _args_chars(self, control: StreamControl) -> bool:
        names = set(control.params)
        if control.method is ControlMethod.UNSUBSCRIBE:
            gone = names & self._topics
            self._topics -= gone
            self._name_chars -= sum(len(name) for name in gone)
            return True
        added = names - self._topics
        name_chars = self._name_chars + sum(len(name) for name in added)
        if _json_list_chars(name_chars, len(self._topics) + len(added)) > self._rule.limit:
            return False
        self._topics |= added
        self._name_chars = name_chars
        return True

    def _requests_in_window(self, window_ns: int) -> bool:
        now = self._clock.monotonic_ns()
        while self._requests and now - self._requests[0] >= window_ns:
            self._requests.popleft()
        if len(self._requests) >= self._rule.limit:
            return False
        self._requests.append(now)
        return True


class DialectReplyKind(StrEnum):
    """What a Bybit, OKX or Kraken control reply says."""

    PONG = "PONG"  # the answer to PING: the connection is alive
    ACK = "ACK"  # a SUBSCRIBE or UNSUBSCRIBE was accepted
    ERROR = "ERROR"  # a control message was refused


@dataclass(frozen=True, slots=True, kw_only=True)
class DialectReply:
    """A Bybit, OKX or Kraken reply to a control message of this seam (MV5, KR4).

    ``method`` is the method the reply answers, None when the venue does not say (an OKX error
    names only the request id, a Kraken alert nothing). ``request_id`` is the echoed id when it is
    one this seam writes (decimal digits, 1 to ``MAX_REQUEST_ID``), else None (always None on
    Kraken, whose frames carry no id). ``names`` holds the OKX stream name of an acknowledged
    channel argument, or the Kraken stream name of each product of an ACK or of a failed
    SUBSCRIBE or UNSUBSCRIBE (the feed alone for the heartbeat). Only an ACK names streams, and an
    ERROR that answers a SUBSCRIBE or UNSUBSCRIBE without a request id (Kraken
    ``subscribed_failed`` and ``unsubscribed_failed``): there the names are the only way to tell
    which subscription failed (review of KR4). ``error_code`` and ``error_message`` are the
    venue's, shortened to printable ASCII.
    """

    kind: DialectReplyKind
    method: ControlMethod | None
    request_id: int | None = None
    names: tuple[str, ...] = ()
    error_code: str = ""
    error_message: str = ""

    def __post_init__(self) -> None:
        """Refuse a reply whose parts do not fit its kind."""
        self._check_types()
        if self.method not in _REPLY_METHODS[self.kind]:
            raise ValueError(f"a {self.kind.value} reply does not answer this method")
        if self.names and not self._may_name_streams():
            raise ValueError(
                "only an ACK reply, or an ERROR of a SUBSCRIBE or UNSUBSCRIBE without a request "
                "id, names a stream"
            )
        if (self.error_code or self.error_message) and self.kind is not DialectReplyKind.ERROR:
            raise ValueError("only an ERROR reply carries an error")

    def _may_name_streams(self) -> bool:
        if self.kind is DialectReplyKind.ACK:
            return True
        return (
            self.kind is DialectReplyKind.ERROR
            and self.method in _SUBSCRIPTION_METHODS
            and self.request_id is None
        )

    def _check_types(self) -> None:
        kind: object = self.kind
        if not isinstance(kind, DialectReplyKind):
            raise TypeError("kind must be a DialectReplyKind member")
        method: object = self.method
        if method is not None and not isinstance(method, ControlMethod):
            raise TypeError("method must be a ControlMethod member or None")
        if self.request_id is not None:
            _require_int(self.request_id, "request_id", MIN_REQUEST_ID, MAX_REQUEST_ID)
        names: object = self.names
        if type(names) is not tuple or not all(
            type(name) is str and 1 <= len(name) <= MAX_PARAM_CHARS for name in self.names
        ):
            raise ValueError("names must be a tuple of stream names")
        for text in (self.error_code, self.error_message):
            if type(text) is not str or _short_text(text) != text:
                raise ValueError("an error text is short printable ASCII")


_REPLY_METHODS: Final = MappingProxyType(
    {
        DialectReplyKind.PONG: frozenset({ControlMethod.PING}),
        DialectReplyKind.ACK: frozenset({ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE}),
        DialectReplyKind.ERROR: frozenset(
            {None, ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE, ControlMethod.PING}
        ),
    }
)
"""The methods each kind of reply may answer (None: the venue did not say which)."""
_SUBSCRIPTION_METHODS: Final = frozenset({ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE})
"""The methods whose failed reply may name streams when it carries no request id (Kraken)."""

_DECIMAL_ID: Final = re.compile(r"[1-9][0-9]{0,15}")


def _echoed_id(value: object) -> int | None:
    """The request id a venue echoed, when it is one this seam writes (decimal text)."""
    if type(value) is not str or not _DECIMAL_ID.fullmatch(value):
        return None
    number = int(value)
    return number if number <= MAX_REQUEST_ID else None


def _venue_text(value: object) -> str:
    return _short_text(value) if type(value) is str else ""


def _json_object(text: object) -> dict[str, object] | None:
    """The JSON object of a short frame, or None (not text, too long, not JSON, not an object)."""
    if type(text) is not str or len(text) > MAX_REPLY_CHARS:
        return None
    try:
        document: object = json.loads(text)
    except (ValueError, RecursionError):
        return None
    return document if type(document) is dict else None


def _bybit_reply(text: str) -> DialectReply | None:
    document = _json_object(text)
    if document is None:
        return None
    op = document.get("op")
    success = document.get("success")
    if type(op) is not str or type(success) is not bool:
        return None
    method = _METHOD_OF_OP.get(op)
    if method is None:
        return None
    request_id = _echoed_id(document.get("req_id"))
    if not success:
        return DialectReply(
            kind=DialectReplyKind.ERROR,
            method=method,
            request_id=request_id,
            error_message=_venue_text(document.get("ret_msg")),
        )
    kind = DialectReplyKind.PONG if method is ControlMethod.PING else DialectReplyKind.ACK
    return DialectReply(kind=kind, method=method, request_id=request_id)


def _okx_names(arg: object) -> tuple[str, ...]:
    """The stream name of the channel argument an OKX reply echoes; () when it is unreadable."""
    if type(arg) is not dict or not set(arg) <= {"channel", *OKX_ARG_KEYS}:
        return ()
    fields = {key: value for key, value in arg.items() if type(value) is str}
    if len(fields) != len(arg) or "channel" not in fields:
        return ()
    try:
        okx_arg = OkxChannelArg(
            fields["channel"],
            inst_type=fields.get("instType"),
            inst_family=fields.get("instFamily"),
            inst_id=fields.get("instId"),
        )
    except ValueError:
        return ()
    return (okx_arg.name,)


def _okx_reply(text: str) -> DialectReply | None:
    if text == OKX_PONG_TEXT:
        return DialectReply(kind=DialectReplyKind.PONG, method=ControlMethod.PING)
    document = _json_object(text)
    if document is None:
        return None
    event = document.get("event")
    request_id = _echoed_id(document.get("id"))
    if event == "error":
        return DialectReply(
            kind=DialectReplyKind.ERROR,
            method=None,
            request_id=request_id,
            error_code=_venue_text(document.get("code")),
            error_message=_venue_text(document.get("msg")),
        )
    method = _METHOD_OF_OP.get(event) if type(event) is str else None
    if method not in (ControlMethod.SUBSCRIBE, ControlMethod.UNSUBSCRIBE):
        return None
    return DialectReply(
        kind=DialectReplyKind.ACK,
        method=method,
        request_id=request_id,
        names=_okx_names(document.get("arg")),
    )


_KRAKEN_REPLY_EVENTS: Final = MappingProxyType(
    {
        "subscribed": (DialectReplyKind.ACK, ControlMethod.SUBSCRIBE),
        "unsubscribed": (DialectReplyKind.ACK, ControlMethod.UNSUBSCRIBE),
        "subscribed_failed": (DialectReplyKind.ERROR, ControlMethod.SUBSCRIBE),
        "unsubscribed_failed": (DialectReplyKind.ERROR, ControlMethod.UNSUBSCRIBE),
        # LIVE 2026-10-16: an invalid product or feed is answered with "alert"; the DOC says
        # "error" (Kraken plan law 13: the parser follows the live service and keeps the DOC form)
        "alert": (DialectReplyKind.ERROR, None),
        "error": (DialectReplyKind.ERROR, None),
    }
)
"""The ``event`` of each Kraken control reply (DOC futures-websocket book "Response Success":
subscribed, subscribed_failed, unsubscribed, unsubscribed_failed; "Response Error": error), with
its kind and the method it answers (None: the venue does not say)."""


def _kraken_names(document: dict[str, object]) -> tuple[str, ...]:
    """The Kraken stream names a reply acknowledges or refuses: one per product, or the feed alone
    when the reply has no product list; () when the feed or a product is unreadable or not
    public."""
    feed = document.get("feed")
    if type(feed) is not str:
        return ()
    try:
        if _KRAKEN_PRODUCTS_KEY not in document:
            return (KrakenFeedArg(feed).name,)
        products = document[_KRAKEN_PRODUCTS_KEY]
        if type(products) is not list or not all(type(product) is str for product in products):
            return ()
        return tuple(KrakenFeedArg(feed, product).name for product in products)
    except ValueError:
        return ()


def _kraken_reply(text: str) -> DialectReply | None:
    document = _json_object(text)
    if document is None:
        return None
    event = document.get("event")
    row = _KRAKEN_REPLY_EVENTS.get(event) if type(event) is str else None
    if row is None:
        return None  # the "info" greeting, market data, a heartbeat frame: the venue's decoder
    kind, method = row
    if kind is DialectReplyKind.ACK:
        return DialectReply(kind=kind, method=method, names=_kraken_names(document))
    # a failed SUBSCRIBE or UNSUBSCRIBE names its feed and products like the ACK (DOC "Response
    # Success"); an alert or error names no method and so no stream
    names = _kraken_names(document) if method is not None else ()
    return DialectReply(
        kind=kind, method=method, names=names, error_message=_venue_text(document.get("message"))
    )


_REPLY_DECODERS: Final = MappingProxyType(
    {
        ControlDialect.BYBIT: _bybit_reply,
        ControlDialect.OKX: _okx_reply,
        ControlDialect.KRAKEN: _kraken_reply,
    }
)


def decode_dialect_reply(dialect: ControlDialect, text: str) -> DialectReply | None:
    """The control reply that ``text`` is in ``dialect``, or None when it is not one.

    BYBIT: ``{"success": bool, "ret_msg": .., "op": "subscribe" | "unsubscribe" | "ping", ...}``
    (a successful ``ping`` is the PONG). OKX: the text ``pong``; ``{"event": "subscribe" |
    "unsubscribe", "arg": {..}, "id": ..}``; ``{"event": "error", "code": .., "msg": ..}``.
    KRAKEN: ``{"event": "subscribed" | "unsubscribed", "feed": .., "product_ids": [..]}`` is an
    ACK naming each product (the heartbeat ACK has no product list); ``subscribed_failed`` and
    ``unsubscribed_failed`` are ERRORs of that method that name the products the same way (a
    Kraken frame has no request id, so the names tell which subscription failed); ``{"event":
    "alert" | "error", "message": ..}`` is an ERROR that names no method and no stream. Kraken
    has no PONG: the WebSocket library takes the protocol Pong, and the heartbeat feed is market
    data for the venue's decoder.
    Anything else (market data, an OKX ``notice``, the Kraken ``info`` greeting, a frame longer
    than ``MAX_REPLY_CHARS``, text that is not JSON) is None and goes to the venue's own decoder;
    nothing here raises on a frame. BINANCE is refused with a ValueError: its replies keep the
    Binance stream decoder.
    """
    checked: object = dialect
    if not isinstance(checked, ControlDialect):
        raise TypeError("dialect must be a ControlDialect member")
    decoder = _REPLY_DECODERS.get(dialect)
    if decoder is None:
        raise ValueError(f"the {dialect.value} replies are read by that venue's stream decoder")
    return decoder(text)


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
