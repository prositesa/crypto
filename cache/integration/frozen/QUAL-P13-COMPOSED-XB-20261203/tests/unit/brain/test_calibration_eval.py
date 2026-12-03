"""Offline calibration evaluation: raw against mapped on held-out days (task DQ-CAL-EVAL, B3).

Synthetic sets with known answers. The over-confident brain of test_calibration says 90 percent
UP and is right 60 percent of the time: on the days it had not seen, the mapped forecasts score a
lower Brier, log loss, ECE and Murphy REL than the raw ones, and the paired log loss says by how
much and how surely. The mapped side is exactly the walk-forward of brain_calibration on the same
rows (same folds, same fitter, same gain, each forecast by its own map); labels not known when a
day began never map it, a label known exactly then does; the floors 150, 30 and 0.002 are the
existing ones and are inclusive, at the caller's cadence; the held-out rows have one
stated-confidence table, shown from the n_eff of the rows as forecast; unqualified evidence never
recommends a map; the report shows the prior and the total n_eff that met or missed the floor;
the report hash ignores the order of the rows and covers every row, field and section. Rows that
cannot donate calibration data (a label from the future, final before its window ended,
EXCLUDED_LATE, VOID, PENDING, an ABSTAIN or a technical failure) are refused, not dropped.
"""

import ast
import hashlib
import inspect
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, fields, replace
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
    PairedLogLoss,
    evaluate_calibration,
)
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_pack import (
    INSUFFICIENT_DATA,
    MAX_REVIEW_COUNT,
    Calibration,
    CalibrationBucket,
)
from trader_domain.brain_scoring import (
    CellScore,
    LossPoint,
    Probs,
    ScoreCell,
    ScoredForecast,
    ScoreKind,
    cell_score,
    confidence_review,
    diebold_mariano,
    log_loss3,
)
from trader_domain.brain_targets import DAY_MS, HOUR_MS, MINUTE_MS, LabelStatus
from trader_domain.canonical_json import canonical_bytes, canonical_sha256

F = Fraction
QUALIFIED: Final = EvidenceQualification.QUALIFIED
NOT_QUALIFIED: Final = EvidenceQualification.UNQUALIFIED
ROWS_PER_DAY: Final = 40
STEP_MS: Final = DAY_MS // ROWS_PER_DAY
OVERCONFIDENT: Final = (F(9, 10), F(1, 20), F(1, 20))
CALIBRATED: Final = (F(3, 5), F(1, 5), F(1, 5))
MIXED: Final = (F(1, 2), F(3, 10), F(1, 5))
SKEWED: Final = (F(1, 5), F(1, 5), F(3, 5))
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
    """``count`` (at most 150) rows on UTC day ``day``, nine minutes apart, each labelled when its
    1h window ends: every one of them is known before the next day begins."""
    base = START + day * DAY_MS
    return [forecast(base + index * 9 * MINUTE_MS, index) for index in range(count)]


