"""BT9 CostTable builder: point-in-time CostTableRow from supplied recorder/archive samples.

P12 PLAN 4.2 (labdata/cost_table.py), 4.4 and BT9. One row per (instrument epoch, fifteen-minute
UTC bucket of the day). Spread p50/p90 come from bookTicker spread samples and depth p50/p10 from
cumulative quote notional on ONE fixed touch-relative band grid (5/10/25/50/100/200 bps per side),
all through the existing lab_stats.empirical_quantile rule. A sample is used only when it was
available at or before as_of (never a future row); measurement_end <= as_of <= available.

Source rank (CostSource declaration order): RECORDED_BOOK, ARCHIVE_DEPTH, ARCHIVE_TICKER,
TERCILE_PRIOR. Only RECORDED_BOOK (the product's own hub streams) is MARKET_VIEW; archive history
and the cross-sectional tercile prior are LIQUIDITY_PROXY, the prior labelled ESTIMATE. A missing
component stays None/empty: never a zero fill. Effective-spread estimators (aggTrades
buyer-minus-seller prints; Corwin-Schultz 2012 and Abdi-Ranaldo 2017 from bars) are reported
beside the row and never enter it: the bar estimators are cross-checks only. ln/sqrt/exp are
Decimal operations under the explicit LEARN_CTX, never float or math.

Supplied DATA only: no file, network, SQL, clock or Store (lab_cost_table rows are elsewhere).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import (
    Context,
    Decimal,
    DivisionByZero,
    FloatOperation,
    Inexact,
    InvalidOperation,
    Overflow,
    localcontext,
)
from enum import StrEnum
from itertools import pairwise
from typing import Annotated, Final, Self

from pydantic import Field, StrictBool, StrictInt, model_validator

from trader_domain.cost_model import (
    BPS,
    BUCKET_NS,
    BUCKETS_PER_DAY,
    DAY_NS,
    CostSource,
    CostTableRow,
    DepthPoint,
    Epoch,
)
from trader_domain.exchange_models import Asset
from trader_domain.lab_stats import MAX_SERIES, empirical_quantile
from trader_domain.lab_vocab import LabLabel, LabModel, Nanoseconds, Ref
from trader_domain.learn_records import LearningRawDecimal
from trader_domain.learn_stats import LEARN_CTX, native_decimal
from trader_domain.order_book import BookSide
from trader_domain.risk_inputs import LiquiditySource

D = Decimal
BAND_EDGES_BPS: Final = tuple(D(edge) for edge in (5, 10, 25, 50, 100, 200))
"""The fixed touch-relative depth grid of the BT4 recorder band summaries, both sides."""
SOURCE_RANK: Final = (
    CostSource.RECORDED_BOOK,
    CostSource.ARCHIVE_DEPTH,
    CostSource.ARCHIVE_TICKER,
    CostSource.TERCILE_PRIOR,
)
P10: Final = D("0.1")
P50: Final = D("0.5")
P90: Final = D("0.9")
TERCILES: Final = 3
MAX_OBSERVATIONS: Final = 1_000_000
MAX_LEVELS: Final = 5_000
_EXACT: Final = Context(
    prec=96, traps=[Inexact, InvalidOperation, DivisionByZero, Overflow, FloatOperation]
)
"""Notional sums and band comparisons are exact or refused, never silently rounded."""

Price = Annotated[LearningRawDecimal, Field(gt=0)]
Nonnegative = Annotated[LearningRawDecimal, Field(ge=0)]
SpreadBps = Annotated[LearningRawDecimal, Field(ge=0, lt=2 * BPS)]


class ObservationOrigin(StrEnum):
    RECORDER = "RECORDER"
    """The product tape recorder: `!bookTicker` and the REST depth rotation band summaries."""
    ARCHIVE = "ARCHIVE"
    """The public historical archive: bookTicker and bookDepth files."""


class Tercile(StrEnum):
    LOW = "LOW"
    MID = "MID"
    HIGH = "HIGH"


class _Timed(LabModel):
    epoch_id: Ref
    timestamp_ns: Nanoseconds
    available_ns: Nanoseconds

    @model_validator(mode="after")
    def _chronology(self) -> Self:
        if self.available_ns < self.timestamp_ns:
            raise ValueError("an observation is never available before it was measured")
        return self


class TickerSample(_Timed):
    """One best bid/ask observation."""

    origin: ObservationOrigin
    bid_price: Price
    ask_price: Price

    @model_validator(mode="after")
    def _uncrossed(self) -> Self:
        if self.bid_price > self.ask_price:
            raise ValueError("a crossed best bid/ask is not a spread observation")
        return self

    def spread_bps(self) -> Decimal:
        """Quoted spread relative to the mid: 2 (ask - bid) / (ask + bid) x 10000."""
        with localcontext(LEARN_CTX):
            return 2 * (self.ask_price - self.bid_price) * BPS / (self.ask_price + self.bid_price)


def _cumulative(values: tuple[Decimal, ...]) -> None:
    if len(values) != len(BAND_EDGES_BPS):
        raise ValueError("depth bands cover exactly the fixed grid")
    if any(left > right for left, right in pairwise(values)):
        raise ValueError("cumulative band notional never decreases outward")


class DepthBandSample(_Timed):
    """Cumulative quote notional within each BAND_EDGES_BPS edge of the touch, per side."""

    origin: ObservationOrigin
    bid_quote: tuple[Nonnegative, ...]
    ask_quote: tuple[Nonnegative, ...]

    @model_validator(mode="after")
    def _grid(self) -> Self:
        _cumulative(self.bid_quote)
        _cumulative(self.ask_quote)
        return self


class AggTradePrint(_Timed):
    price: Price
    quantity: Price
    buyer_is_maker: StrictBool
    """True means the aggressor sold (seller-initiated print)."""


class Bar(LabModel):
    epoch_id: Ref
    open_ns: Nanoseconds
    close_ns: Nanoseconds
    available_ns: Nanoseconds
    high: Price
    low: Price
    close: Price

    @model_validator(mode="after")
    def _bar(self) -> Self:
        if not self.open_ns < self.close_ns <= self.available_ns:
            raise ValueError("a bar closes after it opens and is available after it closes")
        if not self.low <= self.close <= self.high:
            raise ValueError("a bar close lies inside its low/high range")
        return self


class CrossSectionSample(_Timed):
    """One instrument's 24h quote volume and quoted spread in a cross-sectional snapshot."""

    quote_volume: Price
    spread_bps: SpreadBps


