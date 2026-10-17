"""Candles: timeframes, the candle record, aggregation, merging, gaps and the history plan (L0).

"Which bars exist, which of them are closed, and what does it cost to fetch the ones we lack?" This
module is that and nothing else. It is pure: no I/O, no clock read, no asyncio, no configuration and
no float. Times arrive as integers (milliseconds of the exchange), so a caller that knows "now"
passes it in; nothing here asks the host. The hub (task T14) keeps the series, feeds the stream and
pages REST; this module only decides.

Owner document: master-prompt.md M§13 (the eight timeframes, exactly) and M§75 (no look-ahead:
    only CLOSED bars feed decisions); MARKET_INTELLIGENCE.md section 5.1 (MI-D03: bars are
    dual-source, the 1m stream is aggregated upward on UTC epoch buckets and verified against REST;
    MI-Q05: a gap or a REST mismatch makes the series INCOMPLETE); GLOSSARY.md 0.5 (the timeframe
    set); the Phase 3 design of 2026-10-10 (decision D1 and task T6).
Filled in: Phase 3 (AR-P-03), READ SIDE ONLY.

Facts the code rests on (LIVE 2026-10-10 unless marked):

* A kline row has 12 slots ``[openTime, open, high, low, close, volume, closeTime, quoteVolume,
  trades, takerBuyBase, takerBuyQuote, ignore]``; ``closeTime`` is ``openTime + interval - 1`` ms
  (every captured row, usdm-rest klines 1m and 1h). For COIN-M the volumes in slots 5 and 9 are
  CONTRACTS and the quote volumes in slots 7 and 10 are COIN.
* Every minute produces a bar, a flat zero-volume bar (OHLC equal to the previous close, trades 0)
  for a quiet symbol (dq-rules klines_NETUSDT and klines_USDBRLUSDT), so a missing minute is
  ALWAYS a data fault, never silence.
* The last row of an unbounded REST klines answer is the FORMING bar: its ``closeTime`` is in the
  future (usdm-rest 05_klines_btc_1m_l499, fetched 08:00:31 UTC, last row opens 08:00:00 and closes
  08:00:59.999). A bar is closed only if ``close_time <= exchange_now - uncertainty``.
* A new listing returns fewer rows than asked (17 symbols were listed in the last 14 days): a short
  answer is the complete history, not an error.
* Klines weigh 1, 2, 5 or 10 by ``limit``. DOC: limit below 100 costs 1, below 500 costs 2, up to
  1000 costs 5, above costs 10. LIVE clean first-call readings: 99 = 1, 100 = 1, 101 = 2, 500 = 2,
  501 = 5 (the live cost is never above the DOC cost). The governor charges the DOC table and every
  Phase 3 page asks for 499 bars, which costs 2 under BOTH tables (decision D1): 0.00401 weight per
  bar against 0.00667 at limit 1500. Limits 100 and 500 are forbidden in budget arithmetic.
* Premium index klines carry NEGATIVE prices (usdm-rest 23_premKl_xau_1h_l101); trade, mark and
  index klines never do. UNVERIFIED: Phase 3 reads no premium index klines.
* Bucket alignment: 1m and 1h bars open on the minute and on the hour (every captured BTCUSDT 1m
  and XAUUSDT 1h row) and 1d bars open at 00:00 UTC (dapi BTCUSD_260925, rows of 2026-09-24 and
  2026-09-25, both multiples of 86,400,000 ms). UNVERIFIED on the wire (MARKET_INTELLIGENCE
  MI-P01, no captured sample): that 3m and 4h bars open at multiples of their length counted from
  the epoch. ``bucket_open_ms`` implements that reading and nothing else.

Prices, quantities and volumes are finite ``Decimal`` (never a float, never a bool, never NaN).
Sums use an exact 80-digit context, so adding a thousand bars loses nothing. A ``Candle`` is built
validated, and refuses what no exchange could have sent; the data-quality rules judge the values.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Context, Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Self

from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    SYMBOL_MAX_LENGTH,
)
from trader_domain.market_models import MAX_INT64, KlineBar, KlinePage

# ---------------------------------------------------------------------------------------------
# Engineering bounds (no document id unless stated)
# ---------------------------------------------------------------------------------------------

PAGE_LIMIT: Final = 499
"""The ``limit`` of every history page (decision D1): it costs 2 weight under the DOC table and
under the live readings, where 100 and 500 are the two limits on which the tables disagree."""

KLINE_MAX_LIMIT: Final = 1_500
"""The largest ``limit`` the klines endpoints accept (DOC and LIVE 1500 and 1001 answered)."""

MAX_PAGES_PER_SERIES: Final = 200
"""Engineering bound, no document id: pages of one (symbol, timeframe) in a plan. Thirty days of
1m bars are 87 pages; 200 pages of 499 one-minute bars are 69 days."""

MAX_PLAN_PAGES: Final = 100_000
"""Engineering bound, no document id: pages in one plan. The full universe at eight frames is
about 6,600 pages; a plan beyond this bound is a mistake and is refused."""

_MINUTE_MS: Final = 60_000
_DAY_MS: Final = 86_400_000
_SECONDS_PER_MINUTE: Final = 60
_KLINE_WEIGHT_TIERS: Final = ((99, 1), (499, 2), (1_000, 5))
"""(largest limit, weight): below 100 costs 1, below 500 costs 2, up to 1000 costs 5 (DOC)."""
_KLINE_WEIGHT_ABOVE: Final = 10
_ARITHMETIC: Final = Context(prec=2 * DECIMAL_MAX_DIGITS)
"""Sums and differences of validated numbers (at most 40 digits each) are exact in this context."""


# ---------------------------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------------------------


class Timeframe(StrEnum):
    """The eight timeframes of M§13 by exchange interval text (``1s`` and ``1M`` are not here)."""

    M1 = "1m"
    M3 = "3m"
    M5 = "5m"
    M15 = "15m"
    M30 = "30m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"

    @property
    def milliseconds(self) -> int:
        """The length of one bar in milliseconds."""
        return _TIMEFRAME_MS[self]

    @property
    def one_minute_bars(self) -> int:
        """How many 1m bars make one bar of this timeframe (1, 3, 5, 15, 30, 60, 240, 1440)."""
        return _TIMEFRAME_MS[self] // _MINUTE_MS


_TIMEFRAME_MS: Final = MappingProxyType(
    {
        Timeframe.M1: _MINUTE_MS,
        Timeframe.M3: 3 * _MINUTE_MS,
        Timeframe.M5: 5 * _MINUTE_MS,
        Timeframe.M15: 15 * _MINUTE_MS,
        Timeframe.M30: 30 * _MINUTE_MS,
        Timeframe.H1: 60 * _MINUTE_MS,
        Timeframe.H4: 240 * _MINUTE_MS,
        Timeframe.D1: _DAY_MS,
    }
)

TIMEFRAMES: Final = tuple(Timeframe)
"""The eight timeframes, shortest first."""


def parse_timeframe(text: object) -> Timeframe | None:
    """The ``Timeframe`` named by an exchange interval text, or None for anything else.

    The match is exact: ``1M`` (a month), ``1s``, ``1w``, ``1H``, text with a space and a value
    that is not a string are all None. A caller counts a None as a malformed frame.
    """
    if isinstance(text, str):
        try:
            return Timeframe(text)
        except ValueError:
            return None
    return None


class CandleKind(StrEnum):
    """Which price series a bar describes: trades, the mark price, the index price, the premium."""

    TRADE = "TRADE"
    MARK = "MARK"
    INDEX = "INDEX"
    PREMIUM = "PREMIUM"


class CandleSource(StrEnum):
    """Where a bar came from. REST is the authority, then the exchange's own stream, then us."""

    REST = "REST"
    STREAM = "STREAM"
    AGGREGATED = "AGGREGATED"

    @property
    def authority(self) -> int:
        """Higher wins when sources disagree on a closed bar (REST 3, STREAM 2, AGGREGATED 1)."""
        return _AUTHORITY[self]


