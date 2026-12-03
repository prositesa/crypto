"""Scores of the brain's forecasts: Brier, log loss, skill, effective n, and their snapshot (L0).

"How good is this brain at this role and horizon, and how sure are we?" Per forecast (exact
``Fraction`` where the value is rational):

* the 3-class Brier score ``sum_k (p_k - o_k)^2`` in 0..2 (``brier3``);
* the log loss ``-ln(max(p_y, 0.01))`` (``log_loss3``, probabilities floored at 0.01);
* the hit (display only): the outcome's probability is the unique largest;
* the paired skill ``d = BS_clim - BS_i`` against the climatology of the pack.

A model's own ABSTAIN scores as climatology (``d = 0``, brain plan C20). A technical failure (a
call that gave no usable answer) is not scored: it counts against availability only. A label that
is VOID or EXCLUDED_LATE is counted and never scored; a PENDING label is refused.

Per cell (``ScoreCell``: provider, model, CLI major version, role, target version, horizon; two
accounts of one provider are one voter, brain plan C12) ``cell_score`` gives the snapshot
``CellScore``. Only labels resolved at or before the snapshot time count (mutation M54).

* Skill estimates: all-time (unweighted) and recent (decay weights ``2^(-age / half-life)``, 30
  days for brains). ``n_eff = sum over symbols of Kish(weights) * HAC factor``; the HAC factor is
  ``gamma_0 / (Newey-West long-run variance)`` with Bartlett lag ``h / cadence - 1`` on the time
  series of that symbol, capped at 1. ``se = sd / sqrt(n_eff)``; LCB90 and UCB90 are
  ``mean -+ 1.2816 se``.
* BSS ``= mean(d) / mean(BS_clim)`` with a 90% interval (``mean(d) -+ 1.6449 se``, scaled).
* ECE over 10 bins of the top-label confidence; the Murphy decomposition REL, RES and UNC of the
  forecast rows (``mean BS = REL - RES + UNC`` exactly, rows grouped by identical forecasts);
  the hit rate with its Wilson interval (z 1.96, display only).
* ``diebold_mariano`` compares two loss series paired on (cycle, symbol), with the same HAC lag.

Arithmetic: exact fractions per forecast; aggregates in ``Decimal`` with an explicit 50-digit
context, summed in (cycle, symbol) order, so the input order never changes a byte; every number
of a snapshot is quantised to 1E-9 (brain plan section 6). ``ln``, ``exp`` and ``sqrt`` are those
of the decimal module (correctly rounded, the same on every machine). Inputs never include trade
PnL or a loss streak (M§26, AP-04, mutation M57).

Owner document: the brain plan of 2026-10-15, task B3 (scores; the quant report, sections 4-5),
    C10 (n_eff with HAC and overlap; Wilson for the displayed hit rate only), C12 (cells), C20
    (ABSTAIN as climatology), C32 (a new model or CLI major version opens a new cell with a 30%
    prior) and section 6 (determinism).
Filled in: the early brain (brain plan task B3, 2026-10-15), Stage A.

Pure L0: no I/O, no clock, no randomness.
"""

import hashlib
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from enum import StrEnum
from fractions import Fraction
from typing import Annotated, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from trader_domain.brain_catalog import ProviderId, Role
from trader_domain.brain_ids import MAX_INT64, ModelId
from trader_domain.brain_pack import (
    HORIZONS_S,
    INSUFFICIENT_DATA,
    MIN_CALIBRATION_N_EFF,
    STAT_QUANTUM,
    Calibration,
    CalibrationBucket,
    ClassCounts,
    OutcomeClass,
)
from trader_domain.brain_targets import DAY_MS, TARGET_VERSION, LabelStatus
from trader_domain.canonical_json import canonical_bytes

SCORE_SCHEMA_ID: Final = "brain.score.v1"
CLASS_ORDER: Final = (OutcomeClass.UP, OutcomeClass.FLAT, OutcomeClass.DOWN)
"""The order of a probability triplet: up, flat, down (as ``Triplet.probabilities``)."""
LOG_SCORE_PROB_FLOOR: Final = Fraction(1, 100)
"""Brain plan B3: log loss with probabilities floored at 0.01 (the name says score and probability,
not loss: the money rule of Phase 4 task R0 reads ``loss`` as money)."""
Z_ONE_SIDED_90: Final = Decimal("1.2816")
"""Brain plan B3: ``lcb = s - 1.2816 se`` (one-sided 90%)."""
Z_TWO_SIDED_90: Final = Decimal("1.6449")
"""Brain plan B3: BSS with a 90% confidence interval (two-sided)."""
Z_WILSON: Final = Decimal("1.96")
"""The Wilson interval of the displayed hit rate at 95% (the requirements' n=97 row, C10)."""
ECE_BINS: Final = 10
"""Brain plan B3: ECE over 10 bins."""
PRIOR_SHARE: Final = Decimal("0.3")
"""Brain plan C32: a new cell takes the old cell as a prior at 30% of its n."""
DEFAULT_HALF_LIFE_DAYS: Final = 30
"""Brain plan section 5.4: ``ensemble.weights.half_life_days`` default 30."""
MAX_COUNT: Final = 10_000_000
"""Engineering bound, no document id: forecasts in one cell (96 a day for 280 years)."""

