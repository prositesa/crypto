"""BT9 point-in-time cost estimates and labelled synthetic depth (pure L0).

P12 PLAN4.4/BT9: p50/p90 spreads, p50/p10 depth, stale rows force STRESS,
own-depth exponential decay, and ESTIMATED square-root fallback. Fallback formula:
Toth et al arXiv1105.1694v3 Eq1 (observed2026-10-27); Y/volatility/volume are
explicit method inputs, not this program's measured calibration. No builder, storage,
network, execution refusal/slicing, settlement accounting or actor authority is built here.

Synthetic quantities are QUOTE/base-equivalent units for existing walk_book only, not
venue contract quantities. Family-to-settlement conversion and actual VenueCore integration
remain separate. Money is Decimal/Fraction; sqrt/exp and existing book averages are labelled
finite-precision model estimates. ExactRatio preserves those model terms, not observed PnL.
P5's risk_money.CostTerms/loss_per_unit stay the pre-trade sizing authority; this model does
not replace their conservative funding/fees or invent missing economic observations.
"""

from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from typing import Annotated, Literal, Self

from pydantic import BeforeValidator, Field, ValidationInfo, model_validator

from trader_domain.clock import NS_PER_S
from trader_domain.data_manifest import InstrumentEpoch
from trader_domain.exchange_models import Asset, PositionDirection
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.latency_model import Profile
from trader_domain.learn_records import ExactRatio, LearningRawDecimal
from trader_domain.learn_stats import LEARN_CTX, native_decimal
from trader_domain.order_book import BookSide, BookState, BookView, walk_book
from trader_domain.risk_inputs import LiquiditySource, liquidity_input_admissible
from trader_domain.risk_intent import RiskBook

D = Decimal
BPS = 10_000
DAY_NS = 86_400 * NS_PER_S
BUCKET_NS = 900 * NS_PER_S
BUCKETS_PER_DAY = DAY_NS // BUCKET_NS
MAX_BANDS = 64
MAX_CONSUMPTIONS = 1024
Positive = Annotated[LearningRawDecimal, Field(gt=0)]
Nonnegative = Annotated[LearningRawDecimal, Field(ge=0)]


def _native_epoch(value: object, info: ValidationInfo) -> object:
    if info.mode == "python":
        if type(value) is not InstrumentEpoch:
            raise ValueError("native cost epoch requires the existing typed InstrumentEpoch")
        native_decimal(value.contract_multiplier)
    return value


Epoch = Annotated[InstrumentEpoch, BeforeValidator(_native_epoch)]


class CostSource(StrEnum):
    RECORDED_BOOK = "RECORDED_BOOK"
    ARCHIVE_DEPTH = "ARCHIVE_DEPTH"
    ARCHIVE_TICKER = "ARCHIVE_TICKER"
    TERCILE_PRIOR = "TERCILE_PRIOR"


class DepthPoint(LabModel):
    """Cumulative quote notional at a touch-relative bps edge; never venue contract size."""

    edge_bps: Annotated[LearningRawDecimal, Field(ge=0, lt=BPS)]
    cumulative_quote: Nonnegative


DepthCurve = Annotated[tuple[DepthPoint, ...], Field(max_length=MAX_BANDS)]


def _curve_valid(curve: tuple[DepthPoint, ...]) -> None:
    for left, right in pairwise(curve):
        if left.edge_bps >= right.edge_bps or left.cumulative_quote > right.cumulative_quote:
            raise ValueError("depth edges increase and cumulative notional never decreases")