class TercilePrior(LabModel):
    prior_ref: Ref
    tercile: Tercile
    sample_count: Annotated[StrictInt, Field(ge=1, le=MAX_SERIES)]
    measurement_end_ns: Nanoseconds
    available_ns: Nanoseconds
    spread_p50_bps: SpreadBps
    spread_p90_bps: SpreadBps

    @model_validator(mode="after")
    def _prior(self) -> Self:
        if self.measurement_end_ns > self.available_ns:
            raise ValueError("a prior is available only after its measurement")
        if self.spread_p50_bps > self.spread_p90_bps:
            raise ValueError("prior spread quantiles cannot reverse BASE and STRESS")
        return self


class CostRowSpec(LabModel):
    model_version: Ref
    row_ref: Ref
    epoch: Epoch
    quote_currency: Asset
    bucket_utc: Annotated[int, Field(strict=True, ge=0, lt=BUCKETS_PER_DAY)]
    as_of_ns: Nanoseconds
    available_ns: Nanoseconds
    window_ns: Annotated[Nanoseconds, Field(gt=0)]
    min_samples: Annotated[StrictInt, Field(ge=1, le=MAX_SERIES)]

    @model_validator(mode="after")
    def _point_in_time(self) -> Self:
        if self.as_of_ns > self.available_ns:
            raise ValueError("a row is available only at or after its as_of")
        return self


@dataclass(frozen=True, slots=True)
class CostTableBuild:
    row: CostTableRow
    labels: tuple[LabLabel, ...]
    spread_samples: int
    depth_samples: int


@dataclass(frozen=True, slots=True)
class TercileTable:
    priors: tuple[TercilePrior, ...]
    """LOW, MID, HIGH in that order."""
    membership: tuple[tuple[str, Tercile], ...]
    """(epoch_id, tercile), lexically ordered by epoch_id."""

    def prior_for(self, epoch_id: str) -> TercilePrior | None:
        for member, tercile in self.membership:
            if member == epoch_id:
                return self.priors[tuple(Tercile).index(tercile)]
        return None


