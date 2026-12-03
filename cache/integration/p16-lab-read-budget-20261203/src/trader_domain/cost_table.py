"""BT9 CostTable builder: point-in-time CostTableRow from supplied recorder/archive samples (L0).

Home: moved from trader.labdata.cost_table (r2c, 38a9fcdf0) to this pure L0 module on 2026-11-12.
Measured cause: inside trader.labdata the builder broke AR-P-12-LABDATA (pyproject.toml: urllib
forbidden, allow_indirect_imports false) through the chain trader_domain.cost_model (line 31)
-> learn_records (line 27) -> brain_outputs (line 84) -> brain_wire (line 62 takes urlsplit
from urllib.parse). The r2c review measured it with lint-imports, and a static AST import
closure of lane 28df70481 shows the same chain. The builder takes supplied DATA only, so L0 is
its home (AR-D-01: trader_domain imports no other project package). The labdata shell that reads
recorder and archive files and writes lab_cost_table rows is separate and stays BLOCKED (BT4,
store, keys).

P12 PLAN 4.2 (cost_table), 4.4 and BT9. One row per (instrument epoch, fifteen-minute UTC bucket
of the day). Spread p50/p90 come from bookTicker spread samples and depth p50/p10 from cumulative
quote notional on ONE fixed touch-relative band grid (5/10/25/50/100/200 bps per side), all
through the existing lab_stats.empirical_quantile rule. A sample counts only when it is of the
exact epoch, available at or before as_of (never a future row), inside the window and inside the
bucket; such a selected sample outside the epoch's listed interval is refused. A sample outside
the window or the bucket is ignored even when it also lies outside the epoch.

Source rank (CostSource declaration order): RECORDED_BOOK, ARCHIVE_DEPTH, ARCHIVE_TICKER,
TERCILE_PRIOR. A row has exactly one origin: the recorder, the archive (the ARCHIVE_DEPTH tier
pairs archive bookDepth with archive bookTicker spreads, the ARCHIVE_TICKER tier has spreads only)
or the epoch's own tercile prior; origins are never mixed into one row, because CostTableRow has
one source field. A component (spread or depth) the row's source lacks while a lower-ranked source
has it is reported beside the row (CostTableBuild.withheld_spread/withheld_depth), each piece with
its own source, never merged and never silently dropped. Only RECORDED_BOOK (the product's own hub
streams) is MARKET_VIEW; archive history and the cross-sectional tercile prior are
LIQUIDITY_PROXY, the prior labelled ESTIMATE. A missing component stays None/empty: never a zero
fill. A tercile prior is used only when the TercileTable names it as the epoch's own and only when
the WHOLE table is point-in-time: which tercile an epoch lands in, and which instruments form its
group, depends on every cross-section row behind the n//3 cut points, so the table's latest prior
availability (TercileTable.available_ns) must lie at or before as_of, not only the epoch's own
prior's (review r4a: a later table could reclassify an epoch into an older group and understate
its cost from rows that became available after as_of).

Effective-spread estimators (aggTrades buyer-minus-seller prints; Corwin-Schultz 2012 and
Abdi-Ranaldo 2017 from bars) are reported beside the row and never enter it: the bar estimators
are cross-checks only. ln/sqrt/exp are Decimal operations under the explicit LEARN_CTX, never
float or math. Input records refuse bad DATA at construction (pydantic); every refusal of a
builder function is its one typed CostTableError with a CostTableRefusal reason.

Supplied DATA only: no file, network, SQL, clock, entropy or Store.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import (
    Context,
    Decimal,
    DecimalException,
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

from pydantic import Field, StrictBool, StrictInt, ValidationError, model_validator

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
PAIR: Final = 2
MAX_OBSERVATIONS: Final = 1_000_000
MAX_LEVELS: Final = 5_000
_EXACT: Final = Context(
    prec=96, traps=[Inexact, InvalidOperation, DivisionByZero, Overflow, FloatOperation]
)
"""Notional sums and band comparisons are exact or refused, never silently rounded."""

Price = Annotated[LearningRawDecimal, Field(gt=0)]
Nonnegative = Annotated[LearningRawDecimal, Field(ge=0)]
SpreadBps = Annotated[LearningRawDecimal, Field(ge=0, lt=2 * BPS)]


class CostTableRefusal(StrEnum):
    """Why a builder function refused; every refusal carries exactly one."""

    INPUT_TYPE = "INPUT_TYPE"
    """An input is not the exact typed record, tuple, number or enum the function takes."""
    INPUT_INVALID = "INPUT_INVALID"
    """A typed input record fails its own model validation when the builder revalidates it."""
    INPUT_BOUND = "INPUT_BOUND"
    """An input sequence or a quantile series exceeds its allocation bound."""
    FOREIGN_EPOCH = "FOREIGN_EPOCH"
    """A sample names another instrument epoch than the row's."""
    OUTSIDE_EPOCH = "OUTSIDE_EPOCH"
    """An available, in-window, in-bucket sample lies outside its epoch's listed interval."""
    PRIOR_NOT_EPOCH_OWN = "PRIOR_NOT_EPOCH_OWN"
    """A tercile prior that the supplied TercileTable does not name as the epoch's own."""
    PRIOR_FUTURE = "PRIOR_FUTURE"
    """A tercile table any of whose priors (so any row behind its cut points) is after as_of."""
    TERCILES_INVALID = "TERCILES_INVALID"
    """A TercileTable whose priors or membership break its LOW/MID/HIGH lookup contract."""
    CROSS_SECTION_INVALID = "CROSS_SECTION_INVALID"
    """A cross-section with a repeated epoch or fewer than three available instruments."""
    LEVELS_INVALID = "LEVELS_INVALID"
    """Book levels that are empty, not finite, not positive or not strictly outward."""
    ARITHMETIC = "ARITHMETIC"
    """An exact or LEARN_CTX Decimal operation signalled (inexact, overflow, invalid)."""
    ROW_INVALID = "ROW_INVALID"
    """A built record fails its own validator; unreachable for validated inputs, never repaired."""


