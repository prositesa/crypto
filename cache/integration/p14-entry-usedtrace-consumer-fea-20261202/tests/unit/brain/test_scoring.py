"""Scores of the brain's forecasts (brain plan task B3).

Oracles are ``fractions.Fraction`` (a perfect forecaster scores 0, a constant third scores 2/3)
and goldens typed in from hand arithmetic (``ln 3 = 1.098612289``; Wilson 5 of 10 at z 1.96 is
0.236589594..0.763410406; the Diebold-Mariano statistic of the differences 1, 2, 3, 4 is
sqrt(20)). The snapshot tests pin mutation M54 (labels resolved after the snapshot are not
used), C20 (a model's own ABSTAIN scores as climatology) and the byte-identical re-scoring; the
field pins pin M57 (no trade PnL reaches the scores or the weights).
"""

import ast
import dataclasses
from decimal import Context, Decimal
from fractions import Fraction
from pathlib import Path
from typing import Final

import pytest

import trader_domain
from tests.unit.brain.score_builders import (
    DOWN,
    FLAT,
    T0,
    THIRD,
    UP,
    cell,
    observation,
)
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_pack import (
    INSUFFICIENT_DATA,
    Calibration,
    CalibrationBucket,
    ClassCounts,
    OutcomeClass,
)
from trader_domain.brain_scoring import (
    LossPoint,
    ScoredForecast,
    ScoreKind,
    binary_brier,
    brier3,
    cell_score,
    confidence_review,
    decay_weight,
    diebold_mariano,
    expected_calibration_error,
    hac_factor,
    hac_lag,
    is_hit,
    kish_n_eff,
    log_loss3,
    murphy_decomposition,
    probs_of,
    probs_of_counts,
    probs_of_percents,
    skill_estimates,
    successor_prior,
    wilson_interval,
)
from trader_domain.brain_targets import HOUR_MS, LabelStatus

F = Fraction
HALF_QUARTERS: Final = (F(1, 2), F(1, 4), F(1, 4))
ORACLE: Final = Context(prec=50)


# --- per-forecast scores --------------------------------------------------------------------------


def test_a_perfect_forecaster_scores_zero_and_a_constant_third_two_thirds() -> None:
    for outcome, probs in ((UP, (F(1), F(0), F(0))), (FLAT, (F(0), F(1), F(0)))):
        assert brier3(probs, outcome) == 0
    for outcome in (UP, FLAT, DOWN):
        assert brier3(THIRD, outcome) == F(2, 3)
    assert brier3((F(1), F(0), F(0)), DOWN) == 2


def test_brier_goldens() -> None:
    assert brier3((F(1, 2), F(3, 10), F(1, 5)), UP) == F(19, 50)
    assert brier3(HALF_QUARTERS, UP) == F(3, 8)
    assert brier3(HALF_QUARTERS, DOWN) == F(7, 8)


def test_log_loss_goldens_and_the_floor() -> None:
    assert log_loss3(THIRD, UP) == Decimal("1.098612289")
    assert log_loss3(HALF_QUARTERS, UP) == Decimal("0.693147181")
    assert log_loss3((F(1), F(0), F(0)), UP) == 0
    floor = Decimal("4.605170186")
    assert log_loss3((F(0), F(1, 2), F(1, 2)), UP) == floor
    assert log_loss3((F(1, 200), F(199, 400), F(199, 400)), UP) == floor
    assert log_loss3((F(1, 100), F(99, 200), F(99, 200)), UP) == floor


def test_a_hit_is_the_unique_largest_probability() -> None:
    assert is_hit(HALF_QUARTERS, UP)
    assert not is_hit(HALF_QUARTERS, DOWN)
    assert not is_hit((F(1, 2), F(1, 2), F(0)), UP)
    assert not is_hit(THIRD, FLAT)


def test_binary_brier_of_a_plan() -> None:
    assert binary_brier(F(7, 10), event=True) == F(9, 100)
    assert binary_brier(F(7, 10), event=False) == F(49, 100)
    with pytest.raises(ValueError, match=r"0\.\.1"):
        binary_brier(F(3, 2), event=True)