class CostTableRow(LabModel):
    """Supplied quantiles/provenance. Their source rank/authenticity needs the real builder."""

    model_version: Ref
    row_ref: Ref
    epoch: Epoch
    quote_currency: Asset
    bucket_utc: Annotated[int, Field(strict=True, ge=0, lt=BUCKETS_PER_DAY)]
    measurement_end_ns: Nanoseconds
    as_of_ns: Nanoseconds
    available_ns: Nanoseconds
    source: CostSource
    liquidity_source: LiquiditySource
    spread_p50_bps: Annotated[LearningRawDecimal, Field(ge=0, lt=2 * BPS)] | None
    spread_p90_bps: Annotated[LearningRawDecimal, Field(ge=0, lt=2 * BPS)] | None
    bid_p50: DepthCurve
    ask_p50: DepthCurve
    bid_p10: DepthCurve
    ask_p10: DepthCurve

    @model_validator(mode="after")
    def _coverage(self) -> Self:
        if not self.measurement_end_ns <= self.as_of_ns <= self.available_ns:
            raise ValueError("source measurement/asof/availability is chronological")
        if (
            self.source is CostSource.TERCILE_PRIOR
            and self.liquidity_source is not LiquiditySource.LIQUIDITY_PROXY
        ):
            raise ValueError("tercile prior is explicitly LIQUIDITY_PROXY")
        if (
            self.spread_p50_bps is not None
            and self.spread_p90_bps is not None
            and self.spread_p50_bps > self.spread_p90_bps
        ):
            raise ValueError("spread quantiles cannot reverse STRESS and BASE")
        for curve in (self.bid_p50, self.ask_p50, self.bid_p10, self.ask_p10):
            _curve_valid(curve)
        for base, stress in ((self.bid_p50, self.bid_p10), (self.ask_p50, self.ask_p10)):
            if tuple(x.edge_bps for x in base) != tuple(x.edge_bps for x in stress):
                raise ValueError("depth p50/p10 use the same explicit grid")
            if any(
                a.cumulative_quote < b.cumulative_quote for a, b in zip(base, stress, strict=True)
            ):
                raise ValueError("depth p10 cannot exceed depth p50")
        return self


class CostPolicy(LabModel):
    """Explicit versioned method data; registration/calibration/lowering are elsewhere."""

    policy_ref: Ref
    stress_multiple: Annotated[LearningRawDecimal, Field(ge=2)]
    max_row_age_ns: Annotated[Nanoseconds, Field(gt=0)]
    own_decay_ns: Annotated[Nanoseconds, Field(gt=0)]
    impact_y: Positive


class ImpactInputs(LabModel):
    """Same-horizon daily volume and relative volatility, no missing-statistic zero fill."""

    observation_ref: Ref
    epoch: Epoch
    quote_currency: Asset
    window_start_ns: Nanoseconds
    window_end_ns: Nanoseconds
    available_ns: Nanoseconds
    daily_quote_volume: Positive
    daily_relative_volatility: Nonnegative

    @model_validator(mode="after")
    def _daily(self) -> Self:
        if (
            self.window_end_ns - self.window_start_ns != DAY_NS
            or self.available_ns < self.window_end_ns
        ):
            raise ValueError("fallback facts share an explicit completed daily horizon")
        return self


class CostRequest(LabModel):
    epoch: Epoch
    quote_currency: Asset
    decision_ns: Nanoseconds
    side: PositionDirection
    book: RiskBook
    profile: Profile
    reference_price: Positive
    quote_notional: Positive
    fee_rate: Annotated[LearningRawDecimal, Field(gt=-1, lt=1)]
    funding_quote_cost: LearningRawDecimal
    latency_drift_bps: Nonnegative
    fallback: ImpactInputs | None

    @model_validator(mode="after")
    def _side(self) -> Self:
        if self.side is PositionDirection.FLAT:
            raise ValueError("cost estimates need the actual long/buy or short/sell side")
        if not self.epoch.listed_at(self.decision_ns):
            raise ValueError("cost request is inside the actual listed epoch")
        return self


class OwnConsumption(LabModel):
    consumption_ref: Ref
    epoch: Epoch
    quote_currency: Asset
    side: PositionDirection
    timestamp_ns: Nanoseconds
    quote_notional: Nonnegative

    @model_validator(mode="after")
    def _side(self) -> Self:
        if self.side is PositionDirection.FLAT:
            raise ValueError("own-depth debit has a known side")
        return self


@dataclass(frozen=True, slots=True)
class CostBreakdown:
    half_spread_bps: Decimal
    slippage_bps: Decimal | None
    impact_bps: Decimal | None
    latency_drift_bps: Decimal
    fee_quote: ExactRatio
    funding_quote: ExactRatio
    nonfee_quote: ExactRatio
    model_total_quote: ExactRatio


@dataclass(frozen=True, slots=True)
class CostEstimate:
    status: Literal["ESTIMATE", "UNKNOWN"]
    method: Literal["SYNTHETIC_BOOK", "SQRT_FALLBACK"] | None
    profile: Profile
    currency: Asset
    model_version: str
    row_ref: str
    policy_ref: str
    source: CostSource
    liquidity_source: LiquiditySource
    reasons: tuple[str, ...]
    terms: CostBreakdown | None


def _display(value: Fraction) -> Decimal:
    with localcontext(LEARN_CTX):
        return D(value.numerator) / D(value.denominator)


