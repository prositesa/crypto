"""BT21a: the pure L0 kernel of the informational readiness page and its fill-realism criteria.

One frozen record of MEASURED facts and one frozen record of thresholds go in; an ordered tuple of
per-item results (PASS, FAIL or UNKNOWN, each with a reason) and one overall verdict come out. The
overall verdict is PASS only when EVERY item is PASS: a fact that was not measured (``None``) makes
its item UNKNOWN and UNKNOWN never passes.

What this page is (P12 PLAN AMENDMENT 1 of 2026-10-15, which overrides Q14 and the BT21
GoLiveReadiness list; readme-answers "Live from the first day, learning as we go"; ROADMAP row
BT-21 "informational, not a lock"):

* It is an informational page: what has been measured so far. It is never a lock and never a
  precondition of ``live.go``. GO LIVE binds only on the ``phase_gate`` rows 1..19 and on the ONE
  audited GO LIVE press of the M§77 page (RULES-PRECEDENCE, M§77 amendment); there is no typed
  phrase. The overall verdict, PASS included, is DATA: the result has no unlock field and no line
  of the M§77 page.
* There is no minimum paper period. AMENDMENT 1 removed ``promo.golive.min_paper_days`` and
  ``promo.golive.recon_clean_days``: no threshold field accepts either, ``paper_days`` is reported
  as measured DATA and never judged, and the reconciliation is judged clean NOW (one instantaneous
  fact, ``ReadinessFacts.recon_clean_now``), never over a run of days.
* The other items and the section 4.4 fill-realism items stay as informational criteria with their
  thresholds. AMENDMENT 1 removed them only as GO LIVE preconditions (with the fill-count floors);
  here they say how far the measurements have come, nothing more.
* It reads no clock. Paper days are computed from the exchange-clock milliseconds of the first and
  the last paper activity only; there is no host-time parameter (M13-08).
* It carries R, basis points, rates and counts only; no USD and no equity-percent field.

Thresholds with a ``promo.golive.*`` or ``promo.paper.slip_ratio_max`` key arrive in
``ReadinessThresholds`` as explicit arguments; this module has no default for them (the keys are
not registered yet: debt of the composition slice). The numbers the plan states without a key
(section 4.4 and BT21) are the named constants below.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final

from trader_domain.fill_calibration import CalibrationLabel

EXCHANGE_DAY_MS: Final = 86_400_000
MAX_EXCHANGE_MS: Final = 10**14
"""Bound of an exchange-clock millisecond value (year 5138). A microsecond or nanosecond reading
of today's time is above it and is refused instead of being read as milliseconds."""
MAX_COUNT: Final = 10**12

# Plan numbers that have no key (BT21 and section 4.4).
DRAWDOWN_FRACTION_OF_LIMIT: Final = Decimal("0.50")
MIN_LIQUIDITY_TERCILES: Final = 2
LIQUIDITY_TERCILES: Final = 3
BUCKET_ERROR_FLOOR_BPS: Final = Decimal(1)
BUCKET_ERROR_COST_FRACTION: Final = Decimal("0.20")
RATE_BAND_FRACTION: Final = Decimal("0.50")
FILL_REALISM_MIN_DAYS: Final = 14
FILL_REALISM_MIN_WEEKENDS: Final = 2

UNCALIBRATED_FILLS_LABEL: Final = "fills not yet calibrated against real orders"

_SATURDAY: Final = 5
_EPOCH_WEEKDAY: Final = 3  # 1970-01-01 was a Thursday (Monday is 0)


class ReadinessStatus(StrEnum):
    """The verdict of one item and of the whole page."""

    PASS = "PASS"  # noqa: S105 - a verdict name, not a credential
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class ReadinessItem(StrEnum):
    """The informational items of the page, in their fixed order (BT21 list, then section 4.4).

    AMENDMENT 1: no item judges a paper period, and the reconciliation item is the instantaneous
    ``RECON_CLEAN_NOW``, not a clean run of days.
    """

    LINEAGE_LIVE_ELIGIBLE = "LINEAGE_LIVE_ELIGIBLE"
    PORTFOLIO_LCB95 = "PORTFOLIO_LCB95"
    MAX_DRAWDOWN = "MAX_DRAWDOWN"
    INCIDENTS = "INCIDENTS"
    RECON_CLEAN_NOW = "RECON_CLEAN_NOW"
    FILL_TAKER_COVERAGE = "FILL_TAKER_COVERAGE"
    FILL_BUCKET_ERROR = "FILL_BUCKET_ERROR"
    FILL_REJECT_PARTIAL_RATES = "FILL_REJECT_PARTIAL_RATES"
    FILL_SLIPPAGE = "FILL_SLIPPAGE"
    FILL_OBSERVATION_DAYS = "FILL_OBSERVATION_DAYS"
    FILL_MAKER_COVERAGE = "FILL_MAKER_COVERAGE"


