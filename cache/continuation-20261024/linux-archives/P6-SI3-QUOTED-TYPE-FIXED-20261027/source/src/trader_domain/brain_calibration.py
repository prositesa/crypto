"""Calibration of each brain's probabilities: a power map, accepted only when it helps (L0).

"Are this brain's 70 percent really 70 percent, and if not, what do we do with them?" One map per
cell (``brain_scoring.ScoreCell``): ``p'_k`` proportional to ``p_k^a`` with ``a`` in 0.20..1.50
(``a < 1`` softens an over-confident brain, ``a > 1`` sharpens an under-confident one; ``a = 1``
is the identity). Brain plan task B3:

* fitted on a deterministic grid of step 0.01 by mean log loss (probabilities floored at 0.01),
  once the cell's n_eff (its own plus a predecessor's 30% prior, C32) reaches 150;
* ACCEPTED only when it wins out of sample: walk-forward by UTC day, each day scored with the map
  fitted on the rows whose labels were known before that day began, the log loss must improve on
  the identity by at least 0.002 nats per row; otherwise the identity is used;
* isotonic regression is NOT implemented (it needs n_eff >= 1,000; later);
* a new model or CLI major version opens a new cell, which uses its predecessor's map as a prior
  (``successor_calibration_prior``) until its own evidence decides.

The fit runs in floats (statistics; ``math.log`` and ``math.exp`` stay in this module and in
brain_scoring, brain plan B3): every mean is quantised to 1E-9 before any comparison, and rows are
summed in a fixed order. ``power_map`` itself, which the pool applies (task B4), is computed with
the decimal module's ``power`` (the same on every machine) and returns exact fractions.

Owner document: the brain plan of 2026-10-15, task B3 (calibration; the quant report, section 5),
    C32 (successor cells at 30%) and section 6 (determinism: floats only in statistics,
    quantised to 1E-9 before any comparison, hash or snapshot); the learning plan's L2 row (the
    B3 rule, at most one change a day: task LE3 adds the governance).
Filled in: the early brain (brain plan task B3, 2026-10-15), Stage A.

Pure L0: no I/O, no clock, no randomness.
"""

import hashlib
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from typing import Annotated, Final, Literal, Self

from pydantic import Field, StrictInt, model_validator

from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_pack import OutcomeClass
from trader_domain.brain_scoring import (
    CLASS_ORDER,
    LOG_SCORE_PROB_FLOOR,
    PRIOR_SHARE,
    Probs,
    ScoreCell,
    ScoreModel,
    Stat,
    probs_of,
    quantised,
)
from trader_domain.brain_targets import DAY_MS
from trader_domain.canonical_json import canonical_bytes

CALIBRATION_SCHEMA_ID: Final = "brain.calibration.v1"
A_MIN_HUNDREDTHS: Final = 20
A_MAX_HUNDREDTHS: Final = 150
"""Brain plan B3: ``a`` in [0.2, 1.5] on a grid of step 0.01 (131 values)."""
A_GRID: Final = tuple(
    Decimal(value) / 100 for value in range(A_MIN_HUNDREDTHS, A_MAX_HUNDREDTHS + 1)
)
IDENTITY_A: Final = Decimal(1)
MIN_GAIN_NATS: Final = Decimal("0.002")
"""Brain plan B3: a map is accepted only on a walk-forward log-loss gain of 0.002 nats or more."""
DEFAULT_MIN_N_EFF: Final = 150
"""Brain plan B3: a map is fitted once n_eff >= 150 (``ensemble.weights.min_n_eff``)."""

_CTX: Final = Context(prec=50, rounding=ROUND_HALF_EVEN)
_FLOOR: Final = float(LOG_SCORE_PROB_FLOOR)


class CalibrationSource(StrEnum):
    """Where a cell's map comes from."""

    IDENTITY = "IDENTITY"
    FITTED = "FITTED"
    PRIOR = "PRIOR"


@dataclass(frozen=True, slots=True)
class CalibrationRow:
    """One resolved FORECAST row of a cell: its probabilities and outcome. No PnL field."""

    cycle_ms: int
    symbol: str
    resolved_ms: int
    probs: Probs
    outcome: OutcomeClass

    def __post_init__(self) -> None:
        if type(self.cycle_ms) is not int or not 0 <= self.cycle_ms <= self.resolved_ms:
            raise ValueError("0 <= cycle_ms <= resolved_ms")
        probs_of(*self.probs)
        if not isinstance(self.outcome, OutcomeClass):
            raise TypeError("outcome must be an OutcomeClass")


class CalibrationPrior(ScoreModel):
    """A predecessor cell's map as the prior of its successor (C32): its ``a`` at 30% of n."""

    a: Stat
    n_eff: Annotated[Stat, Field(ge=0)]

    @model_validator(mode="after")
    def _on_grid(self) -> Self:
        if self.a not in A_GRID:
            raise ValueError("a is on the grid 0.20..1.50, step 0.01")
        return self