class CostTableError(ValueError):
    """The builder's one typed refusal: nothing is built and no partial result is returned."""

    def __init__(self, reason: CostTableRefusal, detail: str) -> None:
        super().__init__(f"{reason.value}: {detail}")
        self.reason = reason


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
class SpreadEvidence:
    """Spread p50/p90 of ONE source; beside a row it is reported, never merged."""

    source: CostSource
    liquidity_source: LiquiditySource
    labels: tuple[LabLabel, ...]
    samples: int
    """Spread observations of this epoch; for TERCILE_PRIOR the instruments of its tercile."""
    measurement_end_ns: int
    spread_p50_bps: Decimal
    spread_p90_bps: Decimal


@dataclass(frozen=True, slots=True)
class DepthEvidence:
    """Depth p50/p10 curves of ONE source on the fixed grid; beside a row, never merged."""

    source: CostSource
    liquidity_source: LiquiditySource
    labels: tuple[LabLabel, ...]
    samples: int
    measurement_end_ns: int
    bid_p50: tuple[DepthPoint, ...]
    ask_p50: tuple[DepthPoint, ...]
    bid_p10: tuple[DepthPoint, ...]
    ask_p10: tuple[DepthPoint, ...]


@dataclass(frozen=True, slots=True)
class CostTableBuild:
    row: CostTableRow
    labels: tuple[LabLabel, ...]
    spread_samples: int
    depth_samples: int
    withheld_spread: tuple[SpreadEvidence, ...]
    """When the row has no spread: every lower-ranked source that has one, in SOURCE_RANK order."""
    withheld_depth: tuple[DepthEvidence, ...]
    """When the row has no depth: every lower-ranked source that has it, in SOURCE_RANK order."""