@dataclass(frozen=True, slots=True)
class EffectiveSpreadEstimates:
    aggtrade_bps: Decimal | None
    aggtrade_prints: int
    corwin_schultz_bps: Decimal | None
    """Cross-check only; never a row input."""
    abdi_ranaldo_bps: Decimal | None
    """Cross-check only; never a row input."""
    bar_pairs: int
    labels: tuple[LabLabel, ...]


def _bounded[T: LabModel](values: Sequence[T], kind: type[T]) -> tuple[T, ...]:
    if not isinstance(values, tuple) or len(values) > MAX_OBSERVATIONS:
        raise ValueError("observations are an explicit bounded immutable tuple")
    if any(type(value) is not kind for value in values):
        raise TypeError(f"observations are typed {kind.__name__} records")
    return tuple(kind.model_validate(value) for value in values)


def _bucket(timestamp_ns: int) -> int:
    return (timestamp_ns % DAY_NS) // BUCKET_NS


def _selected(spec: CostRowSpec, item: _Timed) -> bool:
    """True for a past, in-window, same-bucket sample of the exact epoch."""
    if item.epoch_id != spec.epoch.epoch_id:
        raise ValueError("cost samples belong to the exact instrument epoch")
    if item.available_ns > spec.as_of_ns:
        return False
    if not spec.epoch.listed_at(item.timestamp_ns):
        raise ValueError("a cost sample lies inside its instrument epoch's listed interval")
    return (
        item.timestamp_ns > spec.as_of_ns - spec.window_ns
        and _bucket(item.timestamp_ns) == spec.bucket_utc
    )


def _quantile(values: tuple[Decimal, ...], probability: Decimal) -> Decimal:
    result = empirical_quantile(values, probability)
    if result is None:
        raise ValueError("a quantile needs at least one sample")
    return result


def _curve(rows: tuple[tuple[Decimal, ...], ...], probability: Decimal) -> tuple[DepthPoint, ...]:
    return tuple(
        DepthPoint(
            edge_bps=edge, cumulative_quote=_quantile(tuple(r[i] for r in rows), probability)
        )
        for i, edge in enumerate(BAND_EDGES_BPS)
    )


def _by_origin[T: (TickerSample, DepthBandSample)](
    spec: CostRowSpec, items: tuple[T, ...], origin: ObservationOrigin
) -> tuple[T, ...]:
    chosen = tuple(x for x in items if _selected(spec, x) and x.origin is origin)
    if len(chosen) > MAX_SERIES:
        raise ValueError("one bucket exceeds the quantile sample bound")
    return chosen if len(chosen) >= spec.min_samples else ()


def _measured_row(
    spec: CostRowSpec,
    source: CostSource,
    tickers: tuple[TickerSample, ...],
    depths: tuple[DepthBandSample, ...],
) -> CostTableBuild:
    spreads = tuple(x.spread_bps() for x in tickers)
    bids = tuple(x.bid_quote for x in depths)
    asks = tuple(x.ask_quote for x in depths)
    proxy = source is not CostSource.RECORDED_BOOK
    row = CostTableRow(
        model_version=spec.model_version,
        row_ref=spec.row_ref,
        epoch=spec.epoch,
        quote_currency=spec.quote_currency,
        bucket_utc=spec.bucket_utc,
        measurement_end_ns=max(x.timestamp_ns for x in (*tickers, *depths)),
        as_of_ns=spec.as_of_ns,
        available_ns=spec.available_ns,
        source=source,
        liquidity_source=LiquiditySource.LIQUIDITY_PROXY if proxy else LiquiditySource.MARKET_VIEW,
        spread_p50_bps=_quantile(spreads, P50) if spreads else None,
        spread_p90_bps=_quantile(spreads, P90) if spreads else None,
        bid_p50=_curve(bids, P50) if depths else (),
        ask_p50=_curve(asks, P50) if depths else (),
        bid_p10=_curve(bids, P10) if depths else (),
        ask_p10=_curve(asks, P10) if depths else (),
    )
    labels = (LabLabel.LIQUIDITY_PROXY,) if proxy else ()
    return CostTableBuild(row, labels, len(tickers), len(depths))