class CellCalibration(ScoreModel):
    """The map of one cell at ``as_of_ms``: ``a``, where it came from, and the evidence."""

    cell: ScoreCell
    as_of_ms: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    a: Stat
    source: CalibrationSource
    n_eff: Annotated[Stat, Field(ge=0)]
    rows: Annotated[StrictInt, Field(ge=0)]
    eval_rows: Annotated[StrictInt, Field(ge=0)]
    gain_nats: Stat | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.a not in A_GRID:
            raise ValueError("a is on the grid 0.20..1.50, step 0.01")
        if self.source is CalibrationSource.IDENTITY and self.a != IDENTITY_A:
            raise ValueError("an IDENTITY map has a = 1")
        return self


class CalibrationSnapshot(ScoreModel):
    """Every cell's map at ``as_of_ms`` (the CALIBRATION_SNAPSHOT of task B8)."""

    schema_id: Literal["brain.calibration.v1"] = CALIBRATION_SCHEMA_ID
    as_of_ms: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    cells: tuple[CellCalibration, ...]

    def canonical(self) -> bytes:
        """The canonical JSON bytes of the snapshot."""
        return canonical_bytes(self.model_dump(mode="python"))

    def sha256(self) -> str:
        """The snapshot hash."""
        return hashlib.sha256(self.canonical()).hexdigest()


def _cell_key(cell: ScoreCell) -> tuple[str, str, str, int, int, int]:
    return (
        cell.provider.value,
        cell.role.value,
        cell.model_id,
        cell.cli_major,
        cell.target_version,
        cell.horizon_s,
    )


def calibration_snapshot(cells: Sequence[CellCalibration], as_of_ms: int) -> CalibrationSnapshot:
    """The snapshot of these cells, sorted by cell.

    Raises:
        ValueError: a cell occurs twice.
    """
    ordered = sorted(cells, key=lambda item: _cell_key(item.cell))
    keys = [_cell_key(item.cell) for item in ordered]
    if len(set(keys)) != len(keys):
        raise ValueError("a cell occurs twice")
    return CalibrationSnapshot(as_of_ms=as_of_ms, cells=tuple(ordered))


def successor_calibration_prior(old: CellCalibration) -> CalibrationPrior:
    """The prior a new model or CLI major version takes from ``old`` (C32)."""
    with localcontext(_CTX):
        return CalibrationPrior(a=old.a, n_eff=quantised(old.n_eff * PRIOR_SHARE))


# --- the map --------------------------------------------------------------------------------------


def power_map(probs: Probs, a: Decimal) -> Probs:
    """``p'_k = p_k^a / sum_j p_j^a`` as exact fractions; each power on the 1E-9 grid first.

    Raises:
        ValueError: ``a`` is not on the grid, or ``probs`` is not a probability triplet.
    """
    probs_of(*probs)
    if a not in A_GRID:
        raise ValueError("a is on the grid 0.20..1.50, step 0.01")
    if a == IDENTITY_A:
        return probs
    with localcontext(_CTX):
        powered = [
            quantised((Decimal(p.numerator) / Decimal(p.denominator)) ** a) if p else Decimal(0)
            for p in probs
        ]
    total = sum((Fraction(value) for value in powered), Fraction(0))
    if total == 0:
        return probs
    up, flat, down = (Fraction(value) / total for value in powered)
    return probs_of(up, flat, down)


# --- the fit ------------------------------------------------------------------------------------


_Group = tuple[Probs, int]


def _groups(rows: Sequence[CalibrationRow]) -> Counter[_Group]:
    return Counter((row.probs, CLASS_ORDER.index(row.outcome)) for row in rows)


def _log_score_table(groups: Sequence[_Group]) -> dict[_Group, list[float]]:
    """The log loss of each distinct (forecast, outcome) under every ``a`` of the grid.

    The names of this fit say ``log_score``, never ``loss``: the money rule of Phase 4 task R0
    (``tests/architecture/rules/money.py``) reads ``loss`` as money, which is never a float.
    """
    table: dict[_Group, list[float]] = {}
    for group in groups:
        probs, outcome = group
        logs = [math.log(float(p)) if p else None for p in probs]
        log_scores: list[float] = []
        for a in A_GRID:
            scale = float(a)
            powered = [0.0 if log is None else math.exp(scale * log) for log in logs]
            share = powered[outcome] / sum(powered)
            # The floor compares the share on the 1E-9 grid (section 6), then logs the share.
            log_scores.append(-math.log(share if round(share, 9) >= _FLOOR else _FLOOR))
        table[group] = log_scores
    return table


