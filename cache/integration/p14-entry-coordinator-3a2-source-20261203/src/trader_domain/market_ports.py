"""The ports of market data: what the hub needs from outside, and what a decoder hands back (L0).

"The hub reads market data through these Protocols and these value types, and imports nothing from
an adapter." The REST client, the stream catalog and decoder of Binance, the listing, the clock
wait and the rate-limit bookkeeping are all behind a Protocol defined HERE, at the lowest layer,
so that a later engine (risk, execution) can import the hub's view without a path to
``trader.adapters`` (a LIVE import-linter prototype of 2026-10-10 showed that the other way round
breaks contract AR-R-01-ENG through the indirect chain; contract AR-D-08-MD keeps the hub itself
off ``trader.adapters``, ``trader.admin`` and ``trader.config``). Nothing here is an
implementation, opens a socket, reads a clock or holds a configuration value.

Owner document: ARCHITECTURE.md AR-L-01 (MarketData over the adapter data face), AR-R-01 and
    AR-R-02 (engines never import adapters; ports and shared records live at L0), AR-D-06 (the
    seams) and AR-P-03; MARKET_INTELLIGENCE.md sections 2 and 3 (the data flow, the sources);
    research/binance.md BX-ENV (hosts) and BX-RL (weights, 429, 418); the Phase 3 design of
    2026-10-10 (decisions D7, D8, D16, D22 to D24 and task T5).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY. Every REST method is named ``fetch_*`` and reads;
    there is no method that sends an order, a leverage or a margin change, and no private stream.

What is here:

* The DECODED FRAME variants (``ControlReply``, ``BookTopEvent``, ``DepthEvent``,
  ``MarkPriceEvents``, ``KlineEvent``, ``SessionEvent``, ``UnknownEvent``, ``MalformedFrame``): the
  closed result type of ``StreamDecoder.decode``. A frame the decoder does not understand is
  ``UnknownEvent`` (counted) or ``MalformedFrame`` (counted, with a printable sample), never an
  exception and never silently skipped.
* ``MarketRest``: the seven REST reads, the shared failure type ``MarketRestError`` (429 and 418
  and a local budget refusal are distinct faults, with a retry wait in nanoseconds) and nothing
  else.
* ``StreamCatalog`` and ``StreamDecoder``: stream names by kind, the route of each kind per host,
  the canary of each connection, the split of a plan into control frames; and the frame text to
  decoded frame function. ``ListingSource``, ``Waiter``, ``RateLimitSink``, ``MarketEventSink``
  (with ``NullSink``) and ``MarketView``.

``MarketView`` is the part Phase 4 and later phases read. It has the symbol snapshot, the list of
symbols, the local book and the two verdict methods (``verdict``, ``global_verdict``) whose result
types (``SymbolVerdict``, ``GlobalVerdict``) are defined by the data-quality model in
``market_quality.py`` (task T9); ``health()`` stays on the hub itself (``HubHealth`` lives in
``trader.marketdata``, which this layer must not import).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol, runtime_checkable

from trader_domain.contract_family import ContractFamily, ContractRecord, ContractVenue
from trader_domain.market_models import (
    MAX_SAMPLE_CHARS,
    MAX_SAMPLES,
    BookTop,
    BookTopBatch,
    KlineBar,
    KlinePage,
    Listing,
    MarkPriceBatch,
    MarkPriceTick,
    PartialDepthSnapshot,
    QuoteStatistics24hObservation,
    SessionState,
    StreamHost,
    StreamKind,
    SymbolSnapshot,
    TradingSchedule,
)
from trader_domain.market_quality import GlobalVerdict, SymbolVerdict
from trader_domain.order_book import BookView, DepthDelta, DepthSnapshot
from trader_domain.stream_seam import MAX_PARAM_CHARS, StreamRoute
from trader_domain.trade_display import AggregateTradeEvent, Ticker24hEvents

# ---------------------------------------------------------------------------------------------
# Structural checks (the decoder builds these values; a bad one is a bug, not market data)
# ---------------------------------------------------------------------------------------------


def _stream_fault(stream: object) -> str | None:
    if (
        type(stream) is not str
        or not stream
        or len(stream) > MAX_PARAM_CHARS
        or any(not char.isprintable() or char.isspace() for char in stream)
    ):
        return "stream is not a stream name"
    return None


def _optional_stream_fault(stream: object) -> str | None:
    return None if stream is None else _stream_fault(stream)


def _text_fault(name: str, text: object) -> str | None:
    if (
        type(text) is not str
        or len(text) > MAX_SAMPLE_CHARS
        or any(not char.isprintable() for char in text)
    ):
        return f"{name} must be printable text of at most {MAX_SAMPLE_CHARS} characters"
    return None


def _count_fault(name: str, value: object) -> str | None:
    if type(value) is not int or value < 0:
        return f"{name} must be a non-negative int"
    return None


def _first_fault(*faults: str | None) -> str | None:
    return next((fault for fault in faults if fault is not None), None)


def _raise_on(fault: str | None) -> None:
    if fault is not None:
        raise ValueError(fault)


def _instance_fault(name: str, value: object, expected: type) -> str | None:
    if isinstance(value, expected):
        return None
    return f"{name} is not a {expected.__name__}"


def _tuple_fault(name: str, value: object, expected: type) -> str | None:
    if isinstance(value, tuple) and all(isinstance(item, expected) for item in value):
        return None
    return f"{name} must be a tuple of {expected.__name__}"


# ---------------------------------------------------------------------------------------------
# Decoded frames: the closed result of StreamDecoder.decode
# ---------------------------------------------------------------------------------------------


class ControlReplyKind(StrEnum):
    """The three shapes of a reply to a control frame (LIVE 2026-10-10)."""

    ACK = "ACK"
    LISTING = "LISTING"
    ERROR = "ERROR"


@dataclass(frozen=True, slots=True, kw_only=True)
class ControlReply:
    """A reply to SUBSCRIBE, UNSUBSCRIBE or LIST_SUBSCRIPTIONS; never wrapped in an envelope.

    ``ACK`` is ``{"result": null, "id": n}`` and proves NOTHING about the stream (the server
    acknowledges any string, D17); ``LISTING`` is ``{"result": [names], "id": n}`` and proves
    server-side acceptance only; ``ERROR`` is ``{"error": {"code": n, "msg": text}, "id": n}`` and
    is fatal for the connection (D-section 1.2). ``request_id`` is None when the server sent a null
    or an unusable id.
    """

    kind: ControlReplyKind
    request_id: int | None = None
    streams: tuple[str, ...] = ()
    error_code: int | None = None
    error_message: str = ""

    def __post_init__(self) -> None:
        """Refuse a reply whose parts do not fit its kind."""
        _raise_on(
            _first_fault(
                _instance_fault("kind", self.kind, ControlReplyKind),
                None if self.request_id is None else _count_fault("request_id", self.request_id),
                _tuple_fault("streams", self.streams, str),
                _text_fault("error_message", self.error_message),
            )
        )
        if any(not name or len(name) > MAX_PARAM_CHARS for name in self.streams):
            raise ValueError("a listed stream name is empty or too long")
        if self.kind is not ControlReplyKind.LISTING and self.streams:
            raise ValueError("only a LISTING reply carries stream names")
        if self.kind is ControlReplyKind.ERROR:
            if type(self.error_code) is not int:
                raise ValueError("an ERROR reply carries an int error code")
        elif self.error_code is not None or self.error_message:
            raise ValueError("only an ERROR reply carries an error")


@dataclass(frozen=True, slots=True, kw_only=True)
class BookTopEvent:
    """One ``bookTicker`` frame (per symbol, or one row of ``!bookTicker``).

    On every ``bookTicker`` stream ``E`` is ``T`` or ``T`` plus 1 ms (a maximum of 23 ms was seen
    in 19,378 rows of the aggregate stream, LIVE captures of 2026-10-10; per symbol 12 ms), so the
    event time measures push latency and carries no staleness information (the hub knows which
    stream it came from by ``stream``). For ``depth`` ``E - T`` is at least 1 ms (median a few ms,
    maximum 300 ms): a lag measured from ``E`` leaves out the matching engine delay. ``pair`` is
    the ``ps`` field as given.
    """

    stream: str
    top: BookTop
    pair: str | None = None

    def __post_init__(self) -> None:
        """Refuse a malformed event."""
        _raise_on(
            _first_fault(
                _stream_fault(self.stream),
                _instance_fault("top", self.top, BookTop),
                None if self.pair is None else _text_fault("pair", self.pair),
            )
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DepthEvent:
    """One ``depthUpdate`` frame of the diff stream: the delta plus the ``st`` and ``ps`` fields."""

    stream: str
    delta: DepthDelta
    pair: str | None = None
    venue_tag: int | None = None

    def __post_init__(self) -> None:
        """Refuse a malformed event."""
        _raise_on(
            _first_fault(
                _stream_fault(self.stream),
                _instance_fault("delta", self.delta, DepthDelta),
                None if self.pair is None else _text_fault("pair", self.pair),
                None if self.venue_tag is None else _count_fault("venue_tag", self.venue_tag),
            )
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PartialDepthEvent:
    """A partial top-20 snapshot, distinct from the diff DepthEvent/DepthDelta."""

    stream: str
    snapshot: PartialDepthSnapshot
    pair: str | None = None
    venue_tag: int | None = None

    def __post_init__(self) -> None:
        _raise_on(
            _first_fault(
                _stream_fault(self.stream),
                _instance_fault("snapshot", self.snapshot, PartialDepthSnapshot),
                None if self.pair is None else _text_fault("pair", self.pair),
                None if self.venue_tag is None else _count_fault("venue_tag", self.venue_tag),
            )
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkPriceEvents:
    """One ``markPriceUpdate`` frame: a single object, or an ARRAY of objects (``!markPrice@arr``).

    ``ticks`` are the elements that parsed. An element that failed is counted in ``rejected`` and
    skipped, the frame survives, and up to three printable ``samples`` of the bad elements are kept
    (G13). A single object has exactly one tick and no rejection (a single object that fails to
    parse is a ``MalformedFrame``). Ghost rows (symbols not in the listing) and ``st`` mismatches
    are NOT filtered here: the hub has the listing.
    """

    stream: str
    ticks: tuple[MarkPriceTick, ...]
    is_array: bool
    rejected: int = 0
    samples: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Refuse a malformed event."""
        _raise_on(
            _first_fault(
                _stream_fault(self.stream),
                _tuple_fault("ticks", self.ticks, MarkPriceTick),
                _count_fault("rejected", self.rejected),
                _tuple_fault("samples", self.samples, str),
            )
        )
        if len(self.samples) > MAX_SAMPLES or any(
            _text_fault("sample", sample) is not None for sample in self.samples
        ):
            raise ValueError("samples are at most three printable shortened texts")
        if not self.is_array and (len(self.ticks) != 1 or self.rejected):
            raise ValueError("a single mark price object carries exactly one tick")