_AUTHORITY: Final = MappingProxyType(
    {CandleSource.REST: 3, CandleSource.STREAM: 2, CandleSource.AGGREGATED: 1}
)


# ---------------------------------------------------------------------------------------------
# Structural checks
# ---------------------------------------------------------------------------------------------


def _int_fault(name: str, value: object) -> str | None:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        return f"{name} must be an int from 0 to {MAX_INT64}"
    return None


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


def _first_fault(*faults: str | None) -> str | None:
    return next((fault for fault in faults if fault is not None), None)


def _raise_on(fault: str | None) -> None:
    if fault is not None:
        raise ValueError(fault)


def _require_int(name: str, value: object, minimum: int = 0, maximum: int = MAX_INT64) -> int:
    """``value`` as a plain int in ``[minimum, maximum]`` (a bool is refused), else ValueError."""
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an int from {minimum} to {maximum}")
    return value


def _require_timeframe(value: object) -> Timeframe:
    if not isinstance(value, Timeframe):
        raise TypeError("timeframe must be a Timeframe")
    return value


# ---------------------------------------------------------------------------------------------
# Time arithmetic
# ---------------------------------------------------------------------------------------------


def bucket_open_ms(ts_ms: int, timeframe: Timeframe) -> int:
    """The open time of the bar of ``timeframe`` that contains ``ts_ms`` (UTC epoch alignment).

    Every timeframe divides a day, so epoch buckets are the usual clock buckets: 1h on the hour, 4h
    at 00, 04, 08 ... UTC, 1d at 00:00 UTC (no time-zone offset). LIVE for 1m, 1h and 1d;
    UNVERIFIED on the wire for 3m and 4h (MI-P01).

    Raises:
        ValueError: ``ts_ms`` is not a plain non-negative int.
        TypeError: ``timeframe`` is not a Timeframe.
    """
    length = _require_timeframe(timeframe).milliseconds
    moment = _require_int("ts_ms", ts_ms)
    return moment - moment % length


def bar_close_ms(open_time_ms: int, timeframe: Timeframe) -> int:
    """The close time of a bar as the exchange states it: ``open + length - 1`` milliseconds."""
    return (
        _require_int("open_time_ms", open_time_ms) + _require_timeframe(timeframe).milliseconds - 1
    )