def _checked[T: LabModel](kind: type[T], value: object) -> T:
    if type(value) is not kind:
        raise CostTableError(CostTableRefusal.INPUT_TYPE, f"expected the typed {kind.__name__}")
    try:
        data = kind.model_validate(value)
    except ValidationError as error:
        raise CostTableError(
            CostTableRefusal.INPUT_INVALID, f"{kind.__name__} fails its own validation"
        ) from error
    return data


def _bounded[T: LabModel](values: Sequence[object], kind: type[T]) -> tuple[T, ...]:
    if type(values) is not tuple:
        raise CostTableError(
            CostTableRefusal.INPUT_TYPE, "observations are an explicit immutable tuple"
        )
    if len(values) > MAX_OBSERVATIONS:
        raise CostTableError(CostTableRefusal.INPUT_BOUND, "too many observations")
    return tuple(_checked(kind, value) for value in values)


def _membership_ids(membership: object) -> tuple[str, ...]:
    if not isinstance(membership, tuple) or type(membership) is not tuple:
        raise CostTableError(
            CostTableRefusal.TERCILES_INVALID,
            "membership is an immutable (epoch_id, tercile) tuple",
        )
    if len(membership) > MAX_OBSERVATIONS:
        raise CostTableError(CostTableRefusal.INPUT_BOUND, "too many tercile members")
    ids: list[str] = []
    for entry in membership:
        if (
            not isinstance(entry, tuple)
            or type(entry) is not tuple
            or len(entry) != PAIR
            or type(entry[0]) is not str
            or type(entry[1]) is not Tercile
        ):
            raise CostTableError(
                CostTableRefusal.TERCILES_INVALID, "a member is one (epoch_id, Tercile) pair"
            )
        ids.append(entry[0])
    if any(left >= right for left, right in pairwise(ids)):
        raise CostTableError(
            CostTableRefusal.TERCILES_INVALID, "membership names each epoch once, in lexical order"
        )
    return tuple(ids)


@dataclass(frozen=True, slots=True)
class TercileTable:
    priors: tuple[TercilePrior, ...]
    """LOW, MID, HIGH in that order."""
    membership: tuple[tuple[str, Tercile], ...]
    """(epoch_id, tercile), lexically ordered by epoch_id, each epoch once."""

    def __post_init__(self) -> None:
        if type(self.priors) is not tuple or len(self.priors) != TERCILES:
            raise CostTableError(
                CostTableRefusal.TERCILES_INVALID, "a tercile table holds exactly three priors"
            )
        checked = tuple(_checked(TercilePrior, prior) for prior in self.priors)
        if tuple(prior.tercile for prior in checked) != tuple(Tercile):
            raise CostTableError(
                CostTableRefusal.TERCILES_INVALID, "tercile priors are LOW, MID, HIGH in order"
            )
        _membership_ids(self.membership)

    @property
    def available_ns(self) -> int:
        """The latest prior availability: the last cross-section row that shaped the cut points.

        build_tercile_priors sets each prior's available_ns to the latest of its group, and every
        row it kept is in exactly one group, so this maximum bounds every row behind the split.
        """
        return max(prior.available_ns for prior in self.priors)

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


def _bucket(timestamp_ns: int) -> int:
    return (timestamp_ns % DAY_NS) // BUCKET_NS


def _selected_at(spec: CostRowSpec, epoch_id: str, timestamp_ns: int, available_ns: int) -> bool:
    """True for a past, in-window, same-bucket sample of the exact epoch's listed interval.

    A sample that is future, outside the window or outside the bucket is ignored first, even when
    it also lies outside the epoch; only a selected sample outside the epoch is refused.
    """
    if epoch_id != spec.epoch.epoch_id:
        raise CostTableError(
            CostTableRefusal.FOREIGN_EPOCH, "cost samples belong to the exact instrument epoch"
        )
    if (
        available_ns > spec.as_of_ns
        or timestamp_ns <= spec.as_of_ns - spec.window_ns
        or _bucket(timestamp_ns) != spec.bucket_utc
    ):
        return False
    if not spec.epoch.listed_at(timestamp_ns):
        raise CostTableError(
            CostTableRefusal.OUTSIDE_EPOCH,
            "a selected cost sample lies inside its instrument epoch's listed interval",
        )
    return True


