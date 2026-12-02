"""Bounded scalar baseline codecs; existing B3/source constructors remain authoritative."""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator

from trader_domain.brain_baselines import BaselineId
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_pack import OutcomeClass, PackSession, PackSymbol
from trader_domain.brain_scoring import Count, ForecastMetrics
from trader_domain.brain_targets import (
    DirectionLabel,
    DirectionTarget,
    LabelPolicy,
    LabelStatus,
    SessionSpan,
    VoidReason,
)
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.contract_family import ContractVenue, SessionGroup
from trader_domain.market_models import (
    KlineBar,
    KlinePage,
    SessionState,
    SessionType,
    TradingSchedule,
)

Time = Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
Horizon = Annotated[StrictInt, Field(ge=3600, le=14400)]
Price = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]


class BaselineState(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", allow_inf_nan=False, hide_input_in_errors=True
    )

    def canonical(self) -> bytes:
        return canonical_bytes(self.model_dump(mode="python"))

    def sha256(self) -> str:
        return canonical_sha256(self.model_dump(mode="python"))


class BaselinePolicyV1(BaselineState):
    cadence_s: Annotated[StrictInt, Field(ge=300, le=86400)]
    horizons_s: Annotated[tuple[Horizon, ...], Field(min_length=1, max_length=2)]
    embargo_s: Annotated[StrictInt, Field(ge=0, le=900)]
    void_after_s: Annotated[StrictInt, Field(ge=86400, le=2592000)]
    max_record_lag_s: Annotated[StrictInt, Field(ge=60, le=1200)]
    half_life_days: Annotated[StrictInt, Field(ge=7, le=365)]

    @model_validator(mode="after")
    def _native(self) -> Self:
        if self.horizons_s != tuple(sorted(set(self.horizons_s))) or not set(self.horizons_s) <= {
            3600,
            14400,
        }:
            raise ValueError("baseline horizons must be sorted and unique")
        self.label_policy()
        return self

    def label_policy(self) -> LabelPolicy:
        return LabelPolicy(self.embargo_s, self.void_after_s, self.max_record_lag_s)


class DirectionTargetPayloadV1(BaselineState):
    as_of_ms: Time
    receipt_ms: Time
    recorded_ms: Time
    horizon_s: Horizon
    theta: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]

    @model_validator(mode="after")
    def _native(self) -> Self:
        self.to_target()
        return self

    def to_target(self) -> DirectionTarget:
        return DirectionTarget(**self.model_dump(mode="python"))

    @classmethod
    def of(cls, target: DirectionTarget) -> Self:
        return cls(
            as_of_ms=target.as_of_ms,
            receipt_ms=target.receipt_ms,
            recorded_ms=target.recorded_ms,
            horizon_s=target.horizon_s,
            theta=target.theta,
        )


class DirectionLabelPayloadV1(BaselineState):
    status: LabelStatus
    void_reason: VoidReason | None
    outcome: OutcomeClass | None
    log_return: Decimal | None
    p_ref: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)] | None
    p_end: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)] | None
    ref_open_ms: Time
    end_ms: Time
    ready_ms: Time

    @model_validator(mode="after")
    def _final(self) -> Self:
        if self.status is LabelStatus.PENDING:
            raise ValueError("pending baseline labels are never recorded")
        if (self.status is LabelStatus.VOID) != (self.void_reason is not None):
            raise ValueError("only a VOID label has a reason")
        values = (self.outcome, self.log_return, self.p_ref, self.p_end)
        if any(v is None for v in values) != all(v is None for v in values):
            raise ValueError("resolved direction facts come together")
        if (self.status is LabelStatus.RESOLVED) != (self.outcome is not None):
            raise ValueError("only a resolved label has outcome facts")
        if not self.ref_open_ms < self.end_ms <= self.ready_ms:
            raise ValueError("baseline label timing differs")
        return self

    def to_label(self) -> DirectionLabel:
        return DirectionLabel(**self.model_dump(mode="python"))

    @classmethod
    def of(cls, label: DirectionLabel) -> Self:
        return cls(
            status=label.status,
            void_reason=label.void_reason,
            outcome=label.outcome,
            log_return=label.log_return,
            p_ref=label.p_ref,
            p_end=label.p_end,
            ref_open_ms=label.ref_open_ms,
            end_ms=label.end_ms,
            ready_ms=label.ready_ms,
        )


class BaselineBarV1(BaselineState):
    open_time_ms: Time
    close_time_ms: Time
    open: Price
    high: Price
    low: Price
    close: Price
    volume: Price
    quote_volume: Price
    trades: Time
    taker_buy_volume: Price
    taker_buy_quote_volume: Price

    def to_bar(self) -> KlineBar:
        return KlineBar(**self.model_dump(mode="python"))

    @model_validator(mode="after")
    def _native(self) -> Self:
        self.to_bar()
        return self

    @classmethod
    def of(cls, bar: KlineBar) -> Self:
        return cls(**{name: getattr(bar, name) for name in cls.model_fields})