def _consumed_quote(
    items: tuple[OwnConsumption, ...], request: CostRequest, policy: CostPolicy
) -> Decimal:
    if type(items) is not tuple or len(items) > MAX_CONSUMPTIONS:
        raise ValueError("own-depth history is an explicit bounded immutable tuple")
    rows = tuple(OwnConsumption.model_validate(x) for x in items)
    if len({x.consumption_ref for x in rows}) != len(rows):
        raise ValueError("own-depth history cannot duplicate a debit")
    with localcontext(LEARN_CTX):
        total = D(0)
        for row in rows:
            if row.epoch != request.epoch or row.quote_currency != request.quote_currency:
                raise ValueError("own-depth history binds the exact epoch and quote unit")
            if row.timestamp_ns > request.decision_ns:
                raise ValueError("own-depth history cannot contain future debits")
            if row.side is request.side:
                elapsed = request.decision_ns - row.timestamp_ns
                total += row.quote_notional * (-D(elapsed) / policy.own_decay_ns).exp()
        return total


def _levels(
    curve: tuple[DepthPoint, ...],
    *,
    price: Decimal,
    side: BookSide,
    spread: Decimal,
    consumed: Decimal,
) -> tuple[tuple[Decimal, Decimal], ...]:
    sign = 1 if side is BookSide.ASK else -1
    touch = Fraction(price) * (1 + sign * Fraction(spread) / (2 * BPS))
    previous = Fraction(0)
    result = []
    for point in curve:
        cumulative = max(Fraction(0), Fraction(point.cumulative_quote) - Fraction(consumed))
        increment = cumulative - previous
        previous = cumulative
        if increment == 0:
            continue
        level_price = touch * (1 + sign * Fraction(point.edge_bps) / BPS)
        result.append((_display(level_price), _display(increment / level_price)))
    return tuple(result)


def _synthetic_walk(
    row: CostTableRow, request: CostRequest, *, profile: Profile, spread: Decimal, consumed: Decimal
) -> Decimal | None:
    curve = (
        (row.ask_p50 if profile is Profile.BASE else row.ask_p10)
        if request.side is PositionDirection.LONG
        else (row.bid_p50 if profile is Profile.BASE else row.bid_p10)
    )
    side = BookSide.ASK if request.side is PositionDirection.LONG else BookSide.BID
    levels = _levels(
        curve, price=request.reference_price, side=side, spread=spread, consumed=consumed
    )
    if not levels:
        return None
    # Internal synthetic shell only: zeros are NOT venue update ids. Never exported as MarketView.
    view = BookView(
        symbol=request.epoch.key.symbol,
        version=0,
        last_update_id=0,
        state=BookState.SEEDED,
        bids=levels if side is BookSide.BID else (),
        asks=levels if side is BookSide.ASK else (),
        bid_frontier=levels[-1][0] if side is BookSide.BID else None,
        ask_frontier=levels[-1][0] if side is BookSide.ASK else None,
        known_depth_bps_bid=None,
        known_depth_bps_ask=None,
        complete_bid=False,
        complete_ask=False,
    )
    walked = walk_book(view, side, request.quote_notional)
    if not walked.complete or walked.avg_price is None:
        return None
    sign = 1 if request.side is PositionDirection.LONG else -1
    gross = sign * (Fraction(walked.avg_price) / Fraction(request.reference_price) - 1) * BPS
    return _display(max(Fraction(0), gross - Fraction(spread) / 2))


def _fallback_impact(request: CostRequest, policy: CostPolicy) -> Decimal | None:
    if request.fallback is None:
        return None
    data = ImpactInputs.model_validate(request.fallback)
    if (
        data.epoch != request.epoch
        or data.quote_currency != request.quote_currency
        or data.available_ns > request.decision_ns
    ):
        raise ValueError(
            "fallback volume/volatility binds epoch, quote unit and point-in-time availability"
        )
    with localcontext(LEARN_CTX):
        return (
            policy.impact_y
            * data.daily_relative_volatility
            * (request.quote_notional / data.daily_quote_volume).sqrt()
            * BPS
        )


def _unknown(
    row: CostTableRow,
    request: CostRequest,
    policy: CostPolicy,
    profile: Profile,
    reasons: tuple[str, ...],
) -> CostEstimate:
    return CostEstimate(
        "UNKNOWN",
        None,
        profile,
        request.quote_currency,
        row.model_version,
        row.row_ref,
        policy.policy_ref,
        row.source,
        row.liquidity_source,
        reasons,
        None,
    )


