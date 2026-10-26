"""P12 BT1 replay events and 4.7 availability, extending the actual venue vocabulary.

Pure data, not a feed or an authenticated producer. Candle validation delegates to the
existing Candle. Prices/quantities use existing normalized Decimal bounds. The five-part
P12 ordering is retained, with segment appended to distinguish cross-venue ties (MV/KR).
Exact duplicate keys are refused by ordered_events; input iteration order never breaks ties.
"""

from collections.abc import Iterable
from dataclasses import asdict
from enum import StrEnum
from itertools import pairwise
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, StrictInt, TypeAdapter, model_validator

from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S
from trader_domain.contract_family import ContractFamily
from trader_domain.exchange_models import InstrumentSpec, Side
from trader_domain.lab_vocab import LabModel, Nanoseconds, RawDecimal, Ref
from trader_domain.manage_vocab import FundingModel
from trader_domain.venues import InstrumentKey

STATISTICS_LAG_NS = 900 * NS_PER_S
PositiveAmount = Annotated[RawDecimal, Field(gt=0)]
NonNegativeAmount = Annotated[RawDecimal, Field(ge=0)]


class AvailabilityPolicy(LabModel):
    """4.7 lags; L_see is explicit source/model input, not a host clock measurement."""

    see_ns: Nanoseconds
    statistics_lag_ns: Nanoseconds = STATISTICS_LAG_NS
    archive_metrics_lag_ns: Nanoseconds = STATISTICS_LAG_NS

    @staticmethod
    def _time(value: int) -> int:
        if type(value) is not int or value < 0:
            raise ValueError("source time must be a nonnegative integer")
        return value

    def candle(self, close_time_ms: int) -> int:
        return (self._time(close_time_ms) + 1) * NS_PER_MS + self.see_ns

    def funding(self, funding_time_ns: int) -> int:
        return self._time(funding_time_ns)

    def statistics(self, timestamp_ns: int) -> int:
        return self._time(timestamp_ns) + self.statistics_lag_ns

    def archive_metrics(self, create_time_ns: int) -> int:
        return self._time(create_time_ns) + self.archive_metrics_lag_ns

    def liquidation(self, *, exchange_ns: int, received_ns: int, clock_offset_ns: int) -> int:
        if type(clock_offset_ns) is not int:
            raise ValueError("clock offset must be a signed integer")
        return max(self._time(exchange_ns) + self.see_ns, self._time(received_ns) - clock_offset_ns)

    def universe(self, listed_time_ns: int) -> int:
        return self._time(listed_time_ns)

    def filters(self, snapshot_time_ns: int) -> int:
        return self._time(snapshot_time_ns)


class CandleData(LabModel):
    """Canonical wire projection; Candle remains the sole bar validator and runtime type."""

    symbol: Ref
    timeframe: Timeframe
    kind: CandleKind
    source: CandleSource
    open_time_ms: Nanoseconds
    close_time_ms: Nanoseconds
    open: RawDecimal
    high: RawDecimal
    low: RawDecimal
    close: RawDecimal
    volume: RawDecimal
    quote_volume: RawDecimal
    trades: Annotated[StrictInt, Field(ge=0)]
    taker_buy_volume: RawDecimal
    taker_buy_quote_volume: RawDecimal
    closed: StrictBool

    def as_candle(self) -> Candle:
        return Candle(**self.model_dump())

    @classmethod
    def from_candle(cls, candle: Candle) -> Self:
        return cls.model_validate(asdict(candle))

    @model_validator(mode="after")
    def _existing_bar(self) -> Self:
        bar = self.as_candle()
        if not bar.closed or bar.kind is CandleKind.PREMIUM:
            raise ValueError("replay bars are closed TRADE/MARK/INDEX bars")
        return self


class _ReplayEvent(LabModel):
    exchange_ns: Nanoseconds
    available_ns: Nanoseconds
    key: InstrumentKey
    family: ContractFamily
    epoch_id: Ref
    source_ref: Ref
    seq: Nanoseconds

    @model_validator(mode="after")
    def _time_and_key(self) -> Self:
        InstrumentKey(self.key.segment, self.key.symbol)
        if self.available_ns < self.exchange_ns:
            raise ValueError("an event cannot be read before its exchange event time")
        return self