PERCENT: Final = 100
MIN_SERIES: Final = 2
"""A variance needs two values."""

_CTX: Final = Context(prec=50, rounding=ROUND_HALF_EVEN)
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
_TWO: Final = Decimal(2)

Probs = tuple[Fraction, Fraction, Fraction]
"""Up, flat and down probabilities as exact fractions summing to 1."""


def quantised(value: Decimal) -> Decimal:
    """``value`` at 1E-9, half to even (brain plan section 6)."""
    return value.quantize(STAT_QUANTUM, rounding=ROUND_HALF_EVEN, context=_CTX)


def _decimal(value: Fraction) -> Decimal:
    with localcontext(_CTX):
        return Decimal(value.numerator) / Decimal(value.denominator)


# --- probabilities ------------------------------------------------------------------------------


def probs_of(up: Fraction, flat: Fraction, down: Fraction) -> Probs:
    """A probability triplet; each in 0..1 and the three summing to exactly 1.

    Raises:
        ValueError: a value is not a Fraction in 0..1, or the sum is not 1.
    """
    values = (up, flat, down)
    loose: tuple[object, ...] = values
    if not all(isinstance(value, Fraction) and 0 <= value <= 1 for value in loose):
        raise ValueError("a probability is a Fraction in 0..1")
    if sum(values) != 1:
        raise ValueError("up, flat and down sum to 1")
    return values


def probs_of_percents(up_pct: int, flat_pct: int, down_pct: int) -> Probs:
    """The triplet of integer percents, renormalised over their sum (``Triplet.probabilities``).

    Raises:
        ValueError: a percent is not an integer in 0..100, or all are zero.
    """
    values = (up_pct, flat_pct, down_pct)
    if not all(type(value) is int and 0 <= value <= PERCENT for value in values):
        raise ValueError("a percent is an integer in 0..100")
    total = sum(values)
    if total == 0:
        raise ValueError("the percents sum to more than 0")
    return probs_of(*(Fraction(value, total) for value in values))


def probs_of_counts(counts: ClassCounts) -> Probs:
    """The climatology of the pack: class counts over their total."""
    total = counts.up + counts.flat + counts.down
    return probs_of(
        Fraction(counts.up, total), Fraction(counts.flat, total), Fraction(counts.down, total)
    )


def _outcome_index(outcome: OutcomeClass) -> int:
    if not isinstance(outcome, OutcomeClass):
        raise TypeError("outcome must be an OutcomeClass")
    return CLASS_ORDER.index(outcome)


# --- per-forecast scores ------------------------------------------------------------------------


def brier3(probs: Probs, outcome: OutcomeClass) -> Fraction:
    """The 3-class Brier score, exact, in 0..2."""
    index = _outcome_index(outcome)
    return sum(
        ((value - (1 if position == index else 0)) ** 2 for position, value in enumerate(probs)),
        Fraction(0),
    )


def ln(value: Decimal) -> Decimal:
    """The natural logarithm in the 50-digit context (``value`` above zero)."""
    if not value.is_finite() or value <= 0:
        raise ValueError("ln needs a finite value above zero")
    with localcontext(_CTX):
        return value.ln()


def log_loss3(probs: Probs, outcome: OutcomeClass) -> Decimal:
    """``-ln(max(p_y, 0.01))`` at 1E-9."""
    floored = max(probs[_outcome_index(outcome)], LOG_SCORE_PROB_FLOOR)
    return quantised(-ln(_decimal(floored)))


def is_hit(probs: Probs, outcome: OutcomeClass) -> bool:
    """True when the outcome's probability is the unique largest of the three."""
    index = _outcome_index(outcome)
    return all(probs[index] > value for position, value in enumerate(probs) if position != index)


def binary_brier(probability: Fraction, *, event: bool) -> Fraction:
    """``(p - o)^2`` of a binary event (a plan's ``p_tp_first`` against its barrier label)."""
    value: object = probability
    if not isinstance(value, Fraction) or not 0 <= value <= 1:
        raise ValueError("a probability is a Fraction in 0..1")
    return (probability - (1 if event else 0)) ** 2