def _stress_floor(
    row: CostTableRow,
    order: CostRequest,
    policy: CostPolicy,
    consumed: Decimal,
    slip: Decimal | None,
    impact: Decimal | None,
) -> tuple[Decimal | None, Decimal | None, bool]:
    if row.spread_p50_bps is None:
        return slip, impact, False
    base_slip = _synthetic_walk(
        row, order, profile=Profile.BASE, spread=row.spread_p50_bps, consumed=consumed
    )
    baseline = base_slip if base_slip is not None else _fallback_impact(order, policy)
    current = slip if slip is not None else impact
    if baseline is not None and current is not None and current < baseline:
        return (baseline, impact, True) if slip is not None else (slip, baseline, True)
    return slip, impact, False


def _execution_fraction(slip: Decimal | None, impact: Decimal | None) -> Fraction:
    value = slip if slip is not None else impact
    if value is None:
        raise ValueError("unknown execution cost cannot be replaced by zero")
    return Fraction(value)


def estimate_cost(
    row: CostTableRow,
    order: CostRequest,
    policy: CostPolicy,
    *,
    prior_consumptions: tuple[OwnConsumption, ...],
) -> CostEstimate:
    """Estimated quote cost only. Nothing here is a risk verdict or permission to dispatch."""
    data, request, spec = (
        CostTableRow.model_validate(row),
        CostRequest.model_validate(order),
        CostPolicy.model_validate(policy),
    )
    if data.epoch != request.epoch or data.quote_currency != request.quote_currency:
        raise ValueError("cost row belongs to the exact instrument epoch and quote currency")
    if data.available_ns > request.decision_ns or data.as_of_ns > request.decision_ns:
        raise ValueError("a future cost observation cannot be fitted to an earlier trade")
    if data.bucket_utc != (request.decision_ns % DAY_NS) // BUCKET_NS:
        raise ValueError("cost row matches the actual fifteen-minute UTC bucket")
    if not liquidity_input_admissible(request.book, data.liquidity_source):
        return _unknown(data, request, spec, request.profile, ("LIQUIDITY_PROXY_NOT_ADMISSIBLE",))
    profile = request.profile
    reasons = []
    if request.decision_ns - data.as_of_ns > spec.max_row_age_ns:
        profile = Profile.STRESS
        reasons.append("COSTS_OUT_OF_WINDOW")
    if data.source is CostSource.TERCILE_PRIOR:
        reasons.append("ESTIMATED_TERCILE_PRIOR")
    spread = data.spread_p50_bps if profile is Profile.BASE else data.spread_p90_bps
    if spread is None:
        return _unknown(data, request, spec, profile, (*reasons, "SPREAD_UNKNOWN"))
    consumed = _consumed_quote(prior_consumptions, request, spec)
    with localcontext(LEARN_CTX):
        slip = _synthetic_walk(data, request, profile=profile, spread=spread, consumed=consumed)
        impact = None
        method: Literal["SYNTHETIC_BOOK", "SQRT_FALLBACK"] = "SYNTHETIC_BOOK"
        if slip is None:
            impact = _fallback_impact(request, spec)
            if impact is None:
                return _unknown(
                    data, request, spec, profile, (*reasons, "DEPTH_OR_FALLBACK_UNKNOWN")
                )
            method = "SQRT_FALLBACK"
            reasons.append("ESTIMATED_SQRT_FALLBACK")
        if profile is Profile.STRESS:
            slip, impact, floored = _stress_floor(data, request, spec, consumed, slip, impact)
            if floored:
                reasons.append("STRESS_BASE_EXECUTION_FLOOR")
        multiple = Fraction(spec.stress_multiple) if profile is Profile.STRESS else Fraction(1)
        half = Fraction(spread) / 2
        execution = _execution_fraction(slip, impact)
        nonfee = (
            Fraction(request.quote_notional)
            * (half + execution + Fraction(request.latency_drift_bps))
            * multiple
            / BPS
        )
        fee = Fraction(request.quote_notional) * Fraction(request.fee_rate)
        funding = Fraction(request.funding_quote_cost)
        terms = CostBreakdown(
            _display(half * multiple),
            None if slip is None else _display(Fraction(slip) * multiple),
            None if impact is None else _display(Fraction(impact) * multiple),
            _display(Fraction(request.latency_drift_bps) * multiple),
            ExactRatio.of(fee),
            ExactRatio.of(funding),
            ExactRatio.of(nonfee),
            ExactRatio.of(fee + funding + nonfee),
        )
        return CostEstimate(
            "ESTIMATE",
            method,
            profile,
            request.quote_currency,
            data.model_version,
            data.row_ref,
            spec.policy_ref,
            data.source,
            data.liquidity_source,
            tuple(reasons),
            terms,
        )
