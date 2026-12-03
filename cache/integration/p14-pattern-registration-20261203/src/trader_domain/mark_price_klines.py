"""Price-only mark history for P5 E15; never contract candles or traded volume."""

from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise

from trader_domain.candles import is_bar_closed, kline_weight, parse_timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    SYMBOL_MAX_LENGTH,
)
from trader_domain.market_models import MAX_INT64
from trader_domain.venues import require_binance_segment


def _time(value: object) -> None:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise ValueError("native nonnegative int64 time required")


def _price(value: object) -> None:
    if (
        type(value) is not Decimal
        or not value.is_finite()
        or value <= 0
        or len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(value.adjusted()) > DECIMAL_MAX_EXPONENT
    ):
        raise ValueError("finite positive native mark price within exchange bounds required")


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkPriceBar:
    """Exact observed OHLC/times; the wire's IGNORE slots confer no volume."""

    open_time_ms: int
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    close_time_ms: int

    def __post_init__(self) -> None:
        _time(self.open_time_ms)
        _time(self.close_time_ms)
        for value in (self.open, self.high, self.low, self.close):
            _price(value)
        if self.close_time_ms < self.open_time_ms or not (
            self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high
        ):
            raise ValueError("inconsistent mark bar")


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkPriceKlinePage:
    """One closed mark-price page and its original pre-request exchange clock cut."""

    venue: ContractVenue
    symbol: str
    interval: str
    bars: tuple[MarkPriceBar, ...]
    forming_dropped: bool
    requested_limit: int
    end_ms: int | None
    fetched_utc_ns: int
    exchange_now_ms: int
    uncertainty_ms: int

    def __post_init__(self) -> None:
        require_binance_segment(self.venue)
        kline_weight(self.requested_limit)
        for value in (self.fetched_utc_ns, self.exchange_now_ms, self.uncertainty_ms):
            _time(value)
        if self.end_ms is not None:
            _time(self.end_ms)
        if type(self.forming_dropped) is not bool:
            raise ValueError("native forming flag required")
        if (
            type(self.symbol) is not str
            or not 0 < len(self.symbol) <= SYMBOL_MAX_LENGTH
            or any(not char.isprintable() or char.isspace() for char in self.symbol)
        ):
            raise ValueError("native symbol required")
        self._bars()

    def _bars(self) -> None:
        frame = parse_timeframe(self.interval)
        if (
            frame is None
            or type(self.bars) is not tuple
            or any(type(bar) is not MarkPriceBar for bar in self.bars)
        ):
            raise ValueError("native mark bars and supported interval required")
        if len(self.bars) > self.requested_limit or any(
            right.open_time_ms <= left.open_time_ms for left, right in pairwise(self.bars)
        ):
            raise ValueError("mark history count or chronology changed")
        for bar in self.bars:
            if (
                bar.open_time_ms % frame.milliseconds
                or bar.close_time_ms != bar.open_time_ms + frame.milliseconds - 1
                or (self.end_ms is not None and bar.open_time_ms > self.end_ms)
                or not is_bar_closed(bar.close_time_ms, self.exchange_now_ms, self.uncertainty_ms)
            ):
                raise ValueError(
                    "unaligned mark bar, outside endTime or not closed at original clock cut"
                )
