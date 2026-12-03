"""BT13 walk-forward aggregation, REGIME_DRIFT and parameter stability: goldens and mutants.

Synthetic fold outcomes and grids only; no archive, dataset, strategy or calibration claim.
Every control runs the kernels on a concrete input and compares the actual outputs with
literals. Each control also runs against in-memory mutants of the module's own source text
(compiled in memory, never written to disk) and must turn RED for every mutant KILLS names for
its test. The mutants of the slice:

* a fold below the minimum trades counted: ``thin-train-counted``
  (``test_fold_below_min_train_trades_is_insufficient``), ``thin-test-counted``
  (``test_fold_below_min_test_trades_is_insufficient``), ``min-trades-exclusive``
  (``test_fold_at_the_trade_minimum_counts``), and too few folds counted, ``few-folds-counted``
  (``test_too_few_folds_is_insufficient``, ``test_class_a_template_needs_eight_folds``);
* zero counted as positive, ``zero-positive``: ``test_positive_fraction_does_not_count_zero``,
  ``test_stability_golden_excludes_the_point_and_zero`` and ``test_isolated_peak_fails``;
* degradation inverted, ``degradation-inverted``:
  ``test_degradation_is_the_retained_oos_fraction``;
* the selected point counted as its own neighbour, ``self-neighbour``:
  ``test_stability_golden_excludes_the_point_and_zero``, ``test_isolated_peak_fails`` and
  ``test_single_point_grid_has_no_neighbours``;
* plateau selection reading test values, ``plateau-look-ahead``:
  ``test_plateau_select_reads_in_sample_values_only``;
* REGIME_DRIFT never raised, ``drift-never``: ``test_sign_disagreement_raises_regime_drift``.

The other mutants remove one guard of the records each. ``test_every_mutant_is_killed`` keeps
KILLS and MUTANTS equal, so no mutant goes without a named test.
"""

import ast
import sys
from collections.abc import Callable, Mapping
from decimal import Decimal
from functools import cache, partial
from itertools import product
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.unit.lab import make_context
from trader_domain import lab_gate, lab_walkforward
from trader_domain.lab_records import ReportMetric, ReportRecord
from trader_domain.lab_spec import TimeWindow
from trader_domain.lab_splits import (
    DAY_NS,
    WalkForwardSpec,
    WfClass,
    walk_forward_windows,
    wf_template,
)

D = Decimal
SOURCE = Path(lab_walkforward.__file__).read_text(encoding="utf-8")

type Row = tuple[int, int, str | None, str | None]
"""One fold: train trades, test trades, in-sample mean R, OOS mean R."""
type Values = Mapping[tuple[int, ...], str]

SPEC = WalkForwardSpec(
    class_id=WfClass.A,
    mode="ROLLING",
    train_ns=3 * DAY_NS,
    test_ns=DAY_NS,
    step_ns=DAY_NS,
    min_folds=3,
    min_train_trades=100,
    min_test_trades=20,
)
ANCHORED = WalkForwardSpec.model_validate({**SPEC.model_dump(), "mode": "ANCHORED"})
STRICTER_ANCHORED = WalkForwardSpec.model_validate({**ANCHORED.model_dump(), "min_test_trades": 25})

# IS sum 10 and OOS sum 5: degradation 0.5 (inverted 2; the mean of per-fold ratios would be
# 0.6333...); OOS > 0 in folds 0, 3 and 4 and exactly 0 in fold 1: positive fraction 3/5.
GOLDEN: tuple[Row, ...] = (
    (150, 30, "1", "1"),
    (150, 30, "2", "0"),
    (150, 30, "3", "-1"),
    (150, 30, "2", "2"),
    (150, 30, "2", "3"),
)
NEGATIVE: tuple[Row, ...] = ((150, 30, "1", "-1"), (150, 30, "1", "-1"), (150, 30, "2", "1"))
NO_EDGE: tuple[Row, ...] = ((150, 30, "-1", "1"), (150, 30, "1", "1"), (150, 30, "0", "-1"))
UP = ("1", "1", "1")
DOWN = ("-1", "-1", "-1")
FLAT = ("1", "-1", "0")

ONE_THIRD = D("0." + "3" * 34)
TWO_THIRDS = D("0." + "6" * 33 + "7")
FOUR_THIRDS = D("1." + "3" * 33)
TEN_NINTHS = D("1." + "1" * 33)

