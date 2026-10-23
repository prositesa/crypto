"""Parsers of the Bybit public market answers: tickers, book, klines, funding, open interest, tiers.

Owner document: the multi-venue plan of 2026-10-16 (.cache/mv-design/PLAN.md task MV7, the line
    "parse_market.py: tickers (mark, index, funding rate, nextFundingTime, fundingIntervalHour,
    bid1/ask1, turnover24h, openInterest); books; klines; funding history; risk-limit tiers as
    BracketTable(NOTIONAL, with mmDeduction)"; section 4.4: Bybit isolated liquidation takes the
    tiers of ``/v5/market/risk-limit`` on a notional basis); DOC v5/market/*; the LA-MV1 captures
    of 2026-10-15 (.cache/mv-design/fixtures/bybit, copied into tests/unit/adapters/bybit/data).
Filled in: multi-venue task MV7, READ SIDE ONLY.

Wire facts the parsers rest on (LIVE 2026-10-15 unless marked):

* tickers: every REST row has the same 32 keys and an absent value is the EMPTY string (a dated
  future has ``fundingRate`` "" and ``nextFundingTime`` "0"; a pre-market row has
  ``curPreListingPhase`` ContinuousTrading). The bulk answer holds every row of the category (912:
  906 Trading plus 6 pre-market), USDC perpetuals and futures included: the parser keeps them all,
  the hub filters with the listing. ``fundingIntervalHour`` is hours as text, "" for a future.
* orderbook: ``{s, b, a, ts, u, seq, cts}``; levels ``[price, size]`` best first. ``u`` is the
  update id of THIS answer. DOC: the REST ``u`` corresponds to the 500-level stream book, not to the
  50-level or level-1 topics, so a REST snapshot never seeds the stream book: ``ws_book``'s
  ``BybitBookSync`` starts from the stream's own snapshot (task MV6; lane D MV-07).
* klines (trade, mark price, index price): rows of strings, NEWEST FIRST; a trade row has seven
  slots ``[start, open, high, low, close, volume, turnover]``, a mark or index row five. Row 0 of an
  unbounded answer is the FORMING bar. An interval Bybit does not know is NOT an error (retCode 0,
  EMPTY list), so the client sends only the intervals of ``endpoints.KLINE_INTERVALS``.
* funding history: ``{symbol, fundingRate, fundingRateTimestamp}`` newest first, spaced by the
  symbol's OWN interval (PUFFERUSDT one hour, BTCUSDT eight).
* open interest: ``{openInterest, timestamp}`` newest first, and a ``nextPageCursor``.
* risk-limit: ``{id, symbol, riskLimitValue, maintenanceMargin, initialMargin, isLowestRisk (a
  NUMBER), maxLeverage, mmDeduction}``; ``mmDeduction`` is "" on tier 1 (zero) and the maintenance
  deduction after (LIVE BTCUSDT tier 2: 510 = 300000 x (0.005 - 0.0033)); ``maxLeverage`` is a
  decimal ("150.00", "1.43").
* recent-trade: ``{execId, symbol, price, size, side, time, isBlockTrade, isRPITrade, seq}``,
  newest first, booleans as JSON booleans and ``seq`` as text.
* system status: ``result.list`` was EMPTY at capture time; the fields of an entry are the
  document's (DOC v5/system-status: id, title, state, begin, end), UNVERIFIED on the wire: an entry
  that does not read is counted, never a crash.

A bulk row that fails is counted and skipped (at most three samples); a page whose order is broken
or whose symbol or category is not the one asked for fails as a whole: a gap is never silent.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from decimal import ROUND_FLOOR, Decimal
from enum import StrEnum
from itertools import pairwise
from types import MappingProxyType
from typing import Any, Final

from pydantic import ValidationError

from trader.adapters.bybit.endpoints import (
    FUNDING_LIMIT_MAX,
    KLINE_INTERVALS,
    KLINE_LIMIT_MAX,
    OPEN_INTEREST_LIMIT_MAX,
    ORDERBOOK_LIMIT_MAX,
    RECENT_TRADE_LIMIT_MAX,
    BybitCategory,
    OpenInterestInterval,
)
from trader.adapters.bybit.parsing import (
    ParseFailure,
    Rejections,
    as_array,
    as_object,
    decimal_value,
    envelope,
    flag,
    integer_value,
    optional_decimal,
    required,
    row_name,
    text_value,
)
from trader_domain.candles import Timeframe, bucket_open_ms, is_bar_closed
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT
from trader_domain.market_models import MAX_INT64, DataSource, MarkPriceTick
from trader_domain.order_book import DepthSnapshot, Level
from trader_domain.risk_inputs import BracketBasis, BracketSource, BracketTable, BracketTier
from trader_domain.risk_intent import MAX_LEVERAGE_REQUEST

SYMBOL_PATTERN: Final = re.compile(r"[A-Z0-9][A-Z0-9-]{1,39}")
"""A Bybit symbol as this adapter sends it: ASCII upper-case letters and digits (a dated future
adds ``-``), 2 to 40 characters. LIVE 2026-10-15 no Bybit symbol is non-ASCII (three DISPLAY names
are); a non-ASCII symbol is refused by name (the non-ASCII addendum of the plan), never sent."""
KLINE_SETTLE_MS: Final = 2_000
"""Engineering bound: a bar counts as closed only when the venue's own answer time is at least this
long after its last millisecond (LIVE 2026-10-15: the stream confirmed the 1-minute bar 670 ms after
its end, so a REST answer within that time may still carry a moving bar; it is held back)."""
RISK_LIMIT_SOURCE: Final = BracketSource.SIGNED_READ
"""The source written on a Bybit risk-limit table. ``BracketSource`` (P4, risk_inputs.py) has no
member for a PUBLIC read of the venue's own table; this is the member that says "the exchange gave
it", so the table is admissible in every book as the venue's own tiers are (plan 4.5 E6). Reported
to the risk owners: a ``PUBLIC_READ`` member would name it exactly."""
_LEVEL_FIELDS: Final = 2
_TRADE_KLINE_SLOTS: Final = 7
_PRICE_KLINE_SLOTS: Final = 5
_LIST: Final = "list"
_CATEGORY: Final = "category"
_SYMBOL: Final = "symbol"
_NEXT_CURSOR: Final = "nextPageCursor"
_CURSOR: Final = re.compile(r"[!-~]{1,512}")


def check_symbol(symbol: object) -> str:
    """``symbol`` when it is a Bybit symbol this adapter may send (``SYMBOL_PATTERN``).

    Raises:
        ValueError: anything else (a non-ASCII symbol among them: refused by name).
    """
    if not isinstance(symbol, str) or not symbol.isascii():
        raise ValueError("symbol is not an ASCII Bybit symbol (non-ASCII symbols are refused)")
    if not SYMBOL_PATTERN.fullmatch(symbol):
        raise ValueError("symbol is not a Bybit symbol (upper-case letters, digits, '-')")
    return symbol


def _check_limit(limit: object, maximum: int) -> int:
    if type(limit) is not int or not 1 <= limit <= maximum:
        raise ValueError(f"limit must be an int from 1 to {maximum}")
    return limit


def _check_time(value: object, name: str) -> int | None:
    if value is None:
        return None
    if type(value) is not int or not 0 < value <= MAX_INT64:
        raise ValueError(f"{name} must be a positive int of milliseconds")
    return value


def _check_category(result: Mapping[str, object], category: BybitCategory) -> None:
    if result.get(_CATEGORY) != category.value:
        raise ParseFailure(_CATEGORY, "wrong_category")


def _check_result_symbol(result: Mapping[str, object], key: str, symbol: str) -> None:
    if result.get(key) != symbol:
        raise ParseFailure(key, "wrong_symbol")


def _cursor(result: Mapping[str, object]) -> str | None:
    value = result.get(_NEXT_CURSOR)
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not _CURSOR.fullmatch(value):
        raise ParseFailure(_NEXT_CURSOR, "not_a_cursor")
    return value


def _decimal_fault(value: object, *, signed: bool) -> bool:
    return (
        not isinstance(value, Decimal)
        or not value.is_finite()
        or len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(value.adjusted()) > DECIMAL_MAX_EXPONENT
        or (not signed and value < 0)
    )


def _int_fault(value: object) -> bool:
    return type(value) is not int or not 0 <= value <= MAX_INT64


# ---------------------------------------------------------------------------------------------
# Server time and system status
# ---------------------------------------------------------------------------------------------

_NS_PER_MS: Final = 1_000_000
_NS_PER_S: Final = 1_000_000_000


def parse_server_time(payload: object) -> int:
    """``/v5/market/time`` as the venue's clock in milliseconds (from ``timeNano``).

    ``timeSecond`` and ``timeNano`` must name the same second (LIVE: 1792105608 and
    1792105608482621603), else the answer is not read.

    Raises:
        ParseFailure: the answer has not that shape or the two readings disagree.
    """
    result = envelope(payload).result
    seconds = integer_value(required(result, "timeSecond"), "timeSecond")
    nanos = integer_value(required(result, "timeNano"), "timeNano")
    if nanos // _NS_PER_S != seconds:
        raise ParseFailure("timeNano", "disagrees_with_timeSecond")
    return nanos // _NS_PER_MS


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitMaintenance:
    """One entry of ``/v5/system/status`` (DOC fields; UNVERIFIED on the wire, see the module)."""

    entry_id: str
    title: str
    state: str
    begin_ms: int
    end_ms: int


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitSystemStatus:
    """The maintenance entries Bybit announced, the entries that did not read, the venue time."""

    entries: tuple[BybitMaintenance, ...]
    rejected: int
    samples: tuple[str, ...]
    venue_time_ms: int


def _maintenance(row: Mapping[str, object]) -> BybitMaintenance:
    begin_ms = integer_value(required(row, "begin"), "begin")
    end_ms = integer_value(required(row, "end"), "end")
    if end_ms < begin_ms:
        raise ParseFailure("end", "before_begin")
    return BybitMaintenance(
        entry_id=text_value(required(row, "id"), "id"),
        title=text_value(required(row, "title"), "title", allow_empty=True),
        state=text_value(required(row, "state"), "state"),
        begin_ms=begin_ms,
        end_ms=end_ms,
    )


def parse_system_status(payload: object) -> BybitSystemStatus:
    """``/v5/system/status``. An entry that does not read is counted, never a crash.

    Raises:
        ParseFailure: the envelope or the list cannot be read.
    """
    answer = envelope(payload)
    entries: list[BybitMaintenance] = []
    rejections = Rejections()
    for index, raw in enumerate(as_array(required(answer.result, _LIST), _LIST)):
        try:
            entries.append(_maintenance(as_object(raw, f"list[{index}]")))
        except ParseFailure as failure:
            rejections.note(f"list[{index}]", failure)
    return BybitSystemStatus(
        entries=tuple(entries),
        rejected=rejections.count,
        samples=rejections.samples,
        venue_time_ms=answer.venue_time_ms,
    )


# ---------------------------------------------------------------------------------------------
# Tickers
# ---------------------------------------------------------------------------------------------


class TickerFieldKind(StrEnum):
    """How a ticker field is read (see ``TICKER_FIELDS``)."""

    PRICE = "PRICE"
    """A decimal of zero or more."""
    SIGNED = "SIGNED"
    """A decimal of either sign (a funding rate, a 24 h change)."""
    TIME = "TIME"
    """Milliseconds; 0 is "not set" (None)."""
    COUNT = "COUNT"
    """A whole number (``fundingIntervalHour``)."""
    TEXT = "TEXT"
    """Short printable text."""


type TickerValue = Decimal | int | str | None
"""The value of one ticker field; None means absent or "not set"."""

TICKER_FIELDS: Final = MappingProxyType(
    {
        "lastPrice": ("last_price", TickerFieldKind.PRICE),
        "indexPrice": ("index_price", TickerFieldKind.PRICE),
        "markPrice": ("mark_price", TickerFieldKind.PRICE),
        "prevPrice24h": ("prev_price_24h", TickerFieldKind.PRICE),
        "price24hPcnt": ("price_24h_pcnt", TickerFieldKind.SIGNED),
        "highPrice24h": ("high_price_24h", TickerFieldKind.PRICE),
        "lowPrice24h": ("low_price_24h", TickerFieldKind.PRICE),
        "prevPrice1h": ("prev_price_1h", TickerFieldKind.PRICE),
        "openInterest": ("open_interest", TickerFieldKind.PRICE),
        "openInterestValue": ("open_interest_value", TickerFieldKind.PRICE),
        "turnover24h": ("turnover_24h", TickerFieldKind.PRICE),
        "volume24h": ("volume_24h", TickerFieldKind.PRICE),
        "fundingRate": ("funding_rate", TickerFieldKind.SIGNED),
        "nextFundingTime": ("next_funding_ms", TickerFieldKind.TIME),
        "fundingIntervalHour": ("funding_interval_hours", TickerFieldKind.COUNT),
        "fundingCap": ("funding_cap", TickerFieldKind.PRICE),
        "bid1Price": ("bid_price", TickerFieldKind.PRICE),
        "bid1Size": ("bid_size", TickerFieldKind.PRICE),
        "ask1Price": ("ask_price", TickerFieldKind.PRICE),
        "ask1Size": ("ask_size", TickerFieldKind.PRICE),
        "deliveryTime": ("delivery_ms", TickerFieldKind.TIME),
        "curPreListingPhase": ("pre_listing_phase", TickerFieldKind.TEXT),
        "tickDirection": ("tick_direction", TickerFieldKind.TEXT),
    }
)
"""Wire name -> (attribute of ``BybitTicker``, kind). Every other key is ignored (new fields are
tolerated); ``basis`` and the other dated-future fields are not read by task MV7."""
_KIND_OF_ATTRIBUTE: Final = MappingProxyType(dict(TICKER_FIELDS.values()))


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitTicker:
    """One ticker: a REST row, or the merged state of a stream topic (``stream_codec``).

    Every field but ``symbol`` may be None (absent, "" on the wire, or a time of 0). A REST row and
    a stream snapshot carry different subsets (the stream has ``tick_direction``, never
    ``delivery_ms``); a stream delta changes only the fields it names (task MV7: "an omitted field
    means unchanged").
    """

    symbol: str
    last_price: Decimal | None = None
    index_price: Decimal | None = None
    mark_price: Decimal | None = None
    prev_price_24h: Decimal | None = None
    price_24h_pcnt: Decimal | None = None
    high_price_24h: Decimal | None = None
    low_price_24h: Decimal | None = None
    prev_price_1h: Decimal | None = None
    open_interest: Decimal | None = None
    open_interest_value: Decimal | None = None
    turnover_24h: Decimal | None = None
    volume_24h: Decimal | None = None
    funding_rate: Decimal | None = None
    next_funding_ms: int | None = None
    funding_interval_hours: int | None = None
    funding_cap: Decimal | None = None
    bid_price: Decimal | None = None
    bid_size: Decimal | None = None
    ask_price: Decimal | None = None
    ask_size: Decimal | None = None
    delivery_ms: int | None = None
    pre_listing_phase: str | None = None
    tick_direction: str | None = None

    def __post_init__(self) -> None:
        """Refuse a value that no venue row could produce."""
        check_symbol(self.symbol)
        for item in fields(self):
            kind = _KIND_OF_ATTRIBUTE.get(item.name)
            if kind is None:
                continue
            fault = _ticker_value_fault(getattr(self, item.name), kind)
            if fault:
                raise ValueError(f"ticker field {item.name} is not a valid {kind.value} value")

    def mark_price_tick(self, event_ms: int, source: DataSource) -> MarkPriceTick | None:
        """The ticker's mark as the shared ``MarkPriceTick``; None without a mark or an index.

        ``next_funding_ms`` is 0 when the ticker has no next funding (a dated future), as in the
        shared record; ``event_ms`` is the venue time of the answer or the frame.
        """
        if self.mark_price is None or self.index_price is None:
            return None
        return MarkPriceTick(
            symbol=self.symbol,
            mark=self.mark_price,
            index=self.index_price,
            next_funding_ms=self.next_funding_ms or 0,
            event_ms=event_ms,
            source=source,
            funding_rate=self.funding_rate,
        )


def _ticker_value_fault(value: object, kind: TickerFieldKind) -> bool:
    if value is None:
        return False
    match kind:
        case TickerFieldKind.PRICE:
            return _decimal_fault(value, signed=False)
        case TickerFieldKind.SIGNED:
            return _decimal_fault(value, signed=True)
        case TickerFieldKind.TIME | TickerFieldKind.COUNT:
            return _int_fault(value)
        case TickerFieldKind.TEXT:
            return not isinstance(value, str) or not value or not value.isprintable()


def _ticker_value(raw: object, key: str, kind: TickerFieldKind) -> TickerValue:
    if raw is None or raw == "":
        return None
    match kind:
        case TickerFieldKind.PRICE:
            return decimal_value(raw, key)
        case TickerFieldKind.SIGNED:
            return decimal_value(raw, key, signed=True)
        case TickerFieldKind.TIME:
            return integer_value(raw, key) or None
        case TickerFieldKind.COUNT:
            return integer_value(raw, key)
        case TickerFieldKind.TEXT:
            return text_value(raw, key)


def ticker_fields(row: Mapping[str, object]) -> dict[str, TickerValue]:
    """The ``BybitTicker`` attributes of the fields a row NAMES (absent keys are not in the result;
    "" is None). Used for REST rows and for stream snapshots and deltas alike.

    Raises:
        ParseFailure: a named field is not a value of its kind.
    """
    return {
        attribute: _ticker_value(row[key], key, kind)
        for key, (attribute, kind) in TICKER_FIELDS.items()
        if key in row
    }


def parse_ticker_row(row: Mapping[str, object]) -> BybitTicker:
    """One REST ticker row.

    Raises:
        ParseFailure: the symbol or a field cannot be read.
    """
    try:
        symbol = check_symbol(text_value(required(row, _SYMBOL), _SYMBOL))
    except ValueError:
        raise ParseFailure(_SYMBOL, "not_a_symbol") from None
    changes: dict[str, Any] = ticker_fields(row)
    try:
        return replace(BybitTicker(symbol=symbol), **changes)
    except ValueError:
        raise ParseFailure(_SYMBOL, "invalid_ticker") from None


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitTickerBatch:
    """The REST tickers of one category (one call, every symbol) or of one symbol."""

    category: BybitCategory
    tickers: tuple[BybitTicker, ...]
    rejected: int
    samples: tuple[str, ...]
    venue_time_ms: int
    fetched_utc_ns: int

    def __post_init__(self) -> None:
        """Refuse a batch that names a symbol twice."""
        if len({ticker.symbol for ticker in self.tickers}) != len(self.tickers):
            raise ValueError("a symbol appears twice in the tickers")

    def get(self, symbol: str) -> BybitTicker | None:
        """The ticker of ``symbol``, or None."""
        return next((ticker for ticker in self.tickers if ticker.symbol == symbol), None)


def parse_tickers(
    payload: object, *, category: BybitCategory, fetched_utc_ns: int
) -> BybitTickerBatch:
    """``/v5/market/tickers`` of ``category``: every row that reads; a bad row is counted.

    Raises:
        ParseFailure: the envelope, the category or the list cannot be read, a symbol appears
            twice, or no row reads at all (an answer with rows but none usable is not data).
    """
    answer = envelope(payload)
    _check_category(answer.result, category)
    rows = as_array(required(answer.result, _LIST), _LIST)
    tickers: list[BybitTicker] = []
    rejections = Rejections()
    for index, raw in enumerate(rows):
        try:
            tickers.append(parse_ticker_row(as_object(raw, f"list[{index}]")))
        except ParseFailure as failure:
            rejections.note(row_name(raw, index), failure)
    if rows and not tickers:
        raise ParseFailure(_LIST, "no_usable_row")
    try:
        return BybitTickerBatch(
            category=category,
            tickers=tuple(tickers),
            rejected=rejections.count,
            samples=rejections.samples,
            venue_time_ms=answer.venue_time_ms,
            fetched_utc_ns=fetched_utc_ns,
        )
    except ValueError:
        raise ParseFailure(_LIST, "duplicate_symbol") from None


# ---------------------------------------------------------------------------------------------
# Order book
# ---------------------------------------------------------------------------------------------


def _levels(raw: object, where: str) -> tuple[Level, ...]:
    levels: list[Level] = []
    for index, item in enumerate(as_array(raw, where)):
        pair = as_array(item, f"{where}[{index}]")
        if len(pair) != _LEVEL_FIELDS:
            raise ParseFailure(f"{where}[{index}]", "not_a_level")
        levels.append(
            (
                decimal_value(pair[0], f"{where}[{index}].price"),
                decimal_value(pair[1], f"{where}[{index}].size"),
            )
        )
    return tuple(levels)


def parse_orderbook(payload: object, *, symbol: str, requested_limit: int) -> DepthSnapshot:
    """``/v5/market/orderbook`` of one symbol as a ``DepthSnapshot`` (see the module docstring).

    ``last_update_id`` is ``u``, ``event_ms`` is ``ts`` and ``tx_ms`` is ``cts`` (the matching
    engine's time; ``ts`` when absent). The snapshot remembers ``requested_limit``, so a side with
    fewer levels is known entirely.

    Raises:
        ParseFailure: another symbol, broken levels, or a snapshot ``DepthSnapshot`` refuses.
    """
    result = envelope(payload).result
    _check_result_symbol(result, "s", symbol)
    event_ms = integer_value(required(result, "ts"), "ts")
    raw_cts = result.get("cts")
    tx_ms = event_ms if raw_cts is None else integer_value(raw_cts, "cts")
    try:
        return DepthSnapshot(
            last_update_id=integer_value(required(result, "u"), "u"),
            event_ms=event_ms,
            tx_ms=tx_ms,
            bids=_levels(required(result, "b"), "b"),
            asks=_levels(required(result, "a"), "a"),
            requested_limit=requested_limit,
        )
    except ValueError:
        raise ParseFailure("orderbook", "invalid_snapshot") from None


def check_orderbook_limit(limit: object) -> int:
    """``limit`` of an order book read: 1 to ``ORDERBOOK_LIMIT_MAX``.

    Raises:
        ValueError: anything else.
    """
    return _check_limit(limit, ORDERBOOK_LIMIT_MAX)


# ---------------------------------------------------------------------------------------------
# Klines
# ---------------------------------------------------------------------------------------------


class KlineKind(StrEnum):
    """Which of the three kline reads (the value is the last path segment)."""

    TRADE = "kline"
    MARK = "mark-price-kline"
    INDEX = "index-price-kline"


KLINE_SLOTS: Final = MappingProxyType(
    {
        KlineKind.TRADE: _TRADE_KLINE_SLOTS,
        KlineKind.MARK: _PRICE_KLINE_SLOTS,
        KlineKind.INDEX: _PRICE_KLINE_SLOTS,
    }
)
"""Slots of a row of each kind (LIVE: seven for a trade kline, five for a mark or index kline)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitKline:
    """One bar. ``end_ms`` is the bar's last millisecond (start + length - 1; the REST row has no
    end, the stream row names it). ``volume`` and ``turnover`` exist only on a trade kline."""

    start_ms: int
    end_ms: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None = None
    turnover: Decimal | None = None

    def __post_init__(self) -> None:
        """Refuse a bar that no venue could have sent."""
        if _int_fault(self.start_ms) or _int_fault(self.end_ms) or self.end_ms < self.start_ms:
            raise ValueError("a bar has two non-negative times, end not before start")
        prices = (self.open, self.high, self.low, self.close)
        if any(_decimal_fault(price, signed=False) for price in prices):
            raise ValueError("a bar's prices are finite Decimals of zero or more")
        if (self.volume is None) != (self.turnover is None) or any(
            value is not None and _decimal_fault(value, signed=False)
            for value in (self.volume, self.turnover)
        ):
            raise ValueError("volume and turnover come together, as Decimals of zero or more")
        if (
            not self.low <= min(self.open, self.close)
            or not max(self.open, self.close) <= self.high
        ):
            raise ValueError(
                "the prices of the bar are not consistent (low <= open, close <= high)"
            )


@dataclass(frozen=True, slots=True)
class KlineRequest:
    """One kline read, checked before it is sent: kind, category, symbol, timeframe, limit and the
    optional ``end`` (milliseconds) that pages backwards.

    Raises (on construction):
        ValueError: a part that the client must not send (another timeframe, a limit outside 1 to
            1000, a symbol that is not a Bybit symbol).
    """

    kind: KlineKind
    category: BybitCategory
    symbol: str
    timeframe: Timeframe
    limit: int
    end_ms: int | None = None

    def __post_init__(self) -> None:
        """Refuse a request that may not be sent."""
        kind: object = self.kind
        frame: object = self.timeframe
        if not isinstance(kind, KlineKind) or not isinstance(frame, Timeframe):
            raise TypeError("kind and timeframe are members of their vocabularies")
        check_symbol(self.symbol)
        _check_limit(self.limit, KLINE_LIMIT_MAX)
        _check_time(self.end_ms, "end_ms")

    @property
    def interval(self) -> str:
        """The Bybit ``interval`` text of the timeframe (``endpoints.KLINE_INTERVALS``)."""
        return KLINE_INTERVALS[self.timeframe]


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitKlinePage:
    """CLOSED bars of one kline read, oldest first, and whether the forming bar was left out.

    A bar is closed when the venue's own answer time (``venue_time_ms``) is at least
    ``KLINE_SETTLE_MS`` after its end; a bar that is not is held back (``forming_dropped``) and the
    caller asks again later. A short page is complete history (a new listing), not an error.
    """

    request: KlineRequest
    bars: tuple[BybitKline, ...]
    forming_dropped: bool
    venue_time_ms: int
    fetched_utc_ns: int


def _kline_row(raw: object, where: str, kind: KlineKind, frame: Timeframe) -> BybitKline:
    row = as_array(raw, where)
    if len(row) != KLINE_SLOTS[kind]:
        raise ParseFailure(where, "wrong_slot_count")
    start = integer_value(row[0], f"{where}.start")
    if bucket_open_ms(start, frame) != start:
        raise ParseFailure(f"{where}.start", "not_on_the_interval")
    values = [decimal_value(item, f"{where}[{slot}]") for slot, item in enumerate(row[1:], 1)]
    volume, turnover = (values[4], values[5]) if kind is KlineKind.TRADE else (None, None)
    try:
        return BybitKline(
            start_ms=start,
            end_ms=start + frame.milliseconds - 1,
            open=values[0],
            high=values[1],
            low=values[2],
            close=values[3],
            volume=volume,
            turnover=turnover,
        )
    except ValueError:
        raise ParseFailure(where, "inconsistent_bar") from None


def parse_kline_page(
    payload: object, *, request: KlineRequest, fetched_utc_ns: int
) -> BybitKlinePage:
    """A kline, mark-price-kline or index-price-kline answer as closed bars, oldest first.

    Raises:
        ParseFailure: another symbol or category, a row that does not read (the whole page fails:
            a gap is never silent), rows not strictly NEWEST FIRST, or more rows than asked for.
    """
    answer = envelope(payload)
    _check_category(answer.result, request.category)
    _check_result_symbol(answer.result, _SYMBOL, request.symbol)
    rows = as_array(required(answer.result, _LIST), _LIST)
    if len(rows) > request.limit:
        raise ParseFailure(_LIST, "more_rows_than_asked")
    newest_first = [
        _kline_row(raw, f"list[{index}]", request.kind, request.timeframe)
        for index, raw in enumerate(rows)
    ]
    bars = newest_first[::-1]
    if any(later.start_ms <= earlier.start_ms for earlier, later in pairwise(bars)):
        raise ParseFailure(_LIST, "not_newest_first")
    cut = next(
        (
            index
            for index, bar in enumerate(bars)
            if not is_bar_closed(bar.end_ms, answer.venue_time_ms, KLINE_SETTLE_MS)
        ),
        len(bars),
    )
    return BybitKlinePage(
        request=request,
        bars=tuple(bars[:cut]),
        forming_dropped=cut < len(bars),
        venue_time_ms=answer.venue_time_ms,
        fetched_utc_ns=fetched_utc_ns,
    )


# ---------------------------------------------------------------------------------------------
# Funding history and open interest
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FundingRequest:
    """One funding history read: symbol, limit (1 to 200) and an optional window.

    Raises (on construction):
        ValueError: a part that may not be sent; a ``start_ms`` without an ``end_ms`` among them
            (DOC v5/market/history-fund-rate: passing only a start time is an error there).
    """

    category: BybitCategory
    symbol: str
    limit: int
    start_ms: int | None = None
    end_ms: int | None = None

    def __post_init__(self) -> None:
        """Refuse a request that may not be sent."""
        check_symbol(self.symbol)
        _check_limit(self.limit, FUNDING_LIMIT_MAX)
        start = _check_time(self.start_ms, "start_ms")
        end = _check_time(self.end_ms, "end_ms")
        if start is not None and (end is None or start > end):
            raise ValueError("a start time needs an end time at or after it")


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitFundingRow:
    """One funding settlement: its time and its rate (either sign)."""

    funding_ms: int
    rate: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitFundingPage:
    """Funding settlements of one symbol, oldest first."""

    request: FundingRequest
    rows: tuple[BybitFundingRow, ...]
    venue_time_ms: int

    def spacings_ms(self) -> tuple[int, ...]:
        """The time between each two settlements (the symbol's OWN interval, never assumed)."""
        return tuple(
            later.funding_ms - earlier.funding_ms for earlier, later in pairwise(self.rows)
        )


def parse_funding_history(payload: object, *, request: FundingRequest) -> BybitFundingPage:
    """``/v5/market/funding/history`` of one symbol, oldest first.

    Raises:
        ParseFailure: another category or symbol, a row that does not read, rows not strictly
            newest first, or more rows than asked for.
    """
    answer = envelope(payload)
    _check_category(answer.result, request.category)
    rows = as_array(required(answer.result, _LIST), _LIST)
    if len(rows) > request.limit:
        raise ParseFailure(_LIST, "more_rows_than_asked")
    newest_first: list[BybitFundingRow] = []
    for index, raw in enumerate(rows):
        row = as_object(raw, f"list[{index}]")
        _check_result_symbol(row, _SYMBOL, request.symbol)
        newest_first.append(
            BybitFundingRow(
                funding_ms=integer_value(
                    required(row, "fundingRateTimestamp"), "fundingRateTimestamp"
                ),
                rate=decimal_value(required(row, "fundingRate"), "fundingRate", signed=True),
            )
        )
    ordered = newest_first[::-1]
    if any(later.funding_ms <= earlier.funding_ms for earlier, later in pairwise(ordered)):
        raise ParseFailure(_LIST, "not_newest_first")
    return BybitFundingPage(
        request=request, rows=tuple(ordered), venue_time_ms=answer.venue_time_ms
    )


@dataclass(frozen=True, slots=True)
class OpenInterestRequest:
    """One open interest read: symbol, ``intervalTime``, limit (1 to 200), optional cursor.

    Raises (on construction):
        ValueError: a part that may not be sent.
    """

    category: BybitCategory
    symbol: str
    interval: OpenInterestInterval
    limit: int
    cursor: str | None = None

    def __post_init__(self) -> None:
        """Refuse a request that may not be sent."""
        interval: object = self.interval
        if not isinstance(interval, OpenInterestInterval):
            raise TypeError("interval is an OpenInterestInterval member")
        check_symbol(self.symbol)
        _check_limit(self.limit, OPEN_INTEREST_LIMIT_MAX)
        if self.cursor is not None and not _CURSOR.fullmatch(self.cursor):
            raise ValueError("a cursor is printable ASCII without white space")


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitOpenInterestRow:
    """The open interest (in the base coin) at one moment."""

    time_ms: int
    open_interest: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitOpenInterestPage:
    """Open interest of one symbol, oldest first, and the cursor of the next (older) page."""

    request: OpenInterestRequest
    rows: tuple[BybitOpenInterestRow, ...]
    next_cursor: str | None
    venue_time_ms: int


def parse_open_interest(payload: object, *, request: OpenInterestRequest) -> BybitOpenInterestPage:
    """``/v5/market/open-interest`` of one symbol, oldest first.

    Raises:
        ParseFailure: another category or symbol, a row that does not read, rows not strictly
            newest first, more rows than asked for, or an unreadable cursor.
    """
    answer = envelope(payload)
    _check_category(answer.result, request.category)
    _check_result_symbol(answer.result, _SYMBOL, request.symbol)
    rows = as_array(required(answer.result, _LIST), _LIST)
    if len(rows) > request.limit:
        raise ParseFailure(_LIST, "more_rows_than_asked")
    newest_first = []
    for index, raw in enumerate(rows):
        row = as_object(raw, f"list[{index}]")
        newest_first.append(
            BybitOpenInterestRow(
                time_ms=integer_value(required(row, "timestamp"), "timestamp"),
                open_interest=decimal_value(required(row, "openInterest"), "openInterest"),
            )
        )
    ordered = newest_first[::-1]
    if any(later.time_ms <= earlier.time_ms for earlier, later in pairwise(ordered)):
        raise ParseFailure(_LIST, "not_newest_first")
    return BybitOpenInterestPage(
        request=request,
        rows=tuple(ordered),
        next_cursor=_cursor(answer.result),
        venue_time_ms=answer.venue_time_ms,
    )


# ---------------------------------------------------------------------------------------------
# Risk-limit tiers
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitRiskTier:
    """One risk-limit tier exactly as the venue states it (the BracketTable rounds the leverage)."""

    tier_id: int
    risk_limit_value: Decimal
    maintenance_margin: Decimal
    initial_margin: Decimal
    max_leverage: Decimal
    mm_deduction: Decimal
    lowest_risk: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitRiskLimits:
    """The tiers of one symbol: as the venue sent them, and as the L0 ``BracketTable``.

    The table is on a NOTIONAL basis (plan 4.4): tier n runs from the previous tier's
    ``riskLimitValue`` (0 for the first) to its own, with ``maintenanceMargin`` as the rate and
    ``mmDeduction`` as the maintenance amount ``cum`` ("" on tier 1 is 0). Its leverage cap is the
    venue's ``maxLeverage`` cut DOWN to a whole number and to ``MAX_LEVERAGE_REQUEST`` (125): Bybit
    gives BTCUSDT 150 on tier 1 and 1.43 on tier 34 (LIVE); a smaller cap is the safe side.
    """

    tiers: tuple[BybitRiskTier, ...]
    table: BracketTable
    venue_time_ms: int


def _leverage_cap(value: Decimal, where: str) -> int:
    whole = int(value.to_integral_value(rounding=ROUND_FLOOR))
    if whole < 1:
        raise ParseFailure(where, "leverage_below_one")
    return min(whole, MAX_LEVERAGE_REQUEST)


def _risk_tier(raw: object, where: str, symbol: str) -> BybitRiskTier:
    row = as_object(raw, where)
    _check_result_symbol(row, _SYMBOL, symbol)
    lowest = integer_value(required(row, "isLowestRisk"), "isLowestRisk")
    return BybitRiskTier(
        tier_id=integer_value(required(row, "id"), "id"),
        risk_limit_value=decimal_value(required(row, "riskLimitValue"), "riskLimitValue"),
        maintenance_margin=decimal_value(required(row, "maintenanceMargin"), "maintenanceMargin"),
        initial_margin=decimal_value(required(row, "initialMargin"), "initialMargin"),
        max_leverage=decimal_value(required(row, "maxLeverage"), "maxLeverage"),
        mm_deduction=optional_decimal(row, "mmDeduction") or Decimal(0),
        lowest_risk=lowest == 1,
    )


def parse_risk_limit(
    payload: object,
    *,
    category: BybitCategory,
    symbol: str,
    segment: ContractVenue,
    as_of_utc_ns: int,
) -> BybitRiskLimits:
    """``/v5/market/risk-limit`` of one symbol as its tiers and its ``BracketTable``.

    Raises:
        ParseFailure: another category or symbol, a tier that does not read, tiers that are not
            strictly ascending, a further page (the table of one symbol fits one page, LIVE: 35
            tiers; a partial table would understate the risk), or a table the L0 model refuses.
    """
    answer = envelope(payload)
    _check_category(answer.result, category)
    if _cursor(answer.result) is not None:
        raise ParseFailure(_NEXT_CURSOR, "partial_table")
    rows = as_array(required(answer.result, _LIST), _LIST)
    if not rows:
        raise ParseFailure(_LIST, "no_tier")
    tiers = tuple(_risk_tier(raw, f"list[{index}]", symbol) for index, raw in enumerate(rows))
    if any(
        later.risk_limit_value <= earlier.risk_limit_value for earlier, later in pairwise(tiers)
    ):
        raise ParseFailure(_LIST, "tiers_not_ascending")
    floors = (Decimal(0), *(tier.risk_limit_value for tier in tiers[:-1]))
    try:
        brackets = tuple(
            BracketTier(
                floor=floor,
                cap=tier.risk_limit_value,
                maint_margin_ratio=tier.maintenance_margin,
                cum=tier.mm_deduction,
                max_leverage=_leverage_cap(tier.max_leverage, f"tier[{tier.tier_id}]"),
            )
            for floor, tier in zip(floors, tiers, strict=True)
        )
        table = BracketTable(
            symbol=symbol,
            venue=segment,
            source=RISK_LIMIT_SOURCE,
            basis=BracketBasis.NOTIONAL,
            tiers=brackets,
            as_of_utc_ns=as_of_utc_ns,
        )
    except ValidationError as error:
        first = error.errors(include_input=False, include_url=False, include_context=False)[0]
        raise ParseFailure("tiers", str(first["type"])) from None
    return BybitRiskLimits(tiers=tiers, table=table, venue_time_ms=answer.venue_time_ms)


# ---------------------------------------------------------------------------------------------
# Public trades
# ---------------------------------------------------------------------------------------------


class BybitSide(StrEnum):
    """The taker side of a public trade, or the side of a liquidated position (DOC v5/enum)."""

    BUY = "Buy"
    SELL = "Sell"


def parse_side(value: object, where: str) -> BybitSide:
    """``Buy`` or ``Sell``; anything else is not read (no side is guessed).

    Raises:
        ParseFailure: another value.
    """
    if value == BybitSide.BUY.value:
        return BybitSide.BUY
    if value == BybitSide.SELL.value:
        return BybitSide.SELL
    raise ParseFailure(where, "not_a_side")


@dataclass(frozen=True, slots=True, kw_only=True)
class BybitPublicTrade:
    """One public trade of the tape (REST ``recent-trade`` or the ``publicTrade`` topic)."""

    exec_id: str
    symbol: str
    price: Decimal
    size: Decimal
    side: BybitSide
    time_ms: int
    block_trade: bool
    rpi_trade: bool | None
    seq: int | None


@dataclass(frozen=True, slots=True)
class RecentTradeRequest:
    """One recent-trade read: symbol and limit (1 to 1000).

    Raises (on construction):
        ValueError: a part that may not be sent.
    """

    category: BybitCategory
    symbol: str
    limit: int

    def __post_init__(self) -> None:
        """Refuse a request that may not be sent."""
        check_symbol(self.symbol)
        _check_limit(self.limit, RECENT_TRADE_LIMIT_MAX)


def _recent_trade(raw: object, where: str, symbol: str) -> BybitPublicTrade:
    row = as_object(raw, where)
    _check_result_symbol(row, _SYMBOL, symbol)
    rpi = row.get("isRPITrade")
    seq = row.get("seq")
    return BybitPublicTrade(
        exec_id=text_value(required(row, "execId"), "execId"),
        symbol=symbol,
        price=decimal_value(required(row, "price"), "price"),
        size=decimal_value(required(row, "size"), "size"),
        side=parse_side(required(row, "side"), "side"),
        time_ms=integer_value(required(row, "time"), "time"),
        block_trade=flag(required(row, "isBlockTrade"), "isBlockTrade"),
        rpi_trade=None if rpi is None else flag(rpi, "isRPITrade"),
        seq=None if seq is None else integer_value(seq, "seq"),
    )


def parse_recent_trades(
    payload: object, *, request: RecentTradeRequest
) -> tuple[BybitPublicTrade, ...]:
    """``/v5/market/recent-trade`` of one symbol, OLDEST first (the venue sends newest first).

    Raises:
        ParseFailure: another category or symbol, a row that does not read, rows whose times go
            forward in the venue's order, or more rows than asked for.
    """
    answer = envelope(payload)
    _check_category(answer.result, request.category)
    rows = as_array(required(answer.result, _LIST), _LIST)
    if len(rows) > request.limit:
        raise ParseFailure(_LIST, "more_rows_than_asked")
    trades = [
        _recent_trade(raw, f"list[{index}]", request.symbol) for index, raw in enumerate(rows)
    ][::-1]
    if any(later.time_ms < earlier.time_ms for earlier, later in pairwise(trades)):
        raise ParseFailure(_LIST, "not_newest_first")
    return tuple(trades)


__all__ = [
    "KLINE_SETTLE_MS",
    "KLINE_SLOTS",
    "RISK_LIMIT_SOURCE",
    "SYMBOL_PATTERN",
    "TICKER_FIELDS",
    "BybitFundingPage",
    "BybitFundingRow",
    "BybitKline",
    "BybitKlinePage",
    "BybitMaintenance",
    "BybitOpenInterestPage",
    "BybitOpenInterestRow",
    "BybitPublicTrade",
    "BybitRiskLimits",
    "BybitRiskTier",
    "BybitSide",
    "BybitSystemStatus",
    "BybitTicker",
    "BybitTickerBatch",
    "FundingRequest",
    "KlineKind",
    "KlineRequest",
    "OpenInterestRequest",
    "RecentTradeRequest",
    "TickerFieldKind",
    "TickerValue",
    "check_orderbook_limit",
    "check_symbol",
    "parse_funding_history",
    "parse_kline_page",
    "parse_open_interest",
    "parse_orderbook",
    "parse_recent_trades",
    "parse_risk_limit",
    "parse_server_time",
    "parse_side",
    "parse_system_status",
    "parse_ticker_row",
    "parse_tickers",
    "ticker_fields",
]