def _prior_row(spec: CostRowSpec, prior: TercilePrior) -> CostTableBuild:
    data = TercilePrior.model_validate(prior)
    if data.available_ns > spec.as_of_ns:
        raise ValueError("a tercile prior from after as_of cannot be fitted to it")
    row = CostTableRow(
        model_version=spec.model_version,
        row_ref=spec.row_ref,
        epoch=spec.epoch,
        quote_currency=spec.quote_currency,
        bucket_utc=spec.bucket_utc,
        measurement_end_ns=data.measurement_end_ns,
        as_of_ns=spec.as_of_ns,
        available_ns=spec.available_ns,
        source=CostSource.TERCILE_PRIOR,
        liquidity_source=LiquiditySource.LIQUIDITY_PROXY,
        spread_p50_bps=data.spread_p50_bps,
        spread_p90_bps=data.spread_p90_bps,
        bid_p50=(),
        ask_p50=(),
        bid_p10=(),
        ask_p10=(),
    )
    return CostTableBuild(row, (LabLabel.ESTIMATE, LabLabel.LIQUIDITY_PROXY), 0, 0)


def build_cost_row(
    spec: CostRowSpec,
    *,
    tickers: tuple[TickerSample, ...],
    depths: tuple[DepthBandSample, ...],
    prior: TercilePrior | None,
) -> CostTableBuild | None:
    """Best-ranked source with at least min_samples; None when nothing is known (never zero)."""
    plan = CostRowSpec.model_validate(spec)
    ticker_rows = _bounded(tickers, TickerSample)
    depth_rows = _bounded(depths, DepthBandSample)
    recorded = (
        _by_origin(plan, ticker_rows, ObservationOrigin.RECORDER),
        _by_origin(plan, depth_rows, ObservationOrigin.RECORDER),
    )
    archived = (
        _by_origin(plan, ticker_rows, ObservationOrigin.ARCHIVE),
        _by_origin(plan, depth_rows, ObservationOrigin.ARCHIVE),
    )
    if recorded[0] or recorded[1]:
        return _measured_row(plan, CostSource.RECORDED_BOOK, *recorded)
    if archived[1]:
        return _measured_row(plan, CostSource.ARCHIVE_DEPTH, *archived)
    if archived[0]:
        return _measured_row(plan, CostSource.ARCHIVE_TICKER, archived[0], ())
    if prior is not None:
        if type(prior) is not TercilePrior:
            raise TypeError("the tercile prior is the typed TercilePrior")
        return _prior_row(plan, prior)
    return None


def depth_bands_from_levels(
    levels: tuple[tuple[Decimal, Decimal], ...], *, side: BookSide
) -> tuple[Decimal, ...]:
    """Cumulative quote notional within each grid edge of the touch, from one book side.

    Levels run from the touch outward (asks ascending, bids descending). Liquidity beyond the
    deepest supplied level is unknown and never extrapolated: the band totals are lower bounds.
    """
    if type(levels) is not tuple or not levels or len(levels) > MAX_LEVELS:
        raise ValueError("book levels are a nonempty bounded immutable tuple")
    rows = tuple((native_decimal(p), native_decimal(q)) for p, q in levels)
    if any(p <= 0 or q <= 0 for p, q in rows):
        raise ValueError("book levels have positive price and quantity")
    sign = 1 if side is BookSide.ASK else -1
    if any(sign * (right[0] - left[0]) <= 0 for left, right in pairwise(rows)):
        raise ValueError("book levels run strictly outward from the touch")
    touch = rows[0][0]
    with localcontext(_EXACT):
        result = []
        for edge in BAND_EDGES_BPS:
            limit = touch * (BPS + sign * edge)
            result.append(sum((p * q for p, q in rows if sign * (p * BPS - limit) <= 0), D(0)))
        return tuple(result)