# 5x5 grid, radius 1. In-sample: a block of 1 over rows and columns 1..3 with 2 at (2, 2), so
# the closed neighbourhood of (2, 2) averages 10/9, the best of the grid; an isolated in-sample
# peak 3 at (0, 4) wins a plain argmax but averages only 2/4 over its neighbourhood. OOS: (2, 2)
# has 8 neighbours, 5 of them > 0 and (1, 3) exactly 0; the best OOS neighbourhood is at (4, 0).
TRAIN: Values = {
    **{(row, column): "1" for row in range(1, 4) for column in range(1, 4)},
    (2, 2): "2",
    (0, 4): "3",
}
OOS: Values = {
    (1, 1): "1",
    (1, 2): "1",
    (1, 3): "0",
    (2, 1): "1",
    (2, 2): "1",
    (2, 3): "-1",
    (3, 0): "9",
    (3, 1): "1",
    (3, 2): "1",
    (3, 3): "-1",
    (4, 0): "9",
    (4, 1): "9",
}
# 1-D isolated peak: in-sample [-1, 0, 2, 0, -1] selects (2,); OOS [-1, 0, 3, -1, -1].
PEAK_TRAIN: Values = {(1,): "0", (2,): "2", (3,): "0"}
PEAK_OOS: Values = {(1,): "0", (2,): "3"}

WF_SUBJECTS = ("stress.wf_positive_fraction", "stress.wf_degradation", "stress.param_stability")

# --------------------------------------------------------------------------- mutants


def _swap(old: str, new: str) -> Callable[[str], str]:
    def apply(source: str) -> str:
        if source.count(old) != 1:
            raise LookupError(f"mutation anchor {old!r} occurs {source.count(old)}x")
        return source.replace(old, new)

    return apply


MUTANTS: dict[str, Callable[[str], str]] = {
    "identity": lambda source: source,
    "few-folds-counted": _swap("len(folds) < spec.min_folds", "False"),
    "thin-train-counted": _swap("return fold.train_trades < spec.min_train_trades", "return False"),
    "thin-test-counted": _swap("return fold.test_trades < spec.min_test_trades", "return False"),
    "min-trades-exclusive": _swap(
        "fold.test_trades < spec.min_test_trades", "fold.test_trades <= spec.min_test_trades"
    ),
    "zero-positive": _swap("return value > _ZERO", "return value >= _ZERO"),
    "degradation-inverted": _swap("oos / in_sample if", "in_sample / oos if"),
    "drift-never": _swap("return DriftStatus.REGIME_DRIFT", "return DriftStatus.CONSISTENT"),
    "drift-always": _swap("return DriftStatus.CONSISTENT", "return DriftStatus.REGIME_DRIFT"),
    "self-neighbour": _swap(" if point != selected", ""),
    "plateau-look-ahead": _swap("cell.point: cell.in_sample_mean_r", "cell.point: cell.oos_mean_r"),
    "plateau-tie-last": _swap("mean > best.mean", "mean >= best.mean"),
    "plateau-argmax": _swap("box.ball(cell.point, radius)", "box.ball(cell.point, 0)"),
    "plan-unchecked": _swap("if tuple(fold.windows for fold in self.folds) != plan:", "if False:"),
    "summary-unchecked": _swap("if recorded != _summarize(self.spec, self.folds):", "if False:"),
    "zero-filled-mean": _swap("return (trades == 0) == (mean is None)", "return True"),
    "off-grid-mean": _swap("if value != value.quantize(OUTPUT_QUANTUM):", "if False:"),
    "huge-mean": _swap("if value.copy_abs() >= MAX_ABS_MEAN_R:", "if False:"),
    "modes-unchecked": _swap(
        'if self.rolling.spec.mode != "ROLLING" or self.anchored.spec.mode != "ANCHORED":',
        "if False:",
    ),
    "pairing-unchecked": _swap(
        "if self.rolling.window != self.anchored.window or not shared:", "if False:"
    ),
    "drift-unchecked": _swap(
        "if self.status is not _drift(self.rolling.oos_mean_r, self.anchored.oos_mean_r):",
        "if False:",
    ),
    "box-unchecked": _swap("if size != len(points):", "if False:"),
    "order-unchecked": _swap(
        "if any(first >= second for first, second in pairwise(points)):", "if False:"
    ),
    "terms-unbounded": _swap("if box.terms(radius) > MAX_NEIGHBOUR_TERMS:", "if False:"),
    "selection-unchecked": _swap("if self.selected != _choice(plateau):", "if False:"),
    "stability-unchecked": _swap(
        "if recorded != _stability(self.grid, self.radius, plateau.point):", "if False:"
    ),
    "radius-unchecked": _swap(
        "if type(radius) is not int or not 1 <= radius <= INT64_MAX:", "if False:"
    ),
}