READINESS_ITEMS: Final = tuple(ReadinessItem)


class ReadinessReason(StrEnum):
    """Why an item has its status."""

    MET = "MET"
    NOT_REQUIRED = "NOT_REQUIRED"
    NOT_MEASURED = "NOT_MEASURED"
    SAMPLE_TOO_SMALL = "SAMPLE_TOO_SMALL"
    NOT_MET = "NOT_MET"


FillCalibrationLabel = CalibrationLabel
"""The calibration state of the fill model (plan section 4.4 resolution): the SAME enum as
``fill_calibration.CalibrationLabel`` (UNCALIBRATED, CALIBRATED_PRELIVE, CALIBRATED_LIVE), not a
copy, so a label the calibration kernel produces is accepted here as it is."""


def _count(value: object, name: str, *, optional: bool = True, limit: int = MAX_COUNT) -> None:
    if value is None and optional:
        return
    if type(value) is not int or not 0 <= value <= limit:
        raise ValueError(f"{name} must be an int from 0 to {limit}")


def _decimal(value: object, name: str, *, minimum: Decimal | None = None) -> None:
    if value is None:
        return
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError(f"{name} must be a finite Decimal")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")


def _rate(value: object, name: str) -> None:
    _decimal(value, name, minimum=Decimal(0))
    if isinstance(value, Decimal) and value > 1:
        raise ValueError(f"{name} must be a rate from 0 to 1")


def _span(first: int | None, last: int | None, name: str) -> None:
    _count(first, f"{name} start", limit=MAX_EXCHANGE_MS)
    _count(last, f"{name} end", limit=MAX_EXCHANGE_MS)
    if first is not None and last is not None and last < first:
        raise ValueError(f"{name} ends before it starts")