def is_bar_closed(close_time_ms: int, exchange_now_ms: int, uncertainty_ms: int) -> bool:
    """True when a bar with this close time is closed: ``close_time <= now - uncertainty``.

    ``exchange_now_ms`` is the best estimate of the exchange clock (the host clock plus the offset
    estimate) and ``uncertainty_ms`` is the half-width of that estimate (LIVE: about 147 ms). A bar
    that closed exactly at the earliest possible exchange time counts as closed; one millisecond
    earlier it does not. A bar that is not known to be closed is treated as forming.
    """
    return _require_int("close_time_ms", close_time_ms) <= _require_int(
        "exchange_now_ms", exchange_now_ms
    ) - _require_int("uncertainty_ms", uncertainty_ms)


def last_closed_open_ms(
    exchange_now_ms: int, timeframe: Timeframe, uncertainty_ms: int
) -> int | None:
    """The open time of the newest bar that ``is_bar_closed``, or None when none has closed yet."""
    length = _require_timeframe(timeframe).milliseconds
    reference = _require_int("exchange_now_ms", exchange_now_ms) - _require_int(
        "uncertainty_ms", uncertainty_ms
    )
    # open + length - 1 <= reference  <=>  open <= reference + 1 - length, aligned downwards.
    latest = (reference + 1) - (reference + 1) % length - length
    return latest if latest >= 0 else None


def kline_weight(limit: int) -> int:
    """The weight the governor charges for a klines request of ``limit`` bars (the DOC table).

    1 below 100, 2 below 500, 5 up to 1000, 10 above (up to 1500). The live cost is never higher
    (decision D1), so charging this table never under-counts.

    Raises:
        ValueError: ``limit`` is not an int from 1 to 1500.
    """
    bars = _require_int("limit", limit, 1, KLINE_MAX_LIMIT)
    for largest, weight in _KLINE_WEIGHT_TIERS:
        if bars <= largest:
            return weight
    return _KLINE_WEIGHT_ABOVE


# ---------------------------------------------------------------------------------------------
# The candle
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Candle:
    """One bar of one symbol, one timeframe and one price series, with its origin and closed flag.

    It is ``KlineBar`` (the numbers) plus the symbol, the timeframe, the kind, the source and
    ``closed``. Refused on construction: a symbol that is not an exchange symbol; an open time that
    is not on a bucket boundary of the timeframe; a close time other than ``open + length - 1``;
    a price that is not a finite Decimal (negative prices are allowed for the PREMIUM kind only); a
    negative volume; low above open or close, or high below them. The numbers are carried as they
    are: a zero volume (a quiet minute) and a zero price are NOT refused here, because the
    data-quality rules must be able to see them.

    A candle with ``closed`` False is a forming bar (a stream message with ``x`` false): it belongs
    in the forming slot of a store, never in a series (``merge_candles`` refuses it) and never in
    an aggregate. For COIN-M the volumes are contracts and the quote volumes are coin (LIVE).
    """

    symbol: str
    timeframe: Timeframe
    kind: CandleKind
    source: CandleSource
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
    closed: bool

    def __post_init__(self) -> None:
        """Refuse a bar that no exchange could have sent."""
        timeframe: object = self.timeframe
        kind: object = self.kind
        source: object = self.source
        closed: object = self.closed
        signed = kind is CandleKind.PREMIUM
        _raise_on(
            _first_fault(
                _symbol_fault(self.symbol),
                None if isinstance(timeframe, Timeframe) else "timeframe is not a Timeframe",
                None if isinstance(kind, CandleKind) else "kind is not a CandleKind",
                None if isinstance(source, CandleSource) else "source is not a CandleSource",
                None if type(closed) is bool else "closed must be a bool",
                _int_fault("open_time_ms", self.open_time_ms),
                _int_fault("close_time_ms", self.close_time_ms),
                _int_fault("trades", self.trades),
                _decimal_fault("open", self.open, signed=signed),
                _decimal_fault("high", self.high, signed=signed),
                _decimal_fault("low", self.low, signed=signed),
                _decimal_fault("close", self.close, signed=signed),
                _decimal_fault("volume", self.volume),
                _decimal_fault("quote_volume", self.quote_volume),
                _decimal_fault("taker_buy_volume", self.taker_buy_volume),
                _decimal_fault("taker_buy_quote_volume", self.taker_buy_quote_volume),
            )
        )
        length = self.timeframe.milliseconds
        if self.open_time_ms % length != 0:
            raise ValueError("open_time_ms is not on a bucket boundary of the timeframe")
        if self.close_time_ms != self.open_time_ms + length - 1:
            raise ValueError("close_time_ms is not open_time_ms plus the timeframe length minus 1")
        if (
            not self.low <= min(self.open, self.close)
            or not max(self.open, self.close) <= self.high
        ):
            raise ValueError(
                "the prices of the bar are not consistent (low <= open, close <= high)"
            )

    @classmethod
    def from_bar(
        cls,
        *,
        symbol: str,
        timeframe: Timeframe,
        kind: CandleKind,
        source: CandleSource,
        bar: KlineBar,
        closed: bool,
    ) -> Self:
        """The candle of a parsed ``KlineBar`` (a REST row or the ``k`` object of a stream frame).

        Raises:
            ValueError: the bar does not fit the timeframe (see the class).
        """
        return cls(
            symbol=symbol,
            timeframe=timeframe,
            kind=kind,
            source=source,
            open_time_ms=bar.open_time_ms,
            close_time_ms=bar.close_time_ms,
            open=bar.open,
            high=bar.high,
            low=bar.low,
            close=bar.close,
            volume=bar.volume,
            quote_volume=bar.quote_volume,
            trades=bar.trades,
            taker_buy_volume=bar.taker_buy_volume,
            taker_buy_quote_volume=bar.taker_buy_quote_volume,
            closed=closed,
        )

    def to_record(self) -> dict[str, str | int]:
        """The canonical flat record (sorted keys, text and ints only, ``closed`` as 1 or 0)."""
        record: dict[str, str | int] = {
            "kind": "candle",
            "candle_kind": self.kind.value,
            "symbol": self.symbol,
            "timeframe": self.timeframe.value,
            "source": self.source.value,
            "open_time_ms": self.open_time_ms,
            "close_time_ms": self.close_time_ms,
            "open": decimal_text(self.open),
            "high": decimal_text(self.high),
            "low": decimal_text(self.low),
            "close": decimal_text(self.close),
            "volume": decimal_text(self.volume),
            "quote_volume": decimal_text(self.quote_volume),
            "trades": self.trades,
            "taker_buy_volume": decimal_text(self.taker_buy_volume),
            "taker_buy_quote_volume": decimal_text(self.taker_buy_quote_volume),
            "closed": int(self.closed),
        }
        return dict(sorted(record.items()))


