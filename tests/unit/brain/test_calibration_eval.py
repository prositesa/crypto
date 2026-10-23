"""Offline calibration evaluation: raw against mapped on held-out days (task DQ-CAL-EVAL, B3).

Synthetic sets with known answers. The over-confident brain of test_calibration says 90 percent
UP and is right 60 percent of the time: on the days it had not seen, the mapped forecasts score a
lower Brier, log loss, ECE and Murphy REL than the raw ones. The mapped side is exactly the
walk-forward of brain_calibration on the same rows (same folds, same fitter, same gain); labels
not known when a day began never map it; the floors 150, 30 and 0.002 are the existing ones and
are inclusive; unqualified evidence never recommends a map; the report hash ignores the order of
the rows. Rows that cannot donate calibration data (a label from the future, EXCLUDED_LATE, VOID,
PENDING, an ABSTAIN or a technical failure) are refused, not dropped.
"""

import ast
import inspect
from collections.abc import Callable, Sequence
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Final

import pytest

import trader_domain
from tests.unit.brain.score_builders import DOWN, FLAT, T0, UP, cell, observation
from trader_domain.brain_calibration import (
    MIN_GAIN_NATS,
    CalibrationPrior,
    CalibrationRow,
    CalibrationSource,
    CellCalibration,
    calibrate_cell,
    fit_power,
    power_map,
    walk_forward,
)
from trader_domain.brain_calibration_eval import (
    EVAL_SCHEMA_ID,
    UNQUALIFIED,
    CalibrationEvalError,
    CalibrationEvaluation,
    EvalFold,
    EvalRefusal,
    EvidenceQualification,
    HeldOutEvaluation,
    evaluate_calibration,
)
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_pack import INSUFFICIENT_DATA, Calibration, CalibrationBucket
from trader_domain.brain_scoring import (
    CellScore,
    Probs,
    ScoreCell,
    ScoredForecast,
    ScoreKind,
    cell_score,
    confidence_review,
)
from trader_domain.brain_targets import DAY_MS, HOUR_MS, MINUTE_MS, LabelStatus

F = Fraction
QUALIFIED: Final = EvidenceQualification.QUALIFIED
NOT_QUALIFIED: Final = EvidenceQualification.UNQUALIFIED
ROWS_PER_DAY: Final = 40
STEP_MS: Final = DAY_MS // ROWS_PER_DAY
OVERCONFIDENT: Final = (F(9, 10), F(1, 20), F(1, 20))
CALIBRATED: Final = (F(3, 5), F(1, 5), F(1, 5))
SIXTY_TWENTY_TWENTY: Final = (UP,) * 6 + (FLAT,) * 2 + (DOWN,) * 2
STATED_PCT: Final = 90
START: Final = T0 - T0 % DAY_MS
"""The first UTC day boundary at or before T0: walk-forward folds are UTC days."""
AS_OF: Final = START + 40 * DAY_MS
LATER: Final = START + 12 * HOUR_MS
CADENCE_S: Final = 3_600
CELL: Final = cell()
"""Horizon 1h at a 1h cadence: HAC lag 0, so the n_eff of a single symbol is its row count."""
FOUR_HOUR: Final = cell(horizon_s=14_400)
"""Horizon 4h at a 1h cadence: HAC lag 3, so the n_eff is below the row count."""


def forecast(
    cycle_ms: int,
    index: int,
    probs: Probs = OVERCONFIDENT,
    *,
    lag_ms: int = HOUR_MS,
    symbol: str = "BTCUSDT",
) -> ScoredForecast:
    """A FORECAST row stating 90 percent; the outcome is entry ``index`` of the 60/20/20 cycle."""
    row = observation(
        cycle_ms,
        SIXTY_TWENTY_TWENTY[index % len(SIXTY_TWENTY_TWENTY)],
        probs,
        symbol=symbol,
        resolved_ms=cycle_ms + lag_ms,
    )
    return replace(row, confidence_pct=STATED_PCT)


def daily(
    probs: Probs = OVERCONFIDENT,
    *,
    days: int = 10,
    lag_ms: int = HOUR_MS,
    symbol: str = "BTCUSDT",
) -> list[ScoredForecast]:
    """``ROWS_PER_DAY`` rows a day from START, each labelled ``lag_ms`` after its cycle."""
    return [
        forecast(START + index * STEP_MS, index, probs, lag_ms=lag_ms, symbol=symbol)
        for index in range(days * ROWS_PER_DAY)
    ]