KILLS: dict[str, tuple[str, ...]] = {
    "test_too_few_folds_is_insufficient": ("few-folds-counted",),
    "test_class_a_template_needs_eight_folds": ("few-folds-counted",),
    "test_fold_below_min_train_trades_is_insufficient": ("thin-train-counted",),
    "test_fold_below_min_test_trades_is_insufficient": ("thin-test-counted",),
    "test_fold_at_the_trade_minimum_counts": ("min-trades-exclusive",),
    "test_zero_trade_fold_is_thin_in_both_windows": (
        "few-folds-counted",
        "thin-train-counted",
        "thin-test-counted",
    ),
    "test_positive_fraction_does_not_count_zero": ("zero-positive",),
    "test_degradation_is_the_retained_oos_fraction": ("degradation-inverted",),
    "test_folds_are_the_complete_plan": ("plan-unchecked",),
    "test_forged_walk_forward_result_is_refused": ("summary-unchecked",),
    "test_a_mean_exists_exactly_when_its_window_has_trades": ("zero-filled-mean",),
    "test_mean_r_is_on_the_bounded_learn_grid": ("off-grid-mean", "huge-mean"),
    "test_sign_disagreement_raises_regime_drift": ("drift-never",),
    "test_equal_signs_are_consistent": ("drift-always",),
    "test_drift_pairs_one_rolling_walk_forward_with_its_anchored_twin": (
        "modes-unchecked",
        "pairing-unchecked",
    ),
    "test_forged_drift_status_is_refused": ("drift-unchecked",),
    "test_stability_golden_excludes_the_point_and_zero": (
        "self-neighbour",
        "zero-positive",
        "plateau-look-ahead",
        "plateau-argmax",
    ),
    "test_isolated_peak_fails": ("self-neighbour", "zero-positive"),
    "test_single_point_grid_has_no_neighbours": ("self-neighbour",),
    "test_plateau_select_reads_in_sample_values_only": ("plateau-look-ahead",),
    "test_plateau_ties_break_by_coordinate_order": ("plateau-tie-last",),
    "test_grid_is_a_complete_ordered_box": ("box-unchecked", "order-unchecked"),
    "test_neighbourhood_sums_are_bounded": ("terms-unbounded",),
    "test_forged_stability_is_refused": ("selection-unchecked", "stability-unchecked"),
    "test_radius_is_a_native_int_of_at_least_one_step": ("radius-unchecked",),
    "test_metrics_feed_the_gate_within_its_domains": ("zero-positive", "degradation-inverted"),
}


@cache
def mutant(name: str) -> ModuleType:
    """The module's source with one mutation, compiled in memory under a private module name."""
    module_name = "lab_walkforward_mutant_" + "".join(c if c.isalnum() else "_" for c in name)
    module = ModuleType(module_name)
    sys.modules[module_name] = module
    try:
        code = compile(MUTANTS[name](SOURCE), lab_walkforward.__file__, "exec")
        exec(code, module.__dict__)  # noqa: S102
    finally:
        del sys.modules[module_name]
    return module


def killed(control: Callable[..., None], names: tuple[str, ...], *args: Any) -> None:
    """The real module and its unmutated copy keep the control GREEN; each mutant turns it RED."""
    control(lab_walkforward, *args)
    control(mutant("identity"), *args)
    for name in names:
        with pytest.raises(AssertionError):
            control(mutant(name), *args)


# --------------------------------------------------------------------------- helpers


def _refused(build: Callable[[], object]) -> str:
    """The refusal text of ``build``, or "" when it is accepted (so a missed refusal is RED)."""
    try:
        build()
    except (ValueError, TypeError, ArithmeticError) as error:
        return str(error)
    return ""


def _refusal(model: Any, changes: Mapping[str, object]) -> str:
    """The refusal text of revalidating ``model`` with ``changes``, or "" when it is accepted."""
    return _refused(lambda: type(model).model_validate(model.model_copy(update=dict(changes))))


def _window(folds: int) -> TimeWindow:
    """A window whose SPEC plan has exactly ``folds`` folds (train 3 days, test and step 1)."""
    return TimeWindow(start_ns=0, end_ns=(3 + folds) * DAY_NS)


def _fold(wf: Any, windows: Any, row: Row) -> Any:
    train, test, in_sample, oos = row
    return wf.FoldOutcome(
        windows=windows,
        train_trades=train,
        test_trades=test,
        in_sample_mean_r=None if in_sample is None else D(in_sample),
        oos_mean_r=None if oos is None else D(oos),
    )


def _result(wf: Any, rows: tuple[Row, ...], spec: WalkForwardSpec = SPEC) -> Any:
    window = _window(len(rows))
    plan = walk_forward_windows(window, spec)
    folds = tuple(_fold(wf, windows, row) for windows, row in zip(plan, rows, strict=True))
    return wf.walk_forward_result(window, spec, folds)


def _status(result: Any) -> tuple[str, tuple[str, ...], tuple[int, ...]]:
    return (
        result.status.value,
        tuple(finding.value for finding in result.findings),
        result.thin_folds,
    )


def _metrics(result: Any) -> tuple[Any, ...]:
    return (
        result.positive_folds,
        result.positive_fraction,
        result.degradation,
        result.in_sample_mean_r,
        result.oos_mean_r,
    )