@dataclass(frozen=True, slots=True, kw_only=True)
class KlineEvent:
    """One ``kline`` frame: the bar, its interval text, and whether the exchange closed it.

    ``closed`` is the ``x`` flag. The bar is the stream's ``k`` object; the hub turns a closed bar
    into a ``Candle`` (candles.py) with the symbol, the timeframe and the source STREAM. A minute
    without trades arrives as a flat bar with zero volume (LIVE).
    """

    stream: str
    symbol: str
    interval: str
    bar: KlineBar
    closed: bool
    event_ms: int

    def __post_init__(self) -> None:
        """Refuse a malformed event."""
        _raise_on(
            _first_fault(
                _stream_fault(self.stream),
                _text_fault("symbol", self.symbol),
                _text_fault("interval", self.interval),
                _instance_fault("bar", self.bar, KlineBar),
                _count_fault("event_ms", self.event_ms),
            )
        )
        if not self.symbol or not self.interval:
            raise ValueError("symbol and interval are not empty")
        if type(self.closed) is not bool:
            raise ValueError("closed must be a bool")


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionEvent:
    """One ``tradingSession`` frame (``EquityUpdate``, ``CommodityUpdate``, ...)."""

    stream: str
    state: SessionState

    def __post_init__(self) -> None:
        """Refuse a malformed event."""
        _raise_on(
            _first_fault(
                _stream_fault(self.stream), _instance_fault("state", self.state, SessionState)
            )
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class UnknownEvent:
    """A well-formed frame of a kind Phase 3 does not read (forceOrder, ...): counted."""

    stream: str | None
    event_type: str | None

    def __post_init__(self) -> None:
        """Refuse a malformed event."""
        _raise_on(
            _first_fault(
                _optional_stream_fault(self.stream),
                None if self.event_type is None else _text_fault("event_type", self.event_type),
            )
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class MalformedFrame:
    """A frame that is not usable: counted, with a ``reason`` and a short printable ``sample``."""

    stream: str | None
    reason: str
    sample: str

    def __post_init__(self) -> None:
        """Refuse a malformed event."""
        _raise_on(
            _first_fault(
                _optional_stream_fault(self.stream),
                _text_fault("reason", self.reason),
                _text_fault("sample", self.sample),
            )
        )


type DecodedFrame = (
    ControlReply
    | BookTopEvent
    | DepthEvent
    | PartialDepthEvent
    | MarkPriceEvents
    | KlineEvent
    | SessionEvent
    | Ticker24hEvents
    | AggregateTradeEvent
    | UnknownEvent
    | MalformedFrame
)
"""The closed result type of ``StreamDecoder.decode``."""


# ---------------------------------------------------------------------------------------------
# REST
# ---------------------------------------------------------------------------------------------


class MarketRestFault(StrEnum):
    """Why a REST read produced no answer. The hub reacts differently to each."""

    THROTTLED = "THROTTLED"
    """HTTP 429: stop calling until ``retry_after_ns`` has passed."""
    BANNED = "BANNED"
    """HTTP 418, or a ban the budget already knows (an IP ban covers every host)."""
    BUDGET_REFUSED = "BUDGET_REFUSED"
    """The shared weight budget refused the request locally; nothing was sent. Retry later."""
    TIMEOUT = "TIMEOUT"
    UNREACHABLE = "UNREACHABLE"
    """The network or TLS failed before an answer."""
    REJECTED = "REJECTED"
    """The exchange refused the request (4xx, for example -1121 invalid symbol): do not repeat."""
    SERVER_ERROR = "SERVER_ERROR"
    """HTTP 5xx."""
    UNREADABLE = "UNREADABLE"
    """An answer came and was not understood (a CloudFront HTML 404, a body that does not parse)."""


class MarketRestError(Exception):
    """A REST read of ``MarketRest`` failed. A failed call is still CHARGED to the budget.

    ``retry_after_ns`` is a lower bound on the wait before the next request to the same pool (from
    ``Retry-After`` or from the budget's refusal), always in nanoseconds; ``asked_wait_s`` is the
    wait the exchange's own ``Retry-After`` asked for (seconds, as the budget bounded it), None when
    the answer carried none, so that a person can be told whether the exchange named the wait
    (SAFE-03, hardening finding H6-F2); ``exchange_code`` is the exchange's own error code when
    there was one. The message is short, printable and never carries a response body or a URL.
    """

    def __init__(
        self,
        fault: MarketRestFault,
        message: str,
        *,
        http_status: int | None = None,
        retry_after_ns: int | None = None,
        asked_wait_s: int | None = None,
        exchange_code: int | None = None,
    ) -> None:
        """Create the error; ``message`` must not contain a body, a URL or a secret."""
        super().__init__(message)
        self.fault = fault
        self.http_status = http_status
        self.retry_after_ns = retry_after_ns
        self.asked_wait_s = asked_wait_s
        self.exchange_code = exchange_code


SHARED_POOL_WEIGHT_PER_MINUTE: Final = 2400
"""research/binance.md BX-RL-01: the one IP weight pool of ``fapi`` and ``dapi`` (the adapter's
``DEFAULT_IP_WEIGHT_LIMIT_PER_MINUTE``; a test pins them equal). This process may use the share
``rate.ip_weight_fraction`` of it outside the PROTECT lane."""

DEPTH_SNAPSHOT_WEIGHTS: Final[Mapping[int, int]] = MappingProxyType(
    {5: 2, 10: 2, 20: 2, 50: 2, 100: 5, 500: 10, 1000: 20}
)
"""Plan Appendix B (DOC equals LIVE): the weight of a REST depth snapshot by its ``limit`` (the
adapter's ``DEPTH_WEIGHT_BY_LIMIT``; a test pins them equal)."""

URGENT_READS_WEIGHT: Final = 90
"""Engineering bound, no document id: the weight of the urgent reads of the hub in one minute
besides its book snapshots: the proof reads with early proofs (at most six a minute per host,
weight 5: 60), a round of clock probes (8), the mark price fallback (20) and the two listings
(2)."""


def urgent_weight_reserve(max_books: int, snapshot_limit: int) -> int:
    """The weight of the shared pool that the hub's urgent reads may need in one minute.

    Every book snapshot at once (a reconnect of every link rebuilds every book: ``book.max_symbols``
    snapshots of ``book.snapshot_limit`` levels) plus ``URGENT_READS_WEIGHT``: 590 at the defaults
    (25 snapshots of weight 20, and 90). The history bootstrap keeps this much of the pool free, so
    that the least urgent reads are never the ones admitted while a book rebuild is refused
    (hardening finding H6-F1).

    Raises:
        ValueError: ``max_books`` is negative or ``snapshot_limit`` is no depth limit.
    """
    if type(max_books) is not int or max_books < 0:
        raise ValueError("max_books must be an int from 0")
    if type(snapshot_limit) is not int or snapshot_limit not in DEPTH_SNAPSHOT_WEIGHTS:
        raise ValueError("snapshot_limit must be one of the depth limits")
    return max_books * DEPTH_SNAPSHOT_WEIGHTS[snapshot_limit] + URGENT_READS_WEIGHT


class MarketRest(Protocol):
    """The seven public REST reads of market data, for both hosts (``fapi`` and ``dapi``).

    Every method raises ``MarketRestError`` on failure and never returns a partial answer. One
    shared weight pool of 2400 per minute pays for all of them (lane DATA); the cost of each call
    is the client's business. Nothing here sends anything but a public GET.
    """

    async def fetch_listing(self, venue: ContractVenue) -> Listing:
        """``exchangeInfo`` of one host as a ``Listing`` (weight 1)."""
        ...

    async def fetch_depth(self, venue: ContractVenue, symbol: str, limit: int) -> DepthSnapshot:
        """A depth snapshot; ``limit`` is one of 5, 10, 20, 50, 100, 500, 1000 (weight 2 to 20)."""
        ...

    async def fetch_klines(
        self, venue: ContractVenue, symbol: str, timeframe: str, limit: int, end_ms: int | None
    ) -> KlinePage:
        """Closed bars of one frame, oldest first; ``end_ms`` pages backwards (D1: limit 499)."""
        ...

    async def fetch_book_tickers(self, venue: ContractVenue) -> BookTopBatch:
        """The best bid and ask of every symbol of a host in one call (weight 5, D11)."""
        ...

    async def fetch_mark_prices(self, venue: ContractVenue) -> MarkPriceBatch:
        """The mark price of every symbol of a host in one call (weight 10)."""
        ...

    async def fetch_trading_schedule(self) -> TradingSchedule:
        """``tradingSchedule``: the sessions of the six TradFi market groups (weight 5)."""
        ...

    async def fetch_server_time(self) -> int:
        """The exchange clock in milliseconds since the epoch (weight 1)."""
        ...


# ---------------------------------------------------------------------------------------------
# Streams
# ---------------------------------------------------------------------------------------------


class StreamCatalog(Protocol):
    """Stream names by construction, the route of each kind, the canary of each connection.

    A name that is built here is lower case ASCII for the letters of the symbol's ASCII part
    (non-ASCII letters are kept), has no ``@250ms``, ``@3s`` or ``kline_1s`` form (those are
    acknowledged and silent, LIVE) and carries no path. A kind that has no route on a host, or a
    plan that cannot be sent, raises ``ValueError``.
    """

    def build_book_ticker(self, symbol: str) -> str:
        """``<symbol>@bookTicker``."""
        ...

    def build_all_book_tickers(self) -> str:
        """``!bookTicker`` (about 100 messages per second, one row per symbol every 5 s)."""
        ...

    def build_all_tickers(self) -> str:
        """``!ticker@arr``, merged UM/CM rolling 24h statistics."""
        ...

    def build_aggregate_trade(self, symbol: str) -> str:
        """``<symbol>@aggTrade``, selected-symbol aggregate prints."""
        ...

    def build_depth(self, symbol: str, speed_ms: int) -> str:
        """``<symbol>@depth@100ms`` / ``@500ms``; 250 is the default speed and has NO suffix."""
        ...

    def build_partial_depth(self, symbol: str, speed_ms: int) -> str:
        """The approved depth20 partial stream at 100 or 500 ms on PUBLIC."""
        ...

    def build_mark_price(self, symbol: str, speed_s: int) -> str:
        """``<symbol>@markPrice@1s``; 3 is the default speed and has NO suffix."""
        ...

    def build_all_mark_prices(self, speed_s: int) -> str:
        """``!markPrice@arr@1s``; 3 is the default speed and has NO suffix."""
        ...

    def build_kline(self, symbol: str, interval: str) -> str:
        """``<symbol>@kline_<interval>`` for one of the eight frames of GL 0.5."""
        ...

    def build_trading_session(self) -> str:
        """``tradingSession``."""
        ...

    def route_for(self, host: StreamHost, kind: StreamKind) -> StreamRoute:
        """The route that carries ``kind`` on ``host`` (a stream on the wrong route is silent)."""
        ...

    def canary_for(
        self,
        host: StreamHost,
        route: StreamRoute,
        reference_symbol: str | None,
        *,
        depth_speed_ms: int,
        mark_speed_s: int,
    ) -> str:
        """The stream that proves a connection alive (fstream ones need no reference symbol)."""
        ...

    def plan_frames(self, names: Sequence[str]) -> tuple[tuple[str, ...], ...]:
        """Split ``names`` into SUBSCRIBE batches of at most 50; refuse more than 900 streams."""
        ...


@runtime_checkable
class StreamEnvelopeReader(Protocol):
    """Read an envelope name without validating or converting its market payload.

    This optional surface is separate from StreamDecoder, so old decoder ports
    remain valid. A name grants no payload quality or freshness; the consumer
    must still use its catalog and the original strict decoder on demand.
    """

    def stream_name(self, text: str) -> str | None:
        """A structurally usable data-envelope name, or None for other frames."""
        ...


class StreamDecoder(Protocol):
    """Pure: the text of one frame to one ``DecodedFrame``. It never raises on bad input."""

    def decode(self, text: str) -> DecodedFrame:
        """Decode one frame; bad or unknown input is ``MalformedFrame`` or ``UnknownEvent``."""
        ...


# ---------------------------------------------------------------------------------------------
# Small ports
# ---------------------------------------------------------------------------------------------


class ListingSource(Protocol):
    """The current listing of each host and what the hub knows of one symbol's contract."""

    def listing(self, venue: ContractVenue) -> Listing | None:
        """The latest listing of a host, or None before the first read."""
        ...

    def record(self, symbol: str) -> ContractRecord | None:
        """The contract record of a symbol listed by either host, or None."""
        ...

    def fetched_mono_ns(self, venue: ContractVenue) -> int | None:
        """The monotonic reading at which the listing of a host was read, or None."""
        ...


class Waiter(Protocol):
    """Waits for a point in monotonic time. The only way logic waits (never ``asyncio.sleep``).

    A test implementation advances a ``ManualClock``; the real one sleeps in the event loop.
    Timers are quantised to about 15.6 ms on Windows.

    ``wait_until`` ALWAYS yields to the event loop at least once, even for a deadline that has
    passed. The hub loops are "work; await wait_until(start + period)": when one pass overruns its
    period the deadline is already in the past, and an implementation that returned without a turn
    of the loop would livelock every other task (chunk B concurrency review F5). The production
    waiter does it and a test pins it (``tests/unit/ctl/test_market_real_wiring.py``); a test
    double may count its calls only if its callers are driven by something that yields.
    """

    async def wait_until(self, deadline_mono_ns: int) -> None:
        """Return when the clock has reached ``deadline_mono_ns`` (or already had), after one turn
        of the event loop at the least."""
        ...


class RateLimitSink(Protocol):
    """Where a stream handshake refusal is reported, so the shared REST budget learns of it.

    An IP ban applies to every host and every lane, so a 418 on a stream handshake must stop the
    REST client too (BX-RL-03). ``record_throttle`` returns the wait in seconds that was applied.
    """

    def record_throttle(
        self, host_kind: StreamHost, http_status: int, retry_after_s: int | None
    ) -> int:
        """Remember a 429 or a 418 seen on ``host_kind``; ``retry_after_s`` may be None."""
        ...

    def ban(self, retry_after_s: int | None) -> None:
        """Apply a ban announced by another host."""
        ...


class MarketEventSink(Protocol):
    """Where a recordable model goes when something stores market data (not in Phase 3, D24).

    The argument is the flat canonical record of ``to_record()`` (its ``kind`` key names it). The
    default is ``NullSink``.
    """

    def record(self, record: Mapping[str, str | int]) -> None:
        """Take one canonical record."""
        ...


class NullSink:
    """The default ``MarketEventSink``: drops every record."""

    def record(self, record: Mapping[str, str | int]) -> None:
        """Do nothing with ``record``."""
        del record


class MarketView(Protocol):
    """What a consumer of market data reads from the hub: snapshots, lists, books and verdicts.

    Reads are synchronous, cheap and never block; every returned value is immutable (a snapshot is
    replaced as a whole, never edited). The verdicts are the data-quality model's (market_quality):
    the gate they carry is an ENTRY gate only and no exit, protective order or reconciliation path
    reads it.
    """

    def symbol(self, symbol: str) -> SymbolSnapshot | None:
        """The latest snapshot of a symbol, or None if the hub does not know the symbol."""
        ...

    def symbols(self, family: ContractFamily | None) -> tuple[str, ...]:
        """The symbols the hub knows, of one family or (None) of all, in a stable order."""
        ...

    def book(self, symbol: str, levels: int | None) -> BookView | None:
        """The local book of a watched symbol as an immutable view, or None when there is none."""
        ...

    def verdict(self, symbol: str) -> SymbolVerdict:
        """The data-quality verdict of a symbol; a symbol the hub does not know is EXCLUDED.

        Never None: an unknown or unlisted symbol gets ``excluded_verdict`` (gate closed), so a
        caller cannot mistake a missing answer for a pass.
        """
        ...

    def global_verdict(self) -> GlobalVerdict:
        """The data-quality verdict of the feed as a whole (OK, DEGRADED, NO_TRADE or UNKNOWN)."""
        ...


class QuoteStatistics24hRest(Protocol):
    """Optional selected USD-M read; the original seven-method MarketRest is unchanged."""

    async def fetch_usdm_quote_statistics_24h_observed(
        self, *, symbol: str
    ) -> QuoteStatistics24hObservation: ...
