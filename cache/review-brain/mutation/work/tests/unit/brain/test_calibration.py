"""Calibration of each cell's probabilities by a power map (brain plan task B3).

Synthetic sets with known answers: an over-confident brain (it says 90 percent UP and is right
60 percent of the time) is softened to ``a = 0.38`` (``ln 3 / ln 18 = 0.3801``) and the map is
accepted on its walk-forward gain; a well-calibrated brain keeps the identity (no gain); a set
below n_eff 150 keeps the identity or its predecessor's prior; labels that were not known before a
day began never train that day's map.
"""

from decimal import Context, Decimal
from fractions import Fraction
from typing import Final

import pytest

from tests.unit.brain.score_builders import DOWN, FLAT, T0, UP, cell
from trader_domain.brain_calibration import (
    A_GRID,
    IDENTITY_A,
    MIN_GAIN_NATS,
    CalibrationPrior,
    CalibrationRow,
    CalibrationSource,
    CellCalibration,
    calibrate_cell,
    calibration_snapshot,
    fit_power,
    power_map,
    successor_calibration_prior,
    walk_forward,
)
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_pack import OutcomeClass
from trader_domain.brain_scoring import Probs
from trader_domain.brain_targets import DAY_MS, HOUR_MS

F = Fraction
ROWS_PER_DAY: Final = 40
STEP_MS: Final = DAY_MS // ROWS_PER_DAY
OVERCONFIDENT: Final = (F(9, 10), F(1, 20), F(1, 20))
CALIBRATED: Final = (F(3, 5), F(1, 5), F(1, 5))
SIXTY_TWENTY_TWENTY: Final = (UP,) * 6 + (FLAT,) * 2 + (DOWN,) * 2
ORACLE: Final = Context(prec=50)
START: Final = T0 - T0 % DAY_MS
"""The first UTC day boundary at or before T0: walk-forward folds are UTC days."""


def rows(
    probs: Probs,
    *,
    days: int = 10,
    pattern: tuple[OutcomeClass, ...] = SIXTY_TWENTY_TWENTY,
    lag_ms: int = HOUR_MS,
) -> list[CalibrationRow]:
    """``ROWS_PER_DAY`` rows a day; outcomes cycle through ``pattern``; labels ``lag_ms`` later."""
    result: list[CalibrationRow] = []
    for index in range(days * ROWS_PER_DAY):
        cycle = START + index * STEP_MS
        result.append(
            CalibrationRow(
                cycle_ms=cycle,
                symbol="BTCUSDT",
                resolved_ms=cycle + lag_ms,
                probs=probs,
                outcome=pattern[index % len(pattern)],
            )
        )
    return result


AS_OF: Final = START + 40 * DAY_MS
CELL: Final = cell()


def test_the_grid_is_020_to_150_by_hundredths() -> None:
    assert len(A_GRID) == 131
    assert (A_GRID[0], A_GRID[-1]) == (Decimal("0.2"), Decimal("1.5"))
    assert IDENTITY_A in A_GRID


def test_the_identity_map_is_exact() -> None:
    assert power_map(OVERCONFIDENT, Decimal(1)) == OVERCONFIDENT
    assert power_map(OVERCONFIDENT, Decimal("1.00")) == OVERCONFIDENT


def test_power_map_golden() -> None:
    roots = [
        ORACLE.sqrt(Decimal(value)).quantize(Decimal("1E-9")) for value in ("0.7", "0.2", "0.1")
    ]
    assert roots == [Decimal("0.836660027"), Decimal("0.447213595"), Decimal("0.316227766")]
    total = sum((F(root) for root in roots), F(0))
    expected = tuple(F(root) / total for root in roots)
    assert power_map((F(7, 10), F(1, 5), F(1, 10)), Decimal("0.5")) == expected
    assert sum(expected) == 1


def test_a_power_below_one_softens_and_above_one_sharpens() -> None:
    soft = power_map(OVERCONFIDENT, Decimal("0.5"))
    sharp = power_map(CALIBRATED, Decimal("1.5"))
    assert soft[0] < OVERCONFIDENT[0]
    assert sharp[0] > CALIBRATED[0]
    zero = power_map((F(1, 2), F(1, 2), F(0)), Decimal("0.3"))
    assert zero == (F(1, 2), F(1, 2), F(0))


@pytest.mark.parametrize("a", ["0.19", "1.51", "0.205"])
def test_power_map_refuses_an_a_off_the_grid(a: str) -> None:
    with pytest.raises(ValueError, match="grid"):
        power_map(CALIBRATED, Decimal(a))


def test_the_fit_finds_the_known_powers() -> None:
    assert fit_power(rows(OVERCONFIDENT)) == Decimal("0.38")
    assert fit_power(rows(CALIBRATED)) == 1
    nine_up = (UP,) * 9 + (DOWN,)
    assert fit_power(rows((F(2, 5), F(3, 10), F(3, 10)), pattern=nine_up)) == Decimal("1.5")
    assert fit_power([]) == 1