class BarClosed(_ReplayEvent):
    kind: Literal["BAR_CLOSED"] = "BAR_CLOSED"
    candle: CandleData

    @model_validator(mode="after")
    def _bar_scope(self) -> Self:
        if (
            self.candle.symbol != self.key.symbol
            or self.exchange_ns != self.candle.close_time_ms * NS_PER_MS
        ):
            raise ValueError("closed bar key/time must match its actual Candle")
        if self.available_ns < (self.candle.close_time_ms + 1) * NS_PER_MS:
            raise ValueError("the closing millisecond is not available before its end")
        return self


class AggTradePrint(_ReplayEvent):
    kind: Literal["AGG_TRADE"] = "AGG_TRADE"
    trade_id: Ref
    price: PositiveAmount
    quantity: PositiveAmount
    buyer_maker: StrictBool


class LiquidationPrint(_ReplayEvent):
    kind: Literal["LIQUIDATION"] = "LIQUIDATION"
    side: Side
    price: PositiveAmount
    quantity: PositiveAmount


class FuturesStatKind(StrEnum):
    OI = "OI"
    TAKER = "TAKER"
    BASIS = "BASIS"


class FuturesStat(_ReplayEvent):
    """Native quantity units of key.segment; BASIS is a dimensionless rate, never price."""

    kind: Literal["FUTURES_STAT"] = "FUTURES_STAT"
    statistic: FuturesStatKind
    open_interest_qty: NonNegativeAmount | None = None
    taker_buy_qty: NonNegativeAmount | None = None
    taker_sell_qty: NonNegativeAmount | None = None
    basis_rate: RawDecimal | None = None

    @model_validator(mode="after")
    def _statistic_fields(self) -> Self:
        actual = tuple(
            value is not None
            for value in (
                self.open_interest_qty,
                self.taker_buy_qty,
                self.taker_sell_qty,
                self.basis_rate,
            )
        )
        expected = {
            FuturesStatKind.OI: (True, False, False, False),
            FuturesStatKind.TAKER: (False, True, True, False),
            FuturesStatKind.BASIS: (False, False, False, True),
        }
        if actual != expected[self.statistic]:
            raise ValueError(
                "statistic must contain exactly its observed fields; missing is not zero"
            )
        return self


class FundingSettled(_ReplayEvent):
    kind: Literal["FUNDING_SETTLED"] = "FUNDING_SETTLED"
    rate: RawDecimal
    interval_ns: Annotated[Nanoseconds, Field(gt=0)]
    funding_model: FundingModel


class UniverseChange(_ReplayEvent):
    kind: Literal["UNIVERSE_CHANGE"] = "UNIVERSE_CHANGE"
    listed: StrictBool


class FilterSnapshot(_ReplayEvent):
    kind: Literal["FILTER_SNAPSHOT"] = "FILTER_SNAPSHOT"
    filters: InstrumentSpec

    @model_validator(mode="after")
    def _filter_scope(self) -> Self:
        if self.filters.symbol != self.key.symbol:
            raise ValueError("filter snapshot belongs to its actual instrument")
        return self


type ReplayEvent = (
    BarClosed
    | AggTradePrint
    | LiquidationPrint
    | FuturesStat
    | FundingSettled
    | UniverseChange
    | FilterSnapshot
)
_KIND_ORDER = (
    "BAR_CLOSED",
    "AGG_TRADE",
    "LIQUIDATION",
    "FUTURES_STAT",
    "FUNDING_SETTLED",
    "UNIVERSE_CHANGE",
    "FILTER_SNAPSHOT",
)


def event_order_key(event: ReplayEvent) -> tuple[int, int, str, str, int, str]:
    return (
        event.available_ns,
        _KIND_ORDER.index(event.kind),
        event.family.value,
        event.key.symbol,
        event.seq,
        event.key.segment.value,
    )


def ordered_events(events: Iterable[ReplayEvent]) -> tuple[ReplayEvent, ...]:
    ordered = tuple(sorted(events, key=event_order_key))
    for previous, current in pairwise(ordered):
        if event_order_key(previous) == event_order_key(current):
            raise ValueError(
                "duplicate replay ordering identity; merge needs a unique source sequence"
            )
    return ordered


_EVENT_ADAPTER: TypeAdapter[ReplayEvent] = TypeAdapter(
    Annotated[ReplayEvent, Field(discriminator="kind")]
)


def parse_event(data: bytes) -> ReplayEvent:
    """One strict union reader; duplicate keys and floating JSON numbers are refused."""
    loads_strict(data)
    return _EVENT_ADAPTER.validate_json(data, strict=True)