def decay_weight(age_ms: int, half_life_days: int) -> Decimal:
    """``2^(-age / half-life)`` at the module context (``age_ms`` >= 0)."""
    if type(age_ms) is not int or age_ms < 0:
        raise ValueError("age_ms is a non-negative integer")
    if type(half_life_days) is not int or half_life_days <= 0:
        raise ValueError("half_life_days is a positive integer")
    with localcontext(_CTX):
        return (-(_TWO.ln()) * Decimal(age_ms) / Decimal(half_life_days * DAY_MS)).exp()


# --- cells and observations ---------------------------------------------------------------------


class ScoreModel(BaseModel):
    """Base of every score model: frozen, strict, no unknown field, no float."""

    model_config = ConfigDict(
        frozen=True, extra="forbid", strict=True, allow_inf_nan=False, hide_input_in_errors=True
    )


Count = Annotated[StrictInt, Field(ge=0, le=MAX_COUNT)]
Stat = Annotated[Decimal, Field(allow_inf_nan=False)]


class ScoreCell(ScoreModel):
    """A learning cell (brain plan C12): provider, model, CLI major version, role, target
    version and horizon. Accounts are not part of it: two accounts of one provider are one voter."""

    provider: ProviderId
    model_id: ModelId
    cli_major: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    role: Role
    target_version: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)] = TARGET_VERSION
    horizon_s: StrictInt

    @model_validator(mode="after")
    def _horizon(self) -> Self:
        if self.horizon_s not in HORIZONS_S:
            raise ValueError(f"horizon_s is one of {HORIZONS_S}")
        return self

    def successor_of(self, old: "ScoreCell") -> bool:
        """True when this cell continues ``old`` with a new model or CLI major version (C32)."""
        same_slot = (old.provider, old.role, old.target_version, old.horizon_s) == (
            self.provider,
            self.role,
            self.target_version,
            self.horizon_s,
        )
        return same_slot and (old.model_id, old.cli_major) != (self.model_id, self.cli_major)


class ScoreKind(StrEnum):
    """A forecast row, the brain's own ABSTAIN for the symbol, or a technical failure."""

    FORECAST = "FORECAST"
    ABSTAIN = "ABSTAIN"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class ScoredForecast:
    """One (cycle, symbol) of one cell with its label. No PnL field, by design (M57).

    ``resolved_ms`` is when the label became final (exchange time); ``probs`` only for a
    FORECAST; ``outcome`` only for a RESOLVED label; ``confidence_pct`` (FORECAST only, may be
    None) is the row's stated confidence: never a probability (brain plan C7), used only by the
    self-review's stated-against-realised table (``confidence_review``).

    Raises:
        ValueError: the fields do not fit together, or a PENDING label is given.
    """

    cycle_ms: int
    symbol: str
    kind: ScoreKind
    label: LabelStatus
    resolved_ms: int
    probs: Probs | None
    clim: Probs
    outcome: OutcomeClass | None
    confidence_pct: int | None = None

    def __post_init__(self) -> None:
        if type(self.cycle_ms) is not int or not 0 <= self.cycle_ms <= MAX_INT64:
            raise ValueError("cycle_ms is a non-negative integer")
        if type(self.resolved_ms) is not int or not self.cycle_ms <= self.resolved_ms <= MAX_INT64:
            raise ValueError("resolved_ms is an integer at or after cycle_ms")
        if self.label is LabelStatus.PENDING:
            raise ValueError("a PENDING label is never scored (labels are never partial)")
        if (self.kind is ScoreKind.FORECAST) != (self.probs is not None):
            raise ValueError("probs are given for a FORECAST row and only for it")
        if (self.label is LabelStatus.RESOLVED) != (self.outcome is not None):
            raise ValueError("an outcome is given for a RESOLVED label and only for it")
        for probs in (self.clim, self.probs):
            if probs is not None:
                probs_of(*probs)
        confidence: object = self.confidence_pct
        if confidence is not None and (
            self.kind is not ScoreKind.FORECAST
            or type(confidence) is not int
            or not 0 <= confidence <= PERCENT
        ):
            raise ValueError("confidence_pct is an integer 0..100 of a FORECAST row, or None")

    @property
    def scored(self) -> bool:
        """True when this row enters the skill: a FORECAST or an ABSTAIN with a RESOLVED label."""
        return self.kind is not ScoreKind.FAILED and self.label is LabelStatus.RESOLVED

    @property
    def effective_probs(self) -> Probs:
        """The probabilities scored: the forecast's, or climatology for an ABSTAIN (C20)."""
        return self.probs if self.probs is not None else self.clim


@dataclass(frozen=True, slots=True)
class _Row:
    """A scored row with its scores (internal)."""

    cycle_ms: int
    symbol: str
    forecast: bool
    probs: Probs
    outcome: OutcomeClass
    brier: Fraction
    brier_clim: Fraction
    d: Decimal
    log_loss: Decimal
    log_loss_clim: Decimal