def test_probability_triplets() -> None:
    assert probs_of_percents(40, 30, 31) == (F(40, 101), F(30, 101), F(31, 101))
    assert probs_of_counts(ClassCounts(up=1, flat=2, down=1)) == (F(1, 4), F(1, 2), F(1, 4))
    with pytest.raises(ValueError, match="sum to 1"):
        probs_of(F(1, 2), F(1, 2), F(1, 2))
    with pytest.raises(ValueError, match="Fraction"):
        probs_of(0.5, F(1, 4), F(1, 4))  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="percent"):
        probs_of_percents(101, 0, 0)


def test_decay_weights_halve_every_half_life() -> None:
    assert decay_weight(0, 30) == 1
    assert decay_weight(30 * 86_400_000, 30).quantize(Decimal("1E-20")) == Decimal("0.5")
    assert decay_weight(60 * 86_400_000, 30).quantize(Decimal("1E-20")) == Decimal("0.25")


# --- effective n -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("horizon_s", "cadence_s", "lag"),
    [(3_600, 900, 3), (14_400, 900, 15), (900, 900, 0), (3_600, 3_600, 0), (3_600, 1_800, 1)],
)
def test_the_newey_west_lag_is_horizon_over_cadence_minus_one(
    horizon_s: int, cadence_s: int, lag: int
) -> None:
    assert hac_lag(horizon_s, cadence_s) == lag


def test_hac_factor_goldens() -> None:
    blocks = [Decimal(value) for value in (1, 1, -1, -1)]
    assert hac_factor(blocks, 1) == Decimal("0.8")
    assert hac_factor(blocks, 0) == 1
    alternating = [Decimal(value) for value in (1, -1, 1, -1, 1, -1)]
    assert hac_factor(alternating, 1) == 1
    assert hac_factor([Decimal(3)] * 5, 3) == 1
    assert hac_factor([Decimal(1)], 3) == 1


def test_kish_effective_n() -> None:
    assert kish_n_eff([Decimal(1)] * 7) == 7
    assert kish_n_eff([Decimal(1), Decimal("0.5")]) == Decimal("1.8")
    assert kish_n_eff([]) == 0


# --- the snapshot of a cell -------------------------------------------------------------------

CELL: Final = cell(horizon_s=3_600)


def four_rows() -> list[ScoredForecast]:
    """d = 7/24, -5/24, 7/24 and 0 (an ABSTAIN), one symbol, one hour apart."""
    return [
        observation(T0, UP, HALF_QUARTERS),
        observation(T0 + HOUR_MS, DOWN, HALF_QUARTERS),
        observation(T0 + 2 * HOUR_MS, UP, HALF_QUARTERS),
        observation(T0 + 3 * HOUR_MS, FLAT, None, kind=ScoreKind.ABSTAIN),
    ]


def oracle_sqrt(value: Fraction) -> Decimal:
    root = ORACLE.sqrt(ORACLE.divide(Decimal(value.numerator), Decimal(value.denominator)))
    return root.quantize(Decimal("1E-9"))


def oracle_estimate(ds: list[Fraction]) -> tuple[Fraction, Fraction]:
    """Mean and population variance, computed apart from the module."""
    mean = sum(ds, F(0)) / len(ds)
    return mean, sum(((d - mean) ** 2 for d in ds), F(0)) / len(ds)


def test_the_cell_snapshot_goldens() -> None:
    score = cell_score(CELL, four_rows(), as_of_ms=T0 + 5 * HOUR_MS, cadence_s=3_600)
    assert (score.n_forecast, score.n_abstain, score.n_failed) == (3, 1, 0)
    assert score.availability == 1
    mean, variance = oracle_estimate([F(7, 24), F(-5, 24), F(7, 24), F(0)])
    assert mean == F(3, 32)
    assert score.skill_all.mean == Decimal("0.09375")
    assert score.skill_all.sd == oracle_sqrt(variance)
    assert score.skill_all.n == 4
    assert score.skill_all.n_eff == 4
    assert score.skill_all.se == oracle_sqrt(variance / 4)
    assert score.mean_brier_clim == Decimal("0.666666667")
    # the mean of the four Brier scores three eighths, seven eighths, three eighths, two thirds
    assert score.mean_brier == Decimal("0.572916667")
    assert score.bss == Decimal("0.140625")
    assert score.mean_log_loss_clim == Decimal("1.098612289")
    assert score.hits == 2
    assert score.hit_rate == Decimal("0.666666667")