def _mean_log_scores(counts: Counter[_Group], table: dict[_Group, list[float]]) -> list[Decimal]:
    """The mean log loss under every ``a``, quantised to 1E-9 (``counts`` holds a row)."""
    total = sum(counts.values())
    sums = [0.0] * len(A_GRID)
    for group in sorted(counts):
        weight = counts[group]
        for index, log_score in enumerate(table[group]):
            sums[index] += weight * log_score
    with localcontext(_CTX):
        return [quantised(Decimal(value) / total) for value in sums]


def _best_a(means: Sequence[Decimal]) -> Decimal:
    """The grid ``a`` of the lowest mean loss; ties go to the one nearest 1, then the smaller."""
    return min(
        zip(means, A_GRID, strict=True), key=lambda item: (item[0], abs(item[1] - 1), item[1])
    )[1]


def fit_power(rows: Sequence[CalibrationRow]) -> Decimal:
    """The grid ``a`` with the lowest mean log loss on ``rows`` (1 without rows)."""
    counts = _groups(rows)
    if not counts:
        return IDENTITY_A
    return _best_a(_mean_log_scores(counts, _log_score_table(sorted(counts))))


@dataclass(frozen=True, slots=True)
class WalkForward:
    """The out-of-sample comparison: rows scored, and the mean gain over the identity."""

    eval_rows: int
    gain_nats: Decimal | None


def walk_forward(rows: Sequence[CalibrationRow], *, min_rows: int) -> WalkForward:
    """Score each UTC day with the map fitted on the rows labelled before it began.

    A day is scored only when at least ``min_rows`` rows were labelled before it.
    """
    counts_all = _groups(rows)
    table = _log_score_table(sorted(counts_all))
    identity = A_GRID.index(IDENTITY_A)
    days = sorted({row.cycle_ms // DAY_MS for row in rows})
    eval_rows = 0
    gain = Decimal(0)
    for day in days:
        start = day * DAY_MS
        train = _groups([row for row in rows if row.resolved_ms <= start])
        if sum(train.values()) < max(1, min_rows):
            continue
        chosen = A_GRID.index(_best_a(_mean_log_scores(train, table)))
        test = _groups([row for row in rows if row.cycle_ms // DAY_MS == day])
        fold = _mean_log_scores(test, table)
        size = sum(test.values())
        with localcontext(_CTX):
            gain += (fold[identity] - fold[chosen]) * size
        eval_rows += size
    if eval_rows == 0:
        return WalkForward(eval_rows=0, gain_nats=None)
    with localcontext(_CTX):
        return WalkForward(eval_rows=eval_rows, gain_nats=quantised(gain / eval_rows))


def calibrate_cell(
    cell: ScoreCell,
    rows: Sequence[CalibrationRow],
    *,
    n_eff: Decimal,
    as_of_ms: int,
    prior: CalibrationPrior | None = None,
    min_n_eff: int = DEFAULT_MIN_N_EFF,
) -> CellCalibration:
    """The map of ``cell`` from its FORECAST rows resolved at or before ``as_of_ms``.

    ``n_eff`` is the cell's own effective n (``CellScore``); a ``prior`` adds 30% of its
    predecessor's. Below ``min_n_eff`` in total, or without any walk-forward day, the map is the
    prior's (when there is one) or the identity; otherwise it is FITTED when the walk-forward gain
    is at least 0.002 nats and the identity when it is not.

    Raises:
        ValueError: ``n_eff`` is negative or ``min_n_eff`` is below 1.
    """
    given: object = n_eff
    if not isinstance(given, Decimal) or not given.is_finite() or given < 0:
        raise ValueError("n_eff is a finite Decimal >= 0")
    if type(min_n_eff) is not int or min_n_eff < 1:
        raise ValueError("min_n_eff is a positive integer")
    known = [row for row in rows if row.resolved_ms <= as_of_ms]
    with localcontext(_CTX):
        total_n = quantised(n_eff + (prior.n_eff if prior is not None else Decimal(0)))

    def result(a: Decimal, source: CalibrationSource, walk: WalkForward | None) -> CellCalibration:
        return CellCalibration(
            cell=cell,
            as_of_ms=as_of_ms,
            a=a,
            source=source,
            n_eff=total_n,
            rows=len(known),
            eval_rows=0 if walk is None else walk.eval_rows,
            gain_nats=None if walk is None else walk.gain_nats,
        )

    fallback = (
        (IDENTITY_A, CalibrationSource.IDENTITY)
        if prior is None
        else (prior.a, CalibrationSource.PRIOR)
    )
    if total_n < min_n_eff:
        return result(*fallback, None)
    walk = walk_forward(known, min_rows=min_n_eff)
    if walk.gain_nats is None:
        return result(*fallback, walk)
    if walk.gain_nats >= MIN_GAIN_NATS:
        return result(fit_power(known), CalibrationSource.FITTED, walk)
    return result(IDENTITY_A, CalibrationSource.IDENTITY, walk)