def _exact_sum(values: Iterable[Decimal]) -> Decimal:
    total = Decimal(0)
    for value in values:
        total = _ARITHMETIC.add(total, value)
    return total


# ---------------------------------------------------------------------------------------------
# The forming bar of a REST answer
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FormingSplit:
    """The rows of a REST klines answer split into CLOSED bars and the forming bar(s)."""

    closed: tuple[KlineBar, ...]
    forming: tuple[KlineBar, ...]

    @property
    def forming_dropped(self) -> bool:
        """True when at least one row was left out because it was not closed."""
        return bool(self.forming)


def drop_forming_bar(
    rows: Sequence[KlineBar], exchange_now_ms: int, uncertainty_ms: int
) -> FormingSplit:
    """Split ``rows`` (oldest first) into closed bars and the forming bar.

    The last row of an unbounded REST klines answer is the forming bar (LIVE: its close time is in
    the future); an answer that ends in the past has none. A row is closed only if ``is_bar_closed``
    says so, so a bar that closed within the clock uncertainty is held back as forming rather than
    risked as closed. Normally at most one row is forming; the not-closed rows are always a suffix.

    Raises:
        ValueError: the rows are not in ascending open-time order, or a time argument is not a
            plain non-negative int.
    """
    now = _require_int("exchange_now_ms", exchange_now_ms)
    margin = _require_int("uncertainty_ms", uncertainty_ms)
    previous_open = -1
    cut = len(rows)
    for index, row in enumerate(rows):
        if row.open_time_ms <= previous_open:
            raise ValueError("rows are not in strictly ascending open-time order")
        previous_open = row.open_time_ms
        if cut == len(rows) and not is_bar_closed(row.close_time_ms, now, margin):
            cut = index
    return FormingSplit(closed=tuple(rows[:cut]), forming=tuple(rows[cut:]))


def history_is_complete(raw_rows: int, requested_limit: int) -> bool:
    """True when an answer with ``raw_rows`` rows (the forming row COUNTED) ends the history.

    A new listing has fewer bars than a page asks for, so a short answer is the whole history, not
    an error. Count the rows before ``drop_forming_bar``: an unbounded page that ends in the forming
    bar holds ``requested_limit`` rows and is not short.
    """
    return _require_int("raw_rows", raw_rows) < _require_int("requested_limit", requested_limit, 1)


def page_ends_history(page: KlinePage) -> bool:
    """True when a fetched klines page shows that no older bar exists (a short page).

    The rows of the answer are the closed bars of the page plus the forming bar when
    ``drop_forming_bar`` left one out; a page that asked for 499 and holds 498 closed bars and the
    forming one is full, not short.
    """
    return history_is_complete(len(page.bars) + int(page.forming_dropped), page.requested_limit)


def earlier_page_end_ms(first_open_time_ms: int) -> int:
    """The ``endTime`` of the page before one whose oldest bar opens at ``first_open_time_ms``.

    Paging backwards uses ``endTime = firstOpenTime - 1`` (LIVE); the bar that opens at
    ``endTime`` or earlier is the newest one the older page can hold, so the two never overlap.
    """
    return _require_int("first_open_time_ms", first_open_time_ms, 1) - 1


# ---------------------------------------------------------------------------------------------
# Aggregation of 1m bars upward
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PartialBucket:
    """A bucket of a coarser timeframe that cannot be closed yet, and which 1m bars it lacks.

    ``present`` counts the CLOSED 1m bars found; a forming 1m bar does not count.
    ``missing_open_ms`` lists the open times of the 1m bars that are absent or not closed, oldest
    first. A hole in the middle of a bucket whose later bars exist is a data fault to back-fill
    (MD-41); the bucket holding the current minute is only forming.
    """

    timeframe: Timeframe
    open_time_ms: int
    close_time_ms: int
    present: int
    expected: int
    missing_open_ms: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class AggregateResult:
    """The outcome of ``aggregate_candles``: closed aggregated candles and the buckets left partial.

    ``candles`` holds every bucket whose constituent 1m bars are ALL present and closed, as closed
    candles with source AGGREGATED, oldest first. ``partial`` holds every other bucket the input
    touched, oldest first: they are flagged and never closed, so a partial bucket can never be
    mistaken for a bar (no look-ahead, M§13).
    """

    candles: tuple[Candle, ...]
    partial: tuple[PartialBucket, ...]

    @property
    def is_complete(self) -> bool:
        """True when no touched bucket is partial."""
        return not self.partial