def test_an_abstain_scores_as_climatology() -> None:
    """C20: a model's own ABSTAIN is neither free nor penalised beyond the base rate."""
    abstains = [
        observation(T0 + index * HOUR_MS, outcome, None, kind=ScoreKind.ABSTAIN)
        for index, outcome in enumerate((UP, DOWN, FLAT, UP))
    ]
    score = cell_score(CELL, abstains, as_of_ms=T0 + 9 * HOUR_MS, cadence_s=3_600)
    assert score.skill_all.mean == 0
    assert score.mean_brier == score.mean_brier_clim
    assert score.mean_log_loss == score.mean_log_loss_clim
    assert score.n_abstain == 4
    assert score.hit_rate is None
    assert score.ece is None


@pytest.mark.parametrize(
    ("label", "outcome"), [(LabelStatus.VOID, None), (LabelStatus.RESOLVED, FLAT)]
)
def test_a_failure_counts_against_availability_only(
    label: LabelStatus, outcome: OutcomeClass | None
) -> None:
    """C20; review BR-MUT-09 (S9): a technical failure is never scored, whatever its label says
    (a RESOLVED label of a failed call is not climatology)."""
    failed = observation(T0 + 4 * HOUR_MS, outcome, None, kind=ScoreKind.FAILED, label=label)
    rows = [*four_rows(), failed]
    score = cell_score(CELL, rows, as_of_ms=T0 + 9 * HOUR_MS, cadence_s=3_600)
    plain = cell_score(CELL, four_rows(), as_of_ms=T0 + 9 * HOUR_MS, cadence_s=3_600)
    assert score.n_failed == 1
    assert score.availability == Decimal("0.8")
    assert score.skill_all == plain.skill_all
    assert score.mean_brier == plain.mean_brier
    assert score.mean_log_loss == plain.mean_log_loss
    assert score.hits == plain.hits
    assert score.n_void == 0


def test_void_and_late_labels_are_counted_and_never_scored() -> None:
    rows = [
        *four_rows(),
        observation(T0 + 4 * HOUR_MS, None, label=LabelStatus.VOID),
        observation(T0 + 5 * HOUR_MS, None, label=LabelStatus.EXCLUDED_LATE),
    ]
    score = cell_score(CELL, rows, as_of_ms=T0 + 9 * HOUR_MS, cadence_s=3_600)
    plain = cell_score(CELL, four_rows(), as_of_ms=T0 + 9 * HOUR_MS, cadence_s=3_600)
    assert (score.n_void, score.n_late) == (1, 1)
    assert score.skill_all == plain.skill_all


def test_labels_resolved_after_the_snapshot_are_not_used() -> None:
    """Mutation M54: the snapshot sees only labels resolved at or before its time."""
    as_of = T0 + 9 * HOUR_MS
    rows = four_rows()
    later = observation(T0 + 4 * HOUR_MS, DOWN, (F(1), F(0), F(0)), resolved_ms=as_of + 1)
    at_time = observation(T0 + 4 * HOUR_MS, DOWN, (F(1), F(0), F(0)), resolved_ms=as_of)
    plain = cell_score(CELL, rows, as_of_ms=as_of, cadence_s=3_600)
    assert cell_score(CELL, [*rows, later], as_of_ms=as_of, cadence_s=3_600) == plain
    assert cell_score(CELL, [*rows, at_time], as_of_ms=as_of, cadence_s=3_600) != plain
    estimates = skill_estimates([*rows, later], horizon_s=3_600, cadence_s=3_600, as_of_ms=as_of)
    assert estimates == (plain.skill_all, plain.skill_recent)