def overlapping(day: int, count: int, *, per_day: int, first: int = 0) -> list[ScoredForecast]:
    """``count`` 4h forecasts on UTC day ``day``, ``per_day`` to a day, each labelled when its
    window ends. Row ``i`` (counted from ``first``) is MIXED in the first five of every fifteen
    and over-confident otherwise; its outcome follows the 60/20/20 cycle in blocks of four."""
    rows: list[ScoredForecast] = []
    for offset in range(count):
        index = first + offset
        cycle_ms = START + day * DAY_MS + offset * (DAY_MS // per_day)
        probs = OVERCONFIDENT if (index // 5) % 3 else MIXED
        rows.append(forecast(cycle_ms, index // 4, probs, lag_ms=4 * HOUR_MS))
    return rows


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


def raw_and_mapped(
    rows: Sequence[ScoredForecast], held_out: HeldOutEvaluation
) -> tuple[list[ScoredForecast], list[ScoredForecast]]:
    """The rows of the held-out days as forecast, and as their fold's map maps each of them."""
    raw: list[ScoredForecast] = []
    mapped: list[ScoredForecast] = []
    for fold in held_out.folds:
        day = [item for item in rows if fold.start_ms <= item.cycle_ms < fold.start_ms + DAY_MS]
        raw += day
        mapped += [
            replace(item, probs=power_map(calibration_row(item).probs, fold.a)) for item in day
        ]
    return raw, mapped


def paired(
    raw: Sequence[ScoredForecast], mapped: Sequence[ScoredForecast], *, lag: int
) -> PairedLogLoss | None:
    """brain_scoring's Diebold-Mariano of the two log-loss series."""

    def losses(rows: Sequence[ScoredForecast]) -> list[LossPoint]:
        return [
            LossPoint(row.cycle_ms, row.symbol, log_loss3(row.probs, row.outcome))
            for row in map(calibration_row, rows)
        ]

    test = diebold_mariano(losses(raw), losses(mapped), lag)
    if test is None:
        return None
    return PairedLogLoss(n=test.n, mean_diff=test.mean_diff, stat=test.stat)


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
    raw, mapped = held_out.raw, held_out.mapped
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


def test_the_held_out_rows_have_one_stated_confidence_table() -> None:
    """A power map rewrites no stated confidence: the held-out rows have one stated-against-
    realised table, of the rows as forecast (90 stated, 60 realised)."""
    rows = daily()
    held_out = held(overconfident(QUALIFIED))
    bucket = CalibrationBucket(low_pct=90, high_pct=100, stated_pct=90, realised_pct=60, n=240)
    assert held_out.stated_confidence == Calibration(n_eff=240, buckets=(bucket,))
    raw, _ = raw_and_mapped(rows, held_out)
    assert held_out.stated_confidence == confidence_review(
        raw, as_of_ms=AS_OF, n_eff=held_out.raw.skill_all.n_eff
    )


@pytest.mark.parametrize(
    ("count", "raw_n_eff", "mapped_n_eff", "shown"),
    [
        (100, "29.801311755", "30.365694471", INSUFFICIENT_DATA),
        (
            104,
            "31.953862837",
            "32.490210038",
            Calibration(
                n_eff=31,
                buckets=(
                    CalibrationBucket(
                        low_pct=90, high_pct=100, stated_pct=90, realised_pct=66, n=104
                    ),
                ),
            ),
        ),
    ],
)
def test_the_held_out_stated_confidence_is_shown_from_the_n_eff_of_the_raw_rows(
    count: int, raw_n_eff: str, mapped_n_eff: str, shown: object
) -> None:
    """Four-hour forecasts every hour overlap (HAC lag 3), and the map changes the n_eff of the
    skill series: the mapped rows would pass n_eff 30 (or count one more) where the raw ones do
    not. The one table of those rows is gated and counted by the n_eff of the rows as forecast."""
    rows = overlapping(0, 400, per_day=400) + overlapping(1, count, per_day=200, first=3)
    held_out = held(evaluate(rows, target=FOUR_HOUR))
    assert [(fold.start_ms - START) // DAY_MS for fold in held_out.folds] == [1]
    assert (held_out.raw.skill_all.n_eff, held_out.mapped.skill_all.n_eff) == (
        Decimal(raw_n_eff),
        Decimal(mapped_n_eff),
    )
    assert held_out.stated_confidence == shown


def test_the_mapped_side_is_the_walk_forward_of_the_same_rows() -> None:
    rows = daily()
    report = overconfident(QUALIFIED)
    held_out = held(report)
    walk = walk_forward([calibration_row(item) for item in rows], min_rows=150)
    assert (held_out.eval_rows, held_out.gain_nats) == (walk.eval_rows, walk.gain_nats)
    for fold in held_out.folds:
        train = [calibration_row(item) for item in rows if item.resolved_ms <= fold.start_ms]
        assert (fold.train_rows, fold.a) == (len(train), fit_power(train))
        day = [item for item in rows if fold.start_ms <= item.cycle_ms < fold.start_ms + DAY_MS]
        assert fold.test_rows == len(day)
    raw, mapped = raw_and_mapped(rows, held_out)
    assert held_out.raw == scored(raw)
    assert held_out.mapped == scored(mapped)
    # The exact log scores agree with the walk-forward, which computes in floats and quantises
    # each mean to 1E-9.
    raw_log, mapped_log = held_out.raw.mean_log_loss, held_out.mapped.mean_log_loss
    assert raw_log is not None
    assert mapped_log is not None
    assert abs(raw_log - mapped_log - held_out.gain_nats) <= Decimal("1E-6")


def test_each_forecast_of_a_day_is_mapped_by_its_own_probabilities() -> None:
    """Three different forecasts on every day: each is mapped from its own probabilities."""
    kinds = (OVERCONFIDENT, CALIBRATED, SKEWED)
    rows = [forecast(START + index * STEP_MS, index, kinds[index % 3]) for index in range(400)]
    held_out = held(evaluate(rows))
    assert any(fold.a != 1 for fold in held_out.folds)
    raw, mapped = raw_and_mapped(rows, held_out)
    assert {item.probs for item in raw} == set(kinds)
    assert len({item.probs for item in mapped}) == 3 * len({fold.a for fold in held_out.folds})
    assert held_out.mapped == scored(mapped)
    assert held_out.paired_log_loss == paired(raw, mapped, lag=0)


def test_the_raw_and_the_mapped_log_loss_are_paired_on_the_same_rows() -> None:
    """Diebold-Mariano over the held-out log loss with the cell's HAC lag (0 for 1h forecasts at
    a 1h cadence, 3 for 4h ones): the uncertainty of the difference, reported as it comes."""
    rows = daily()
    held_out = held(overconfident(QUALIFIED))
    raw, mapped = raw_and_mapped(rows, held_out)
    pairs = held_out.paired_log_loss
    assert pairs is not None
    assert pairs == paired(raw, mapped, lag=0)
    assert pairs.n == held_out.eval_rows == 240
    assert pairs.stat > 0
    raw_log, mapped_log = held_out.raw.mean_log_loss, held_out.mapped.mean_log_loss
    assert raw_log is not None
    assert mapped_log is not None
    assert abs(pairs.mean_diff - (raw_log - mapped_log)) <= Decimal("2E-9")
    rows = overlapping(0, 400, per_day=400) + overlapping(1, 104, per_day=200, first=3)
    four_hour = held(evaluate(rows, target=FOUR_HOUR))
    raw, mapped = raw_and_mapped(rows, four_hour)
    assert four_hour.paired_log_loss == paired(raw, mapped, lag=3)
    assert four_hour.paired_log_loss != paired(raw, mapped, lag=0)
    one_day = held(evaluate(on_day(0, 150) + on_day(1, 1)))
    assert (one_day.eval_rows, one_day.paired_log_loss) == (1, None)


def test_the_cohort_and_the_recommendation_come_from_the_same_rows() -> None:
    rows = daily()
    report = overconfident(QUALIFIED)
    score = scored(rows)
    assert report.cohort.score == score
    assert report.cohort.stated_confidence == confidence_review(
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
    assert (thin.prior, thin.total_n_eff, thin.held_out) == (None, own, INSUFFICIENT_DATA)
    calibration = recommended(thin)
    assert (calibration.source, calibration.n_eff, calibration.gain_nats) == (
        CalibrationSource.IDENTITY,
        own,
        None,
    )
    lift = CalibrationPrior(a=Decimal("0.5"), n_eff=150 - own)
    at_floor = evaluate(rows, target=FOUR_HOUR, prior=lift)
    floor = Decimal(150)
    assert (at_floor.prior, at_floor.total_n_eff, recommended(at_floor).n_eff) == (
        lift,
        floor,
        floor,
    )
    assert held(at_floor).eval_rows == 80
    below = CalibrationPrior(a=Decimal("0.5"), n_eff=150 - own - Decimal("1E-9"))
    short = evaluate(rows, target=FOUR_HOUR, prior=below)
    assert (short.prior, short.total_n_eff) == (below, Decimal("149.999999999"))
    assert short.held_out == INSUFFICIENT_DATA
    assert (recommended(short).source, recommended(short).a) == (
        CalibrationSource.PRIOR,
        Decimal("0.5"),
    )


def test_the_callers_cadence_decides_n_eff_and_so_the_150_floor() -> None:
    """Hourly forecasts at a 15-minute cadence overlap (HAC lag 3): 240 rows are n_eff 123.87,
    so the cell keeps the identity although at a 1h cadence they would be fitted."""
    rows = daily(days=6)
    report = evaluate_calibration(
        CELL, rows, as_of_ms=AS_OF, cadence_s=900, qualification=QUALIFIED
    )
    assert report.cohort.score.skill_all.n_eff == Decimal("123.870967742")
    assert report.held_out == INSUFFICIENT_DATA
    assert recommended(report).source is CalibrationSource.IDENTITY
    assert recommended(evaluate(rows)).source is CalibrationSource.FITTED


def test_the_callers_cadence_and_half_life_reach_every_score() -> None:
    rows = daily()
    report = evaluate_calibration(
        CELL, rows, as_of_ms=AS_OF, cadence_s=900, qualification=QUALIFIED, half_life_days=2
    )
    assert report.cohort.score == cell_score(
        CELL, rows, as_of_ms=AS_OF, cadence_s=900, half_life_days=2
    )
    held_out = held(report)
    raw, mapped = raw_and_mapped(rows, held_out)
    for side, part in ((held_out.raw, raw), (held_out.mapped, mapped)):
        assert side == cell_score(CELL, part, as_of_ms=AS_OF, cadence_s=900, half_life_days=2)
    assert held_out.paired_log_loss == paired(raw, mapped, lag=3)
    assert held_out.paired_log_loss != paired(raw, mapped, lag=0)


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
    mapped_log, raw_log = held_out.mapped.mean_log_loss, held_out.raw.mean_log_loss
    assert mapped_log is not None
    assert raw_log is not None
    assert mapped_log > raw_log
    assert held_out.gain_nats < MIN_GAIN_NATS
    assert (recommended(report).source, recommended(report).a) == (
        CalibrationSource.IDENTITY,
        Decimal(1),
    )


@pytest.mark.parametrize(
    ("late_ms", "expected"), [(0, [(1, 150, 40), (2, 190, 40)]), (1, [(2, 190, 40)])]
)
def test_a_label_resolved_at_the_day_start_counts_and_one_a_millisecond_later_does_not(
    late_ms: int, expected: list[tuple[int, int, int]]
) -> None:
    """The fold boundary of walk_forward is inclusive: the 150th label, final exactly at 00:00 of
    day 1, maps day 1; final a millisecond later, it maps only day 2."""
    boundary = forecast(START + DAY_MS - HOUR_MS, 0, lag_ms=HOUR_MS + late_ms)
    rows = [*on_day(0, 149), boundary, *on_day(1, 40), *on_day(2, 40)]
    held_out = held(evaluate(rows))
    assert [
        ((fold.start_ms - START) // DAY_MS, fold.train_rows, fold.test_rows)
        for fold in held_out.folds
    ] == expected
    walk = walk_forward([calibration_row(item) for item in rows], min_rows=150)
    assert (held_out.eval_rows, held_out.gain_nats) == (walk.eval_rows, walk.gain_nats)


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
    assert isinstance(report.cohort.stated_confidence, Calibration)
    held_out = held(report)
    assert held_out.eval_rows == count
    for side in (held_out.raw, held_out.mapped):
        assert side.skill_all.n_eff == count
    bucket = CalibrationBucket(low_pct=90, high_pct=100, stated_pct=90, realised_pct=60, n=30)
    if count < 30:
        assert held_out.stated_confidence == INSUFFICIENT_DATA
    else:
        assert held_out.stated_confidence == Calibration(n_eff=30, buckets=(bucket,))


def test_a_thin_cell_is_insufficient_data_and_keeps_the_identity_or_the_prior() -> None:
    rows = on_day(0, 20)
    report = evaluate(rows)
    assert report.cohort.score.skill_all.n_eff == 20
    assert report.cohort.stated_confidence == INSUFFICIENT_DATA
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


def test_unqualified_evidence_with_a_prior_still_recommends_nothing() -> None:
    prior = CalibrationPrior(a=Decimal("0.5"), n_eff=Decimal(30))
    report = evaluate(on_day(0, 20), qualification=NOT_QUALIFIED, prior=prior)
    assert report.recommendation == UNQUALIFIED


def test_the_report_shows_the_prior_and_the_total_n_eff_that_met_the_floor() -> None:
    """Unqualified 4h rows of n_eff 123.87 and a prior of n_eff 30: the held-out days are mapped
    from a total n_eff of 153.87, and the report says so, and which prior it was, in its content
    and its hash. Another prior of the same n_eff maps the same days and gives another hash."""
    rows = daily(days=6, lag_ms=4 * HOUR_MS)
    softer = CalibrationPrior(a=Decimal("0.5"), n_eff=Decimal(30))
    sharper = CalibrationPrior(a=Decimal("1.2"), n_eff=Decimal(30))
    alone, lifted, other = (
        evaluate(rows, target=FOUR_HOUR, qualification=NOT_QUALIFIED, prior=prior)
        for prior in (None, softer, sharper)
    )
    assert (alone.prior, alone.total_n_eff, alone.held_out) == (
        None,
        Decimal("123.870967742"),
        INSUFFICIENT_DATA,
    )
    assert (lifted.prior, lifted.total_n_eff) == (softer, Decimal("153.870967742"))
    assert held(lifted).eval_rows == 80
    assert alone.recommendation == lifted.recommendation == UNQUALIFIED
    # The rows and their score are the same; the prior, the total and the held-out days are not.
    assert (lifted.cohort, lifted.cohort_sha256) == (alone.cohort, alone.cohort_sha256)
    assert lifted.sha256() != alone.sha256()
    content = json.loads(lifted.canonical())
    assert (content["prior"], content["total_n_eff"]) == (
        {"a": "0.5", "n_eff": "30"},
        "153.870967742",
    )
    assert (other.held_out, other.total_n_eff) == (lifted.held_out, lifted.total_n_eff)
    assert other.sha256() != lifted.sha256()


def test_the_report_refuses_a_total_n_eff_or_held_out_days_its_prior_does_not_explain() -> None:
    rows = daily(days=6, lag_ms=4 * HOUR_MS)
    own = Decimal("123.870967742")
    lift = CalibrationPrior(a=Decimal("0.5"), n_eff=150 - own)
    report = evaluate(rows, target=FOUR_HOUR, qualification=NOT_QUALIFIED, prior=lift)
    assert isinstance(report.held_out, HeldOutEvaluation)
    fields = dict(report)
    assert CalibrationEvaluation(**fields) == report
    for change in ({"total_n_eff": Decimal("150.000000001")}, {"prior": None}):
        with pytest.raises(ValueError, match="total_n_eff is the cohort's n_eff plus the prior's"):
            CalibrationEvaluation(**{**fields, **change})
    below = CalibrationPrior(a=Decimal("0.5"), n_eff=150 - own - Decimal("1E-9"))
    for prior, total in ((None, own), (below, Decimal("149.999999999"))):
        with pytest.raises(ValueError, match="total_n_eff of 150 only"):
            CalibrationEvaluation(**{**fields, "prior": prior, "total_n_eff": total})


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
    "early": (lambda: forecast(LATER, 0, lag_ms=HOUR_MS - 1), EvalRefusal.EARLY),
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


def test_a_subclass_or_a_forged_kind_is_refused() -> None:
    """A lookalike class is not a ScoredForecast, and a row whose kind was forged to ABSTAIN
    after it was built (keeping its probabilities and outcome) is not a FORECAST."""

    @dataclass(frozen=True, slots=True)
    class Lookalike(ScoredForecast):
        pass

    row = forecast(LATER, 0)
    lookalike = Lookalike(**{field.name: getattr(row, field.name) for field in fields(row)})
    forged = forecast(LATER, 0)
    object.__setattr__(forged, "kind", ScoreKind.ABSTAIN)
    for extra, code in ((lookalike, EvalRefusal.INPUT), (forged, EvalRefusal.NOT_FORECAST)):
        with pytest.raises(CalibrationEvalError) as refused:
            evaluate([*on_day(0, 3), extra])
        assert (refused.value.code, refused.value.position) == (code, 3)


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


def test_a_label_final_before_the_window_of_the_cell_ended_is_refused() -> None:
    """No direction label is final before cycle + horizon (brain_targets): a label final an hour
    after its cycle is refused in a 4h cell; one final when the 4h window ends is used."""
    with pytest.raises(CalibrationEvalError) as refused:
        evaluate(on_day(0, 3), target=FOUR_HOUR)
    assert (refused.value.code, refused.value.position) == (EvalRefusal.EARLY, 0)
    exact = [forecast(LATER, 0, lag_ms=4 * HOUR_MS)]
    assert evaluate(exact, target=FOUR_HOUR).cohort.score.n_forecast == 1


def test_more_rows_than_a_review_counts_are_refused_before_any_is_read() -> None:
    row = forecast(LATER, 0)
    with pytest.raises(CalibrationEvalError) as refused:
        evaluate([row] * (MAX_REVIEW_COUNT + 1))
    assert (refused.value.code, refused.value.position) == (EvalRefusal.INPUT, None)
    with pytest.raises(CalibrationEvalError) as refused:
        evaluate([row] * MAX_REVIEW_COUNT)
    assert (refused.value.code, refused.value.position) == (EvalRefusal.DUPLICATE, 1)


def test_as_of_zero_is_a_valid_instant() -> None:
    assert evaluate([], as_of_ms=0).as_of_ms == 0


@pytest.mark.parametrize(
    ("change", "position"),
    [
        ({"cell": None}, None),
        ({"cell": CELL.model_dump()}, None),
        ({"prior": calibrate_cell(CELL, [], n_eff=Decimal(0), as_of_ms=AS_OF)}, None),
        ({"as_of_ms": -1}, None),
        ({"as_of_ms": True}, None),
        ({"as_of_ms": MAX_INT64 + 1}, None),
        ({"cadence_s": 0}, None),
        ({"cadence_s": True}, None),
        ({"cadence_s": MAX_INT64 + 1}, None),
        ({"half_life_days": 0}, None),
        ({"half_life_days": True}, None),
        ({"half_life_days": MAX_INT64 + 1}, None),
        ({"observations": iter(on_day(0, 3))}, None),
        ({"observations": "rows"}, None),
        ({"observations": b"rows"}, None),
        ({"observations": [calibration_row(forecast(START, 0))]}, 0),
    ],
)
def test_the_arguments_are_checked(change: dict[str, object], position: int | None) -> None:
    """A wrong argument is refused as a whole (no position); text and bytes are not rows."""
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
    assert (refused.value.code, refused.value.position) == (EvalRefusal.INPUT, position)


# --- the report and its hash --------------------------------------------------------------------


def test_the_hash_ignores_the_order_of_the_rows() -> None:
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


def test_the_cohort_hash_changes_with_every_field_of_a_row() -> None:
    rows = on_day(0, 3)
    base = evaluate(rows)
    for changed in (
        replace(rows[1], outcome=DOWN),
        replace(rows[1], confidence_pct=91),
        replace(rows[1], resolved_ms=rows[1].resolved_ms + 1),
        replace(rows[1], probs=CALIBRATED),
        replace(rows[1], clim=(F(1, 2), F(1, 4), F(1, 4))),
        replace(rows[1], cycle_ms=rows[1].cycle_ms - 1),
    ):
        other = evaluate([rows[0], changed, rows[2]])
        assert other.cohort_sha256 != base.cohort_sha256
        assert other.sha256() != base.sha256()
    # Another symbol scores alike; only the hash of the rows tells the two cohorts apart.
    renamed = evaluate([replace(item, symbol="ETHUSDT") for item in rows])
    assert renamed.cohort == base.cohort
    assert renamed.cohort_sha256 != base.cohort_sha256
    assert renamed.sha256() != base.sha256()


def test_the_cohort_hash_covers_every_row() -> None:
    rows = on_day(0, 3)
    base = evaluate(rows).cohort_sha256
    for index in range(len(rows)):
        changed = [*rows[:index], replace(rows[index], confidence_pct=91), *rows[index + 1 :]]
        assert evaluate(changed).cohort_sha256 != base, index
    assert evaluate(rows[:2]).cohort_sha256 != base
    assert evaluate(rows[1:]).cohort_sha256 != base


def test_the_cohort_hash_is_pinned_to_its_canonical_form() -> None:
    """Two symbols on two cycles, given in reverse: the hash is that of every row as one fixed
    object, in order of (cycle, symbol), each fraction as [numerator, denominator]."""
    first = on_day(0, 2)
    rows = first + [replace(item, symbol="ETHUSDT") for item in first]
    expected = tuple(
        {
            "cycle_ms": cycle_ms,
            "symbol": symbol,
            "kind": "FORECAST",
            "label": "RESOLVED",
            "resolved_ms": cycle_ms + HOUR_MS,
            "probs": ((9, 10), (1, 20), (1, 20)),
            "clim": ((1, 3), (1, 3), (1, 3)),
            "outcome": "UP",
            "confidence_pct": 90,
        }
        for cycle_ms in (START, START + 9 * MINUTE_MS)
        for symbol in ("BTCUSDT", "ETHUSDT")
    )
    digest = evaluate(rows[::-1]).cohort_sha256
    assert digest == canonical_sha256(expected)
    assert digest == "54a153cd2866384287b0a62222aa778b7ef9288ebd47e337727d2310e5067cb3"


def test_the_report_hash_is_the_sha256_of_every_section() -> None:
    report = overconfident(QUALIFIED)
    assert report.canonical() == canonical_bytes(report.model_dump(mode="python"))
    assert set(json.loads(report.canonical())) == set(CalibrationEvaluation.model_fields)
    assert report.sha256() == hashlib.sha256(report.canonical()).hexdigest()
    # The held-out days change the hash on their own...
    unqualified = overconfident(NOT_QUALIFIED)
    fields, parts = dict(unqualified), dict(held(unqualified))
    nudged = HeldOutEvaluation(**{**parts, "gain_nats": parts["gain_nats"] + Decimal("1E-9")})
    assert CalibrationEvaluation(**{**fields, "held_out": nudged}).sha256() != unqualified.sha256()

    # ... and so does the score of the cohort: the same rows at another half-life.
    def at(half_life_days: int) -> CalibrationEvaluation:
        return evaluate_calibration(
            CELL,
            on_day(0, 20),
            as_of_ms=AS_OF,
            cadence_s=CADENCE_S,
            qualification=NOT_QUALIFIED,
            half_life_days=half_life_days,
        )

    slow, fast = at(30), at(2)
    assert (slow.cohort_sha256, slow.total_n_eff, slow.held_out, slow.recommendation) == (
        fast.cohort_sha256,
        fast.total_n_eff,
        fast.held_out,
        fast.recommendation,
    )
    assert slow.cohort != fast.cohort
    assert slow.sha256() != fast.sha256()


def test_the_report_refuses_parts_that_do_not_fit_together() -> None:
    report = overconfident(QUALIFIED)
    held_out = held(report)
    fold = dict(held_out.folds[0])
    with pytest.raises(ValueError, match="UTC day boundary"):
        EvalFold(**{**fold, "start_ms": START + 4 * DAY_MS + 1})
    with pytest.raises(ValueError, match="grid"):
        EvalFold(**{**fold, "a": Decimal("0.385")})
    parts = dict(held_out)
    for folds in (held_out.folds[::-1], (held_out.folds[0], *held_out.folds[:-1])):
        with pytest.raises(ValueError, match="increasing"):
            HeldOutEvaluation(**{**parts, "folds": folds})
    with pytest.raises(ValueError, match="eval_rows rows in total"):
        HeldOutEvaluation(**{**parts, "eval_rows": held_out.eval_rows - 1})
    for side in ("raw", "mapped"):
        with pytest.raises(ValueError, match="both score"):
            HeldOutEvaluation(**{**parts, side: report.cohort.score})
    shown = held_out.stated_confidence
    assert isinstance(shown, Calibration)
    with pytest.raises(ValueError, match="n_eff of the raw rows"):
        HeldOutEvaluation(
            **{**parts, "stated_confidence": Calibration(n_eff=239, buckets=shown.buckets)}
        )
    pairs = held_out.paired_log_loss
    assert pairs is not None
    with pytest.raises(ValueError, match="pairs are"):
        HeldOutEvaluation(**{**parts, "paired_log_loss": PairedLogLoss(**{**dict(pairs), "n": 2})})
    fields = dict(report)
    with pytest.raises(ValueError, match="every score"):
        CalibrationEvaluation(**{**fields, "as_of_ms": AS_OF + 1})
    other = evaluate(on_day(0, 3), target=cell(model_id="model-b")).cohort
    for whole in (report, evaluate(on_day(0, 3))):
        with pytest.raises(ValueError, match="every score"):
            CalibrationEvaluation(**{**dict(whole), "cohort": other})
    for name, change in (("raw", {"cadence_s": 900}), ("mapped", {"half_life_days": 2})):
        side = getattr(held_out, name).model_copy(update=change)
        with pytest.raises(ValueError, match="every score"):
            CalibrationEvaluation(
                **{**fields, "held_out": HeldOutEvaluation(**{**parts, name: side})}
            )
    total = report.total_n_eff
    for recommendation in (
        calibrate_cell(FOUR_HOUR, [], n_eff=total, as_of_ms=AS_OF),
        calibrate_cell(CELL, [], n_eff=total, as_of_ms=AS_OF + 1),
        calibrate_cell(CELL, [], n_eff=Decimal(0), as_of_ms=AS_OF),
    ):
        with pytest.raises(ValueError, match="recommendation is for"):
            CalibrationEvaluation(**{**fields, "recommendation": recommendation})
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