def _rows(observations: Iterable[ScoredForecast], as_of_ms: int) -> list[_Row]:
    rows: list[_Row] = []
    for item in observations:
        if not item.scored or item.resolved_ms > as_of_ms or item.outcome is None:
            continue
        probs = item.effective_probs
        brier = brier3(probs, item.outcome)
        brier_clim = brier3(item.clim, item.outcome)
        rows.append(
            _Row(
                cycle_ms=item.cycle_ms,
                symbol=item.symbol,
                forecast=item.kind is ScoreKind.FORECAST,
                probs=probs,
                outcome=item.outcome,
                brier=brier,
                brier_clim=brier_clim,
                d=_decimal(brier_clim - brier),
                log_loss=log_loss3(probs, item.outcome),
                log_loss_clim=log_loss3(item.clim, item.outcome),
            )
        )
    rows.sort(key=lambda row: (row.cycle_ms, row.symbol))
    keys = [(row.cycle_ms, row.symbol) for row in rows]
    if len(set(keys)) != len(keys):
        raise ValueError("a (cycle, symbol) occurs twice in one cell")
    return rows


# --- effective n and skill ----------------------------------------------------------------------


def hac_lag(horizon_s: int, cadence_s: int) -> int:
    """Brain plan B3: the Newey-West lag ``h / cadence - 1`` (at least 0)."""
    if type(cadence_s) is not int or cadence_s <= 0:
        raise ValueError("cadence_s is a positive integer")
    return max(0, -(-horizon_s // cadence_s) - 1)


def hac_factor(series: Sequence[Decimal], lag: int) -> Decimal:
    """``gamma_0 / LRV`` of a time-ordered series with a Bartlett kernel of ``lag``, capped at 1.

    1 for a series shorter than 2 or with no variance (no evidence of dependence to discount).
    """
    count = len(series)
    if count < MIN_SERIES:
        return _ONE
    with localcontext(_CTX):
        mean = sum(series, _ZERO) / count
        centred = [value - mean for value in series]
        gamma_0 = sum((value * value for value in centred), _ZERO) / count
        if gamma_0 == 0:
            return _ONE
        long_run = gamma_0
        for k in range(1, min(lag, count - 1) + 1):
            gamma_k = sum((centred[t] * centred[t - k] for t in range(k, count)), _ZERO) / count
            long_run += 2 * (1 - Decimal(k) / Decimal(lag + 1)) * gamma_k
        if long_run <= gamma_0:
            return _ONE
        return gamma_0 / long_run


def kish_n_eff(weights: Sequence[Decimal]) -> Decimal:
    """Kish's effective n: ``(sum w)^2 / sum w^2`` (0 for no weight)."""
    with localcontext(_CTX):
        total = sum(weights, _ZERO)
        squares = sum((weight * weight for weight in weights), _ZERO)
        return _ZERO if squares == 0 else total * total / squares


class SkillEstimate(ScoreModel):
    """The paired skill ``d = BS_clim - BS_i`` of a cell: mean, spread, n and n_eff, and the
    90% one-sided bounds. ``se``, ``lcb90`` and ``ucb90`` are None when ``n_eff`` is 0."""

    mean: Stat
    sd: Stat
    n: Count
    n_eff: Stat
    se: Stat | None
    lcb90: Stat | None
    ucb90: Stat | None


def _estimate(
    rows: Sequence[_Row], weights: Sequence[Decimal], factors: dict[str, Decimal]
) -> SkillEstimate:
    if not rows:
        return SkillEstimate(
            mean=_ZERO, sd=_ZERO, n=0, n_eff=_ZERO, se=None, lcb90=None, ucb90=None
        )
    by_symbol: dict[str, list[Decimal]] = defaultdict(list)
    for row, weight in zip(rows, weights, strict=True):
        by_symbol[row.symbol].append(weight)
    with localcontext(_CTX):
        total = sum(weights, _ZERO)
        mean = sum((w * row.d for row, w in zip(rows, weights, strict=True)), _ZERO) / total
        spread = sum(
            (w * (row.d - mean) * (row.d - mean) for row, w in zip(rows, weights, strict=True)),
            _ZERO,
        )
        sd = (spread / total).sqrt()
        n_eff = sum(
            (kish_n_eff(by_symbol[symbol]) * factors[symbol] for symbol in sorted(by_symbol)),
            _ZERO,
        )
        se = sd / n_eff.sqrt() if n_eff > 0 else None
        n_eff_q = quantised(n_eff)
        if se is None or n_eff_q == 0:
            return SkillEstimate(
                mean=quantised(mean), sd=quantised(sd), n=len(rows), n_eff=n_eff_q, se=None,
                lcb90=None, ucb90=None,
            )  # fmt: skip
        return SkillEstimate(
            mean=quantised(mean),
            sd=quantised(sd),
            n=len(rows),
            n_eff=n_eff_q,
            se=quantised(se),
            lcb90=quantised(mean - Z_ONE_SIDED_90 * se),
            ucb90=quantised(mean + Z_ONE_SIDED_90 * se),
        )


def _hac_factors(rows: Sequence[_Row], lag: int) -> dict[str, Decimal]:
    series: dict[str, list[Decimal]] = defaultdict(list)
    for row in rows:
        series[row.symbol].append(row.d)
    return {symbol: hac_factor(values, lag) for symbol, values in series.items()}


def _skills(
    rows: Sequence[_Row], *, lag: int, as_of_ms: int, half_life_days: int
) -> tuple[SkillEstimate, SkillEstimate]:
    factors = _hac_factors(rows, lag)
    flat = [_ONE] * len(rows)
    decayed = [decay_weight(as_of_ms - row.cycle_ms, half_life_days) for row in rows]
    return _estimate(rows, flat, factors), _estimate(rows, decayed, factors)


def skill_estimates(
    observations: Iterable[ScoredForecast],
    *,
    horizon_s: int,
    cadence_s: int,
    as_of_ms: int,
    half_life_days: int = DEFAULT_HALF_LIFE_DAYS,
) -> tuple[SkillEstimate, SkillEstimate]:
    """The all-time and the recent (decayed) skill of the rows resolved by ``as_of_ms``.

    Raises:
        ValueError: a (cycle, symbol) occurs twice, or an argument is out of range.
    """
    rows = _rows(observations, as_of_ms)
    return _skills(
        rows, lag=hac_lag(horizon_s, cadence_s), as_of_ms=as_of_ms, half_life_days=half_life_days
    )


class SkillPrior(ScoreModel):
    """The old cell as a prior of its successor (brain plan C32): 30% of its n_eff."""

    n_eff: Annotated[Stat, Field(ge=0)]
    mean: Stat
    sd: Annotated[Stat, Field(ge=0)]


def successor_prior(old: SkillEstimate) -> SkillPrior:
    """The prior a new model or CLI major version takes from ``old`` (C32)."""
    with localcontext(_CTX):
        return SkillPrior(n_eff=quantised(old.n_eff * PRIOR_SHARE), mean=old.mean, sd=old.sd)


# --- calibration and resolution diagnostics -----------------------------------------------------


def expected_calibration_error(rows: Sequence[tuple[Probs, OutcomeClass]]) -> Fraction | None:
    """Top-label ECE over 10 equal confidence bins (None without rows)."""
    if not rows:
        return None
    bins: dict[int, list[tuple[Fraction, bool]]] = defaultdict(list)
    for probs, outcome in rows:
        confidence = max(probs)
        index = min(int(confidence * ECE_BINS), ECE_BINS - 1)
        bins[index].append((confidence, is_hit(probs, outcome)))
    total = Fraction(0)
    for members in bins.values():
        accuracy = Fraction(sum(1 for _, hit in members if hit), len(members))
        confidence = sum((value for value, _ in members), Fraction(0)) / len(members)
        total += Fraction(len(members), len(rows)) * abs(accuracy - confidence)
    return total


@dataclass(frozen=True, slots=True)
class Murphy:
    """The Murphy decomposition of a mean Brier score: ``REL - RES + UNC``."""

    reliability: Fraction
    resolution: Fraction
    uncertainty: Fraction


def murphy_decomposition(rows: Sequence[tuple[Probs, OutcomeClass]]) -> Murphy | None:
    """REL, RES and UNC of the rows, grouped by identical forecasts (exact; None without rows)."""
    if not rows:
        return None
    groups: dict[Probs, list[int]] = defaultdict(lambda: [0, 0, 0])
    for probs, outcome in rows:
        groups[probs][_outcome_index(outcome)] += 1
    count = len(rows)
    base = [Fraction(sum(group[k] for group in groups.values()), count) for k in range(3)]
    reliability = Fraction(0)
    resolution = Fraction(0)
    for probs, outcomes in groups.items():
        size = sum(outcomes)
        observed = [Fraction(outcomes[k], size) for k in range(3)]
        reliability += size * sum((probs[k] - observed[k]) ** 2 for k in range(3))
        resolution += size * sum((observed[k] - base[k]) ** 2 for k in range(3))
    uncertainty = sum((value * (1 - value) for value in base), Fraction(0))
    return Murphy(reliability / count, resolution / count, uncertainty)


def wilson_interval(hits: int, n: int, z: Decimal = Z_WILSON) -> tuple[Decimal, Decimal] | None:
    """The Wilson score interval of ``hits / n`` at 1E-9 (None when ``n`` is 0)."""
    if type(hits) is not int or type(n) is not int or not 0 <= hits <= n:
        raise ValueError("0 <= hits <= n, integers")
    if n == 0:
        return None
    with localcontext(_CTX):
        share = Decimal(hits) / n
        z2 = z * z
        denominator = 1 + z2 / n
        centre = (share + z2 / (2 * n)) / denominator
        half = z * (share * (1 - share) / n + z2 / (4 * n * n)).sqrt() / denominator
        return quantised(max(_ZERO, centre - half)), quantised(min(_ONE, centre + half))


@dataclass(frozen=True, slots=True)
class LossPoint:
    """One loss of one forecaster at one (cycle, symbol), for ``diebold_mariano``."""

    cycle_ms: int
    symbol: str
    loss: Decimal


@dataclass(frozen=True, slots=True)
class DieboldMariano:
    """``stat = mean(a - b) / sqrt(LRV / n)``; positive when ``b`` has the lower loss."""

    n: int
    mean_diff: Decimal
    stat: Decimal


def diebold_mariano(
    losses_a: Sequence[LossPoint], losses_b: Sequence[LossPoint], lag: int
) -> DieboldMariano | None:
    """The Diebold-Mariano statistic of two loss series paired on (cycle, symbol), Newey-West
    long-run variance with Bartlett ``lag``. None with fewer than 2 pairs or no variance."""
    right = {(point.cycle_ms, point.symbol): point.loss for point in losses_b}
    if len(right) != len(losses_b) or len({(p.cycle_ms, p.symbol) for p in losses_a}) != len(
        losses_a
    ):
        raise ValueError("a (cycle, symbol) occurs twice in one series")
    with localcontext(_CTX):
        diffs = [
            point.loss - right[(point.cycle_ms, point.symbol)]
            for point in sorted(losses_a, key=lambda p: (p.cycle_ms, p.symbol))
            if (point.cycle_ms, point.symbol) in right
        ]
        count = len(diffs)
        if count < MIN_SERIES:
            return None
        mean = sum(diffs, _ZERO) / count
        centred = [value - mean for value in diffs]
        long_run = sum((value * value for value in centred), _ZERO) / count
        for k in range(1, min(lag, count - 1) + 1):
            gamma_k = sum((centred[t] * centred[t - k] for t in range(k, count)), _ZERO) / count
            long_run += 2 * (1 - Decimal(k) / Decimal(lag + 1)) * gamma_k
        if long_run <= 0:
            return None
        stat = mean / (long_run / count).sqrt()
    return DieboldMariano(n=count, mean_diff=quantised(mean), stat=quantised(stat))


# --- the self-review's calibration section (brain plan AMENDMENT 3 (c)) ------------------------

CONFIDENCE_BUCKET_PCT: Final = 10
"""Ten buckets of ten points of stated confidence (the last one holds 90 to 100)."""


def confidence_review(
    observations: Iterable[ScoredForecast], *, as_of_ms: int, n_eff: Decimal
) -> Calibration | Literal["INSUFFICIENT_DATA"]:
    """Section (c) of a brain's self-review: per bucket of stated confidence, the mean stated
    confidence against the realised hit rate (the outcome was the forecast's unique top class),
    with n, over the FORECAST rows that state a confidence and were resolved by ``as_of_ms``.

    INSUFFICIENT_DATA below ``n_eff`` 30 (AMENDMENT 3) or without such a row; never a guess.
    Percentages are rounded half to even.
    """
    if n_eff < MIN_CALIBRATION_N_EFF:
        return INSUFFICIENT_DATA
    buckets: dict[int, list[tuple[int, bool]]] = defaultdict(list)
    for item in observations:
        confidence = item.confidence_pct
        if (
            item.kind is not ScoreKind.FORECAST
            or not item.scored
            or item.resolved_ms > as_of_ms
            or confidence is None
            or item.probs is None
            or item.outcome is None
        ):
            continue
        index = min(confidence // CONFIDENCE_BUCKET_PCT, ECE_BINS - 1)
        buckets[index].append((confidence, is_hit(item.probs, item.outcome)))
    if not buckets:
        return INSUFFICIENT_DATA
    rows: list[CalibrationBucket] = []
    for index in sorted(buckets):
        members = buckets[index]
        low = index * CONFIDENCE_BUCKET_PCT
        high = PERCENT if index == ECE_BINS - 1 else low + CONFIDENCE_BUCKET_PCT - 1
        rows.append(
            CalibrationBucket(
                low_pct=low,
                high_pct=high,
                stated_pct=round(Fraction(sum(c for c, _ in members), len(members))),
                realised_pct=round(
                    Fraction(PERCENT * sum(1 for _, hit in members if hit), len(members))
                ),
                n=len(members),
            )
        )
    return Calibration(n_eff=int(n_eff), buckets=tuple(rows))


# --- the snapshot of one cell -------------------------------------------------------------------


class ForecastMetrics(ScoreModel):
    """Provider-free B3 arithmetic shared by real-provider cells and code baselines."""

    mean_brier: Stat | None
    mean_brier_clim: Stat | None
    mean_log_loss: Stat | None
    mean_log_loss_clim: Stat | None
    skill_all: SkillEstimate
    skill_recent: SkillEstimate
    bss: Stat | None
    bss_low90: Stat | None
    bss_high90: Stat | None
    ece: Stat | None
    murphy_rel: Stat | None
    murphy_res: Stat | None
    murphy_unc: Stat | None
    hits: Count
    hit_rate: Stat | None
    hit_low: Stat | None
    hit_high: Stat | None


class CellScore(ScoreModel):
    """The score snapshot of one cell at ``as_of_ms`` (``cell_score``). Hash: ``sha256()``.

    Counts: FORECAST and ABSTAIN rows scored, technical failures, VOID and EXCLUDED_LATE labels.
    Means over the scored rows (ABSTAIN as climatology); ECE, Murphy and the hit rate over the
    FORECAST rows only. A value is None when it has no rows to stand on.
    """

    schema_id: Literal["brain.score.v1"] = SCORE_SCHEMA_ID
    cell: ScoreCell
    as_of_ms: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    cadence_s: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
    half_life_days: Annotated[StrictInt, Field(ge=1, le=MAX_INT64)]
    n_forecast: Count
    n_abstain: Count
    n_failed: Count
    n_void: Count
    n_late: Count
    availability: Stat | None
    mean_brier: Stat | None
    mean_brier_clim: Stat | None
    mean_log_loss: Stat | None
    mean_log_loss_clim: Stat | None
    skill_all: SkillEstimate
    skill_recent: SkillEstimate
    bss: Stat | None
    bss_low90: Stat | None
    bss_high90: Stat | None
    ece: Stat | None
    murphy_rel: Stat | None
    murphy_res: Stat | None
    murphy_unc: Stat | None
    hits: Count
    hit_rate: Stat | None
    hit_low: Stat | None
    hit_high: Stat | None

    def canonical(self) -> bytes:
        """The canonical JSON bytes of the snapshot."""
        return canonical_bytes(self.model_dump(mode="python"))

    def sha256(self) -> str:
        """The SHA-256 of ``canonical()``: equal inputs give equal bytes and equal hashes."""
        return hashlib.sha256(self.canonical()).hexdigest()


def _mean(values: Sequence[Decimal]) -> Decimal | None:
    if not values:
        return None
    with localcontext(_CTX):
        return quantised(sum(values, _ZERO) / len(values))


def _bss(
    rows: Sequence[_Row], skill: SkillEstimate
) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    clim = _mean([_decimal(row.brier_clim) for row in rows])
    if clim is None or clim == 0:
        return None, None, None
    with localcontext(_CTX):
        mean_d = sum((row.d for row in rows), _ZERO) / len(rows)
        bss = quantised(mean_d / clim)
        if skill.se is None:
            return bss, None, None
        half = Z_TWO_SIDED_90 * skill.se
        return bss, quantised((mean_d - half) / clim), quantised((mean_d + half) / clim)


def _counts(observations: Sequence[ScoredForecast], as_of_ms: int) -> dict[str, int]:
    seen = [item for item in observations if item.resolved_ms <= as_of_ms]
    return {
        "n_forecast": sum(1 for item in seen if item.scored and item.kind is ScoreKind.FORECAST),
        "n_abstain": sum(1 for item in seen if item.scored and item.kind is ScoreKind.ABSTAIN),
        "n_failed": sum(1 for item in seen if item.kind is ScoreKind.FAILED),
        "n_void": sum(
            1
            for item in seen
            if item.kind is not ScoreKind.FAILED and item.label is LabelStatus.VOID
        ),
        "n_late": sum(
            1
            for item in seen
            if item.kind is not ScoreKind.FAILED and item.label is LabelStatus.EXCLUDED_LATE
        ),
    }


def forecast_metrics(
    observations: Sequence[ScoredForecast],
    *,
    horizon_s: int,
    as_of_ms: int,
    cadence_s: int,
    half_life_days: int = DEFAULT_HALF_LIFE_DAYS,
) -> ForecastMetrics:
    """The unchanged B3 metric arithmetic, without a provider identity envelope."""
    for name, value, minimum in (
        ("as_of_ms", as_of_ms, 0),
        ("cadence_s", cadence_s, 1),
        ("half_life_days", half_life_days, 1),
    ):
        if type(value) is not int or not minimum <= value <= MAX_INT64:
            raise ValueError(f"{name} is outside the existing score envelope bounds")
    rows = _rows(observations, as_of_ms)
    skill_all, skill_recent = _skills(
        rows,
        lag=hac_lag(horizon_s, cadence_s),
        as_of_ms=as_of_ms,
        half_life_days=half_life_days,
    )
    forecast_rows = [(row.probs, row.outcome) for row in rows if row.forecast]
    murphy = murphy_decomposition(forecast_rows)
    ece = expected_calibration_error(forecast_rows)
    hits = sum(1 for probs, outcome in forecast_rows if is_hit(probs, outcome))
    wilson = wilson_interval(hits, len(forecast_rows))
    bss, bss_low, bss_high = _bss(rows, skill_all)
    return ForecastMetrics(
        mean_brier=_mean([_decimal(row.brier) for row in rows]),
        mean_brier_clim=_mean([_decimal(row.brier_clim) for row in rows]),
        mean_log_loss=_mean([row.log_loss for row in rows]),
        mean_log_loss_clim=_mean([row.log_loss_clim for row in rows]),
        skill_all=skill_all,
        skill_recent=skill_recent,
        bss=bss,
        bss_low90=bss_low,
        bss_high90=bss_high,
        ece=None if ece is None else quantised(_decimal(ece)),
        murphy_rel=None if murphy is None else quantised(_decimal(murphy.reliability)),
        murphy_res=None if murphy is None else quantised(_decimal(murphy.resolution)),
        murphy_unc=None if murphy is None else quantised(_decimal(murphy.uncertainty)),
        hits=hits,
        hit_rate=(
            quantised(_decimal(Fraction(hits, len(forecast_rows)))) if forecast_rows else None
        ),
        hit_low=None if wilson is None else wilson[0],
        hit_high=None if wilson is None else wilson[1],
    )


def cell_score(
    cell: ScoreCell,
    observations: Sequence[ScoredForecast],
    *,
    as_of_ms: int,
    cadence_s: int,
    half_life_days: int = DEFAULT_HALF_LIFE_DAYS,
) -> CellScore:
    """The score snapshot of ``cell`` from its observations resolved at or before ``as_of_ms``.

    Rows resolved later are left out entirely (mutation M54); the order of ``observations``
    never changes a byte of the result.

    Raises:
        ValueError: a (cycle, symbol) occurs twice, or an argument is out of range.
    """
    rows = _rows(observations, as_of_ms)
    counts = _counts(observations, as_of_ms)
    skill_all, skill_recent = _skills(
        rows,
        lag=hac_lag(cell.horizon_s, cadence_s),
        as_of_ms=as_of_ms,
        half_life_days=half_life_days,
    )
    answered = counts["n_forecast"] + counts["n_abstain"]
    calls = answered + counts["n_failed"]
    forecast_rows = [(row.probs, row.outcome) for row in rows if row.forecast]
    murphy = murphy_decomposition(forecast_rows)
    ece = expected_calibration_error(forecast_rows)
    hits = sum(1 for probs, outcome in forecast_rows if is_hit(probs, outcome))
    wilson = wilson_interval(hits, len(forecast_rows))
    bss, bss_low, bss_high = _bss(rows, skill_all)
    return CellScore(
        cell=cell,
        as_of_ms=as_of_ms,
        cadence_s=cadence_s,
        half_life_days=half_life_days,
        n_forecast=counts["n_forecast"],
        n_abstain=counts["n_abstain"],
        n_failed=counts["n_failed"],
        n_void=counts["n_void"],
        n_late=counts["n_late"],
        availability=quantised(_decimal(Fraction(answered, calls))) if calls else None,
        mean_brier=_mean([_decimal(row.brier) for row in rows]),
        mean_brier_clim=_mean([_decimal(row.brier_clim) for row in rows]),
        mean_log_loss=_mean([row.log_loss for row in rows]),
        mean_log_loss_clim=_mean([row.log_loss_clim for row in rows]),
        skill_all=skill_all,
        skill_recent=skill_recent,
        bss=bss,
        bss_low90=bss_low,
        bss_high90=bss_high,
        ece=None if ece is None else quantised(_decimal(ece)),
        murphy_rel=None if murphy is None else quantised(_decimal(murphy.reliability)),
        murphy_res=None if murphy is None else quantised(_decimal(murphy.resolution)),
        murphy_unc=None if murphy is None else quantised(_decimal(murphy.uncertainty)),
        hits=hits,
        hit_rate=(
            quantised(_decimal(Fraction(hits, len(forecast_rows)))) if forecast_rows else None
        ),
        hit_low=None if wilson is None else wilson[0],
        hit_high=None if wilson is None else wilson[1],
    )