def test_rescoring_gives_byte_identical_aggregates_whatever_the_order() -> None:
    rows = [
        observation(T0 + index * 900_000, (UP, FLAT, DOWN)[index % 3], probs, symbol=symbol)
        for index in range(40)
        for symbol, probs in (
            ("BTCUSDT", HALF_QUARTERS),
            ("ETHUSDT", (F(1, 5), F(1, 2), F(3, 10))),
        )
    ]
    first = cell_score(CELL, rows, as_of_ms=T0 + 50 * HOUR_MS, cadence_s=900)
    shuffled = rows[1::2][::-1] + rows[::2]
    second = cell_score(CELL, shuffled, as_of_ms=T0 + 50 * HOUR_MS, cadence_s=900)
    assert first.canonical() == second.canonical()
    assert first.sha256() == second.sha256()
    assert first.skill_all.n == 80


def test_the_effective_n_adds_the_symbols_and_discounts_overlap() -> None:
    def rows(symbols: tuple[str, ...]) -> list[ScoredForecast]:
        return [
            observation(
                T0 + index * 900_000, UP if index % 8 < 4 else DOWN, HALF_QUARTERS, symbol=s
            )
            for index in range(16)
            for s in symbols
        ]

    one = skill_estimates(
        rows(("BTCUSDT",)), horizon_s=3_600, cadence_s=900, as_of_ms=T0 + 9 * HOUR_MS
    )[0]
    two = skill_estimates(
        rows(("BTCUSDT", "ETHUSDT")), horizon_s=3_600, cadence_s=900, as_of_ms=T0 + 9 * HOUR_MS
    )[0]
    assert one.n == 16
    assert 0 < one.n_eff < 16
    assert abs(two.n_eff - 2 * one.n_eff) <= Decimal("1E-9")


def test_the_recent_estimate_weighs_recent_rows_more() -> None:
    old = [observation(T0 + index * HOUR_MS, DOWN, HALF_QUARTERS) for index in range(10)]
    new = [
        observation(T0 + 120 * 86_400_000 + index * HOUR_MS, UP, HALF_QUARTERS)
        for index in range(10)
    ]
    all_time, recent = skill_estimates(
        old + new, horizon_s=3_600, cadence_s=3_600, as_of_ms=T0 + 121 * 86_400_000
    )
    assert all_time.mean == Decimal("0.041666667")
    assert recent.mean > Decimal("0.2")
    assert recent.n_eff < all_time.n_eff


def test_a_duplicate_cycle_and_symbol_is_refused() -> None:
    rows = [observation(T0, UP), observation(T0, DOWN)]
    with pytest.raises(ValueError, match="twice"):
        cell_score(CELL, rows, as_of_ms=T0 + 9 * HOUR_MS, cadence_s=3_600)


def test_an_observation_refuses_a_pending_label_and_mismatched_fields() -> None:
    with pytest.raises(ValueError, match="PENDING"):
        observation(T0, None, label=LabelStatus.PENDING)
    with pytest.raises(ValueError, match="FORECAST"):
        ScoredForecast(
            cycle_ms=T0, symbol="BTCUSDT", kind=ScoreKind.ABSTAIN, label=LabelStatus.RESOLVED,
            resolved_ms=T0, probs=THIRD, clim=THIRD, outcome=UP,
        )  # fmt: skip
    with pytest.raises(ValueError, match="outcome"):
        ScoredForecast(
            cycle_ms=T0, symbol="BTCUSDT", kind=ScoreKind.FORECAST, label=LabelStatus.VOID,
            resolved_ms=T0, probs=THIRD, clim=THIRD, outcome=UP,
        )  # fmt: skip
    with pytest.raises(ValueError, match="resolved_ms"):
        observation(T0, UP, resolved_ms=T0 - 1)


# --- diagnostics ----------------------------------------------------------------------------------


def test_ece_golden() -> None:
    seventy = (F(7, 10), F(1, 5), F(1, 10))
    assert expected_calibration_error([(seventy, UP), (seventy, DOWN)]) == F(1, 5)
    rows = [(seventy, UP), (seventy, DOWN), (HALF_QUARTERS, UP)]
    assert expected_calibration_error(rows) == F(3, 10)
    assert expected_calibration_error([]) is None