def _drift_rows(oos: tuple[str, str, str]) -> tuple[Row, ...]:
    return tuple((150, 30, "1", value) for value in oos)


def _drift(wf: Any, rolling: tuple[str, str, str], anchored: tuple[str, str, str]) -> str:
    check = wf.regime_drift(
        _result(wf, _drift_rows(rolling)), _result(wf, _drift_rows(anchored), ANCHORED)
    )
    return str(check.status.value)


def _grid(wf: Any, shape: tuple[int, ...], train: Values, oos: Values, default: str = "-1") -> Any:
    return wf.ParamGrid(
        cells=tuple(
            wf.GridCell(
                point=point,
                in_sample_mean_r=D(train.get(point, default)),
                oos_mean_r=D(oos.get(point, default)),
            )
            for point in product(*(range(size) for size in shape))
        )
    )


def _single(wf: Any) -> Any:
    return wf.ParamGrid(cells=(wf.GridCell(point=(4, 7), in_sample_mean_r=D(1), oos_mean_r=D(1)),))


def _gate(
    rows: tuple[ReportMetric, ...], positive: str, degradation: str, stability: str
) -> list[tuple[str, str, str]]:
    """The findings of the real gate on the three walk-forward subjects of a report."""
    report = ReportRecord(
        experiment_ref="exp-synthetic",
        trial_ref="trial-0001",
        sequence=0,
        context=make_context(),
        trade_count=250,
        metrics=tuple(sorted(rows, key=lambda row: row.name)),
    )
    promo = lab_gate.LabPromoValues.model_validate(
        {
            **dict.fromkeys(lab_gate.LabPromoValues.model_fields),
            "wf_positive_fraction": D(positive),
            "wf_degradation": D(degradation),
            "param_stability": D(stability),
        }
    )
    result = lab_gate.evaluate(report, promo, lab_gate.LabGateLimits(max_drawdown_fraction=None))
    return [
        (finding.reason.value, str(finding.subject), finding.outcome.value)
        for finding in result.findings
        if str(finding.subject) in WF_SUBJECTS
    ]


# --------------------------------------------------------------------------- sufficiency


def _few_folds(wf: Any) -> None:
    result = _result(wf, GOLDEN[:2])
    assert _status(result) == ("INSUFFICIENT", ("FOLDS_BELOW_MIN",), ())
    assert _metrics(result) == (None, None, None, None, None)
    assert result.report_metrics() == (
        ReportMetric(name="stress.wf_degradation", value=None),
        ReportMetric(name="stress.wf_positive_fraction", value=None),
    )


def test_too_few_folds_is_insufficient() -> None:
    killed(_few_folds, KILLS["test_too_few_folds_is_insufficient"])


def _class_a(wf: Any) -> None:
    spec = wf_template(WfClass.A)

    def run(days: int) -> Any:
        window = TimeWindow(start_ns=0, end_ns=days * DAY_NS)
        plan = walk_forward_windows(window, spec)
        folds = tuple(_fold(wf, windows, (150, 30, "1", "1")) for windows in plan)
        return wf.walk_forward_result(window, spec, folds)

    eight, seven = run(330), run(300)
    assert (len(eight.folds), _status(eight)) == (8, ("SUFFICIENT", (), ()))
    assert (len(seven.folds), _status(seven)) == (7, ("INSUFFICIENT", ("FOLDS_BELOW_MIN",), ()))


def test_class_a_template_needs_eight_folds() -> None:
    killed(_class_a, KILLS["test_class_a_template_needs_eight_folds"])


def _thin_train(wf: Any) -> None:
    rows: tuple[Row, ...] = (*GOLDEN[:2], (99, 30, "3", "-1"), *GOLDEN[3:])
    result = _result(wf, rows)
    assert _status(result) == ("INSUFFICIENT", ("TRAIN_TRADES_BELOW_MIN",), (2,))
    assert _metrics(result) == (None, None, None, None, None)


def test_fold_below_min_train_trades_is_insufficient() -> None:
    killed(_thin_train, KILLS["test_fold_below_min_train_trades_is_insufficient"])


def _thin_test(wf: Any) -> None:
    rows: tuple[Row, ...] = (GOLDEN[0], (150, 19, "2", "0"), *GOLDEN[2:])
    result = _result(wf, rows)
    assert _status(result) == ("INSUFFICIENT", ("TEST_TRADES_BELOW_MIN",), (1,))
    assert _metrics(result) == (None, None, None, None, None)


def test_fold_below_min_test_trades_is_insufficient() -> None:
    killed(_thin_test, KILLS["test_fold_below_min_test_trades_is_insufficient"])


def _at_minimum(wf: Any) -> None:
    result = _result(wf, ((100, 20, "1", "1"), (100, 20, "2", "0"), (100, 20, "3", "-1")))
    assert _status(result) == ("SUFFICIENT", (), ())
    assert _metrics(result) == (1, ONE_THIRD, D(0), D(2), D(0))