def _selected(spec: CostRowSpec, item: _Timed) -> bool:
    return _selected_at(spec, item.epoch_id, item.timestamp_ns, item.available_ns)


def _quantile(values: tuple[Decimal, ...], probability: Decimal) -> Decimal:
    result = empirical_quantile(values, probability)
    if result is None:
        raise CostTableError(CostTableRefusal.ROW_INVALID, "a quantile needs at least one sample")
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
        raise CostTableError(
            CostTableRefusal.INPUT_BOUND, "one bucket exceeds the quantile sample bound"
        )
    return chosen if len(chosen) >= spec.min_samples else ()


def _liquidity(source: CostSource) -> LiquiditySource:
    if source is CostSource.RECORDED_BOOK:
        return LiquiditySource.MARKET_VIEW
    return LiquiditySource.LIQUIDITY_PROXY


def _labels(source: CostSource) -> tuple[LabLabel, ...]:
    if source is CostSource.RECORDED_BOOK:
        return ()
    if source is CostSource.TERCILE_PRIOR:
        return (LabLabel.ESTIMATE, LabLabel.LIQUIDITY_PROXY)
    return (LabLabel.LIQUIDITY_PROXY,)


def _spread_evidence(
    source: CostSource, tickers: tuple[TickerSample, ...]
) -> SpreadEvidence | None:
    if not tickers:
        return None
    spreads = tuple(x.spread_bps() for x in tickers)
    return SpreadEvidence(
        source=source,
        liquidity_source=_liquidity(source),
        labels=_labels(source),
        samples=len(tickers),
        measurement_end_ns=max(x.timestamp_ns for x in tickers),
        spread_p50_bps=_quantile(spreads, P50),
        spread_p90_bps=_quantile(spreads, P90),
    )


def _depth_evidence(
    source: CostSource, depths: tuple[DepthBandSample, ...]
) -> DepthEvidence | None:
    if not depths:
        return None
    bids = tuple(x.bid_quote for x in depths)
    asks = tuple(x.ask_quote for x in depths)
    return DepthEvidence(
        source=source,
        liquidity_source=_liquidity(source),
        labels=_labels(source),
        samples=len(depths),
        measurement_end_ns=max(x.timestamp_ns for x in depths),
        bid_p50=_curve(bids, P50),
        ask_p50=_curve(asks, P50),
        bid_p10=_curve(bids, P10),
        ask_p10=_curve(asks, P10),
    )


def _prior_evidence(prior: TercilePrior | None) -> SpreadEvidence | None:
    if prior is None:
        return None
    return SpreadEvidence(
        source=CostSource.TERCILE_PRIOR,
        liquidity_source=LiquiditySource.LIQUIDITY_PROXY,
        labels=_labels(CostSource.TERCILE_PRIOR),
        samples=prior.sample_count,
        measurement_end_ns=prior.measurement_end_ns,
        spread_p50_bps=prior.spread_p50_bps,
        spread_p90_bps=prior.spread_p90_bps,
    )


def _own_prior(
    spec: CostRowSpec, prior: TercilePrior | None, terciles: TercileTable | None
) -> TercilePrior | None:
    """The prior only when the TercileTable names it as this epoch's own, and only from the past.

    The past check covers the whole table, not the epoch's own prior alone: every cross-section
    row decides the cut points and so the epoch's group. The own prior is one of the table's
    priors, so the table bound also covers it.
    """
    if terciles is not None and type(terciles) is not TercileTable:
        raise CostTableError(CostTableRefusal.INPUT_TYPE, "terciles is the typed TercileTable")
    if prior is None:
        return None
    data = _checked(TercilePrior, prior)
    if terciles is None or terciles.prior_for(spec.epoch.epoch_id) != data:
        raise CostTableError(
            CostTableRefusal.PRIOR_NOT_EPOCH_OWN,
            "a tercile prior is used only when the TercileTable names it as the epoch's own",
        )
    if terciles.available_ns > spec.as_of_ns:
        raise CostTableError(
            CostTableRefusal.PRIOR_FUTURE,
            "a tercile table classified from rows available after as_of cannot be fitted to it",
        )
    return data