def test_the_murphy_decomposition_adds_up_exactly() -> None:
    rows = [
        (HALF_QUARTERS, UP),
        (HALF_QUARTERS, DOWN),
        (HALF_QUARTERS, UP),
        ((F(1, 5), F(3, 5), F(1, 5)), FLAT),
        ((F(1, 5), F(3, 5), F(1, 5)), UP),
    ]
    murphy = murphy_decomposition(rows)
    assert murphy is not None
    mean = sum((brier3(p, o) for p, o in rows), F(0)) / len(rows)
    assert murphy.reliability - murphy.resolution + murphy.uncertainty == mean
    flat = murphy_decomposition([(THIRD, UP), (THIRD, FLAT), (THIRD, DOWN)])
    assert flat is not None
    assert (flat.reliability, flat.resolution, flat.uncertainty) == (F(0), F(0), F(2, 3))


def test_wilson_goldens() -> None:
    assert wilson_interval(5, 10) == (Decimal("0.236589594"), Decimal("0.763410406"))
    low, high = wilson_interval(0, 10) or (None, None)
    assert low == 0
    assert high == Decimal("0.277540169")
    assert wilson_interval(0, 0) is None
    with pytest.raises(ValueError, match="hits"):
        wilson_interval(3, 2)


def test_diebold_mariano_golden() -> None:
    a = [LossPoint(T0 + i, "BTCUSDT", Decimal(i)) for i in (1, 2, 3, 4)]
    b = [LossPoint(T0 + i, "BTCUSDT", Decimal(0)) for i in (1, 2, 3, 4)]
    result = diebold_mariano(a, b, 0)
    assert result is not None
    assert (result.n, result.mean_diff, result.stat) == (4, Decimal("2.5"), Decimal("4.472135955"))
    assert diebold_mariano(a[:1], b, 0) is None
    assert diebold_mariano(b, b, 1) is None
    unpaired = [LossPoint(T0 + 9, "ETHUSDT", Decimal(1))]
    assert diebold_mariano(a, unpaired, 0) is None


# --- the self-review's calibration section ------------------------------------------------------


def stated(cycle_ms: int, outcome: OutcomeClass, confidence: int) -> ScoredForecast:
    """A FORECAST of 1/2, 1/4, 1/4 (a hit when the outcome is UP) at a stated confidence."""
    return dataclasses.replace(
        observation(cycle_ms, outcome, HALF_QUARTERS), confidence_pct=confidence
    )


def test_the_confidence_review_compares_stated_and_realised() -> None:
    rows = [
        stated(T0, UP, 72),
        stated(T0 + HOUR_MS, DOWN, 75),
        stated(T0 + 2 * HOUR_MS, UP, 78),
        stated(T0 + 3 * HOUR_MS, UP, 95),
        stated(T0 + 4 * HOUR_MS, UP, 100),
        observation(T0 + 5 * HOUR_MS, UP, None, kind=ScoreKind.ABSTAIN),
        dataclasses.replace(stated(T0 + 6 * HOUR_MS, DOWN, 30), resolved_ms=T0 + 99 * HOUR_MS),
    ]
    review = confidence_review(rows, as_of_ms=T0 + 9 * HOUR_MS, n_eff=Decimal("30.5"))
    assert review == Calibration(
        n_eff=30,
        buckets=(
            CalibrationBucket(low_pct=70, high_pct=79, stated_pct=75, realised_pct=67, n=3),
            CalibrationBucket(low_pct=90, high_pct=100, stated_pct=98, realised_pct=100, n=2),
        ),
    )


def test_the_confidence_review_is_insufficient_below_n_eff_30_or_without_rows() -> None:
    rows = [stated(T0, UP, 72)]
    assert confidence_review(rows, as_of_ms=T0 + 9 * HOUR_MS, n_eff=Decimal("29.999999999")) == (
        INSUFFICIENT_DATA
    )
    assert confidence_review([], as_of_ms=T0 + 9 * HOUR_MS, n_eff=Decimal(500)) == INSUFFICIENT_DATA