def test_an_overconfident_cell_gets_a_fitted_map() -> None:
    result = calibrate_cell(CELL, rows(OVERCONFIDENT), n_eff=Decimal(400), as_of_ms=AS_OF)
    assert result.source is CalibrationSource.FITTED
    assert result.a == Decimal("0.38")
    assert result.gain_nats is not None
    assert result.gain_nats >= Decimal("0.002")
    assert result.eval_rows == 6 * ROWS_PER_DAY
    assert result.rows == 400


def test_a_calibrated_cell_keeps_the_identity() -> None:
    result = calibrate_cell(CELL, rows(CALIBRATED), n_eff=Decimal(400), as_of_ms=AS_OF)
    assert result.source is CalibrationSource.IDENTITY
    assert result.a == 1
    assert result.gain_nats is not None
    assert result.gain_nats < MIN_GAIN_NATS
    assert result.eval_rows == 6 * ROWS_PER_DAY


def test_below_n_eff_150_the_map_is_the_identity_or_the_prior() -> None:
    small = calibrate_cell(
        CELL, rows(OVERCONFIDENT), n_eff=Decimal("149.999999999"), as_of_ms=AS_OF
    )
    assert (small.source, small.a, small.gain_nats) == (
        CalibrationSource.IDENTITY,
        Decimal(1),
        None,
    )
    prior = CalibrationPrior(a=Decimal("0.5"), n_eff=Decimal(30))
    inherited = calibrate_cell(
        CELL, rows(OVERCONFIDENT, days=2), n_eff=Decimal(100), as_of_ms=AS_OF, prior=prior
    )
    assert (inherited.source, inherited.a) == (CalibrationSource.PRIOR, Decimal("0.5"))
    assert inherited.n_eff == 130


def test_the_prior_counts_towards_the_floor_and_own_evidence_then_decides() -> None:
    prior = CalibrationPrior(a=Decimal("0.5"), n_eff=Decimal(60))
    result = calibrate_cell(CELL, rows(CALIBRATED), n_eff=Decimal(100), as_of_ms=AS_OF, prior=prior)
    assert result.n_eff == 160
    assert result.source is CalibrationSource.IDENTITY


def test_labels_not_known_before_a_day_never_train_its_map() -> None:
    """Every label resolves 20 days late: no day had a training set, so nothing is fitted."""
    late = rows(OVERCONFIDENT, lag_ms=20 * DAY_MS)
    assert walk_forward(late, min_rows=150).eval_rows == 0
    result = calibrate_cell(CELL, late, n_eff=Decimal(400), as_of_ms=AS_OF)
    assert result.source is CalibrationSource.IDENTITY
    assert result.gain_nats is None


def test_rows_resolved_after_the_snapshot_are_not_used() -> None:
    result = calibrate_cell(
        CELL, rows(OVERCONFIDENT), n_eff=Decimal(400), as_of_ms=START + 5 * DAY_MS
    )
    # The row of 23:24 on day 4 resolves at 00:24 on day 5, after the snapshot.
    assert result.rows == 5 * ROWS_PER_DAY - 1
    assert result.eval_rows == ROWS_PER_DAY - 1


def test_a_successor_cell_inherits_thirty_percent() -> None:
    fitted = calibrate_cell(CELL, rows(OVERCONFIDENT), n_eff=Decimal(400), as_of_ms=AS_OF)
    prior = successor_calibration_prior(fitted)
    assert prior == CalibrationPrior(a=Decimal("0.38"), n_eff=Decimal(120))


def test_a_cell_calibration_is_consistent() -> None:
    with pytest.raises(ValueError, match="IDENTITY"):
        CellCalibration(
            cell=CELL, as_of_ms=T0, a=Decimal("0.5"), source=CalibrationSource.IDENTITY,
            n_eff=Decimal(0), rows=0, eval_rows=0, gain_nats=None,
        )  # fmt: skip
    with pytest.raises(ValueError, match="grid"):
        CalibrationPrior(a=Decimal("0.1"), n_eff=Decimal(1))


def test_the_snapshot_is_sorted_hashed_and_refuses_a_cell_twice() -> None:
    first = calibrate_cell(CELL, rows(CALIBRATED), n_eff=Decimal(400), as_of_ms=AS_OF)
    second = calibrate_cell(
        cell(ProviderId.AGY_CLI), rows(OVERCONFIDENT), n_eff=Decimal(400), as_of_ms=AS_OF
    )
    snapshot = calibration_snapshot([first, second], AS_OF)
    assert [item.cell.provider for item in snapshot.cells] == [
        ProviderId.AGY_CLI,
        ProviderId.CLAUDE_CLI,
    ]
    assert snapshot.sha256() == calibration_snapshot([second, first], AS_OF).sha256()
    with pytest.raises(ValueError, match="twice"):
        calibration_snapshot([first, first], AS_OF)