class BaselinePageV1(BaselineState):
    venue: ContractVenue
    symbol: PackSymbol
    interval: Literal["1m"]
    bars: Annotated[tuple[BaselineBarV1, ...], Field(max_length=240)]
    forming_dropped: StrictBool
    requested_limit: Annotated[StrictInt, Field(ge=1, le=240)]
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
            raise ValueError("baseline page needs its original bounded end")
        if page.interval != "1m":
            raise ValueError("baseline page must be one-minute")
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


class BaselineSessionV1(BaselineState):
    group: SessionGroup
    session_type: SessionType
    start_ms: Time
    end_ms: Time
    event_ms: Time | None

    def to_session(self) -> SessionState:
        return SessionState(**self.model_dump(mode="python"))

    @model_validator(mode="after")
    def _native(self) -> Self:
        self.to_session()
        return self

    @classmethod
    def of(cls, row: SessionState) -> Self:
        return cls(**{name: getattr(row, name) for name in cls.model_fields})


class BaselineScheduleV1(BaselineState):
    sessions: tuple[BaselineSessionV1, ...]
    fetched_utc_ns: Time
    update_ms: Time | None

    def to_schedule(self) -> TradingSchedule:
        return TradingSchedule(
            sessions=tuple(row.to_session() for row in self.sessions),
            fetched_utc_ns=self.fetched_utc_ns,
            update_ms=self.update_ms,
        )

    @model_validator(mode="after")
    def _native(self) -> Self:
        self.to_schedule()
        return self

    def spans(self, group: SessionGroup, start: int, end: int) -> tuple[SessionSpan, ...] | None:
        rows = sorted(
            (
                s
                for s in self.sessions
                if s.group is group and s.start_ms < end and start < s.end_ms
            ),
            key=lambda row: row.start_ms,
        )
        point = start
        spans: list[SessionSpan] = []
        for row in rows:
            if row.start_ms > point or (spans and row.start_ms < point):
                return None
            if row.end_ms <= point:
                return None
            spans.append(SessionSpan(row.start_ms, row.end_ms, PackSession(row.session_type.value)))
            point = row.end_ms
        return tuple(spans) if point >= end else None

    @classmethod
    def of(cls, schedule: TradingSchedule, group: SessionGroup, start: int, end: int) -> Self:
        return cls(
            sessions=tuple(
                BaselineSessionV1.of(row)
                for row in schedule.sessions
                if row.group is group and row.start_ms < end and start < row.end_ms
            ),
            fetched_utc_ns=schedule.fetched_utc_ns,
            update_ms=schedule.update_ms,
        )


class BaselineLabelEvidenceV1(BaselineState):
    page: BaselinePageV1
    completion_mono_ns: Time
    continuous: StrictBool
    schedule: BaselineScheduleV1 | None
    schedule_observed_mono_ns: Time | None

    @model_validator(mode="after")
    def _schedule(self) -> Self:
        if (self.schedule is None) != (self.schedule_observed_mono_ns is None):
            raise ValueError("schedule and original observation come together")
        if self.continuous and self.schedule is not None:
            raise ValueError("continuous family does not invent a schedule")
        return self


class BaselineScoreV1(BaselineState):
    baseline: BaselineId
    recipe_id: Literal["CLIMATOLOGY_V1", "NAIVE_MOMENTUM_SIGN2_V1"]
    cadence_s: Annotated[StrictInt, Field(ge=300, le=86400)]
    half_life_days: Annotated[StrictInt, Field(ge=7, le=365)]
    n_total: Count
    n_available: Count
    n_unavailable: Count
    n_pending: Count
    n_resolved: Count
    n_void: Count
    n_late: Count
    n_scored: Count
    metrics: ForecastMetrics

    @model_validator(mode="after")
    def _coverage(self) -> Self:
        if self.n_total != self.n_available + self.n_unavailable:
            raise ValueError("baseline forecast coverage differs")
        if self.n_total != self.n_pending + self.n_resolved + self.n_void + self.n_late:
            raise ValueError("baseline label coverage differs")
        if self.n_scored > min(self.n_available, self.n_resolved):
            raise ValueError("scored baseline rows exceed known resolved forecasts")
        expected = (
            "CLIMATOLOGY_V1"
            if self.baseline is BaselineId.CLIMATOLOGY
            else "NAIVE_MOMENTUM_SIGN2_V1"
        )
        if self.recipe_id != expected:
            raise ValueError("baseline score recipe differs")
        return self