def test_the_confidence_review_is_shown_from_exactly_n_eff_30() -> None:
    """AMENDMENT 3(c) and review BR-MUT-09 (S13): calibration is shown when n_eff >= 30."""
    review = confidence_review([stated(T0, UP, 72)], as_of_ms=T0 + 9 * HOUR_MS, n_eff=Decimal(30))
    assert review == Calibration(
        n_eff=30,
        buckets=(CalibrationBucket(low_pct=70, high_pct=79, stated_pct=72, realised_pct=100, n=1),),
    )


def test_a_confidence_belongs_to_a_forecast_row_only() -> None:
    abstain = observation(T0, UP, None, kind=ScoreKind.ABSTAIN)
    with pytest.raises(ValueError, match="confidence_pct"):
        dataclasses.replace(abstain, confidence_pct=50)
    with pytest.raises(ValueError, match="confidence_pct"):
        stated(T0, UP, 101)


# --- cells and priors ---------------------------------------------------------------------------


def test_a_new_model_or_cli_major_opens_a_successor_cell() -> None:
    old = cell()
    assert cell(model_id="model-b").successor_of(old)
    assert cell(cli_major=3).successor_of(old)
    assert not cell().successor_of(old)
    assert not cell(ProviderId.CODEX_CLI, model_id="model-b").successor_of(old)
    assert not cell(model_id="model-b", horizon_s=14_400).successor_of(old)
    # Review BR-MUT-09 (S20): a cell of another target version is no successor (C32), either way.
    other_target = cell(model_id="model-b").model_copy(update={"target_version": 2})
    assert not other_target.successor_of(old)
    assert not cell(model_id="model-b").successor_of(old.model_copy(update={"target_version": 2}))


def test_a_successor_takes_thirty_percent_of_the_old_n() -> None:
    score = cell_score(CELL, four_rows(), as_of_ms=T0 + 9 * HOUR_MS, cadence_s=3_600)
    prior = successor_prior(score.skill_all)
    assert prior.n_eff == Decimal("1.2")
    assert (prior.mean, prior.sd) == (score.skill_all.mean, score.skill_all.sd)


# --- what may enter: no PnL (M57), and where logarithms live -------------------------------------

PNL_WORDS: Final = ("pnl", "profit", "loss_streak", "streak", "equity", "balance", "fill_price")


def test_the_scored_inputs_carry_no_trade_pnl() -> None:
    """Mutation M57: a PnL or loss-streak field would have to be added here first."""
    fields = tuple(field.name for field in dataclasses.fields(ScoredForecast))
    assert fields == (
        "cycle_ms",
        "symbol",
        "kind",
        "label",
        "resolved_ms",
        "probs",
        "clim",
        "outcome",
        "confidence_pct",
    )
    assert not any(word in name for name in fields for word in PNL_WORDS)


SOURCE: Final = Path(trader_domain.__file__).resolve().parent


@pytest.mark.parametrize("module", ["brain_targets.py", "brain_weights.py"])
def test_logarithms_and_powers_stay_in_scoring_and_calibration(module: str) -> None:
    """Brain plan B3: math.log or pow only in brain_scoring and brain_calibration; and no float
    in the targets or the weights."""
    tree = ast.parse((SOURCE / module).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(alias.name != "math" for alias in node.names), module
        if isinstance(node, ast.ImportFrom):
            assert node.module != "math", module
        assert not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow)), module
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in {"pow", "float"}, module
        assert not (isinstance(node, ast.Constant) and isinstance(node.value, float)), module


def test_scoring_holds_no_float() -> None:
    tree = ast.parse((SOURCE / "brain_scoring.py").read_text(encoding="utf-8"))
    assert not any(
        isinstance(node, ast.Constant) and isinstance(node.value, float) for node in ast.walk(tree)
    )
    assert "import math" not in (SOURCE / "brain_scoring.py").read_text(encoding="utf-8")