def build_tercile_priors(
    samples: tuple[CrossSectionSample, ...], *, prior_ref: str, as_of_ns: int
) -> TercileTable:
    """Liquidity terciles by 24h quote volume (LOW n//3, MID to 2n//3, HIGH the rest)."""
    rows = tuple(x for x in _bounded(samples, CrossSectionSample) if x.available_ns <= as_of_ns)
    if len({x.epoch_id for x in rows}) != len(rows):
        raise ValueError("one cross-sectional sample per instrument epoch")
    if len(rows) < TERCILES:
        raise ValueError("terciles need at least three available instruments")
    ordered = sorted(rows, key=lambda x: (x.quote_volume, x.epoch_id))
    n = len(ordered)
    groups = (ordered[: n // 3], ordered[n // 3 : 2 * n // 3], ordered[2 * n // 3 :])
    priors: list[TercilePrior] = []
    membership: list[tuple[str, Tercile]] = []
    for tercile, group in zip(Tercile, groups, strict=True):
        if len(group) > MAX_SERIES:
            raise ValueError("one tercile exceeds the quantile sample bound")
        spreads = tuple(x.spread_bps for x in group)
        priors.append(
            TercilePrior(
                prior_ref=prior_ref,
                tercile=tercile,
                sample_count=len(group),
                measurement_end_ns=max(x.timestamp_ns for x in group),
                available_ns=max(x.available_ns for x in group),
                spread_p50_bps=_quantile(spreads, P50),
                spread_p90_bps=_quantile(spreads, P90),
            )
        )
        membership.extend((x.epoch_id, tercile) for x in group)
    return TercileTable(tuple(priors), tuple(sorted(membership)))


def _aggtrade_bps(prints: tuple[AggTradePrint, ...]) -> Decimal | None:
    buys = tuple(x for x in prints if not x.buyer_is_maker)
    sells = tuple(x for x in prints if x.buyer_is_maker)
    if not buys or not sells:
        return None
    with localcontext(LEARN_CTX):
        vwap_buy = sum((x.price * x.quantity for x in buys), D(0)) / sum(
            (x.quantity for x in buys), D(0)
        )
        vwap_sell = sum((x.price * x.quantity for x in sells), D(0)) / sum(
            (x.quantity for x in sells), D(0)
        )
        return 2 * (vwap_buy - vwap_sell) * BPS / (vwap_buy + vwap_sell)


def _corwin_schultz(pairs: tuple[tuple[Bar, Bar], ...]) -> Decimal:
    with localcontext(LEARN_CTX):
        root2 = D(2).sqrt()
        k = 3 - 2 * root2
        total = D(0)
        for a, b in pairs:
            beta = (a.high / a.low).ln() ** 2 + (b.high / b.low).ln() ** 2
            gamma = (max(a.high, b.high) / min(a.low, b.low)).ln() ** 2
            alpha = ((2 * beta).sqrt() - beta.sqrt()) / k - (gamma / k).sqrt()
            growth = alpha.exp()
            total += max(D(0), 2 * (growth - 1) / (1 + growth))
        return total / len(pairs) * BPS


def _abdi_ranaldo(pairs: tuple[tuple[Bar, Bar], ...]) -> Decimal:
    with localcontext(LEARN_CTX):
        total = D(0)
        for a, b in pairs:
            close = a.close.ln()
            mid_a = (a.high.ln() + a.low.ln()) / 2
            mid_b = (b.high.ln() + b.low.ln()) / 2
            total += 4 * (close - mid_a) * (close - mid_b)
        return max(D(0), total / len(pairs)).sqrt() * BPS


def effective_spreads(
    spec: CostRowSpec, *, prints: tuple[AggTradePrint, ...], bars: tuple[Bar, ...]
) -> EffectiveSpreadEstimates:
    """Effective-spread estimates for the same epoch, bucket, window and as_of as the row."""
    plan = CostRowSpec.model_validate(spec)
    trades = tuple(x for x in _bounded(prints, AggTradePrint) if _selected(plan, x))
    kept = []
    for bar in _bounded(bars, Bar):
        if bar.epoch_id != plan.epoch.epoch_id:
            raise ValueError("bars belong to the exact instrument epoch")
        if (
            bar.available_ns <= plan.as_of_ns
            and bar.open_ns > plan.as_of_ns - plan.window_ns
            and _bucket(bar.open_ns) == plan.bucket_utc
        ):
            kept.append(bar)
    ordered = sorted(kept, key=lambda x: x.open_ns)
    pairs = tuple((a, b) for a, b in pairwise(ordered) if a.close_ns == b.open_ns)
    return EffectiveSpreadEstimates(
        aggtrade_bps=_aggtrade_bps(trades),
        aggtrade_prints=len(trades),
        corwin_schultz_bps=_corwin_schultz(pairs) if pairs else None,
        abdi_ranaldo_bps=_abdi_ranaldo(pairs) if pairs else None,
        bar_pairs=len(pairs),
        labels=(LabLabel.ESTIMATE,),
    )