def _aggregate_bucket(members: list[Candle], timeframe: Timeframe, bucket: int) -> Candle:
    members.sort(key=lambda bar: bar.open_time_ms)
    first, last = members[0], members[-1]
    return Candle(
        symbol=first.symbol,
        timeframe=timeframe,
        kind=first.kind,
        source=CandleSource.AGGREGATED,
        open_time_ms=bucket,
        close_time_ms=bar_close_ms(bucket, timeframe),
        open=first.open,
        high=max(bar.high for bar in members),
        low=min(bar.low for bar in members),
        close=last.close,
        volume=_exact_sum(bar.volume for bar in members),
        quote_volume=_exact_sum(bar.quote_volume for bar in members),
        trades=sum(bar.trades for bar in members),
        taker_buy_volume=_exact_sum(bar.taker_buy_volume for bar in members),
        taker_buy_quote_volume=_exact_sum(bar.taker_buy_quote_volume for bar in members),
        closed=True,
    )


def aggregate_candles(bars_1m: Iterable[Candle], timeframe: Timeframe) -> AggregateResult:
    """Aggregate 1m candles of ONE symbol and kind into ``timeframe`` on UTC epoch buckets (MI-D03).

    A bucket is closed only when every one of its constituent 1m bars is present AND closed
    (3, 5, 15, 30, 60, 240 or 1440 of them). Open is the first bar's open, close the last bar's
    close, high and low the extremes, and volume, quote volume, trades and the taker-buy fields are
    exact sums. The input may be in any order and may start or end in the middle of a bucket.

    Raises:
        ValueError: ``timeframe`` is not coarser than 1m; an input candle is not a 1m candle; the
            input mixes symbols or kinds; or two input candles have the same open time (merge
            first).
        TypeError: ``timeframe`` is not a Timeframe.
    """
    target = _require_timeframe(timeframe)
    if target is Timeframe.M1:
        raise ValueError("the target timeframe must be coarser than 1m")
    bars = tuple(bars_1m)
    if not bars:
        return AggregateResult(candles=(), partial=())
    identity = (bars[0].symbol, bars[0].kind)
    seen: set[int] = set()
    closed_by_bucket: dict[int, list[Candle]] = {}
    for bar in bars:
        if bar.timeframe is not Timeframe.M1:
            raise ValueError("only 1m candles can be aggregated")
        if (bar.symbol, bar.kind) != identity:
            raise ValueError("candles of different symbols or kinds cannot be aggregated")
        if bar.open_time_ms in seen:
            raise ValueError("two 1m candles have the same open time")
        seen.add(bar.open_time_ms)
        members = closed_by_bucket.setdefault(bucket_open_ms(bar.open_time_ms, target), [])
        if bar.closed:
            members.append(bar)
    expected = target.one_minute_bars
    candles: list[Candle] = []
    partial: list[PartialBucket] = []
    for bucket in sorted(closed_by_bucket):
        members = closed_by_bucket[bucket]
        if len(members) == expected:
            candles.append(_aggregate_bucket(members, target, bucket))
            continue
        present = {bar.open_time_ms for bar in members}
        missing = tuple(
            bucket + step * _MINUTE_MS
            for step in range(expected)
            if bucket + step * _MINUTE_MS not in present
        )
        partial.append(
            PartialBucket(
                timeframe=target,
                open_time_ms=bucket,
                close_time_ms=bar_close_ms(bucket, target),
                present=len(members),
                expected=expected,
                missing_open_ms=missing,
            )
        )
    return AggregateResult(candles=tuple(candles), partial=tuple(partial))


# ---------------------------------------------------------------------------------------------
# Merging: a series of closed bars from several sources
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Replacement:
    """One closed bar that was replaced by another: the bar that was held and the one that won."""

    previous: Candle
    current: Candle


@dataclass(frozen=True, slots=True)
class MergeResult:
    """The outcome of ``merge_candles``.

    ``candles`` is the merged series, oldest first, one bar per open time. ``added`` are the
    incoming bars whose open time was new. ``replaced`` are the bars displaced by an incoming bar
    (the incident record of MD-42). ``unchanged`` counts incoming bars that agreed with the held
    bar within the tolerance, so the held bar stayed. ``refused`` counts incoming bars that
    disagreed with a held bar of HIGHER authority, so the held bar stayed.
    """

    candles: tuple[Candle, ...]
    added: tuple[Candle, ...]
    replaced: tuple[Replacement, ...]
    unchanged: int
    refused: int