def _row_from(
    spec: CostRowSpec,
    source: CostSource,
    spread: SpreadEvidence | None,
    depth: DepthEvidence | None,
) -> CostTableRow:
    return CostTableRow(
        model_version=spec.model_version,
        row_ref=spec.row_ref,
        epoch=spec.epoch,
        quote_currency=spec.quote_currency,
        bucket_utc=spec.bucket_utc,
        measurement_end_ns=max(x.measurement_end_ns for x in (spread, depth) if x is not None),
        as_of_ns=spec.as_of_ns,
        available_ns=spec.available_ns,
        source=source,
        liquidity_source=_liquidity(source),
        spread_p50_bps=None if spread is None else spread.spread_p50_bps,
        spread_p90_bps=None if spread is None else spread.spread_p90_bps,
        bid_p50=() if depth is None else depth.bid_p50,
        ask_p50=() if depth is None else depth.ask_p50,
        bid_p10=() if depth is None else depth.bid_p10,
        ask_p10=() if depth is None else depth.ask_p10,
    )


def _assemble(
    spec: CostRowSpec,
    recorded: tuple[tuple[TickerSample, ...], tuple[DepthBandSample, ...]],
    archived: tuple[tuple[TickerSample, ...], tuple[DepthBandSample, ...]],
    prior: TercilePrior | None,
) -> CostTableBuild | None:
    rec_spread = _spread_evidence(CostSource.RECORDED_BOOK, recorded[0])
    rec_depth = _depth_evidence(CostSource.RECORDED_BOOK, recorded[1])
    arc_spread = _spread_evidence(CostSource.ARCHIVE_TICKER, archived[0])
    arc_depth = _depth_evidence(CostSource.ARCHIVE_DEPTH, archived[1])
    prior_spread = _prior_evidence(prior)
    spreads = tuple(x for x in (rec_spread, arc_spread, prior_spread) if x is not None)
    depths = tuple(x for x in (rec_depth, arc_depth) if x is not None)
    tiers = (
        (rec_spread is not None or rec_depth is not None, rec_spread, rec_depth),
        (arc_depth is not None, arc_spread, arc_depth),
        (arc_spread is not None, arc_spread, None),
        (prior_spread is not None, prior_spread, None),
    )
    # The first qualifying tier decides the row. Every present evidence of a component the row
    # lacks is lower-ranked by construction (a higher tier with it would have qualified first),
    # so it is all reported beside the row, in SOURCE_RANK order, and none of it enters the row.
    for source, (qualifies, spread, depth) in zip(SOURCE_RANK, tiers, strict=True):
        if qualifies:
            measured = source is not CostSource.TERCILE_PRIOR
            return CostTableBuild(
                row=_row_from(spec, source, spread, depth),
                labels=_labels(source),
                spread_samples=spread.samples if spread is not None and measured else 0,
                depth_samples=0 if depth is None else depth.samples,
                withheld_spread=() if spread is not None else spreads,
                withheld_depth=() if depth is not None else depths,
            )
    return None