def on_day(day: int, count: int) -> list[ScoredForecast]:
    """``count`` (at most 160) rows on UTC day ``day``, nine minutes apart, labelled a minute
    later: every one of them is known before the next day begins."""
    base = START + day * DAY_MS
    return [
        forecast(base + index * 9 * MINUTE_MS, index, lag_ms=MINUTE_MS) for index in range(count)
    ]


def evaluate(
    rows: Sequence[ScoredForecast],
    *,
    target: ScoreCell = CELL,
    qualification: EvidenceQualification = QUALIFIED,
    prior: CalibrationPrior | None = None,
    as_of_ms: int = AS_OF,
) -> CalibrationEvaluation:
    return evaluate_calibration(
        target,
        rows,
        as_of_ms=as_of_ms,
        cadence_s=CADENCE_S,
        qualification=qualification,
        prior=prior,
    )


def scored(rows: Sequence[ScoredForecast], target: ScoreCell = CELL) -> CellScore:
    return cell_score(target, rows, as_of_ms=AS_OF, cadence_s=CADENCE_S)


def calibration_row(item: ScoredForecast) -> CalibrationRow:
    assert item.probs is not None
    assert item.outcome is not None
    return CalibrationRow(
        cycle_ms=item.cycle_ms,
        symbol=item.symbol,
        resolved_ms=item.resolved_ms,
        probs=item.probs,
        outcome=item.outcome,
    )


def held(report: CalibrationEvaluation) -> HeldOutEvaluation:
    assert isinstance(report.held_out, HeldOutEvaluation)
    return report.held_out


def recommended(report: CalibrationEvaluation) -> CellCalibration:
    assert isinstance(report.recommendation, CellCalibration)
    return report.recommendation


@cache
def overconfident(qualification: EvidenceQualification) -> CalibrationEvaluation:
    """Ten days of the over-confident brain (computed once per qualification)."""
    return evaluate(daily(), qualification=qualification)


# --- raw against mapped -------------------------------------------------------------------------