def candles_differ(
    left: Candle, right: Candle, *, tick_size: Decimal, volume_tolerance: Decimal
) -> bool:
    """True when two bars of one open time disagree beyond the tolerance (MD-42, MI-D03).

    Prices: any of open, high, low, close differing by MORE than ``tick_size`` (one tick of
    difference is tolerated). Volume: the base volumes differing by more than ``volume_tolerance``
    (a fraction, ``data.candle_vol_tol_frac``) of the larger one. Quote volume, trades and the
    taker-buy fields are not compared.

    Raises:
        ValueError: ``tick_size`` is not a finite Decimal above zero, or ``volume_tolerance`` is not
            a finite Decimal from 0 up to (not including) 1.
    """
    _require_tolerances(tick_size, volume_tolerance)
    price_pairs = (
        (left.open, right.open),
        (left.high, right.high),
        (left.low, right.low),
        (left.close, right.close),
    )
    if any(_ARITHMETIC.subtract(a, b).copy_abs() > tick_size for a, b in price_pairs):
        return True
    volume_gap = _ARITHMETIC.subtract(left.volume, right.volume).copy_abs()
    return volume_gap > _ARITHMETIC.multiply(volume_tolerance, max(left.volume, right.volume))


def _require_tolerances(tick_size: object, volume_tolerance: object) -> None:
    if not (isinstance(tick_size, Decimal) and tick_size.is_finite() and tick_size > 0):
        raise ValueError("tick_size must be a finite Decimal above zero")
    if not (
        isinstance(volume_tolerance, Decimal)
        and volume_tolerance.is_finite()
        and 0 <= volume_tolerance < 1
    ):
        raise ValueError("volume_tolerance must be a finite Decimal from 0 up to 1")


def _series_by_open(
    candles: Iterable[Candle], identity: list[tuple[str, Timeframe, CandleKind]]
) -> dict[int, Candle]:
    """Index closed candles of one series by open time; refuse a mixed or duplicated series."""
    indexed: dict[int, Candle] = {}
    for candle in candles:
        if not candle.closed:
            raise ValueError("only closed candles can be merged; a forming bar has its own slot")
        key = (candle.symbol, candle.timeframe, candle.kind)
        if not identity:
            identity.append(key)
        elif identity[0] != key:
            raise ValueError("candles of different series cannot be merged")
        if candle.open_time_ms in indexed:
            raise ValueError("two candles of one series have the same open time")
        indexed[candle.open_time_ms] = candle
    return indexed


def merge_candles(
    existing: Iterable[Candle],
    incoming: Iterable[Candle],
    *,
    tick_size: Decimal,
    volume_tolerance: Decimal,
) -> MergeResult:
    """Merge ``incoming`` closed bars into the series ``existing`` (idempotent).

    One bar per open time survives. For an open time held already:

    * the incoming bar agrees within the tolerance (``candles_differ`` is False): the held bar
      stays, whichever source either has (an equal bar never replaces anything);
    * they disagree and the incoming source has the same or higher authority (REST above STREAM
      above AGGREGATED): the incoming bar replaces the held one, and the pair is reported. This is
      MI-D03: a REST bar replaces a stream or aggregated bar that differs beyond the tolerance;
    * they disagree and the held bar has higher authority: the held bar stays and is counted as
      refused.

    Merging the same ``incoming`` twice gives the result of merging it once, because each open
    time is decided by its held bar and its incoming bar alone. Both inputs must hold at most one
    bar per open time, all closed, all of the same symbol, timeframe and kind.

    Raises:
        ValueError: a bar is not closed, the bars are of different series, an open time appears
            twice in ``existing`` or in ``incoming``, or a tolerance argument is out of range.
    """
    _require_tolerances(tick_size, volume_tolerance)
    identity: list[tuple[str, Timeframe, CandleKind]] = []
    merged = _series_by_open(existing, identity)
    fresh = _series_by_open(incoming, identity)
    added: list[Candle] = []
    replaced: list[Replacement] = []
    unchanged = 0
    refused = 0
    for open_time, candle in fresh.items():
        held = merged.get(open_time)
        if held is None:
            merged[open_time] = candle
            added.append(candle)
        elif not candles_differ(
            held, candle, tick_size=tick_size, volume_tolerance=volume_tolerance
        ):
            unchanged += 1
        elif candle.source.authority >= held.source.authority:
            merged[open_time] = candle
            replaced.append(Replacement(previous=held, current=candle))
        else:
            refused += 1
    return MergeResult(
        candles=tuple(merged[open_time] for open_time in sorted(merged)),
        added=tuple(added),
        replaced=tuple(replaced),
        unchanged=unchanged,
        refused=refused,
    )


# ---------------------------------------------------------------------------------------------
# Gaps
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CandleGap:
    """A run of consecutive missing bars: the open time of the first and of the last one."""

    first_missing_open_ms: int
    last_missing_open_ms: int
    missing_count: int


def find_gaps(
    series: Sequence[Candle],
    timeframe: Timeframe,
    *,
    first_open_ms: int | None = None,
    last_open_ms: int | None = None,
) -> tuple[CandleGap, ...]:
    """The runs of missing bars in ``series`` (strictly ascending open times), oldest first.

    Without bounds only the holes BETWEEN the first and the last bar are found. ``first_open_ms``
    and ``last_open_ms`` (inclusive, on bucket boundaries) state the span that must be covered, so
    a missing newest bar or a short start is a gap too; bars outside the span are ignored. An empty
    series has no gaps unless both bounds are given, when the whole span is one gap. Every minute
    has a bar (LIVE), so any gap in a 1m series is a data fault (MD-41).

    Raises:
        ValueError: a candle is of another timeframe; the open times are not strictly ascending; or
            a bound is not on a bucket boundary or the first bound is after the last.
        TypeError: ``timeframe`` is not a Timeframe.
    """
    length = _require_timeframe(timeframe).milliseconds
    span = _gap_span(series, timeframe, first_open_ms, last_open_ms)
    if span is None:
        return ()
    first, last = span
    gaps: list[CandleGap] = []
    expected = first
    for candle in series:
        if candle.open_time_ms < first:
            continue
        if candle.open_time_ms > last:
            break
        if candle.open_time_ms > expected:
            gaps.append(_gap(expected, candle.open_time_ms - length, length))
        expected = candle.open_time_ms + length
    if expected <= last:
        gaps.append(_gap(expected, last, length))
    return tuple(gaps)