def test_fold_at_the_trade_minimum_counts() -> None:
    killed(_at_minimum, KILLS["test_fold_at_the_trade_minimum_counts"])


def _zero_trades(wf: Any) -> None:
    result = _result(wf, ((0, 0, None, None), (150, 30, "1", "1")))
    findings = ("FOLDS_BELOW_MIN", "TRAIN_TRADES_BELOW_MIN", "TEST_TRADES_BELOW_MIN")
    assert _status(result) == ("INSUFFICIENT", findings, (0,))
    assert _metrics(result) == (None, None, None, None, None)


def test_zero_trade_fold_is_thin_in_both_windows() -> None:
    killed(_zero_trades, KILLS["test_zero_trade_fold_is_thin_in_both_windows"])


# --------------------------------------------------------------------------- metrics


def _positive_fraction(wf: Any) -> None:
    result = _result(wf, GOLDEN)
    assert _status(result) == ("SUFFICIENT", (), ())
    assert (result.positive_folds, result.positive_fraction) == (3, D("0.6"))


def test_positive_fraction_does_not_count_zero() -> None:
    killed(_positive_fraction, KILLS["test_positive_fraction_does_not_count_zero"])


def _degradation(wf: Any) -> None:
    golden = _result(wf, GOLDEN)
    assert (golden.in_sample_mean_r, golden.oos_mean_r, golden.degradation) == (
        D(2),
        D(1),
        D("0.5"),
    )
    negative = _result(wf, NEGATIVE)
    assert _metrics(negative) == (1, ONE_THIRD, D("-0.25"), FOUR_THIRDS, ONE_THIRD.copy_negate())
    no_edge = _result(wf, NO_EDGE)
    assert _status(no_edge) == ("SUFFICIENT", ("IN_SAMPLE_NOT_POSITIVE",), ())
    assert _metrics(no_edge) == (2, TWO_THIRDS, None, D(0), ONE_THIRD)
    assert type(golden).from_bytes(golden.canonical_bytes()) == golden


def test_degradation_is_the_retained_oos_fraction() -> None:
    killed(_degradation, KILLS["test_degradation_is_the_retained_oos_fraction"])


# --------------------------------------------------------------------------- record guards


def _plan(wf: Any) -> None:
    window = _window(len(GOLDEN))
    plan = walk_forward_windows(window, SPEC)
    folds = tuple(_fold(wf, windows, row) for windows, row in zip(plan, GOLDEN, strict=True))
    text = "complete walk-forward plan"
    assert text in _refused(partial(wf.walk_forward_result, window, SPEC, folds[:4]))
    assert text in _refused(partial(wf.walk_forward_result, window, SPEC, folds[:2] + folds[3:]))
    reordered = (folds[1], folds[0], *folds[2:])
    assert text in _refused(partial(wf.walk_forward_result, window, SPEC, reordered))
    assert text in _refused(partial(wf.walk_forward_result, window, ANCHORED, folds))
    assert wf.walk_forward_result(window, SPEC, folds).status.value == "SUFFICIENT"


def test_folds_are_the_complete_plan() -> None:
    killed(_plan, KILLS["test_folds_are_the_complete_plan"])


def _forged_walk_forward(wf: Any) -> None:
    result = _result(wf, GOLDEN)
    text = "computed from folds"
    assert text in _refusal(result, {"positive_fraction": D("0.8")})
    assert text in _refusal(result, {"degradation": D("0.6")})
    assert text in _refusal(result, {"positive_folds": 4})
    assert text in _refusal(result, {"status": wf.WfStatus.INSUFFICIENT})
    thin = _result(wf, GOLDEN[:2])
    assert text in _refusal(thin, {"positive_fraction": D(1)})
    assert _refusal(result, {}) == ""


def test_forged_walk_forward_result_is_refused() -> None:
    killed(_forged_walk_forward, KILLS["test_forged_walk_forward_result_is_refused"])


def _known_means(wf: Any) -> None:
    windows = walk_forward_windows(_window(1), SPEC)[0]
    text = "zero-filled"
    build = wf.FoldOutcome
    assert text in _refused(
        partial(
            build,
            windows=windows,
            train_trades=150,
            test_trades=0,
            in_sample_mean_r=D(1),
            oos_mean_r=D(0),
        )
    )
    assert text in _refused(
        partial(
            build,
            windows=windows,
            train_trades=0,
            test_trades=30,
            in_sample_mean_r=D(0),
            oos_mean_r=D(1),
        )
    )
    assert text in _refused(
        partial(
            build,
            windows=windows,
            train_trades=150,
            test_trades=30,
            in_sample_mean_r=D(1),
            oos_mean_r=None,
        )
    )
    empty = build(
        windows=windows, train_trades=0, test_trades=0, in_sample_mean_r=None, oos_mean_r=None
    )
    assert (empty.in_sample_mean_r, empty.oos_mean_r) == (None, None)