def _days(values: object, name: str) -> None:
    if values is None:
        return
    if type(values) is not tuple:
        raise ValueError(f"{name} must be a tuple of exchange day indexes")
    previous = -1
    for day in values:
        _count(day, name, optional=False, limit=MAX_EXCHANGE_MS // EXCHANGE_DAY_MS)
        if day <= previous:
            raise ValueError(f"{name} must be strictly increasing")
        previous = day


def exchange_day_index(exchange_ms: int) -> int:
    """The UTC day number of an exchange-clock millisecond value (day 0 is 1970-01-01)."""
    _count(exchange_ms, "exchange_ms", optional=False, limit=MAX_EXCHANGE_MS)
    return exchange_ms // EXCHANGE_DAY_MS


@dataclass(frozen=True, slots=True)
class ReadinessThresholds:
    """The human-owned thresholds of the informational criteria, each named after its key.

    None has a default here. AMENDMENT 1 removed ``promo.golive.min_paper_days`` and
    ``promo.golive.recon_clean_days``: no field accepts them. The fill-count floors below stay as
    thresholds of this informational page only; AMENDMENT 1 removed them as GO LIVE preconditions.
    """

    min_fills_per_bucket: int
    """``promo.golive.min_fills_per_bucket`` (200): a bucket with fewer fills is not judged."""
    min_taker_fills: int
    """``promo.golive.min_taker_fills`` (200)."""
    min_symbols: int
    """``promo.golive.min_symbols`` (20)."""
    min_stress_days: int
    """``promo.golive.min_stress_days`` (1)."""
    min_maker_orders: int
    """``promo.golive.min_maker_orders`` (50)."""
    slip_ratio_max: Decimal
    """``promo.paper.slip_ratio_max`` (1.5)."""

    def __post_init__(self) -> None:
        for name in (
            "min_fills_per_bucket", "min_taker_fills", "min_symbols", "min_stress_days",
            "min_maker_orders",
        ):  # fmt: skip
            _count(getattr(self, name), name, optional=False)
        if self.slip_ratio_max is None:
            raise ValueError("slip_ratio_max is required")
        _decimal(self.slip_ratio_max, "slip_ratio_max")
        if self.slip_ratio_max <= 0:
            raise ValueError("slip_ratio_max must be positive")


@dataclass(frozen=True, slots=True)
class FillBucket:
    """One liquidity bucket of paper taker fills, in basis points."""

    bucket_id: str
    fills: int
    median_model_minus_reference_bps: Decimal
    """The median over the bucket of (modelled fill cost - reference book walk)."""
    modelled_cost_bps: Decimal

    def __post_init__(self) -> None:
        if type(self.bucket_id) is not str or not self.bucket_id:
            raise ValueError("bucket_id must be a non-empty str")
        _count(self.fills, "fills", optional=False)
        for name in ("median_model_minus_reference_bps", "modelled_cost_bps"):
            if getattr(self, name) is None:
                raise ValueError(f"{name} is required")
        _decimal(self.median_model_minus_reference_bps, "median_model_minus_reference_bps")
        _decimal(self.modelled_cost_bps, "modelled_cost_bps", minimum=Decimal(0))


@dataclass(frozen=True, slots=True)
class ReadinessFacts:
    """The measured facts. ``None`` means "not measured" and makes the item UNKNOWN.

    Every time is an exchange-clock value: milliseconds, or a UTC day index made by
    ``exchange_day_index``. There is no field for the current time.
    """

    fill_calibration: CalibrationLabel
    live_eligible_lineages: int | None
    first_paper_activity_exchange_ms: int | None
    """Reported DATA only (``ReadinessVerdict.paper_days``); no item judges the paper period."""
    last_paper_activity_exchange_ms: int | None
    portfolio_lcb95_r: Decimal | None
    """The 95% lower confidence bound of the portfolio expectancy in R, at calibrated costs."""
    max_drawdown_r: Decimal | None
    """The largest paper drawdown in R, as a non-negative size."""
    drawdown_limit_r: Decimal | None
    """The drawdown limit in R (positive)."""
    unresolved_protection_incidents: int | None
    unresolved_liquidation_incidents: int | None
    recon_clean_now: bool | None
    """Whether the reconciliation is clean NOW: one instantaneous fact supplied by the caller
    (AMENDMENT 1), never a run of clean days. ``None`` when it was not measured."""
    taker_fills: int | None
    taker_symbols: int | None
    taker_liquidity_terciles: int | None
    fill_buckets: tuple[FillBucket, ...] | None
    reject_rate_paper: Decimal | None
    reject_rate_backtest: Decimal | None
    partial_rate_paper: Decimal | None
    partial_rate_backtest: Decimal | None
    paper_slippage_bps: Decimal | None
    model_slippage_bps: Decimal | None
    activity_day_indexes: tuple[int, ...] | None
    """The exchange UTC days that had paper activity, strictly increasing."""
    stress_day_indexes: tuple[int, ...] | None
    """The days of ``activity_day_indexes`` classified as stress days."""
    has_maker_strategy: bool | None
    maker_orders_with_base_and_stress: int | None
    """Paper maker orders that carry both a BASE and a STRESS prediction."""

    def __post_init__(self) -> None:
        if type(self.fill_calibration) is not CalibrationLabel:
            raise ValueError("fill_calibration must be a FillCalibrationLabel")
        for name in (
            "live_eligible_lineages", "unresolved_protection_incidents",
            "unresolved_liquidation_incidents", "taker_fills", "taker_symbols",
            "maker_orders_with_base_and_stress",
        ):  # fmt: skip
            _count(getattr(self, name), name)
        _count(self.taker_liquidity_terciles, "taker_liquidity_terciles", limit=LIQUIDITY_TERCILES)
        _span(
            self.first_paper_activity_exchange_ms,
            self.last_paper_activity_exchange_ms,
            "paper activity",
        )
        if self.recon_clean_now is not None and type(self.recon_clean_now) is not bool:
            raise ValueError("recon_clean_now must be a bool")
        _decimal(self.portfolio_lcb95_r, "portfolio_lcb95_r")
        _decimal(self.max_drawdown_r, "max_drawdown_r", minimum=Decimal(0))
        _decimal(self.drawdown_limit_r, "drawdown_limit_r")
        if self.drawdown_limit_r is not None and self.drawdown_limit_r <= 0:
            raise ValueError("drawdown_limit_r must be positive")
        for name in (
            "reject_rate_paper", "reject_rate_backtest", "partial_rate_paper",
            "partial_rate_backtest",
        ):  # fmt: skip
            _rate(getattr(self, name), name)
        _decimal(self.paper_slippage_bps, "paper_slippage_bps")
        _decimal(self.model_slippage_bps, "model_slippage_bps", minimum=Decimal(0))
        self._check_buckets()
        _days(self.activity_day_indexes, "activity_day_indexes")
        _days(self.stress_day_indexes, "stress_day_indexes")
        if self.stress_day_indexes and not set(self.stress_day_indexes) <= set(
            self.activity_day_indexes or ()
        ):
            raise ValueError("stress_day_indexes must be days with paper activity")
        if self.has_maker_strategy is not None and type(self.has_maker_strategy) is not bool:
            raise ValueError("has_maker_strategy must be a bool")

    def _check_buckets(self) -> None:
        if self.fill_buckets is None:
            return
        if type(self.fill_buckets) is not tuple:
            raise ValueError("fill_buckets must be a tuple")
        names = [bucket.bucket_id for bucket in self.fill_buckets if type(bucket) is FillBucket]
        if len(names) != len(self.fill_buckets) or len(set(names)) != len(names):
            raise ValueError("fill_buckets must hold FillBucket records with distinct ids")


@dataclass(frozen=True, slots=True)
class ReadinessItemResult:
    """The verdict of one item."""

    item: ReadinessItem
    status: ReadinessStatus
    reason: ReadinessReason


_PASS_REASONS: Final = frozenset({ReadinessReason.MET, ReadinessReason.NOT_REQUIRED})
_UNKNOWN_REASONS: Final = frozenset(
    {ReadinessReason.NOT_MEASURED, ReadinessReason.SAMPLE_TOO_SMALL}
)


def overall_status(items: tuple[ReadinessItemResult, ...]) -> ReadinessStatus:
    """PASS only when every item is PASS; else FAIL when any failed; else UNKNOWN."""
    statuses = [result.status for result in items]
    if statuses and all(status is ReadinessStatus.PASS for status in statuses):
        return ReadinessStatus.PASS
    if ReadinessStatus.FAIL in statuses:
        return ReadinessStatus.FAIL
    return ReadinessStatus.UNKNOWN


@dataclass(frozen=True, slots=True)
class ReadinessVerdict:
    """The whole informational page: every item once, in order, and the overall verdict.

    It is DATA, also when every item is PASS: it has no field that adds a line to the M§77 page
    and nothing that unlocks ``live.go`` (see the module docstring). A record whose overall
    verdict is not the one its items give, or that omits or reorders an item, cannot be
    constructed.
    """

    items: tuple[ReadinessItemResult, ...]
    overall: ReadinessStatus
    paper_days: int | None
    """Whole days between the first and the last paper activity on the exchange clock: reported
    as measured DATA and never judged (AMENDMENT 1: no minimum paper period)."""
    fill_calibration: CalibrationLabel
    label: str | None
    """``UNCALIBRATED_FILLS_LABEL`` until the fill model is CALIBRATED_LIVE, then None."""

    def __post_init__(self) -> None:
        if type(self.items) is not tuple or any(
            type(result) is not ReadinessItemResult for result in self.items
        ):
            raise ValueError("items must be a tuple of ReadinessItemResult")
        if tuple(result.item for result in self.items) != READINESS_ITEMS:
            raise ValueError("a verdict holds every readiness item once, in order")
        for result in self.items:
            allowed = {
                ReadinessStatus.PASS: _PASS_REASONS,
                ReadinessStatus.UNKNOWN: _UNKNOWN_REASONS,
                ReadinessStatus.FAIL: frozenset({ReadinessReason.NOT_MET}),
            }.get(result.status)
            if allowed is None or result.reason not in allowed:
                raise ValueError("an item reason does not belong to its status")
        if self.overall is not overall_status(self.items):
            raise ValueError("the overall verdict must be the one the items give")
        _count(self.paper_days, "paper_days")
        if type(self.fill_calibration) is not CalibrationLabel:
            raise ValueError("fill_calibration must be a FillCalibrationLabel")
        if self.label != _label(self.fill_calibration):
            raise ValueError("the label must follow the calibration state")


_Outcome = tuple[ReadinessStatus, ReadinessReason]
_MET: Final[_Outcome] = (ReadinessStatus.PASS, ReadinessReason.MET)
_NOT_REQUIRED: Final[_Outcome] = (ReadinessStatus.PASS, ReadinessReason.NOT_REQUIRED)
_NOT_MET: Final[_Outcome] = (ReadinessStatus.FAIL, ReadinessReason.NOT_MET)
_NOT_MEASURED: Final[_Outcome] = (ReadinessStatus.UNKNOWN, ReadinessReason.NOT_MEASURED)
_TOO_SMALL: Final[_Outcome] = (ReadinessStatus.UNKNOWN, ReadinessReason.SAMPLE_TOO_SMALL)


def _judge(*, met: bool) -> _Outcome:
    return _MET if met else _NOT_MET


def _label(calibration: CalibrationLabel) -> str | None:
    if calibration is CalibrationLabel.CALIBRATED_LIVE:
        return None
    return UNCALIBRATED_FILLS_LABEL


def _whole_days(first_ms: int | None, last_ms: int | None) -> int | None:
    if first_ms is None or last_ms is None:
        return None
    return (last_ms - first_ms) // EXCHANGE_DAY_MS


def _lineage(facts: ReadinessFacts) -> _Outcome:
    if facts.live_eligible_lineages is None:
        return _NOT_MEASURED
    return _judge(met=facts.live_eligible_lineages >= 1)


def _lcb(facts: ReadinessFacts) -> _Outcome:
    if facts.portfolio_lcb95_r is None:
        return _NOT_MEASURED
    return _judge(met=facts.portfolio_lcb95_r >= 0)


def _drawdown(facts: ReadinessFacts) -> _Outcome:
    if facts.max_drawdown_r is None or facts.drawdown_limit_r is None:
        return _NOT_MEASURED
    return _judge(met=facts.max_drawdown_r <= DRAWDOWN_FRACTION_OF_LIMIT * facts.drawdown_limit_r)


def _incidents(facts: ReadinessFacts) -> _Outcome:
    protection = facts.unresolved_protection_incidents
    liquidation = facts.unresolved_liquidation_incidents
    if (protection or 0) > 0 or (liquidation or 0) > 0:
        return _NOT_MET
    if protection is None or liquidation is None:
        return _NOT_MEASURED
    return _MET


def _recon_now(facts: ReadinessFacts) -> _Outcome:
    if facts.recon_clean_now is None:
        return _NOT_MEASURED
    return _judge(met=facts.recon_clean_now)


def _taker_coverage(facts: ReadinessFacts, thresholds: ReadinessThresholds) -> _Outcome:
    fills, symbols = facts.taker_fills, facts.taker_symbols
    terciles = facts.taker_liquidity_terciles
    if fills is None or symbols is None or terciles is None:
        return _NOT_MEASURED
    return _judge(
        met=(
            fills >= thresholds.min_taker_fills
            and symbols >= thresholds.min_symbols
            and terciles >= MIN_LIQUIDITY_TERCILES
        )
    )


def bucket_error_tolerance_bps(modelled_cost_bps: Decimal) -> Decimal:
    """max(1 bp, 20% of the modelled cost): the allowed size of a bucket's median error."""
    return max(BUCKET_ERROR_FLOOR_BPS, BUCKET_ERROR_COST_FRACTION * modelled_cost_bps)


def _bucket_error(facts: ReadinessFacts, thresholds: ReadinessThresholds) -> _Outcome:
    buckets = facts.fill_buckets
    if not buckets:
        return _NOT_MEASURED
    judged = [bucket for bucket in buckets if bucket.fills >= thresholds.min_fills_per_bucket]
    if not all(
        abs(bucket.median_model_minus_reference_bps)
        <= bucket_error_tolerance_bps(bucket.modelled_cost_bps)
        for bucket in judged
    ):
        return _NOT_MET
    if len(judged) != len(buckets):
        return _TOO_SMALL
    return _MET


def _within_band(observed: Decimal, predicted: Decimal) -> bool:
    return abs(observed - predicted) <= RATE_BAND_FRACTION * predicted


def _rates(facts: ReadinessFacts) -> _Outcome:
    pairs = (
        (facts.reject_rate_paper, facts.reject_rate_backtest),
        (facts.partial_rate_paper, facts.partial_rate_backtest),
    )
    measured = [
        (seen, predicted) for seen, predicted in pairs if seen is not None and predicted is not None
    ]
    if not all(_within_band(seen, predicted) for seen, predicted in measured):
        return _NOT_MET
    if len(measured) != len(pairs):
        return _NOT_MEASURED
    return _MET


def _slippage(facts: ReadinessFacts, thresholds: ReadinessThresholds) -> _Outcome:
    if facts.paper_slippage_bps is None or facts.model_slippage_bps is None:
        return _NOT_MEASURED
    return _judge(
        met=facts.paper_slippage_bps <= thresholds.slip_ratio_max * facts.model_slippage_bps
    )


def count_weekends(day_indexes: tuple[int, ...]) -> int:
    """How many whole weekends (a Saturday and the Sunday after it) the days contain."""
    days = set(day_indexes)
    return sum(1 for day in days if (day + _EPOCH_WEEKDAY) % 7 == _SATURDAY and day + 1 in days)


def _observation_days(facts: ReadinessFacts, thresholds: ReadinessThresholds) -> _Outcome:
    days, stress = facts.activity_day_indexes, facts.stress_day_indexes
    if days is None or stress is None:
        return _NOT_MEASURED
    return _judge(
        met=(
            len(days) >= FILL_REALISM_MIN_DAYS
            and count_weekends(days) >= FILL_REALISM_MIN_WEEKENDS
            and len(stress) >= thresholds.min_stress_days
        )
    )


def _maker(facts: ReadinessFacts, thresholds: ReadinessThresholds) -> _Outcome:
    if facts.has_maker_strategy is None:
        return _NOT_MEASURED
    if facts.has_maker_strategy is False:
        return _NOT_REQUIRED
    if facts.maker_orders_with_base_and_stress is None:
        return _NOT_MEASURED
    return _judge(met=facts.maker_orders_with_base_and_stress >= thresholds.min_maker_orders)


def evaluate_readiness(facts: ReadinessFacts, thresholds: ReadinessThresholds) -> ReadinessVerdict:
    """Judge every informational readiness item on the measured facts; pure, no clock, no I/O.

    The paper period is reported in ``paper_days`` and never judged. The verdict is DATA and
    never a permission (see the module docstring).

    Raises:
        TypeError: when ``facts`` or ``thresholds`` is not its exact record type.
    """
    if type(facts) is not ReadinessFacts or type(thresholds) is not ReadinessThresholds:
        raise TypeError("evaluate_readiness takes ReadinessFacts and ReadinessThresholds")
    outcomes: dict[ReadinessItem, _Outcome] = {
        ReadinessItem.LINEAGE_LIVE_ELIGIBLE: _lineage(facts),
        ReadinessItem.PORTFOLIO_LCB95: _lcb(facts),
        ReadinessItem.MAX_DRAWDOWN: _drawdown(facts),
        ReadinessItem.INCIDENTS: _incidents(facts),
        ReadinessItem.RECON_CLEAN_NOW: _recon_now(facts),
        ReadinessItem.FILL_TAKER_COVERAGE: _taker_coverage(facts, thresholds),
        ReadinessItem.FILL_BUCKET_ERROR: _bucket_error(facts, thresholds),
        ReadinessItem.FILL_REJECT_PARTIAL_RATES: _rates(facts),
        ReadinessItem.FILL_SLIPPAGE: _slippage(facts, thresholds),
        ReadinessItem.FILL_OBSERVATION_DAYS: _observation_days(facts, thresholds),
        ReadinessItem.FILL_MAKER_COVERAGE: _maker(facts, thresholds),
    }
    items = tuple(ReadinessItemResult(item, *outcomes[item]) for item in READINESS_ITEMS)
    return ReadinessVerdict(
        items=items,
        overall=overall_status(items),
        paper_days=_whole_days(
            facts.first_paper_activity_exchange_ms, facts.last_paper_activity_exchange_ms
        ),
        fill_calibration=facts.fill_calibration,
        label=_label(facts.fill_calibration),
    )