def _gap_span(
    series: Sequence[Candle],
    timeframe: Timeframe,
    first_open_ms: int | None,
    last_open_ms: int | None,
) -> tuple[int, int] | None:
    """Check ``find_gaps`` input and return the span to cover, or None when there is none."""
    length = timeframe.milliseconds
    previous = -1
    for candle in series:
        if candle.timeframe is not timeframe:
            raise ValueError("a candle is of another timeframe")
        if candle.open_time_ms <= previous:
            raise ValueError("the series is not in strictly ascending open-time order")
        previous = candle.open_time_ms
    for name, bound in (("first_open_ms", first_open_ms), ("last_open_ms", last_open_ms)):
        if bound is not None and _require_int(name, bound) % length != 0:
            raise ValueError(f"{name} is not on a bucket boundary of the timeframe")
    first = (
        first_open_ms if first_open_ms is not None else (series[0].open_time_ms if series else None)
    )
    last = (
        last_open_ms if last_open_ms is not None else (series[-1].open_time_ms if series else None)
    )
    if first is None or last is None:
        return None
    if first > last:
        raise ValueError("first_open_ms is after last_open_ms")
    return first, last


def _gap(first: int, last: int, length: int) -> CandleGap:
    return CandleGap(
        first_missing_open_ms=first,
        last_missing_open_ms=last,
        missing_count=(last - first) // length + 1,
    )


# ---------------------------------------------------------------------------------------------
# The history plan
# ---------------------------------------------------------------------------------------------


class HistoryScope(StrEnum):
    """How wide a bootstrap is (the ``--scope`` of ``market bootstrap``, plan T6 and T17)."""

    WATCH = "watch"
    UNIVERSE = "universe"
    UNIVERSE_FULL = "universe-full"


SCOPE_TIMEFRAMES: Final[Mapping[HistoryScope, tuple[Timeframe, ...]]] = MappingProxyType(
    {
        HistoryScope.WATCH: TIMEFRAMES,
        HistoryScope.UNIVERSE: (Timeframe.H1, Timeframe.H4, Timeframe.D1),
        HistoryScope.UNIVERSE_FULL: TIMEFRAMES,
    }
)
"""The frames of each scope: the watch set and the full universe get all eight, the plain universe
gets 1h, 4h and 1d (819 x 6 = 4,914 weight, plan T6)."""