def test_a_mean_exists_exactly_when_its_window_has_trades() -> None:
    killed(_known_means, KILLS["test_a_mean_exists_exactly_when_its_window_has_trades"])


def _mean_grid(wf: Any) -> None:
    windows = walk_forward_windows(_window(1), SPEC)[0]

    def made(value: str) -> str:
        return _refused(
            partial(
                wf.FoldOutcome,
                windows=windows,
                train_trades=150,
                test_trades=30,
                in_sample_mean_r=D(value),
                oos_mean_r=D(1),
            )
        )

    assert "output grid" in made("0.0000000000001")
    assert "output grid" in made("2.0000000000005")
    assert "inside +/-1e12" in made("1e12")
    assert "inside +/-1e12" in made("-1000000000000")
    assert made("999999999999.999999999999") == ""
    assert made("-0.000000000001") == ""
    assert made("1.5000000000000") == ""
    off_grid = partial(wf.GridCell, point=(0,), in_sample_mean_r=D(0), oos_mean_r=D("1e-13"))
    assert "output grid" in _refused(off_grid)


def test_mean_r_is_on_the_bounded_learn_grid() -> None:
    killed(_mean_grid, KILLS["test_mean_r_is_on_the_bounded_learn_grid"])


def test_kernels_take_their_exact_types() -> None:
    window = _window(len(GOLDEN))
    plan = walk_forward_windows(window, SPEC)
    folds = tuple(
        _fold(lab_walkforward, windows, row) for windows, row in zip(plan, GOLDEN, strict=True)
    )
    listed: Any = list(folds)
    with pytest.raises(TypeError, match="immutable tuple"):
        lab_walkforward.walk_forward_result(window, SPEC, listed)
    cells: Any = _grid(lab_walkforward, (2, 2), {}, {}).cells
    with pytest.raises(TypeError, match="exact typed ParamGrid"):
        lab_walkforward.plateau_select(cells, 1)
    with pytest.raises(TypeError, match="exact typed ParamGrid"):
        lab_walkforward.param_stability(cells, 1)


# --------------------------------------------------------------------------- REGIME_DRIFT


def _disagreement(wf: Any) -> None:
    assert [
        _drift(wf, UP, DOWN),
        _drift(wf, DOWN, UP),
        _drift(wf, FLAT, UP),
        _drift(wf, DOWN, FLAT),
    ] == ["REGIME_DRIFT"] * 4
    check = wf.regime_drift(_result(wf, _drift_rows(UP)), _result(wf, _drift_rows(DOWN), ANCHORED))
    assert (check.rolling.oos_mean_r, check.anchored.oos_mean_r) == (D(1), D(-1))
    assert type(check).from_bytes(check.canonical_bytes()) == check


def test_sign_disagreement_raises_regime_drift() -> None:
    killed(_disagreement, KILLS["test_sign_disagreement_raises_regime_drift"])


def _agreement(wf: Any) -> None:
    assert [_drift(wf, UP, UP), _drift(wf, DOWN, DOWN), _drift(wf, FLAT, FLAT)] == [
        "CONSISTENT"
    ] * 3
    thin = wf.regime_drift(
        _result(wf, _drift_rows(UP)[:2]), _result(wf, _drift_rows(DOWN)[:2], ANCHORED)
    )
    assert thin.status.value == "INSUFFICIENT"


def test_equal_signs_are_consistent() -> None:
    killed(_agreement, KILLS["test_equal_signs_are_consistent"])


def _pairing(wf: Any) -> None:
    rolling = _result(wf, _drift_rows(UP))
    anchored = _result(wf, _drift_rows(DOWN), ANCHORED)
    wider = _result(wf, (*_drift_rows(DOWN), (150, 30, "1", "-1")), ANCHORED)
    stricter = _result(wf, _drift_rows(DOWN), STRICTER_ANCHORED)
    assert "ANCHORED twin" in _refused(partial(wf.regime_drift, rolling, rolling))
    assert "ANCHORED twin" in _refused(partial(wf.regime_drift, anchored, rolling))
    assert "shares the window" in _refused(partial(wf.regime_drift, rolling, wider))
    assert "shares the window" in _refused(partial(wf.regime_drift, rolling, stricter))
    assert wf.regime_drift(rolling, anchored).status.value == "REGIME_DRIFT"


def test_drift_pairs_one_rolling_walk_forward_with_its_anchored_twin() -> None:
    killed(_pairing, KILLS["test_drift_pairs_one_rolling_walk_forward_with_its_anchored_twin"])


