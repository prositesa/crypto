"""Closed hypothetical FINAL target/source DATA; no execution or source authority."""

from decimal import Decimal
from typing import Annotated, Final, Literal, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from trader_domain.brain_baseline_state import (
    BaselineBarV1,
    BaselineScheduleV1,
    BaselineState,
    DirectionTargetPayloadV1,
)
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_outputs import EntryKind, PlanSide
from trader_domain.brain_pack import PackSymbol
from trader_domain.brain_targets import (
    MAX_FILL_WINDOW_S,
    MAX_HOLD_S,
    BarrierPlan,
    BarrierTarget,
    LabelPolicy,
    reference_open_ms,
)
from trader_domain.candles import KLINE_MAX_LIMIT, Candle, CandleKind, CandleSource, Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.market_models import KlinePage

Time = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
Price = Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
MINUTE_S: Final = 60
FINAL_MAX_PAGE_COUNT: Final = (
    (MAX_HOLD_S + MAX_FILL_WINDOW_S) // MINUTE_S + KLINE_MAX_LIMIT - 1
) // KLINE_MAX_LIMIT


class FinalBarrierTargetV1(BaselineState):
    side: PlanSide
    entry_kind: EntryKind
    entry: Price
    stop: Price
    take_profit: Price
    max_hold_s: Time
    fill_window_s: Time
    as_of_ms: Time
    receipt_ms: Time
    recorded_ms: Time
    entry_low: Price
    entry_high: Price

    def to_target(self) -> BarrierTarget:
        return BarrierTarget(
            BarrierPlan(
                self.side,
                self.entry_kind,
                self.entry,
                self.stop,
                self.take_profit,
                self.max_hold_s,
                self.fill_window_s,
            ),
            self.as_of_ms,
            self.receipt_ms,
            self.recorded_ms,
        )

    @model_validator(mode="after")
    def _native(self) -> Self:
        self.to_target()
        if not self.entry_low <= self.entry <= self.entry_high:
            raise ValueError("FINAL entry differs from its original price bounds")
        return self


class FinalLabelPolicyV1(BaselineState):
    embargo_s: Time
    void_after_s: Time
    max_record_lag_s: Time

    def to_policy(self) -> LabelPolicy:
        return LabelPolicy(self.embargo_s, self.void_after_s, self.max_record_lag_s)

    @model_validator(mode="after")
    def _native(self) -> Self:
        self.to_policy()
        return self

    @classmethod
    def of(cls, policy: LabelPolicy) -> Self:
        return cls(
            embargo_s=policy.embargo_s,
            void_after_s=policy.void_after_s,
            max_record_lag_s=policy.max_record_lag_s,
        )


class FinalLabelTargetV1(BaselineState):
    v: Literal[1] = 1
    label_kind: Literal["DIRECTION", "BARRIER"]
    price_basis: Literal["LAST_TRADE_1M"] = "LAST_TRADE_1M"
    cost_basis: Literal["NOT_A_NET_PROFIT_EVENT"] = "NOT_A_NET_PROFIT_EVENT"
    policy: FinalLabelPolicyV1
    direction: DirectionTargetPayloadV1 | None
    barrier: FinalBarrierTargetV1 | None

    @model_validator(mode="after")
    def _arm(self) -> Self:
        direction = self.label_kind == "DIRECTION"
        if direction != (self.direction is not None) or direction == (self.barrier is not None):
            raise ValueError("FINAL target carries exactly its declared arm")
        if self.direction is not None and self.direction.horizon_s not in (3600, 14400):
            raise ValueError("FINAL direction uses its actual h1 or h4 event")
        return self

    @property
    def horizon_s(self) -> int:
        if self.direction is not None:
            return self.direction.horizon_s
        if self.barrier is None:
            raise ValueError("FINAL barrier target is missing")
        return self.barrier.max_hold_s

    @property
    def start_ms(self) -> int:
        target = self.direction if self.direction is not None else self.barrier
        if target is None:
            raise ValueError("FINAL original target is missing")
        return reference_open_ms(target.receipt_ms)

    @property
    def end_ms(self) -> int:
        fill = 0 if self.barrier is None else self.barrier.fill_window_s
        return self.start_ms + (self.horizon_s + fill) * 1000


class FinalPageV1(BaselineState):
    """The same public KlinePage with the endpoint's existing 1500-bar bound."""

    venue: ContractVenue
    symbol: PackSymbol
    interval: Literal["1m"]
    bars: Annotated[tuple[BaselineBarV1, ...], Field(max_length=KLINE_MAX_LIMIT)]
    forming_dropped: StrictBool
    requested_limit: Annotated[StrictInt, Field(ge=1, le=KLINE_MAX_LIMIT)]
    end_ms: Time
    fetched_utc_ns: Time

    def to_page(self) -> KlinePage:
        return KlinePage(
            venue=self.venue,
            symbol=self.symbol,
            interval=self.interval,
            bars=tuple(bar.to_bar() for bar in self.bars),
            forming_dropped=self.forming_dropped,
            requested_limit=self.requested_limit,
            end_ms=self.end_ms,
            fetched_utc_ns=self.fetched_utc_ns,
        )

    def candles(self) -> tuple[Candle, ...]:
        return tuple(
            Candle.from_bar(
                symbol=self.symbol,
                timeframe=Timeframe.M1,
                kind=CandleKind.TRADE,
                source=CandleSource.REST,
                bar=bar,
                closed=True,
            )
            for bar in self.to_page().bars
        )

    @model_validator(mode="after")
    def _native(self) -> Self:
        self.to_page()
        self.candles()
        return self

    @classmethod
    def of(cls, page: KlinePage) -> Self:
        if page.end_ms is None:
            raise ValueError("FINAL source requires its original bounded request end")
        return cls(
            venue=page.venue,
            symbol=page.symbol,
            interval="1m",
            bars=tuple(BaselineBarV1.of(bar) for bar in page.bars),
            forming_dropped=page.forming_dropped,
            requested_limit=page.requested_limit,
            end_ms=page.end_ms,
            fetched_utc_ns=page.fetched_utc_ns,
        )


class FinalLabelEvidenceV1(BaselineState):
    pages: Annotated[tuple[FinalPageV1, ...], Field(min_length=1, max_length=FINAL_MAX_PAGE_COUNT)]
    completion_mono_ns: Annotated[
        tuple[Time, ...], Field(min_length=1, max_length=FINAL_MAX_PAGE_COUNT)
    ]
    continuous: StrictBool
    schedule: BaselineScheduleV1 | None
    schedule_observed_mono_ns: Time | None

    @model_validator(mode="after")
    def _original_reads(self) -> Self:
        if len(self.pages) != len(self.completion_mono_ns):
            raise ValueError("each actual FINAL page retains its own completion")
        if tuple(sorted(self.completion_mono_ns)) != self.completion_mono_ns:
            raise ValueError("FINAL reads preserve their original monotonic order")
        if (self.schedule is None) != (self.schedule_observed_mono_ns is None):
            raise ValueError("FINAL schedule retains its actual observation")
        if self.continuous and self.schedule is not None:
            raise ValueError("continuous FINAL source does not invent a schedule")
        return self

    def candles(self) -> tuple[Candle, ...]:
        return tuple(bar for page in self.pages for bar in page.candles())
