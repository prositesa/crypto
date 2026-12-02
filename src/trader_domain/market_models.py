"""The shared records of market data: book top, mark price, session, kline bar, listing (L0).

"What does one piece of public market data look like once it is parsed, whichever way it came?"
These are the values that travel between a decoder, the hub's state store, the REST client and the
data-quality rules. They are pure values: no I/O, no clock, no asyncio, no configuration. Times
arrive as integers (milliseconds of the exchange, or the monotonic and UTC nanoseconds that the
caller read from its own ``Clock``).

Owner document: MARKET_INTELLIGENCE.md section 3.1 (sources) and section 11 (MI-Q01 to MI-Q03:
    what makes a price or a book unusable); research/binance.md BX-ENV-07 and BX-FLT-01 to 04;
    the Phase 3 design of 2026-10-10 (decisions D2, D12, D18, D22, D23 and task T5).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Hot-path records (``BookTop``, ``MarkPriceTick``, ``SessionState``, ``KlineBar``) are frozen,
slotted dataclasses with keyword-only fields. They are validated STRUCTURALLY when built: a price is
a finite ``Decimal`` of zero or more (never a float, a bool or NaN), an id or a time is a plain
non-negative ``int``. They are NOT judged: a zero price, a zero quantity and a crossed top are
carried as they are, because the data-quality rules (MD-20, MD-23, task T9) must be able to see
them and name them INVALID or CROSSED; a decoder that threw such a row away would turn a bad price
into silence. Report-style records (``Listing``) are pydantic models like the other read models.

Every recordable model has ``to_record()``: a flat ``dict`` with sorted keys whose values are
``str`` or ``int`` only, a Decimal in its canonical text (``0.10`` and ``0.1`` give the same text),
a missing optional value left out, and a ``kind`` key that names the record. Nothing persists them
in Phase 3 (decision D24); ``MarketEventSink`` (market_ports.py) is where a later phase plugs in.

Facts the records rest on (LIVE 2026-10-10 unless marked):

* ``BookTop.update_id`` is the ``u`` of the ``bookTicker`` stream and the ``lastUpdateId`` of the
  REST row; they are the same counter (equal in every case where the stream had emitted before the
  REST read: 28 of 28 comparable rows of one capture). A REST row has one time, ``time``, which is
  stored as both ``event_ms`` and ``tx_ms``.
* In the ``!markPrice@arr`` frames the field ``T`` is the NEXT FUNDING TIME and not a transaction
  time; a delivery contract has ``next_funding_ms`` 0 and ``funding_rate`` 0, which is normal.
* A COIN-M REST row carries ``pair``; stream rows carry ``st`` (USD-M 1, COIN-M 2), kept here as
  ``venue_tag`` and checked by the hub, which has the listing.
* A kline row has 12 slots; the bar keeps the 11 that matter. For COIN-M the volumes in slots 5 and
  9 are contracts and the quote volumes in slots 7 and 10 are coin.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Context, Decimal
from enum import StrEnum
from functools import cached_property
from itertools import pairwise
from typing import Final

from pydantic import model_validator

from trader_domain.contract_family import (
    ContractFamily,
    ContractRecord,
    ContractVenue,
    SessionGroup,
    decimal_text,
)
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    SYMBOL_MAX_LENGTH,
    ExchangeModel,
    PositiveInt,
    RawText,
)
from trader_domain.order_book import BookState
from trader_domain.venues import require_binance_segment

MAX_INT64: Final = 2**63 - 1
"""Engineering bound, no document id: the largest id, time or count (a signed 64-bit integer; LIVE
2026-10-10 update ids were about 1.2e13 and times about 1.8e12)."""

MAX_SAMPLE_CHARS: Final = 80
"""Engineering bound, no document id: characters of a kept sample of bad input (printable,
shortened; G13 of the Phase 3 plan)."""

MAX_SAMPLES: Final = 3
"""Engineering bound, no document id: samples of bad input kept per counter (G13)."""

MAX_INTERVAL_CHARS: Final = 8
"""Engineering bound, no document id: characters of a kline interval text (``15m`` has 3)."""

_BPS_PER_UNIT: Final = Decimal(10_000)
_HALF: Final = Decimal(2)
_BPS_CONTEXT: Final = Context(prec=2 * DECIMAL_MAX_DIGITS)
"""A mid price and a spread of two 40-digit numbers are exact in this context."""


# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------


class DataSource(StrEnum):
    """Where a value came from: a WebSocket frame, or a REST answer (fallback or reconcile)."""

    STREAM = "STREAM"
    REST = "REST"


class SessionType(StrEnum):
    """The type of a trading session of ``tradingSchedule`` and ``tradingSession`` (LIVE)."""

    PRE_MARKET = "PRE_MARKET"
    REGULAR = "REGULAR"
    AFTER_MARKET = "AFTER_MARKET"
    OVERNIGHT = "OVERNIGHT"
    NO_TRADING = "NO_TRADING"
    UNKNOWN = "UNKNOWN"


def parse_session_type(text: object) -> SessionType:
    """The ``SessionType`` named by ``text``; anything else (no string, unknown) is UNKNOWN."""
    if isinstance(text, str):
        try:
            return SessionType(text.strip())
        except ValueError:
            return SessionType.UNKNOWN
    return SessionType.UNKNOWN


class StreamHost(StrEnum):
    """The WebSocket host families of the Futures exchange (values are the configuration words).

    ``fstream`` serves USD-M and, per the key ``stream.coinm_host``, may serve COIN-M too;
    ``dstream`` serves COIN-M (decision D7). The origin of each host is configuration.
    """

    FSTREAM = "fstream"
    DSTREAM = "dstream"


class StreamKind(StrEnum):
    """The kinds of stream Phase 3 subscribes to; every kind has exactly one route per host."""

    BOOK_TICKER = "BOOK_TICKER"
    ALL_BOOK_TICKERS = "ALL_BOOK_TICKERS"
    DEPTH = "DEPTH"
    MARK_PRICE = "MARK_PRICE"
    ALL_MARK_PRICES = "ALL_MARK_PRICES"
    KLINE = "KLINE"
    ALL_TICKERS = "ALL_TICKERS"
    AGGREGATE_TRADE = "AGGREGATE_TRADE"
    TRADING_SESSION = "TRADING_SESSION"
    PARTIAL_DEPTH = "PARTIAL_DEPTH"


def stream_host_for(venue: ContractVenue, coinm_host: StreamHost) -> StreamHost:
    """The stream host that serves the per-symbol streams of ``venue`` (decision D7).

    USD-M symbols always go to ``fstream``; COIN-M symbols go to ``coinm_host`` (key
    ``stream.coinm_host``, default ``dstream``).

    Raises:
        ValueError: ``venue`` is not a Binance segment (``venues.require_binance_segment``).
    """
    require_binance_segment(venue)
    return StreamHost.FSTREAM if venue is ContractVenue.USD_M else coinm_host


def safe_sample(text: str, limit: int = MAX_SAMPLE_CHARS) -> str:
    """A printable, shortened copy of untrusted text, for a kept sample or a message.

    Every character that is not printable (or is a space other than a plain space) becomes ``?``;
    text longer than ``limit`` is cut and ends in three dots.
    """
    cleaned = "".join(
        char if char.isprintable() and (char == " " or not char.isspace()) else "?" for char in text
    )
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(limit - 3, 0)] + "..."


# ---------------------------------------------------------------------------------------------
# Structural checks (not judgements: see the module docstring)
# ---------------------------------------------------------------------------------------------


def _int_fault(name: str, value: object) -> str | None:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        return f"{name} must be an int from 0 to {MAX_INT64}"
    return None


def _optional_int_fault(name: str, value: object) -> str | None:
    return None if value is None else _int_fault(name, value)


def _decimal_fault(name: str, value: object, *, signed: bool = False) -> str | None:
    if (
        not isinstance(value, Decimal)
        or not value.is_finite()
        or len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(value.adjusted()) > DECIMAL_MAX_EXPONENT
    ):
        return f"{name} must be a finite Decimal"
    if not signed and value < 0:
        return f"{name} must not be negative"
    return None


def _symbol_fault(value: object) -> str | None:
    if (
        type(value) is not str
        or not value
        or len(value) > SYMBOL_MAX_LENGTH
        or any(not char.isprintable() or char.isspace() for char in value)
    ):
        return "symbol is not a valid exchange symbol"
    return None


def _instance_fault(name: str, value: object, expected: type) -> str | None:
    if isinstance(value, expected):
        return None
    return f"{name} is not a {expected.__name__}"


def _tuple_fault(name: str, value: object, expected: type) -> str | None:
    if isinstance(value, tuple) and all(isinstance(item, expected) for item in value):
        return None
    return f"{name} must be a tuple of {expected.__name__}"


def _first_fault(*faults: str | None) -> str | None:
    return next((fault for fault in faults if fault is not None), None)


def _raise_on(fault: str | None) -> None:
    if fault is not None:
        raise ValueError(fault)


# ---------------------------------------------------------------------------------------------
# Book top
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class BookTop:
    """The best bid and ask of one symbol: a ``bookTicker`` frame or a REST ``bookTicker`` row.

    Prices and quantities are finite Decimals of zero or more; a zero price or quantity is carried
    (an expired delivery contract has a zero bid in the REST bulk answer, D23) and judged later.
    ``update_id`` is the shared counter of the stream and the REST row (D12). ``venue_tag`` is the
    ``st`` field as given (USD-M 1, COIN-M 2) or None.
    """

    symbol: str
    bid: Decimal
    bid_qty: Decimal
    ask: Decimal
    ask_qty: Decimal
    update_id: int
    event_ms: int
    tx_ms: int
    source: DataSource
    venue_tag: int | None = None

    def __post_init__(self) -> None:
        """Refuse a value that no exchange row could produce."""
        _raise_on(
            _first_fault(
                _symbol_fault(self.symbol),
                _decimal_fault("bid", self.bid),
                _decimal_fault("bid_qty", self.bid_qty),
                _decimal_fault("ask", self.ask),
                _decimal_fault("ask_qty", self.ask_qty),
                _int_fault("update_id", self.update_id),
                _int_fault("event_ms", self.event_ms),
                _int_fault("tx_ms", self.tx_ms),
                _optional_int_fault("venue_tag", self.venue_tag),
                _instance_fault("source", self.source, DataSource),
            )
        )

    @property
    def is_two_sided(self) -> bool:
        """True when both prices and both quantities are above zero."""
        return self.bid > 0 and self.ask > 0 and self.bid_qty > 0 and self.ask_qty > 0

    @property
    def is_crossed(self) -> bool:
        """True when both prices exist and the bid is at or above the ask (MD-23)."""
        return self.bid > 0 and self.ask > 0 and self.bid >= self.ask

    @property
    def mid(self) -> Decimal | None:
        """The mid of the two prices, or None unless both are above zero."""
        if self.bid <= 0 or self.ask <= 0:
            return None
        return _BPS_CONTEXT.divide(_BPS_CONTEXT.add(self.bid, self.ask), _HALF)

    @property
    def spread_bps(self) -> float | None:
        """(ask - bid) / mid in basis points; negative for a crossed top; None unless both exist."""
        middle = self.mid
        if middle is None:
            return None
        gap = _BPS_CONTEXT.subtract(self.ask, self.bid)
        return float(_BPS_CONTEXT.multiply(_BPS_CONTEXT.divide(gap, middle), _BPS_PER_UNIT))

    def to_record(self) -> dict[str, str | int]:
        """The canonical flat record (sorted keys, text and ints only)."""
        record: dict[str, str | int] = {
            "kind": "book_top",
            "symbol": self.symbol,
            "bid": decimal_text(self.bid),
            "bid_qty": decimal_text(self.bid_qty),
            "ask": decimal_text(self.ask),
            "ask_qty": decimal_text(self.ask_qty),
            "update_id": self.update_id,
            "event_ms": self.event_ms,
            "tx_ms": self.tx_ms,
            "source": self.source.value,
        }
        if self.venue_tag is not None:
            record["venue_tag"] = self.venue_tag
        return dict(sorted(record.items()))


# ---------------------------------------------------------------------------------------------
# Mark price
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkPriceTick:
    """The mark price of one symbol: an element of ``markPrice`` / ``!markPrice@arr`` or a REST row.

    ``next_funding_ms`` is the field ``T`` of the stream (the NEXT FUNDING TIME, not a transaction
    time) or ``nextFundingTime`` of the REST row. A delivery contract has funding rate 0 and next
    funding 0: both are normal and are stored as they are. The converse does not hold: ``next_
    funding_ms == 0`` does NOT identify a delivery contract (LIVE 2026-10-10, wire finding W7: 51
    symbols had it in the arrays, 14 delivery contracts, 36 SETTLING perpetuals and one
    PENDING_TRADING perpetual). Among TRADING symbols only the delivery contracts have it; use
    ``ContractRecord.family`` and the status, never this field. ``estimated_settle`` is the REST
    ``estimatedSettlePrice``; the stream's ``ap`` field is not it (its meaning is UNVERIFIED) and
    is left out. ``funding_rate`` is None when the source gave none. ``event_ms`` is ``E`` of the
    stream or ``time`` of the REST row.
    """

    symbol: str
    mark: Decimal
    index: Decimal
    next_funding_ms: int
    event_ms: int
    source: DataSource
    estimated_settle: Decimal | None = None
    funding_rate: Decimal | None = None
    venue_tag: int | None = None

    def __post_init__(self) -> None:
        """Refuse a value that no exchange row could produce."""
        _raise_on(
            _first_fault(
                _symbol_fault(self.symbol),
                _decimal_fault("mark", self.mark),
                _decimal_fault("index", self.index),
                None
                if self.estimated_settle is None
                else _decimal_fault("estimated_settle", self.estimated_settle),
                None
                if self.funding_rate is None
                else _decimal_fault("funding_rate", self.funding_rate, signed=True),
                _int_fault("next_funding_ms", self.next_funding_ms),
                _int_fault("event_ms", self.event_ms),
                _optional_int_fault("venue_tag", self.venue_tag),
                _instance_fault("source", self.source, DataSource),
            )
        )

    def to_record(self) -> dict[str, str | int]:
        """The canonical flat record (sorted keys, text and ints only)."""
        record: dict[str, str | int] = {
            "kind": "mark_price",
            "symbol": self.symbol,
            "mark": decimal_text(self.mark),
            "index": decimal_text(self.index),
            "next_funding_ms": self.next_funding_ms,
            "event_ms": self.event_ms,
            "source": self.source.value,
        }
        if self.estimated_settle is not None:
            record["estimated_settle"] = decimal_text(self.estimated_settle)
        if self.funding_rate is not None:
            record["funding_rate"] = decimal_text(self.funding_rate)
        if self.venue_tag is not None:
            record["venue_tag"] = self.venue_tag
        return dict(sorted(record.items()))


# ---------------------------------------------------------------------------------------------
# Trading sessions (TradFi underlyings)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionState:
    """One trading session of an underlying's market group (REST schedule, ``tradingSession``).

    ``start_ms`` and ``end_ms`` bound the session (the stream's ``t`` and ``T``); ``event_ms`` is
    the stream's ``E`` and is None for a row of the REST schedule. The group is one of the six real
    schedule keys, never ``SessionGroup.NONE``. A session is information that annotates a quiet
    symbol (D18); it never turns a stale one into a quiet one.
    """

    group: SessionGroup
    session_type: SessionType
    start_ms: int
    end_ms: int
    event_ms: int | None = None

    def __post_init__(self) -> None:
        """Refuse a value that no exchange row could produce."""
        _raise_on(
            _first_fault(
                _instance_fault("group", self.group, SessionGroup),
                None
                if self.group is not SessionGroup.NONE
                else "group must be one of the six schedule keys",
                _instance_fault("session_type", self.session_type, SessionType),
                _int_fault("start_ms", self.start_ms),
                _int_fault("end_ms", self.end_ms),
                _optional_int_fault("event_ms", self.event_ms),
                None if self.start_ms <= self.end_ms else "start_ms is after end_ms",
            )
        )

    @property
    def is_no_trading(self) -> bool:
        """True when the underlying market is closed (type NO_TRADING)."""
        return self.session_type is SessionType.NO_TRADING

    def contains(self, moment_ms: int) -> bool:
        """True when ``start_ms <= moment_ms < end_ms``."""
        return self.start_ms <= moment_ms < self.end_ms

    def to_record(self) -> dict[str, str | int]:
        """The canonical flat record (sorted keys, text and ints only)."""
        record: dict[str, str | int] = {
            "kind": "session",
            "group": self.group.value,
            "session_type": self.session_type.value,
            "start_ms": self.start_ms,
            "end_ms": self.end_ms,
        }
        if self.event_ms is not None:
            record["event_ms"] = self.event_ms
        return dict(sorted(record.items()))


@dataclass(frozen=True, slots=True, kw_only=True)
class TradingSchedule:
    """The answer of ``GET /fapi/v1/tradingSchedule``: the sessions of every group (REST, LIVE).

    The exchange sends about a week back and a week forward; ``update_ms`` may be 21 minutes old.
    The schedule is a cross-check and an annotation only (D18), never a blocking input.
    """

    sessions: tuple[SessionState, ...]
    fetched_utc_ns: int
    update_ms: int | None = None

    def __post_init__(self) -> None:
        """Refuse a value that no exchange row could produce."""
        _raise_on(
            _first_fault(
                _int_fault("fetched_utc_ns", self.fetched_utc_ns),
                _optional_int_fault("update_ms", self.update_ms),
                _tuple_fault("sessions", self.sessions, SessionState),
            )
        )

    def state_at(self, group: SessionGroup, moment_ms: int) -> SessionState | None:
        """The session of ``group`` that contains ``moment_ms``, or None.

        None also when no session contains it and when MORE THAN ONE does (an ambiguous schedule is
        not guessed at). The caller treats None as "session unknown": it removes an annotation and
        never blocks anything.
        """
        matches = [
            item for item in self.sessions if item.group is group and item.contains(moment_ms)
        ]
        return matches[0] if len(matches) == 1 else None


# ---------------------------------------------------------------------------------------------
# Kline bar
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class KlineBar:
    """The numbers of one kline, from a REST row (12 slots) or the ``k`` object of a stream frame.

    It carries no symbol and no interval and no closed flag: those belong to the page or the event
    around it, and ``Candle`` (candles.py) adds them. The prices are one consistent bar: ``low`` is
    not above ``open``, ``close`` or ``high``. A bar of a minute without trades is flat and has
    zero volume and zero trades (LIVE: the exchange sends one for every minute).

    The prices are never negative here. The premium index klines of the exchange DO carry negative
    prices (21 of 7,676 captured rows, wire finding W4 of the chunk A review), so a REST row of a
    premium index cannot become a ``KlineBar``: Phase 3 reads no premium index klines, and the
    signed ``CandleKind.PREMIUM`` of ``candles.py`` is built by hand until a later phase gives this
    record a signed form together with the endpoint that reads them.
    """

    open_time_ms: int
    close_time_ms: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal
    quote_volume: Decimal
    trades: int
    taker_buy_volume: Decimal
    taker_buy_quote_volume: Decimal

    def __post_init__(self) -> None:
        """Refuse a bar that no exchange could have sent."""
        _raise_on(
            _first_fault(
                _int_fault("open_time_ms", self.open_time_ms),
                _int_fault("close_time_ms", self.close_time_ms),
                _int_fault("trades", self.trades),
                _decimal_fault("open", self.open),
                _decimal_fault("high", self.high),
                _decimal_fault("low", self.low),
                _decimal_fault("close", self.close),
                _decimal_fault("volume", self.volume),
                _decimal_fault("quote_volume", self.quote_volume),
                _decimal_fault("taker_buy_volume", self.taker_buy_volume),
                _decimal_fault("taker_buy_quote_volume", self.taker_buy_quote_volume),
            )
        )
        if self.close_time_ms < self.open_time_ms:
            raise ValueError("close_time_ms is before open_time_ms")
        if (
            not self.low <= min(self.open, self.close)
            or not max(self.open, self.close) <= self.high
        ):
            raise ValueError(
                "the prices of the bar are not consistent (low <= open, close <= high)"
            )


# ---------------------------------------------------------------------------------------------
# REST answers (what the MarketRest port returns)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class KlinePage:
    """The answer of one REST klines request, CLOSED bars only, oldest first.

    ``forming_dropped`` is True when the last row of the answer was the forming bar and was left
    out (an unbounded request ends in it, LIVE). A short answer (fewer bars than
    ``requested_limit``) is complete history, not an error: a new listing has fewer bars. Open
    times are strictly ascending.
    """

    venue: ContractVenue
    symbol: str
    interval: str
    bars: tuple[KlineBar, ...]
    forming_dropped: bool
    requested_limit: int
    end_ms: int | None
    fetched_utc_ns: int

    def __post_init__(self) -> None:
        """Refuse a page that no honest answer could make."""
        _raise_on(
            _first_fault(
                _symbol_fault(self.symbol),
                _int_fault("requested_limit", self.requested_limit),
                _optional_int_fault("end_ms", self.end_ms),
                _int_fault("fetched_utc_ns", self.fetched_utc_ns),
                _instance_fault("venue", self.venue, ContractVenue),
                None
                if type(self.interval) is str
                and 0 < len(self.interval) <= MAX_INTERVAL_CHARS
                and self.interval.isalnum()
                else "interval is not a kline interval text",
                _tuple_fault("bars", self.bars, KlineBar),
            )
        )
        opens = [bar.open_time_ms for bar in self.bars]
        if any(later <= earlier for earlier, later in pairwise(opens)):
            raise ValueError("bars are not in strictly ascending open-time order")
        if len(self.bars) > self.requested_limit:
            raise ValueError("more bars than the requested limit")


def _unique_symbols(items: tuple[BookTop, ...] | tuple[MarkPriceTick, ...]) -> bool:
    return len({item.symbol for item in items}) == len(items)


@dataclass(frozen=True, slots=True, kw_only=True)
class BookTopBatch:
    """The answer of the all-symbol REST ``bookTicker`` of one host: one top per symbol.

    The rows include expired delivery contracts and rows with a zero price (D23); the hub filters
    them with the listing and counts them. ``rejected_rows`` counts the rows the parser could not
    read. Every top has ``source`` REST and the symbols are unique.
    """

    venue: ContractVenue
    tops: tuple[BookTop, ...]
    rejected_rows: int
    fetched_utc_ns: int

    def __post_init__(self) -> None:
        """Refuse a batch that no honest answer could make."""
        _raise_on(
            _first_fault(
                _int_fault("rejected_rows", self.rejected_rows),
                _int_fault("fetched_utc_ns", self.fetched_utc_ns),
                _instance_fault("venue", self.venue, ContractVenue),
                _tuple_fault("tops", self.tops, BookTop),
            )
        )
        if any(top.source is not DataSource.REST for top in self.tops):
            raise ValueError("every top of a REST batch has source REST")
        if not _unique_symbols(self.tops):
            raise ValueError("a symbol appears twice in the book tickers")


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkPriceBatch:
    """The answer of the all-symbol REST ``premiumIndex`` of one host: one tick per symbol.

    ``premiumIndex`` of all symbols returns rows of symbols that are no longer listed (D23); the
    hub filters them with the listing. Every tick has ``source`` REST and the symbols are unique.
    """

    venue: ContractVenue
    ticks: tuple[MarkPriceTick, ...]
    rejected_rows: int
    fetched_utc_ns: int

    def __post_init__(self) -> None:
        """Refuse a batch that no honest answer could make."""
        _raise_on(
            _first_fault(
                _int_fault("rejected_rows", self.rejected_rows),
                _int_fault("fetched_utc_ns", self.fetched_utc_ns),
                _instance_fault("venue", self.venue, ContractVenue),
                _tuple_fault("ticks", self.ticks, MarkPriceTick),
            )
        )
        if any(tick.source is not DataSource.REST for tick in self.ticks):
            raise ValueError("every tick of a REST batch has source REST")
        if not _unique_symbols(self.ticks):
            raise ValueError("a symbol appears twice in the mark prices")


# ---------------------------------------------------------------------------------------------
# The listing
# ---------------------------------------------------------------------------------------------


class Listing(ExchangeModel):
    """The contracts one host listed at one moment (``exchangeInfo`` of ``fapi`` or ``dapi``).

    ``skipped_symbols`` are symbols the exchange listed and the parser could not read: they count
    as listed (a cross-check against the live book must not call them unlisted) but have no
    record, so nothing is scored on them. The body's ``serverTime`` is a frozen stamp on both hosts
    (LIVE) and is not kept. Symbols are unique and every record belongs to ``venue``.
    """

    venue: ContractVenue
    records: tuple[ContractRecord, ...]
    fetched_utc_ns: PositiveInt
    skipped_symbols: tuple[RawText, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> "Listing":
        names = [record.symbol for record in self.records]
        if len(set(names)) != len(names):
            raise ValueError("a symbol appears twice in the listing")
        if any(record.venue is not self.venue for record in self.records):
            raise ValueError("a record belongs to another venue")
        if len(set(self.skipped_symbols)) != len(self.skipped_symbols):
            raise ValueError("a skipped symbol appears twice")
        if set(self.skipped_symbols) & set(names):
            raise ValueError("a symbol is both read and skipped")
        return self

    @cached_property
    def _index(self) -> Mapping[str, ContractRecord]:
        return {record.symbol: record for record in self.records}

    def get(self, symbol: str) -> ContractRecord | None:
        """The record of ``symbol``, or None (also for a skipped or an unlisted symbol)."""
        return self._index.get(symbol)

    @property
    def listed_symbols(self) -> frozenset[str]:
        """Every symbol the exchange listed: the records and the skipped ones."""
        return frozenset(self._index) | frozenset(self.skipped_symbols)

    def by_family(self, family: ContractFamily) -> tuple[ContractRecord, ...]:
        """The records of one family, in listing order."""
        return tuple(record for record in self.records if record.family is family)

    def trading(self) -> tuple[ContractRecord, ...]:
        """The records whose status is TRADING, in listing order."""
        return tuple(record for record in self.records if record.is_trading)

    def counts(self) -> Mapping[tuple[ContractFamily, str], int]:
        """How many records each (family, raw status text) pair holds, for a report."""
        found: dict[tuple[ContractFamily, str], int] = {}
        for record in self.records:
            key = (record.family, record.status_raw)
            found[key] = found.get(key, 0) + 1
        return found


# ---------------------------------------------------------------------------------------------
# What the hub knows about one symbol
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SymbolSnapshot:
    """The latest state of one symbol, replaced as a whole by the hub (never edited in place).

    Every component has the monotonic nanosecond reading at which the hub RECEIVED it
    (``*_received_mono_ns``, from the hub's ``Clock``); a consumer computes an age with ITS clock.
    A component and its reading are both present or both None. ``top_throttled`` is True when the
    top came from the aggregate ``!bookTicker`` stream, which sends at most one row per symbol
    every 5 s (D10, D12). ``book_state`` is the state of the local order book (``EMPTY`` when none
    is kept for the symbol). The closed candles are NOT part of this record: ``candles.py`` imports
    this module, so the bars live in the hub's candle store (task T14, ``MarketHub.candles``).
    """

    record: ContractRecord
    top: BookTop | None = None
    top_received_mono_ns: int | None = None
    top_throttled: bool = False
    mark: MarkPriceTick | None = None
    mark_received_mono_ns: int | None = None
    session: SessionState | None = None
    session_received_mono_ns: int | None = None
    book_state: BookState = BookState.EMPTY
    book_last_update_id: int | None = None

    def __post_init__(self) -> None:
        """Refuse a snapshot whose components and readings do not belong together."""
        _raise_on(
            _first_fault(
                _optional_int_fault("top_received_mono_ns", self.top_received_mono_ns),
                _optional_int_fault("mark_received_mono_ns", self.mark_received_mono_ns),
                _optional_int_fault("session_received_mono_ns", self.session_received_mono_ns),
                _optional_int_fault("book_last_update_id", self.book_last_update_id),
            )
        )
        for name, part, reading in (
            ("top", self.top, self.top_received_mono_ns),
            ("mark", self.mark, self.mark_received_mono_ns),
            ("session", self.session, self.session_received_mono_ns),
        ):
            if (part is None) != (reading is None):
                raise ValueError(f"{name} and its received reading come together")
        if self.top is not None and self.top.symbol != self.record.symbol:
            raise ValueError("the top belongs to another symbol")
        if self.mark is not None and self.mark.symbol != self.record.symbol:
            raise ValueError("the mark price belongs to another symbol")


_QUOTE_STATISTICS_SHA256_HEX_LENGTH = 64


@dataclass(frozen=True, slots=True, kw_only=True)
class UsdMQuoteStatistics24h:
    """Actual USD-M rolling-window statistics; close_ms is not a local receipt time."""

    symbol: str
    venue: ContractVenue
    quote_volume: Decimal
    last_price: Decimal
    open_ms: int
    close_ms: int

    def __post_init__(self) -> None:
        _raise_on(
            _first_fault(
                _symbol_fault(self.symbol),
                _decimal_fault("quote_volume", self.quote_volume),
                _decimal_fault("last_price", self.last_price),
                _int_fault("open_ms", self.open_ms),
                _int_fault("close_ms", self.close_ms),
            )
        )
        try:
            require_binance_segment(self.venue)
        except (TypeError, ValueError):
            raise ValueError("24h statistics require the original USD-M segment") from None
        if self.venue is not ContractVenue.USD_M:
            raise ValueError("24h statistics require the original USD-M segment")
        if self.last_price <= 0 or self.open_ms > self.close_ms:
            raise ValueError("24h statistics have an invalid price or window")


@dataclass(frozen=True, slots=True, kw_only=True)
class QuoteStatistics24hObservation:
    """Original body and parsing samples; DATA without owned UTC or caller authority."""

    statistics: UsdMQuoteStatistics24h
    body_available_mono_ns: int
    page_accepted_mono_ns: int
    body_sha256: str

    def __post_init__(self) -> None:
        _raise_on(
            _first_fault(
                _int_fault("body_available_mono_ns", self.body_available_mono_ns),
                _int_fault("page_accepted_mono_ns", self.page_accepted_mono_ns),
            )
        )
        if type(self.statistics) is not UsdMQuoteStatistics24h:
            raise ValueError("24h observation requires exact statistics DATA")
        if self.body_available_mono_ns > self.page_accepted_mono_ns:
            raise ValueError("24h observation body and parsing samples are reversed")
        if (
            type(self.body_sha256) is not str
            or len(self.body_sha256) != _QUOTE_STATISTICS_SHA256_HEX_LENGTH
            or any(char not in "0123456789abcdef" for char in self.body_sha256)
        ):
            raise ValueError("24h observation requires the original body SHA256")


@dataclass(frozen=True, slots=True, kw_only=True, eq=False, weakref_slot=True)
class HubQuoteStatistics24hRead:
    """One actual selected Hub read; its measured close time is never freshly stamped."""

    symbol: str
    venue: ContractVenue
    observation: QuoteStatistics24hObservation
    completed_mono_ns: int

    def __post_init__(self) -> None:
        _raise_on(
            _first_fault(
                _symbol_fault(self.symbol),
                _int_fault("completed_mono_ns", self.completed_mono_ns),
            )
        )
        if type(self.observation) is not QuoteStatistics24hObservation:
            raise ValueError("Hub 24h read requires exact observed DATA")
        statistics = self.observation.statistics
        try:
            require_binance_segment(self.venue)
        except (TypeError, ValueError):
            raise ValueError(
                "Hub 24h read changed its selected symbol, segment or samples"
            ) from None
        if (
            self.venue is not ContractVenue.USD_M
            or statistics.venue is not self.venue
            or statistics.symbol != self.symbol
            or self.observation.page_accepted_mono_ns > self.completed_mono_ns
        ):
            raise ValueError("Hub 24h read changed its selected symbol, segment or samples")


# OP4 partial snapshots retain their wire sequence facts; they are not diff deltas.
PARTIAL_DEPTH_LEVELS: Final = 20
"""The depth20 stream's protocol cardinality, not a local-book completeness claim."""
_PARTIAL_LEVEL_FIELDS: Final = 2


def _partial_levels_fault(name: str, levels: object) -> str | None:
    if type(levels) is not tuple:
        return f"{name} must be a tuple of levels"
    if len(levels) > PARTIAL_DEPTH_LEVELS:
        return f"{name} exceeds the depth20 stream's level count"
    for level in levels:
        if type(level) is not tuple or len(level) != _PARTIAL_LEVEL_FIELDS:
            return f"{name} holds a level that is not a pair"
        fault = _decimal_fault(f"{name} price", level[0]) or _decimal_fault(
            f"{name} quantity", level[1]
        )
        if fault is not None:
            return fault
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class PartialDepthSnapshot:
    """Original top-20 wire levels and E/T/U/u/pu, without a continuity verdict.

    E and T remain distinct exchange times. U/u/pu are preserved even when pu
    does not join another frame; no previous frame, Receipt or local diff book
    is consulted. Side order, empty sides and zero values remain original DATA
    for the consumer's quality judgement, as with BookTop.
    """

    symbol: str
    event_ms: int
    tx_ms: int
    first_id: int
    last_id: int
    prev_id: int
    bids: tuple[tuple[Decimal, Decimal], ...]
    asks: tuple[tuple[Decimal, Decimal], ...]

    def __post_init__(self) -> None:
        _raise_on(
            _first_fault(
                _symbol_fault(self.symbol),
                _int_fault("event_ms", self.event_ms),
                _int_fault("tx_ms", self.tx_ms),
                _int_fault("first_id", self.first_id),
                _int_fault("last_id", self.last_id),
                _int_fault("prev_id", self.prev_id),
                _partial_levels_fault("bids", self.bids),
                _partial_levels_fault("asks", self.asks),
            )
        )
        if self.first_id > self.last_id:
            raise ValueError("first_id is greater than last_id")