def build_cost_row(
    spec: CostRowSpec,
    *,
    tickers: tuple[TickerSample, ...],
    depths: tuple[DepthBandSample, ...],
    prior: TercilePrior | None,
    terciles: TercileTable | None,
) -> CostTableBuild | None:
    """Best-ranked source with at least min_samples; None when nothing is known (never zero).

    `terciles` proves that a supplied `prior` is the epoch's own (TercileTable.prior_for); with
    no prior it is not consulted. A supplied prior is refused when it is not the epoch's own or
    when its table holds any prior from after as_of (TercileTable.available_ns), even when a
    higher-ranked source decides the row.
    """
    plan = _checked(CostRowSpec, spec)
    ticker_rows = _bounded(tickers, TickerSample)
    depth_rows = _bounded(depths, DepthBandSample)
    own = _own_prior(plan, prior, terciles)
    recorded = (
        _by_origin(plan, ticker_rows, ObservationOrigin.RECORDER),
        _by_origin(plan, depth_rows, ObservationOrigin.RECORDER),
    )
    archived = (
        _by_origin(plan, ticker_rows, ObservationOrigin.ARCHIVE),
        _by_origin(plan, depth_rows, ObservationOrigin.ARCHIVE),
    )
    try:
        built = _assemble(plan, recorded, archived, own)
    except DecimalException as error:
        raise CostTableError(CostTableRefusal.ARITHMETIC, "a cost quantile signalled") from error
    except ValidationError as error:
        raise CostTableError(
            CostTableRefusal.ROW_INVALID, "a built cost record is invalid"
        ) from error
    return built


def _book_side(side: object) -> int:
    if not isinstance(side, BookSide):
        raise CostTableError(CostTableRefusal.INPUT_TYPE, "the book side is the typed BookSide")
    return 1 if side is BookSide.ASK else -1


def _native(value: object) -> Decimal:
    if not isinstance(value, Decimal) or type(value) is not Decimal:
        raise CostTableError(
            CostTableRefusal.INPUT_TYPE, "book levels are native Decimal, never float/int/text"
        )
    try:
        number = native_decimal(value)
    except ValueError as error:
        raise CostTableError(CostTableRefusal.LEVELS_INVALID, "book levels are finite") from error
    return number


def _level(level: object) -> tuple[Decimal, Decimal]:
    if not isinstance(level, tuple) or type(level) is not tuple or len(level) != PAIR:
        raise CostTableError(
            CostTableRefusal.INPUT_TYPE, "a book level is one (price, quantity) pair"
        )
    price, quantity = level
    return _native(price), _native(quantity)


def _levels(levels: Sequence[object], sign: int) -> tuple[tuple[Decimal, Decimal], ...]:
    if type(levels) is not tuple:
        raise CostTableError(CostTableRefusal.INPUT_TYPE, "book levels are an immutable tuple")
    if not levels:
        raise CostTableError(CostTableRefusal.LEVELS_INVALID, "book levels are nonempty")
    if len(levels) > MAX_LEVELS:
        raise CostTableError(CostTableRefusal.INPUT_BOUND, "too many book levels")
    rows = tuple(_level(level) for level in levels)
    if any(p <= 0 or q <= 0 for p, q in rows):
        raise CostTableError(
            CostTableRefusal.LEVELS_INVALID, "book levels have positive price and quantity"
        )
    if not all(_outward(left[0], right[0], sign) for left, right in pairwise(rows)):
        raise CostTableError(
            CostTableRefusal.LEVELS_INVALID, "book levels run strictly outward from the touch"
        )
    return rows


def _outward(touchward: Decimal, outer: Decimal, sign: int) -> bool:
    """Pure comparison (no context-dependent arithmetic): asks ascend, bids descend."""
    return outer > touchward if sign > 0 else outer < touchward


def depth_bands_from_levels(
    levels: tuple[tuple[Decimal, Decimal], ...], *, side: BookSide
) -> tuple[Decimal, ...]:
    """Cumulative quote notional within each grid edge of the touch, from one book side.

    Levels run from the touch outward (asks ascending, bids descending). Liquidity beyond the
    deepest supplied level is unknown and never extrapolated: the band totals are lower bounds.
    """
    sign = _book_side(side)
    rows = _levels(levels, sign)
    touch = rows[0][0]
    try:
        with localcontext(_EXACT):
            bands = tuple(
                sum(
                    (p * q for p, q in rows if sign * (p * BPS - touch * (BPS + sign * edge)) <= 0),
                    D(0),
                )
                for edge in BAND_EDGES_BPS
            )
    except DecimalException as error:
        raise CostTableError(
            CostTableRefusal.ARITHMETIC, "band notional is exact or refused"
        ) from error
    return bands


