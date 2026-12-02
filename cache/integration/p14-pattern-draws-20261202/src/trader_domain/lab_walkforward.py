"""P12 BT13 walk-forward aggregation, REGIME_DRIFT and parameter stability (pure L0).

PLAN 4.5 walk-forward (the A-D table, "plateau selection in train", "at least 100 train trades
and 20 test trades per fold", "positive-window fraction >= 0.6; degradation >= 0.5", "anchored WF
also runs as a diagnostic; a sign disagreement gives REGIME_DRIFT"), the Monte Carlo item
"parameter perturbation +/-1 step, stability >= 0.6", the BT13 keys
``promo.lab.wf_positive_fraction``, ``.wf_degradation`` and ``.param_stability``, and
LEARNING_RESEARCH 6.2 and LR-A9. These kernels compute the VALUES of the report metrics
``stress.wf_positive_fraction``, ``stress.wf_degradation`` and ``stress.param_stability``
(``lab_gate.LabGateMetric``); they judge nothing. Every threshold stays with
``lab_gate.evaluate`` and its explicit promo values.

Inputs are caller DATA: one ``FoldOutcome`` for EVERY fold of the plan
``lab_splits.walk_forward_windows(window, spec)``, in sequence order, none omitted; and one
``ParamGrid``. Every R value is a STRESS mean net R per trade (Q10; no BASE twin is produced
here) on the learn_stats output grid: a multiple of ``OUTPUT_QUANTUM`` with |value| < 1e12.

Walk-forward (``walk_forward_result``):

* INSUFFICIENT, with every metric None (never a number), when the plan has fewer folds than
  ``spec.min_folds`` or any fold has fewer train trades than ``spec.min_train_trades`` or fewer
  test trades than ``spec.min_test_trades``. A thin fold is never dropped to rescue the others.
* ``positive_fraction`` = (folds whose OOS mean R > 0) / (all folds). Zero is not positive.
* ``degradation`` = sum_k OOS_k / sum_k IS_k (= mean_k OOS_k / mean_k IS_k, folds weighted
  equally), where IS_k is the in-sample STRESS mean net R of the point selected on fold k's
  train window and OOS_k is the STRESS mean net R of that SAME point on fold k's test window.
  LR-A9 reads ``wf_degradation`` as the minimum retained out-of-sample fraction: this ratio is
  the retained fraction (1 keeps the whole in-sample edge, 0.5 half of it, a negative value means
  the out-of-sample sign flipped), larger is better, and the promo key is its lower bound. It is
  defined only when sum_k IS_k > 0; otherwise it is None with ``IN_SAMPLE_NOT_POSITIVE``.
* Every metric is ONE LEARN_CTX division of exact integers or exact sums (the R grid keeps every
  sum exact), so one half-even rounding at 34 significant digits; nothing is quantized again.
  The exact counts stay in the record (``positive_folds`` and the folds themselves).

REGIME_DRIFT (``regime_drift``): a ROLLING walk-forward and its ANCHORED diagnostic over the same
window and spec (mode aside, so both have the same test windows) are compared by the sign, in
{-1, 0, +1}, of their aggregate OOS mean R (mean_k OOS_k). Different signs give REGIME_DRIFT,
equal signs CONSISTENT, and an INSUFFICIENT side gives INSUFFICIENT (no judgement).

Parameter stability (``plateau_select``, ``param_stability``): the grid is the COMPLETE box of
its integer step coordinates, so no omitted point can hide a weak neighbour. The neighbourhood
of a point at radius r is every grid point within Chebyshev distance r (max |difference| <= r
steps), clipped at the edge of the box.

* ``plateau_select`` picks the point whose closed neighbourhood (the point itself included) has
  the best mean IN-SAMPLE value; OOS values are never read there. Ties go to the first point in
  ascending coordinate order.
* ``stability`` = (neighbours of the selected point, the point itself EXCLUDED, whose OOS value
  > 0) / (those neighbours). An isolated peak (a point among non-positive neighbours) gives 0. A
  selected point without any neighbour gives None with ``NO_NEIGHBOURS``.

DECISIONS FOR REVIEW (stated, not silent):

* folds weigh equally in ``degradation`` and in the drift aggregate; the alternative is weighting
  by test trades (the "concatenated" OOS result of LEARNING_RESEARCH 6.2);
* ``degradation`` is None when sum IS <= 0, and ``lab_gate`` reads a null metric as
  INSUFFICIENT_DATA: such a candidate is not promoted, but it is not FAIL either;
* REGIME_DRIFT compares the three-valued sign, so 0 against a nonzero aggregate is drift;
* the plateau mean includes the point itself, and an edge point averages over fewer cells;
* a non-box (constrained) grid is refused rather than measured.

Pure L0: no I/O, clock, float or entropy. Content identity only, not an authenticated
producer; grants no permission to trade.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import StrEnum
from itertools import pairwise, product
from typing import Annotated, Final, Self

from pydantic import AfterValidator, Field, StrictInt, model_validator

from trader_domain.lab_gate import LabGateMetric
from trader_domain.lab_records import ReportMetric
from trader_domain.lab_spec import TimeWindow
from trader_domain.lab_splits import MAX_FOLDS, FoldWindows, WalkForwardSpec, walk_forward_windows
from trader_domain.lab_vocab import INT64_MAX, LabModel, RawDecimal, RecordDecimal
from trader_domain.learn_stats import LEARN_CTX, OUTPUT_QUANTUM

MAX_ABS_MEAN_R: Final = Decimal("1e12")
"""Engineering bound, no document id: |mean R| < 1e12 on the 1e-12 grid needs at most 24 digits,
so a sum of up to 1e10 such values stays exact in the 34 digits of LEARN_CTX."""
MAX_GRID_AXES: Final = 64
"""Engineering bound on the parameter axes of one grid point."""
MAX_GRID_CELLS: Final = 1 << 20
"""Engineering bound on the points of one grid."""
MAX_NEIGHBOUR_TERMS: Final = 1 << 24
"""Engineering bound on the values summed over every neighbourhood of a grid at one radius."""

_ZERO: Final = Decimal(0)


def _mean_r(value: Decimal) -> Decimal:
    if value.copy_abs() >= MAX_ABS_MEAN_R:
        raise ValueError("a mean R lies strictly inside +/-1e12")
    with localcontext(LEARN_CTX):
        if value != value.quantize(OUTPUT_QUANTUM):
            raise ValueError("a mean R lies on the learn_stats 1e-12 output grid")
    return value


MeanR = Annotated[RawDecimal, AfterValidator(_mean_r)]
Count = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
Step = Annotated[StrictInt, Field(ge=0, le=INT64_MAX)]
GridPoint = Annotated[tuple[Step, ...], Field(min_length=1, max_length=MAX_GRID_AXES)]
Radius = Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]


def _positive(value: Decimal) -> bool:
    """Zero is not positive."""
    return value > _ZERO


# Walk-forward ------------------------------------------------------------------------------


def _known_mean(trades: int, mean: Decimal | None) -> bool:
    return (trades == 0) == (mean is None)


class FoldOutcome(LabModel):
    """One fold of a walk-forward: its plan windows, trade counts and the two STRESS means.

    ``in_sample_mean_r`` is the in-sample STRESS mean net R of the point selected on this fold's
    train window, ``oos_mean_r`` that same point's STRESS mean net R on the fold's test window. A
    window without trades has no mean (None), never a zero-filled one.
    """

    windows: FoldWindows
    train_trades: Count
    test_trades: Count
    in_sample_mean_r: MeanR | None
    oos_mean_r: MeanR | None

    @model_validator(mode="after")
    def _means(self) -> Self:
        if not (
            _known_mean(self.train_trades, self.in_sample_mean_r)
            and _known_mean(self.test_trades, self.oos_mean_r)
        ):
            raise ValueError(
                "a mean exists exactly when its window has trades; none is zero-filled"
            )
        return self


class WfStatus(StrEnum):
    SUFFICIENT = "SUFFICIENT"
    INSUFFICIENT = "INSUFFICIENT"


class WfFinding(StrEnum):
    """The first three make a walk-forward INSUFFICIENT; the last leaves only degradation None."""

    FOLDS_BELOW_MIN = "FOLDS_BELOW_MIN"
    TRAIN_TRADES_BELOW_MIN = "TRAIN_TRADES_BELOW_MIN"
    TEST_TRADES_BELOW_MIN = "TEST_TRADES_BELOW_MIN"
    IN_SAMPLE_NOT_POSITIVE = "IN_SAMPLE_NOT_POSITIVE"


@dataclass(frozen=True, slots=True)
class _WfSummary:
    status: WfStatus
    findings: tuple[WfFinding, ...]
    thin_folds: tuple[int, ...]
    positive_folds: int | None
    in_sample_mean_r: Decimal | None
    oos_mean_r: Decimal | None
    positive_fraction: Decimal | None
    degradation: Decimal | None


def _train_thin(fold: FoldOutcome, spec: WalkForwardSpec) -> bool:
    return fold.train_trades < spec.min_train_trades


def _test_thin(fold: FoldOutcome, spec: WalkForwardSpec) -> bool:
    return fold.test_trades < spec.min_test_trades


def _known(value: Decimal | None) -> Decimal:
    if value is None:
        raise ValueError("a sufficient fold carries both of its means")
    return value


def _summarize(spec: WalkForwardSpec, folds: tuple[FoldOutcome, ...]) -> _WfSummary:
    thin_train = tuple(fold.windows.sequence for fold in folds if _train_thin(fold, spec))
    thin_test = tuple(fold.windows.sequence for fold in folds if _test_thin(fold, spec))
    findings = tuple(
        finding
        for finding, present in (
            (WfFinding.FOLDS_BELOW_MIN, len(folds) < spec.min_folds),
            (WfFinding.TRAIN_TRADES_BELOW_MIN, bool(thin_train)),
            (WfFinding.TEST_TRADES_BELOW_MIN, bool(thin_test)),
        )
        if present
    )
    if findings:
        thin = tuple(sorted({*thin_train, *thin_test}))
        return _WfSummary(WfStatus.INSUFFICIENT, findings, thin, None, None, None, None, None)
    with localcontext(LEARN_CTX):
        oos_values = tuple(_known(fold.oos_mean_r) for fold in folds)
        in_sample = sum((_known(fold.in_sample_mean_r) for fold in folds), _ZERO)
        oos = sum(oos_values, _ZERO)
        count = Decimal(len(folds))
        positive = sum(1 for value in oos_values if _positive(value))
        degradation = oos / in_sample if in_sample > _ZERO else None
        return _WfSummary(
            status=WfStatus.SUFFICIENT,
            findings=() if degradation is not None else (WfFinding.IN_SAMPLE_NOT_POSITIVE,),
            thin_folds=(),
            positive_folds=positive,
            in_sample_mean_r=in_sample / count,
            oos_mean_r=oos / count,
            positive_fraction=Decimal(positive) / count,
            degradation=degradation,
        )


class WalkForwardResult(LabModel):
    """The aggregate of one walk-forward plan; every field after ``folds`` is computed from it."""

    window: TimeWindow
    spec: WalkForwardSpec
    folds: Annotated[tuple[FoldOutcome, ...], Field(max_length=MAX_FOLDS)]
    status: WfStatus
    findings: tuple[WfFinding, ...]
    thin_folds: tuple[Count, ...]
    positive_folds: Count | None
    in_sample_mean_r: RecordDecimal | None
    oos_mean_r: RecordDecimal | None
    positive_fraction: RecordDecimal | None
    degradation: RecordDecimal | None

    @model_validator(mode="after")
    def _computed(self) -> Self:
        plan = walk_forward_windows(self.window, self.spec)
        if tuple(fold.windows for fold in self.folds) != plan:
            raise ValueError("folds are the complete walk-forward plan of the window and spec")
        recorded = _WfSummary(
            self.status,
            self.findings,
            self.thin_folds,
            self.positive_folds,
            self.in_sample_mean_r,
            self.oos_mean_r,
            self.positive_fraction,
            self.degradation,
        )
        if recorded != _summarize(self.spec, self.folds):
            raise ValueError("walk-forward status, findings and metrics are computed from folds")
        return self

    def report_metrics(self) -> tuple[ReportMetric, ReportMetric]:
        """The ``stress.wf_*`` report rows, ordered by name; a None value stays null."""
        return (
            ReportMetric(name=LabGateMetric.WF_DEGRADATION.value, value=self.degradation),
            ReportMetric(
                name=LabGateMetric.WF_POSITIVE_FRACTION.value, value=self.positive_fraction
            ),
        )


def walk_forward_result(
    window: TimeWindow, spec: WalkForwardSpec, folds: tuple[FoldOutcome, ...]
) -> WalkForwardResult:
    """Aggregate one outcome per fold of ``walk_forward_windows(window, spec)``.

    Raises:
        TypeError: ``folds`` is not a tuple.
        ValueError: the folds are not exactly the plan, or an input fails its validators.
    """
    data, policy = TimeWindow.model_validate(window), WalkForwardSpec.model_validate(spec)
    if type(folds) is not tuple:
        raise TypeError("fold outcomes are an immutable tuple")
    rows = tuple(FoldOutcome.model_validate(fold) for fold in folds)
    summary = _summarize(policy, rows)
    return WalkForwardResult(
        window=data,
        spec=policy,
        folds=rows,
        status=summary.status,
        findings=summary.findings,
        thin_folds=summary.thin_folds,
        positive_folds=summary.positive_folds,
        in_sample_mean_r=summary.in_sample_mean_r,
        oos_mean_r=summary.oos_mean_r,
        positive_fraction=summary.positive_fraction,
        degradation=summary.degradation,
    )


# REGIME_DRIFT ------------------------------------------------------------------------------


class DriftStatus(StrEnum):
    CONSISTENT = "CONSISTENT"
    REGIME_DRIFT = "REGIME_DRIFT"
    INSUFFICIENT = "INSUFFICIENT"


def _sign(value: Decimal) -> int:
    if value > _ZERO:
        return 1
    if value < _ZERO:
        return -1
    return 0


def _drift(rolling: Decimal | None, anchored: Decimal | None) -> DriftStatus:
    if rolling is None or anchored is None:
        return DriftStatus.INSUFFICIENT
    if _sign(rolling) != _sign(anchored):
        return DriftStatus.REGIME_DRIFT
    return DriftStatus.CONSISTENT


def _shared_fields(spec: WalkForwardSpec) -> dict[str, object]:
    return spec.model_dump(exclude={"mode"})


class RegimeDriftCheck(LabModel):
    """A ROLLING walk-forward, its ANCHORED diagnostic and the sign comparison of the two."""

    rolling: WalkForwardResult
    anchored: WalkForwardResult
    status: DriftStatus

    @model_validator(mode="after")
    def _paired(self) -> Self:
        if self.rolling.spec.mode != "ROLLING" or self.anchored.spec.mode != "ANCHORED":
            raise ValueError("REGIME_DRIFT compares a ROLLING walk-forward with its ANCHORED twin")
        shared = _shared_fields(self.rolling.spec) == _shared_fields(self.anchored.spec)
        if self.rolling.window != self.anchored.window or not shared:
            raise ValueError("the anchored diagnostic shares the window and every spec field")
        if self.status is not _drift(self.rolling.oos_mean_r, self.anchored.oos_mean_r):
            raise ValueError("the drift status is computed from the two aggregate OOS means")
        return self


def regime_drift(rolling: WalkForwardResult, anchored: WalkForwardResult) -> RegimeDriftCheck:
    """Compare the signs of the aggregate OOS mean R of a ROLLING and an ANCHORED walk-forward.

    Raises:
        ValueError: the two are not one ROLLING and one ANCHORED walk-forward of the same window
            and spec.
    """
    first = WalkForwardResult.model_validate(rolling)
    second = WalkForwardResult.model_validate(anchored)
    return RegimeDriftCheck(
        rolling=first, anchored=second, status=_drift(first.oos_mean_r, second.oos_mean_r)
    )


# Parameter stability ----------------------------------------------------------------------


class GridCell(LabModel):
    """One grid point (integer steps per parameter axis) with its in-sample and OOS STRESS means."""

    point: GridPoint
    in_sample_mean_r: MeanR
    oos_mean_r: MeanR


def _bounds(points: tuple[tuple[int, ...], ...]) -> tuple[tuple[int, ...], tuple[int, ...]]:
    axes = range(len(points[0]))
    lower = tuple(min(point[axis] for point in points) for axis in axes)
    upper = tuple(max(point[axis] for point in points) for axis in axes)
    return lower, upper


class ParamGrid(LabModel):
    """A complete box of grid points in ascending coordinate order."""

    cells: Annotated[tuple[GridCell, ...], Field(min_length=1, max_length=MAX_GRID_CELLS)]

    @model_validator(mode="after")
    def _complete_box(self) -> Self:
        points = tuple(cell.point for cell in self.cells)
        if any(len(point) != len(points[0]) for point in points):
            raise ValueError("every grid point has the same parameter axes")
        if any(first >= second for first, second in pairwise(points)):
            raise ValueError("grid points occur once in ascending coordinate order")
        lower, upper = _bounds(points)
        size = 1
        for low, high in zip(lower, upper, strict=True):
            size *= high - low + 1
        if size != len(points):
            raise ValueError("the grid is the complete box of its per-axis step ranges")
        return self


@dataclass(frozen=True, slots=True)
class _Box:
    lower: tuple[int, ...]
    upper: tuple[int, ...]

    def ball(self, centre: tuple[int, ...], radius: int) -> Iterator[tuple[int, ...]]:
        """The box points within Chebyshev distance ``radius`` of ``centre``, in ascending order."""
        return product(
            *(
                range(max(low, value - radius), min(high, value + radius) + 1)
                for value, low, high in zip(centre, self.lower, self.upper, strict=True)
            )
        )

    def terms(self, radius: int) -> int:
        """The number of values summed over the neighbourhoods of every box point."""
        total = 1
        for low, high in zip(self.lower, self.upper, strict=True):
            total *= sum(
                min(high, value + radius) - max(low, value - radius) + 1
                for value in range(low, high + 1)
            )
        return total


def _box(grid: ParamGrid, radius: int) -> _Box:
    lower, upper = _bounds(tuple(cell.point for cell in grid.cells))
    box = _Box(lower, upper)
    if box.terms(radius) > MAX_NEIGHBOUR_TERMS:
        raise ValueError("the neighbourhood sums of this grid and radius exceed their bound")
    return box


@dataclass(frozen=True, slots=True)
class _Plateau:
    point: tuple[int, ...]
    cells: int
    mean: Decimal


def _plateau(grid: ParamGrid, radius: int) -> _Plateau:
    box = _box(grid, radius)
    values = {cell.point: cell.in_sample_mean_r for cell in grid.cells}
    best: _Plateau | None = None
    with localcontext(LEARN_CTX):
        for cell in grid.cells:
            members = tuple(box.ball(cell.point, radius))
            mean = sum((values[member] for member in members), _ZERO) / Decimal(len(members))
            if best is None or mean > best.mean:
                best = _Plateau(cell.point, len(members), mean)
    if best is None:
        raise ValueError("a grid has at least one point")
    return best


class StabilityStatus(StrEnum):
    MEASURED = "MEASURED"
    NO_NEIGHBOURS = "NO_NEIGHBOURS"


@dataclass(frozen=True, slots=True)
class _StabilitySummary:
    status: StabilityStatus
    neighbours: int
    positive_neighbours: int
    stability: Decimal | None


def _stability(grid: ParamGrid, radius: int, selected: tuple[int, ...]) -> _StabilitySummary:
    box = _box(grid, radius)
    oos = {cell.point: cell.oos_mean_r for cell in grid.cells}
    around = tuple(point for point in box.ball(selected, radius) if point != selected)
    if not around:
        return _StabilitySummary(StabilityStatus.NO_NEIGHBOURS, 0, 0, None)
    positive = sum(1 for point in around if _positive(oos[point]))
    with localcontext(LEARN_CTX):
        return _StabilitySummary(
            StabilityStatus.MEASURED,
            len(around),
            positive,
            Decimal(positive) / Decimal(len(around)),
        )


class PlateauChoice(LabModel):
    """The in-sample plateau point, its closed neighbourhood size and in-sample mean."""

    point: GridPoint
    plateau_cells: Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]
    plateau_in_sample_mean_r: RecordDecimal


def _choice(plateau: _Plateau) -> PlateauChoice:
    return PlateauChoice(
        point=plateau.point,
        plateau_cells=plateau.cells,
        plateau_in_sample_mean_r=plateau.mean,
    )


class ParamStability(LabModel):
    """The stability of the plateau point of one grid; every field after ``radius`` is computed."""

    grid: ParamGrid
    radius: Radius
    selected: PlateauChoice
    status: StabilityStatus
    neighbours: Count
    positive_neighbours: Count
    stability: RecordDecimal | None

    @model_validator(mode="after")
    def _computed(self) -> Self:
        plateau = _plateau(self.grid, self.radius)
        if self.selected != _choice(plateau):
            raise ValueError("the selected point is the in-sample plateau of the grid")
        recorded = _StabilitySummary(
            self.status, self.neighbours, self.positive_neighbours, self.stability
        )
        if recorded != _stability(self.grid, self.radius, plateau.point):
            raise ValueError("stability counts and value are computed from the grid")
        return self

    def report_metric(self) -> ReportMetric:
        """The ``stress.param_stability`` report row; a None value stays null."""
        return ReportMetric(name=LabGateMetric.PARAM_STABILITY.value, value=self.stability)


def _checked_grid(grid: ParamGrid) -> ParamGrid:
    if type(grid) is not ParamGrid:
        raise TypeError("parameter stability takes its exact typed ParamGrid")
    return ParamGrid.model_validate(grid)


def _checked_radius(radius: int) -> int:
    if type(radius) is not int or not 1 <= radius <= INT64_MAX:
        raise ValueError("the neighbourhood radius is a native int of at least one step")
    return radius


def plateau_select(grid: ParamGrid, radius: int) -> PlateauChoice:
    """The point with the best closed-neighbourhood mean of IN-SAMPLE values; first on ties.

    Raises:
        TypeError: ``grid`` is not a ParamGrid.
        ValueError: an invalid radius, or neighbourhood sums beyond ``MAX_NEIGHBOUR_TERMS``.
    """
    return _choice(_plateau(_checked_grid(grid), _checked_radius(radius)))


def param_stability(grid: ParamGrid, radius: int) -> ParamStability:
    """The share of the plateau point's neighbours (itself excluded) with an OOS value > 0.

    Raises:
        TypeError: ``grid`` is not a ParamGrid.
        ValueError: an invalid radius, or neighbourhood sums beyond ``MAX_NEIGHBOUR_TERMS``.
    """
    checked, steps = _checked_grid(grid), _checked_radius(radius)
    plateau = _plateau(checked, steps)
    summary = _stability(checked, steps, plateau.point)
    return ParamStability(
        grid=checked,
        radius=steps,
        selected=_choice(plateau),
        status=summary.status,
        neighbours=summary.neighbours,
        positive_neighbours=summary.positive_neighbours,
        stability=summary.stability,
    )