def test_an_overconfident_cell_is_softened_on_days_it_had_not_seen() -> None:
    report = overconfident(QUALIFIED)
    assert report.schema_id == EVAL_SCHEMA_ID
    assert report.cohort.score.n_forecast == 10 * ROWS_PER_DAY
    held_out = held(report)
    # Day 4 is the first with 150 labels known when it began (159: the row of 23:24 on day 3
    # resolves at 00:24); its map is fitted on those rows alone.
    assert [(fold.start_ms - START) // DAY_MS for fold in held_out.folds] == [4, 5, 6, 7, 8, 9]
    assert [fold.a for fold in held_out.folds] == [Decimal("0.39")] + [Decimal("0.38")] * 5
    assert held_out.eval_rows == 6 * ROWS_PER_DAY
    raw, mapped = held_out.raw.score, held_out.mapped.score
    # Hand arithmetic: Brier (6 x 0.015 + 4 x 1.715) / 10; log loss (6 ln(10/9) + 4 ln 20) / 10
    # with each row's log loss at 1E-9; ECE |0.6 - 0.9|; REL (0.9-0.6)^2 + 2 x (0.05-0.2)^2.
    assert (raw.mean_brier, raw.mean_log_loss, raw.ece, raw.murphy_rel) == (
        Decimal("0.695"),
        Decimal("1.261509219"),
        Decimal("0.3"),
        Decimal("0.135"),
    )
    for name in ("mean_brier", "mean_log_loss", "ece", "murphy_rel"):
        assert getattr(mapped, name) < getattr(raw, name), name
    assert mapped.murphy_unc == raw.murphy_unc
    assert held_out.gain_nats >= MIN_GAIN_NATS
    calibration = recommended(report)
    assert (calibration.source, calibration.a) == (CalibrationSource.FITTED, Decimal("0.38"))
    assert (calibration.eval_rows, calibration.gain_nats) == (
        held_out.eval_rows,
        held_out.gain_nats,
    )


def test_the_map_keeps_the_stated_confidence_buckets() -> None:
    """A power map rewrites no stated confidence and keeps the top class: the stated-against-
    realised buckets of the mapped rows are those of the raw rows (90 stated, 60 realised)."""
    held_out = held(overconfident(QUALIFIED))
    bucket = CalibrationBucket(low_pct=90, high_pct=100, stated_pct=90, realised_pct=60, n=240)
    expected = Calibration(n_eff=240, buckets=(bucket,))
    assert held_out.raw.reliability == held_out.mapped.reliability == expected


def test_the_mapped_side_is_the_walk_forward_of_the_same_rows() -> None:
    rows = daily()
    report = overconfident(QUALIFIED)
    held_out = held(report)
    walk = walk_forward([calibration_row(item) for item in rows], min_rows=150)
    assert (held_out.eval_rows, held_out.gain_nats) == (walk.eval_rows, walk.gain_nats)
    raw: list[ScoredForecast] = []
    mapped: list[ScoredForecast] = []
    for fold in held_out.folds:
        train = [calibration_row(item) for item in rows if item.resolved_ms <= fold.start_ms]
        assert (fold.train_rows, fold.a) == (len(train), fit_power(train))
        day = [item for item in rows if fold.start_ms <= item.cycle_ms < fold.start_ms + DAY_MS]
        assert fold.test_rows == len(day)
        raw += day
        mapped += [
            replace(item, probs=power_map(calibration_row(item).probs, fold.a)) for item in day
        ]
    assert held_out.raw.score == scored(raw)
    assert held_out.mapped.score == scored(mapped)
    # The exact log scores agree with the walk-forward, which computes in floats and quantises
    # each mean to 1E-9.
    raw_log, mapped_log = held_out.raw.score.mean_log_loss, held_out.mapped.score.mean_log_loss
    assert raw_log is not None
    assert mapped_log is not None
    assert abs(raw_log - mapped_log - held_out.gain_nats) <= Decimal("1E-6")


def test_the_cohort_and_the_recommendation_come_from_the_same_rows() -> None:
    rows = daily()
    report = overconfident(QUALIFIED)
    score = scored(rows)
    assert report.cohort.score == score
    assert report.cohort.reliability == confidence_review(
        rows, as_of_ms=AS_OF, n_eff=score.skill_all.n_eff
    )
    assert report.recommendation == calibrate_cell(
        CELL,
        [calibration_row(item) for item in rows],
        n_eff=score.skill_all.n_eff,
        as_of_ms=AS_OF,
    )


def test_n_eff_is_the_scored_n_eff_and_not_the_row_count() -> None:
    """Four-hour forecasts every hour overlap (HAC lag 3): 240 rows are worth n_eff 123.87, below
    150, although the rows alone would allow walk-forward days. n_eff decides, the prior counts
    towards it (C32), and n_eff 150 exactly is enough."""
    rows = daily(days=6, lag_ms=4 * HOUR_MS)
    own = scored(rows, FOUR_HOUR).skill_all.n_eff
    assert own == Decimal("123.870967742")
    assert walk_forward([calibration_row(item) for item in rows], min_rows=150).eval_rows == 80
    thin = evaluate(rows, target=FOUR_HOUR)
    assert thin.cohort.score.skill_all.n_eff == own
    assert thin.held_out == INSUFFICIENT_DATA
    calibration = recommended(thin)
    assert (calibration.source, calibration.n_eff, calibration.gain_nats) == (
        CalibrationSource.IDENTITY,
        own,
        None,
    )
    at_floor = evaluate(
        rows, target=FOUR_HOUR, prior=CalibrationPrior(a=Decimal("0.5"), n_eff=150 - own)
    )
    assert recommended(at_floor).n_eff == 150
    assert held(at_floor).eval_rows == 80
    below = CalibrationPrior(a=Decimal("0.5"), n_eff=150 - own - Decimal("1E-9"))
    short = evaluate(rows, target=FOUR_HOUR, prior=below)
    assert short.held_out == INSUFFICIENT_DATA
    assert (recommended(short).source, recommended(short).a) == (
        CalibrationSource.PRIOR,
        Decimal("0.5"),
    )


# --- folds: no leakage, the existing floors ------------------------------------------------------


def test_labels_not_known_when_a_day_began_never_map_it() -> None:
    """Five calibrated days, then an over-confident one. Day 5 is mapped by the calibrated days
    only (a = 1.01); its own labels, had they trained it, would have softened it to 0.68."""
    rows = [
        forecast(START + index * STEP_MS, index, CALIBRATED if index < 200 else OVERCONFIDENT)
        for index in range(240)
    ]
    report = evaluate(rows)
    held_out = held(report)
    assert [
        ((fold.start_ms - START) // DAY_MS, fold.train_rows, fold.a) for fold in held_out.folds
    ] == [(4, 159, Decimal("1.01")), (5, 199, Decimal("1.01"))]
    leaked = [calibration_row(item) for item in rows if item.resolved_ms <= START + 6 * DAY_MS]
    assert fit_power(leaked) == Decimal("0.68")
    # That map does not help the over-confident day: the evaluation says so and the identity
    # stays (gain below 0.002 nats).
    mapped_log, raw_log = held_out.mapped.score.mean_log_loss, held_out.raw.score.mean_log_loss
    assert mapped_log is not None
    assert raw_log is not None
    assert mapped_log > raw_log
    assert held_out.gain_nats < MIN_GAIN_NATS
    assert (recommended(report).source, recommended(report).a) == (
        CalibrationSource.IDENTITY,
        Decimal(1),
    )


def test_labels_resolved_too_late_for_every_day_give_insufficient_data() -> None:
    late = evaluate(daily(lag_ms=20 * DAY_MS))
    assert late.cohort.score.skill_all.n_eff == 400
    assert late.held_out == INSUFFICIENT_DATA
    assert (recommended(late).source, recommended(late).gain_nats) == (
        CalibrationSource.IDENTITY,
        None,
    )


def test_a_day_is_mapped_once_150_labels_were_known_when_it_began() -> None:
    """Day 1 begins with 149 known labels and is not mapped; day 2 begins with 150 and is."""
    rows = on_day(0, 149) + on_day(1, 1) + on_day(2, 40)
    held_out = held(evaluate(rows))
    assert [(fold.start_ms, fold.train_rows, fold.test_rows) for fold in held_out.folds] == [
        (START + 2 * DAY_MS, 150, 40)
    ]
    assert held_out.eval_rows == 40


@pytest.mark.parametrize("count", [29, 30])
def test_held_out_buckets_are_shown_from_n_eff_30_of_the_held_out_rows(count: int) -> None:
    """AMENDMENT 3 (c): the buckets need n_eff 30 of the rows they describe; the whole cohort's
    n_eff (179 or 180) does not lend them any."""
    report = evaluate(on_day(0, 150) + on_day(1, count))
    assert isinstance(report.cohort.reliability, Calibration)
    held_out = held(report)
    assert held_out.eval_rows == count
    bucket = CalibrationBucket(low_pct=90, high_pct=100, stated_pct=90, realised_pct=60, n=30)
    for side in (held_out.raw, held_out.mapped):
        assert side.score.skill_all.n_eff == count
        if count < 30:
            assert side.reliability == INSUFFICIENT_DATA
        else:
            assert side.reliability == Calibration(n_eff=30, buckets=(bucket,))


def test_a_thin_cell_is_insufficient_data_and_keeps_the_identity_or_the_prior() -> None:
    rows = on_day(0, 20)
    report = evaluate(rows)
    assert report.cohort.score.skill_all.n_eff == 20
    assert report.cohort.reliability == INSUFFICIENT_DATA
    assert report.held_out == INSUFFICIENT_DATA
    calibration = recommended(report)
    assert (calibration.source, calibration.a, calibration.n_eff, calibration.gain_nats) == (
        CalibrationSource.IDENTITY,
        Decimal(1),
        Decimal(20),
        None,
    )
    prior = CalibrationPrior(a=Decimal("0.5"), n_eff=Decimal(30))
    inherited = recommended(evaluate(rows, prior=prior))
    assert (inherited.source, inherited.a, inherited.n_eff) == (
        CalibrationSource.PRIOR,
        Decimal("0.5"),
        Decimal(50),
    )
    assert evaluate(rows, qualification=NOT_QUALIFIED).recommendation == UNQUALIFIED
    empty = evaluate([])
    assert (empty.cohort.score.n_forecast, empty.held_out) == (0, INSUFFICIENT_DATA)
    assert recommended(empty).source is CalibrationSource.IDENTITY


# --- qualification ------------------------------------------------------------------------------


def test_unqualified_evidence_never_yields_a_recommendation() -> None:
    qualified, unqualified = overconfident(QUALIFIED), overconfident(NOT_QUALIFIED)
    assert recommended(qualified).source is CalibrationSource.FITTED
    assert unqualified.recommendation == UNQUALIFIED
    assert unqualified.qualification is NOT_QUALIFIED
    # The same evaluation, without the map it would recommend.
    assert unqualified.held_out == qualified.held_out
    assert unqualified.cohort == qualified.cohort
    assert unqualified.cohort_sha256 == qualified.cohort_sha256
    assert unqualified.sha256() != qualified.sha256()
    fields = dict(qualified)
    with pytest.raises(ValueError, match="QUALIFIED evidence and only for it"):
        CalibrationEvaluation(**{**fields, "qualification": NOT_QUALIFIED})
    with pytest.raises(ValueError, match="QUALIFIED evidence and only for it"):
        CalibrationEvaluation(**{**fields, "recommendation": UNQUALIFIED})


@pytest.mark.parametrize("flag", [True, "QUALIFIED", None])
def test_the_qualification_is_an_explicit_flag(flag: object) -> None:
    with pytest.raises(CalibrationEvalError) as refused:
        evaluate_calibration(
            CELL,
            on_day(0, 3),
            as_of_ms=AS_OF,
            cadence_s=CADENCE_S,
            qualification=flag,  # type: ignore[arg-type]
        )
    assert (refused.value.code, refused.value.position) == (EvalRefusal.INPUT, None)
    with pytest.raises(TypeError, match="qualification"):
        evaluate_calibration(CELL, on_day(0, 3), as_of_ms=AS_OF, cadence_s=CADENCE_S)  # type: ignore[call-arg]


# --- refusals -----------------------------------------------------------------------------------


def _pending() -> ScoredForecast:
    """A PENDING row as a forger would build it: ScoredForecast itself refuses PENDING."""
    row = forecast(LATER, 0)
    object.__setattr__(row, "label", LabelStatus.PENDING)
    return row


REFUSED: Final[dict[str, tuple[Callable[[], ScoredForecast], EvalRefusal]]] = {
    "future": (lambda: replace(forecast(LATER, 0), resolved_ms=AS_OF + 1), EvalRefusal.FUTURE),
    "late": (
        lambda: observation(LATER, None, label=LabelStatus.EXCLUDED_LATE),
        EvalRefusal.LATE,
    ),
    "void": (lambda: observation(LATER, None, label=LabelStatus.VOID), EvalRefusal.VOID),
    "pending": (_pending, EvalRefusal.PENDING),
    "abstain": (lambda: observation(LATER, UP, kind=ScoreKind.ABSTAIN), EvalRefusal.NOT_FORECAST),
    "failed": (lambda: observation(LATER, UP, kind=ScoreKind.FAILED), EvalRefusal.NOT_FORECAST),
    "duplicate": (lambda: forecast(START, 5), EvalRefusal.DUPLICATE),
}


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_a_row_that_cannot_donate_calibration_data_is_refused(case: str) -> None:
    build, code = REFUSED[case]
    for qualification in EvidenceQualification:
        with pytest.raises(CalibrationEvalError) as refused:
            evaluate([*on_day(0, 3), build()], qualification=qualification)
        assert (refused.value.code, refused.value.position) == (code, 3)
        assert str(refused.value) == f"calibration evaluation refused: {code.value} at row 3"


def test_a_pending_label_cannot_even_be_built() -> None:
    with pytest.raises(ValueError, match="PENDING"):
        observation(LATER, None, label=LabelStatus.PENDING)


def test_a_label_resolved_exactly_at_as_of_is_used() -> None:
    rows = on_day(0, 3)
    known = rows[-1].resolved_ms
    assert evaluate(rows, as_of_ms=known).cohort.score.n_forecast == 3
    with pytest.raises(CalibrationEvalError) as refused:
        evaluate(rows, as_of_ms=known - 1)
    assert (refused.value.code, refused.value.position) == (EvalRefusal.FUTURE, 2)


@pytest.mark.parametrize(
    "change",
    [
        {"cell": None},
        {"cell": CELL.model_dump()},
        {"prior": calibrate_cell(CELL, [], n_eff=Decimal(0), as_of_ms=AS_OF)},
        {"as_of_ms": -1},
        {"as_of_ms": True},
        {"as_of_ms": MAX_INT64 + 1},
        {"cadence_s": 0},
        {"half_life_days": 0},
        {"observations": iter(on_day(0, 3))},
        {"observations": "rows"},
        {"observations": [calibration_row(forecast(START, 0))]},
    ],
)
def test_the_arguments_are_checked(change: dict[str, object]) -> None:
    arguments: dict[str, object] = {
        "cell": CELL,
        "observations": on_day(0, 3),
        "as_of_ms": AS_OF,
        "cadence_s": CADENCE_S,
        "qualification": QUALIFIED,
        "prior": None,
        "half_life_days": 30,
    } | change
    with pytest.raises(CalibrationEvalError) as refused:
        evaluate_calibration(**arguments)  # type: ignore[arg-type]
    assert refused.value.code is EvalRefusal.INPUT
    assert refused.value.position in (None, 0)


# --- the report and its hash --------------------------------------------------------------------


def test_the_hash_ignores_the_order_of_the_rows_and_covers_every_row() -> None:
    rows = daily(days=3) + daily(days=3, symbol="ETHUSDT")
    base = evaluate(rows)
    assert held(base).folds[0].start_ms == START + 2 * DAY_MS
    for order in (
        rows[::-1],
        rows[1::2] + rows[::2],
        sorted(rows, key=lambda item: (item.symbol, -item.cycle_ms)),
    ):
        other = evaluate(order)
        assert other.canonical() == base.canonical()
        assert other.sha256() == base.sha256()
    for changed in (
        replace(rows[7], outcome=DOWN),
        replace(rows[7], confidence_pct=91),
        replace(rows[7], resolved_ms=rows[7].resolved_ms + 1),
    ):
        other = evaluate([*rows[:7], changed, *rows[8:]])
        assert other.cohort_sha256 != base.cohort_sha256
        assert other.sha256() != base.sha256()


def test_the_report_refuses_parts_that_do_not_fit_together() -> None:
    report = overconfident(QUALIFIED)
    held_out = held(report)
    fold = dict(held_out.folds[0])
    with pytest.raises(ValueError, match="UTC day boundary"):
        EvalFold(**{**fold, "start_ms": START + 4 * DAY_MS + 1})
    with pytest.raises(ValueError, match="grid"):
        EvalFold(**{**fold, "a": Decimal("0.385")})
    parts = dict(held_out)
    with pytest.raises(ValueError, match="increasing"):
        HeldOutEvaluation(**{**parts, "folds": held_out.folds[::-1]})
    with pytest.raises(ValueError, match="eval_rows rows in total"):
        HeldOutEvaluation(**{**parts, "eval_rows": held_out.eval_rows - 1})
    with pytest.raises(ValueError, match="both score"):
        HeldOutEvaluation(**{**parts, "mapped": report.cohort})
    fields = dict(report)
    with pytest.raises(ValueError, match="cohort is scored"):
        CalibrationEvaluation(**{**fields, "as_of_ms": AS_OF + 1})
    other = calibrate_cell(FOUR_HOUR, [], n_eff=Decimal(0), as_of_ms=AS_OF)
    with pytest.raises(ValueError, match="recommendation is for"):
        CalibrationEvaluation(**{**fields, "recommendation": other})
    assert CalibrationEvaluation(**fields) == report


# --- what may enter -----------------------------------------------------------------------------

MODULE: Final = Path(trader_domain.__file__).resolve().parent / "brain_calibration_eval.py"
PNL_WORDS: Final = ("pnl", "profit", "streak", "equity", "balance", "fill", "clock", "now")


def test_the_reducer_is_pure_reuses_the_kernels_and_takes_no_pnl() -> None:
    """No clock, no randomness, no I/O, no float and no logarithm of its own (the fit and the
    scores are brain_calibration's and brain_scoring's); no PnL or clock input (M57)."""
    tree = ast.parse(MODULE.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module or "")
        assert not (isinstance(node, ast.Constant) and isinstance(node.value, float))
        assert not (isinstance(node, ast.Name) and node.id == "float")
    assert imported == {
        "hashlib",
        "collections",
        "collections.abc",
        "dataclasses",
        "decimal",
        "enum",
        "typing",
        "pydantic",
        "trader_domain.brain_calibration",
        "trader_domain.brain_ids",
        "trader_domain.brain_pack",
        "trader_domain.brain_scoring",
        "trader_domain.brain_targets",
        "trader_domain.canonical_json",
    }
    parameters = tuple(inspect.signature(evaluate_calibration).parameters)
    assert parameters == (
        "cell",
        "observations",
        "as_of_ms",
        "cadence_s",
        "qualification",
        "prior",
        "half_life_days",
    )
    assert not any(word in name for name in parameters for word in PNL_WORDS)