def build_tercile_priors(
    samples: tuple[CrossSectionSample, ...], *, prior_ref: str, as_of_ns: int
) -> TercileTable:
    """Liquidity terciles by 24h quote volume (LOW n//3, MID to 2n//3, HIGH the rest)."""
    if type(as_of_ns) is not int or as_of_ns < 0:
        raise CostTableError(CostTableRefusal.INPUT_TYPE, "as_of is a nonnegative native int")
    rows = tuple(x for x in _bounded(samples, CrossSectionSample) if x.available_ns <= as_of_ns)
    if len({x.epoch_id for x in rows}) != len(rows):
        raise CostTableError(
            CostTableRefusal.CROSS_SECTION_INVALID, "one cross-sectional sample per epoch"
        )
    if len(rows) < TERCILES:
        raise CostTableError(
            CostTableRefusal.CROSS_SECTION_INVALID, "terciles need three available instruments"
        )
    ordered = sorted(rows, key=lambda x: (x.quote_volume, x.epoch_id))
    n = len(ordered)
    groups = (ordered[: n // 3], ordered[n // 3 : 2 * n // 3], ordered[2 * n // 3 :])
    priors: list[TercilePrior] = []
    membership: list[tuple[str, Tercile]] = []
    for tercile, group in zip(Tercile, groups, strict=True):
        if len(group) > MAX_SERIES:
            raise CostTableError(
                CostTableRefusal.INPUT_BOUND, "one tercile exceeds the quantile sample bound"
            )
        priors.append(_tercile_prior(prior_ref, tercile, tuple(group)))
        membership.extend((x.epoch_id, tercile) for x in group)
    return TercileTable(tuple(priors), tuple(sorted(membership)))


def _tercile_prior(
    prior_ref: str, tercile: Tercile, group: tuple[CrossSectionSample, ...]
) -> TercilePrior:
    spreads = tuple(x.spread_bps for x in group)
    try:
        prior = TercilePrior(
            prior_ref=prior_ref,
            tercile=tercile,
            sample_count=len(group),
            measurement_end_ns=max(x.timestamp_ns for x in group),
            available_ns=max(x.available_ns for x in group),
            spread_p50_bps=_quantile(spreads, P50),
            spread_p90_bps=_quantile(spreads, P90),
        )
    except ValidationError as error:
        raise CostTableError(
            CostTableRefusal.INPUT_INVALID, "the prior reference and quantiles form a TercilePrior"
        ) from error
    return prior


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
    plan = _checked(CostRowSpec, spec)
    trades = tuple(x for x in _bounded(prints, AggTradePrint) if _selected(plan, x))
    kept = tuple(
        bar
        for bar in _bounded(bars, Bar)
        if _selected_at(plan, bar.epoch_id, bar.open_ns, bar.available_ns)
    )
    ordered = sorted(kept, key=lambda x: x.open_ns)
    pairs = tuple((a, b) for a, b in pairwise(ordered) if a.close_ns == b.open_ns)
    try:
        aggtrade = _aggtrade_bps(trades)
        corwin = _corwin_schultz(pairs) if pairs else None
        abdi = _abdi_ranaldo(pairs) if pairs else None
    except DecimalException as error:
        raise CostTableError(
            CostTableRefusal.ARITHMETIC, "an effective-spread estimator signalled"
        ) from error
    return EffectiveSpreadEstimates(
        aggtrade_bps=aggtrade,
        aggtrade_prints=len(trades),
        corwin_schultz_bps=corwin,
        abdi_ranaldo_bps=abdi,
        bar_pairs=len(pairs),
        labels=(LabLabel.ESTIMATE,),
    )