def _forged_drift(wf: Any) -> None:
    check = wf.regime_drift(_result(wf, _drift_rows(UP)), _result(wf, _drift_rows(DOWN), ANCHORED))
    text = "two aggregate OOS means"
    assert text in _refusal(check, {"status": wf.DriftStatus.CONSISTENT})
    assert text in _refusal(check, {"status": wf.DriftStatus.INSUFFICIENT})
    assert _refusal(check, {}) == ""


def test_forged_drift_status_is_refused() -> None:
    killed(_forged_drift, KILLS["test_forged_drift_status_is_refused"])


# --------------------------------------------------------------------------- parameter stability


def _stability_golden(wf: Any) -> None:
    result = wf.param_stability(_grid(wf, (5, 5), TRAIN, OOS), 1)
    selected = result.selected
    assert (selected.point, selected.plateau_cells, selected.plateau_in_sample_mean_r) == (
        (2, 2),
        9,
        TEN_NINTHS,
    )
    assert (
        result.status.value,
        result.neighbours,
        result.positive_neighbours,
        result.stability,
    ) == ("MEASURED", 8, 5, D("0.625"))
    assert result.report_metric() == ReportMetric(name="stress.param_stability", value=D("0.625"))
    assert type(result).from_bytes(result.canonical_bytes()) == result


def test_stability_golden_excludes_the_point_and_zero() -> None:
    killed(_stability_golden, KILLS["test_stability_golden_excludes_the_point_and_zero"])


def _isolated_peak(wf: Any) -> None:
    result = wf.param_stability(_grid(wf, (5,), PEAK_TRAIN, PEAK_OOS), 1)
    selected = result.selected
    assert (selected.point, selected.plateau_cells, selected.plateau_in_sample_mean_r) == (
        (2,),
        3,
        TWO_THIRDS,
    )
    assert (result.neighbours, result.positive_neighbours, result.stability) == (2, 0, D(0))


def test_isolated_peak_fails() -> None:
    killed(_isolated_peak, KILLS["test_isolated_peak_fails"])


def _no_neighbours(wf: Any) -> None:
    result = wf.param_stability(_single(wf), 3)
    assert (result.selected.point, result.selected.plateau_cells) == ((4, 7), 1)
    assert (
        result.status.value,
        result.neighbours,
        result.positive_neighbours,
        result.stability,
    ) == ("NO_NEIGHBOURS", 0, 0, None)
    assert result.report_metric() == ReportMetric(name="stress.param_stability", value=None)


def test_single_point_grid_has_no_neighbours() -> None:
    killed(_no_neighbours, KILLS["test_single_point_grid_has_no_neighbours"])


def _look_ahead(wf: Any) -> None:
    choice = wf.plateau_select(_grid(wf, (5, 5), TRAIN, OOS), 1)
    assert (choice.point, choice.plateau_cells, choice.plateau_in_sample_mean_r) == (
        (2, 2),
        9,
        TEN_NINTHS,
    )
    other_oos: Values = {(0, 0): "9", (0, 1): "9", (1, 0): "9"}
    assert wf.plateau_select(_grid(wf, (5, 5), TRAIN, other_oos), 1) == choice


def test_plateau_select_reads_in_sample_values_only() -> None:
    killed(_look_ahead, KILLS["test_plateau_select_reads_in_sample_values_only"])


def _ties(wf: Any) -> None:
    choice = wf.plateau_select(_grid(wf, (2, 3), {}, {}, default="1"), 1)
    assert (choice.point, choice.plateau_cells, choice.plateau_in_sample_mean_r) == (
        (0, 0),
        4,
        D(1),
    )


def test_plateau_ties_break_by_coordinate_order() -> None:
    killed(_ties, KILLS["test_plateau_ties_break_by_coordinate_order"])


def _box(wf: Any) -> None:
    full = tuple(product(range(2), range(3)))

    def cells(points: tuple[tuple[int, ...], ...]) -> tuple[Any, ...]:
        return tuple(
            wf.GridCell(point=point, in_sample_mean_r=D(1), oos_mean_r=D(1)) for point in points
        )

    def refusal(points: tuple[tuple[int, ...], ...]) -> str:
        return _refused(partial(wf.ParamGrid, cells=cells(points)))

    assert refusal(full) == ""
    assert "complete box" in refusal(full[:-1])
    assert "complete box" in refusal((*full[:2], *full[3:]))
    assert "complete box" in refusal(((0,), (2,)))
    assert "ascending coordinate order" in refusal((full[1], full[0], *full[2:]))
    assert "ascending coordinate order" in refusal((full[0], *full))
    assert "same parameter axes" in refusal(((0,), (0, 1)))


def test_grid_is_a_complete_ordered_box() -> None:
    killed(_box, KILLS["test_grid_is_a_complete_ordered_box"])