def bars_for_days(timeframe: Timeframe, days: int) -> int:
    """The number of bars in ``days`` whole days (every timeframe divides a day exactly)."""
    length = _require_timeframe(timeframe).milliseconds
    return _require_int("days", days, 1) * (_DAY_MS // length)


def pages_for_days(timeframe: Timeframe, days: int) -> int:
    """The pages of ``PAGE_LIMIT`` bars that cover ``days`` days (rounded up).

    MARKET_INTELLIGENCE requires 30 days of 15m: 2,880 bars, 6 pages, 12 weight. 30 days of 1h is
    2 pages, of 4h and 1d one page.
    """
    return -(-bars_for_days(timeframe, days) // PAGE_LIMIT)


@dataclass(frozen=True, slots=True)
class HistoryFrame:
    """One timeframe wanted for a tier, and how many pages deep (one page is 499 bars)."""

    timeframe: Timeframe
    pages: int = 1

    def __post_init__(self) -> None:
        """Refuse a frame that is not a timeframe or whose depth is out of range."""
        _require_timeframe(self.timeframe)
        _require_int("pages", self.pages, 1, MAX_PAGES_PER_SERIES)


def frame_for_days(timeframe: Timeframe, days: int) -> HistoryFrame:
    """The frame deep enough for ``days`` days of history."""
    return HistoryFrame(timeframe, pages_for_days(timeframe, days))


@dataclass(frozen=True, slots=True)
class HistoryTier:
    """A group of symbols and the frames wanted for all of them (a name for display only)."""

    name: str
    symbols: tuple[str, ...]
    frames: tuple[HistoryFrame, ...]

    def __post_init__(self) -> None:
        """Refuse bad symbols, no frames, or one timeframe twice."""
        _raise_on(
            _first_fault(*(_symbol_fault(symbol) for symbol in self.symbols))
            or (None if self.frames else "a tier needs at least one frame")
        )
        if len({frame.timeframe for frame in self.frames}) != len(self.frames):
            raise ValueError("a timeframe appears twice in one tier")


def tier_for_scope(scope: HistoryScope, symbols: Iterable[str], *, pages: int = 1) -> HistoryTier:
    """The tier of a scope over ``symbols``: its frames, ``pages`` deep (one page = 499 bars)."""
    return HistoryTier(
        name=scope.value,
        symbols=tuple(symbols),
        frames=tuple(HistoryFrame(frame, pages) for frame in SCOPE_TIMEFRAMES[scope]),
    )


@dataclass(frozen=True, slots=True)
class PageRequest:
    """One klines request: ``limit`` bars of one frame of one symbol ending at ``end_ms``.

    ``end_ms`` None means "the newest bars at execution time" (the answer ends in the forming bar).
    ``limit`` is at most ``PAGE_LIMIT``, so no request can cost more than 2 (decision D1).
    ``page_index`` is 0 for the newest page of a series and counts backwards.
    """

    symbol: str
    timeframe: Timeframe
    end_ms: int | None
    limit: int = PAGE_LIMIT
    page_index: int = 0

    def __post_init__(self) -> None:
        """Refuse a request no honest plan would make."""
        _raise_on(_symbol_fault(self.symbol))
        _require_timeframe(self.timeframe)
        if self.end_ms is not None:
            _require_int("end_ms", self.end_ms)
        _require_int("limit", self.limit, 1, PAGE_LIMIT)
        _require_int("page_index", self.page_index, 0, MAX_PAGES_PER_SERIES)

    @property
    def weight(self) -> int:
        """The weight charged for this request."""
        return kline_weight(self.limit)


@dataclass(frozen=True, slots=True)
class HistoryPlan:
    """The pages to fetch and what they cost.

    ``total_weight`` is a MAXIMUM: a series that ends early (a new listing) is complete after a
    short page and its later pages are not requested (``history_is_complete``). ``pages`` are
    grouped by series, newest page first. ``per_symbol_weight`` maps each symbol to its share.
    """

    pages: tuple[PageRequest, ...]
    total_weight: int
    per_symbol_weight: Mapping[str, int]

    def __post_init__(self) -> None:
        """Refuse a plan whose totals do not add up, and freeze the per-symbol map."""
        shares: dict[str, int] = {}
        for page in self.pages:
            shares[page.symbol] = shares.get(page.symbol, 0) + page.weight
        if self.total_weight != sum(shares.values()) or dict(self.per_symbol_weight) != shares:
            raise ValueError("the totals of the plan do not add up")
        object.__setattr__(self, "per_symbol_weight", MappingProxyType(shares))

    @property
    def series_count(self) -> int:
        """The number of (symbol, timeframe) series the plan covers."""
        return len({(page.symbol, page.timeframe) for page in self.pages})

    def seconds_at(self, weight_per_minute: int) -> int:
        """Whole seconds (rounded up) the plan takes when paced to ``weight_per_minute``."""
        rate = _require_int("weight_per_minute", weight_per_minute, 1)
        return -(-self.total_weight * _SECONDS_PER_MINUTE // rate)


def plan_history(
    tiers: Sequence[HistoryTier], now_ms: int, *, uncertainty_ms: int = 0
) -> HistoryPlan:
    """Plan the klines pages that bootstrap the history of every tier (decision D1).

    Every page asks for ``PAGE_LIMIT`` (499) bars. The newest page of a series ends with the last
    bar that is closed at ``now_ms`` (``last_closed_open_ms``), so it holds 499 closed bars and
    needs no forming-bar handling; each older page ends one millisecond before the page after it
    begins, so the pages tile the history without overlap or hole. A symbol that appears in several
    tiers is planned once per timeframe, at the greatest depth any tier asks.

    ``now_ms`` is the exchange clock estimate and ``uncertainty_ms`` its half-width. The plan is
    as of ``now_ms``: an executor that runs it much later should plan again, or chain the pages
    with ``earlier_page_end_ms``. Costs at 2 weight a page: the 8 frames of one symbol are 16,
    the 819 symbols of the universe at 8 frames are 13,104, at 3 frames 4,914.

    Raises:
        ValueError: a time argument is not a plain non-negative int; no bar of some timeframe has
            closed yet at ``now_ms``; a page would end before the epoch; or the plan is larger
            than ``MAX_PLAN_PAGES``.
    """
    now = _require_int("now_ms", now_ms)
    margin = _require_int("uncertainty_ms", uncertainty_ms)
    depth: dict[tuple[str, Timeframe], int] = {}
    for tier in tiers:
        for symbol in tier.symbols:
            for frame in tier.frames:
                key = (symbol, frame.timeframe)
                depth[key] = max(depth.get(key, 0), frame.pages)
    if sum(depth.values()) > MAX_PLAN_PAGES:
        raise ValueError("the plan is larger than the bound on pages")
    newest_end: dict[Timeframe, int] = {}
    pages: list[PageRequest] = []
    for (symbol, timeframe), count in depth.items():
        if timeframe not in newest_end:
            newest = last_closed_open_ms(now, timeframe, margin)
            if newest is None:
                raise ValueError("no bar of this timeframe has closed yet")
            newest_end[timeframe] = bar_close_ms(newest, timeframe)
        step = PAGE_LIMIT * timeframe.milliseconds
        for index in range(count):
            end = newest_end[timeframe] - index * step
            if end - step < -1:
                raise ValueError("the plan reaches before the epoch")
            pages.append(PageRequest(symbol, timeframe, end, PAGE_LIMIT, index))
    shares: dict[str, int] = {}
    for page in pages:
        shares[page.symbol] = shares.get(page.symbol, 0) + page.weight
    return HistoryPlan(
        pages=tuple(pages),
        total_weight=sum(shares.values()),
        per_symbol_weight=shares,
    )