def _terms(wf: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    grid = _grid(wf, (3, 3), {}, {})  # seven summed values on each axis, so 49 terms
    monkeypatch.setattr(wf, "MAX_NEIGHBOUR_TERMS", 48)
    assert "exceed their bound" in _refused(partial(wf.plateau_select, grid, 1))
    monkeypatch.setattr(wf, "MAX_NEIGHBOUR_TERMS", 49)
    assert wf.plateau_select(grid, 1).point == (0, 0)


def test_neighbourhood_sums_are_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    killed(_terms, KILLS["test_neighbourhood_sums_are_bounded"], monkeypatch)


def _forged_stability(wf: Any) -> None:
    result = wf.param_stability(_grid(wf, (5, 5), TRAIN, OOS), 1)
    other = wf.PlateauChoice(point=(4, 0), plateau_cells=4, plateau_in_sample_mean_r=D(-1))
    assert "in-sample plateau" in _refusal(result, {"selected": other})
    assert "computed from the grid" in _refusal(result, {"stability": D("0.75")})
    assert "computed from the grid" in _refusal(result, {"positive_neighbours": 6})
    assert _refusal(result, {}) == ""


def test_forged_stability_is_refused() -> None:
    killed(_forged_stability, KILLS["test_forged_stability_is_refused"])


def _radius(wf: Any) -> None:
    grid = _grid(wf, (2, 2), {}, {})
    text = "native int of at least one step"
    assert text in _refused(partial(wf.plateau_select, grid, 0))
    assert text in _refused(partial(wf.plateau_select, grid, radius=True))
    assert text in _refused(partial(wf.param_stability, grid, 0))
    assert text in _refused(partial(wf.plateau_select, grid, -1))
    assert wf.plateau_select(grid, 1).point == (0, 0)


def test_radius_is_a_native_int_of_at_least_one_step() -> None:
    killed(_radius, KILLS["test_radius_is_a_native_int_of_at_least_one_step"])


# --------------------------------------------------------------------------- the gate


def _gate_feed(wf: Any) -> None:
    walk = _result(wf, GOLDEN)
    stable = wf.param_stability(_grid(wf, (5, 5), TRAIN, OOS), 1)
    rows = (*walk.report_metrics(), stable.report_metric())
    assert _gate(rows, "0.6", "0.5", "0.6") == []
    assert _gate(rows, "0.61", "0.51", "0.626") == [
        ("LAB.WF_POSITIVE_FRACTION_LOW", "stress.wf_positive_fraction", "FAILED"),
        ("LAB.WF_DEGRADED", "stress.wf_degradation", "FAILED"),
        ("LAB.PARAM_UNSTABLE", "stress.param_stability", "FAILED"),
    ]
    peak = wf.param_stability(_grid(wf, (5,), PEAK_TRAIN, PEAK_OOS), 1)
    assert _gate((*walk.report_metrics(), peak.report_metric()), "0.6", "0.5", "0.6") == [
        ("LAB.PARAM_UNSTABLE", "stress.param_stability", "FAILED"),
    ]
    thin = _result(wf, GOLDEN[:2])
    lonely = wf.param_stability(_single(wf), 1)
    assert _gate((*thin.report_metrics(), lonely.report_metric()), "0.6", "0.5", "0.6") == [
        ("LAB.METRIC_MISSING", "stress.wf_positive_fraction", "INSUFFICIENT"),
        ("LAB.METRIC_MISSING", "stress.wf_degradation", "INSUFFICIENT"),
        ("LAB.METRIC_MISSING", "stress.param_stability", "INSUFFICIENT"),
    ]


def test_metrics_feed_the_gate_within_its_domains() -> None:
    killed(_gate_feed, KILLS["test_metrics_feed_the_gate_within_its_domains"])


# --------------------------------------------------------------------------- the census


def test_every_mutant_is_killed() -> None:
    tests = {name for name in globals() if name.startswith("test_")}
    assert set(KILLS) <= tests, set(KILLS) - tests
    named = {name for names in KILLS.values() for name in names}
    assert named == set(MUTANTS) - {"identity"}


def test_every_registered_mutant_changes_the_source_and_parses() -> None:
    for name, transform in MUTANTS.items():
        mutated = transform(SOURCE)
        assert (mutated == SOURCE) == (name == "identity"), name
        ast.parse(mutated)


def test_module_imports_are_pure_l0() -> None:
    tree = ast.parse(SOURCE)
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is not None
            imported.add(node.module)
    assert imported == {
        "collections.abc",
        "dataclasses",
        "decimal",
        "enum",
        "itertools",
        "typing",
        "pydantic",
        "trader_domain.lab_gate",
        "trader_domain.lab_records",
        "trader_domain.lab_spec",
        "trader_domain.lab_splits",
        "trader_domain.lab_vocab",
        "trader_domain.learn_stats",
    }
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not calls & {"open", "float", "print", "input", "hash", "id", "round"}
