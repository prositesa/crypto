"""Offline evaluation of a cell's calibration: raw against mapped on held-out days (L0).

"Would this cell's power map have helped on days it had not seen, and how do its raw and mapped
forecasts compare?" A reducer over rows the caller supplies; it activates nothing, calls no
provider and reads no clock. Brain plan task B3 and the decision-quality requirement "Calibrate
reported confidence" (its 2026-10-22 row):

* Input: one cell's resolved FORECAST rows (``brain_scoring.ScoredForecast``), each resolved at or
  before ``as_of_ms``, and an explicit ``EvidenceQualification``. Any other row is REFUSED
  (``CalibrationEvalError``), never silently dropped, so the cohort hash covers exactly the rows
  evaluated: a label resolved after ``as_of_ms`` (FUTURE), one resolved before its window could
  end at ``cycle + horizon`` (EARLY: no direction label of ``brain_targets`` is), EXCLUDED_LATE
  (LATE), VOID, PENDING, an ABSTAIN or a technical failure (NOT_FORECAST), a (cycle, symbol)
  given twice (DUPLICATE). More rows than a review counts (``brain_pack.MAX_REVIEW_COUNT``, the
  most a stated-confidence table, ``brain_pack.Calibration``, can hold in its n_eff and in a
  bucket) are refused as a whole (INPUT).
* The cohort is scored once by ``cell_score``; its ``n_eff`` (Kish and HAC, never a raw count or a
  caller's guess) feeds ``calibrate_cell``, which applies the B3 rule unchanged: fitted from
  n_eff 150 (a predecessor's 30% prior included), accepted on a walk-forward gain of 0.002 nats,
  otherwise the prior or the identity. The report keeps the ``prior`` and the ``total_n_eff``
  that met or missed the floor of 150 (the cohort's own plus the prior's, as ``calibrate_cell``
  sums them), so that it is read and replayed from its own content.
* The held-out comparison uses the folds of ``walk_forward``: each UTC day of the cohort is mapped
  by ``fit_power`` over the rows whose labels were resolved at or before that day began, once at
  least 150 such rows exist, and the day's own rows are mapped by ``power_map``. The same rows,
  raw and mapped, are scored by ``cell_score`` (Brier, log loss, ECE, Murphy REL, RES and UNC,
  each with its own uncertainty) and paired on (cycle, symbol) by ``diebold_mariano`` over their
  log loss with the cell's HAC lag: the uncertainty of the difference, reported as is (nothing
  here reads it against a threshold). ``eval_rows`` and ``gain_nats`` are the walk-forward values
  of ``calibrate_cell``. It is INSUFFICIENT_DATA when ``calibrate_cell`` scored no walk-forward
  day.
* A recommendation (the ``CellCalibration`` of ``calibrate_cell``) is given for QUALIFIED
  evidence only; UNQUALIFIED evidence is evaluated and never recommends a map. A recommendation
  is a proposal for the learning plan's governance (LE3), never an activation.

Stated confidence: ``confidence_review`` reads each row's stated confidence and whether the
outcome was its forecast's unique top class. A power map rewrites no stated confidence (C7), so
the held-out rows have ONE stated-against-realised table: of the rows as they were forecast,
shown from the n_eff 30 of that raw score (AMENDMENT 3 (c)). The map's effect on the
probabilities is in the Brier score, the log loss, the ECE and Murphy REL of the mapped side.

Qualification: rows derived from the recorded cohort (``brain_calibration_cohort``: every
observation TIMING_UNQUALIFIED and CLI_MAJOR_UNQUALIFIED) are UNQUALIFIED. Nothing in the tree
proves yet that a label was available at decision time, so no caller holds QUALIFIED evidence
today; the flag exists so that a later owner of that proof says so explicitly.

Floors: 150 (``brain_calibration.DEFAULT_MIN_N_EFF``), 30 (``brain_pack.MIN_CALIBRATION_N_EFF``,
inside ``confidence_review``) and 0.002 (``brain_calibration.MIN_GAIN_NATS``, inside
``calibrate_cell``) are reused; this module adds no threshold and no second fitter. Inputs never
include trade PnL (M57). The order of the rows never changes a byte of the report or its hash.

Owner document: the brain plan of 2026-10-15, task B3 (calibration; walk-forward by UTC day) and
    AMENDMENT 3 (c) (n_eff 30, INSUFFICIENT_DATA); the decision-quality requirements of
    2026-10-19, row "Calibrate reported confidence" of 2026-10-22 ("report uncertainty"); the
    calibration gap map of 2026-10-22, item "Measure calibration and reduce overconfidence".
Filled in: the early brain (decision-quality task DQ-CAL-EVAL, 2026-10-23), after Stage A.

Pure L0: no I/O, no clock, no randomness.
"""

import hashlib
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Final, Literal, NoReturn, Self

from pydantic import Field, StrictInt, model_validator

from trader_domain.brain_calibration import (
    A_GRID,
    DEFAULT_MIN_N_EFF,
    CalibrationPrior,
    CalibrationRow,
    CellCalibration,
    calibrate_cell,
    fit_power,
    power_map,
)
from trader_domain.brain_ids import MAX_INT64, Sha256Hex
from trader_domain.brain_pack import INSUFFICIENT_DATA, MAX_REVIEW_COUNT, Calibration
from trader_domain.brain_scoring import (
    DEFAULT_HALF_LIFE_DAYS,
    CellScore,
    Count,
    LossPoint,
    Probs,
    ScoreCell,
    ScoredForecast,
    ScoreKind,
    ScoreModel,
    Stat,
    cell_score,
    confidence_review,
    diebold_mariano,
    hac_lag,
    log_loss3,
)
from trader_domain.brain_targets import DAY_MS, SECOND_MS, LabelStatus
from trader_domain.canonical_json import canonical_bytes, canonical_sha256

EVAL_SCHEMA_ID: Final = "brain.calibration_eval.v1"
UNQUALIFIED: Final = "UNQUALIFIED"
"""The recommendation written for UNQUALIFIED evidence: there is none."""


class EvidenceQualification(StrEnum):
    """Whether the caller holds proof that each label was available at decision time."""

    UNQUALIFIED = "UNQUALIFIED"
    QUALIFIED = "QUALIFIED"


class EvalRefusal(StrEnum):
    """Why an input was refused."""

    INPUT = "INPUT"
    FUTURE = "FUTURE"
    EARLY = "EARLY"
    LATE = "LATE"
    VOID = "VOID"
    PENDING = "PENDING"
    NOT_FORECAST = "NOT_FORECAST"
    DUPLICATE = "DUPLICATE"


_LABEL_REFUSALS: Final = {
    LabelStatus.PENDING: EvalRefusal.PENDING,
    LabelStatus.VOID: EvalRefusal.VOID,
    LabelStatus.EXCLUDED_LATE: EvalRefusal.LATE,
}


class CalibrationEvalError(ValueError):
    """A fixed refusal: its code, and the position of the row in the input (None for an
    argument). No row content is included."""

    __slots__ = ("code", "position")

    def __init__(self, code: EvalRefusal, position: int | None = None) -> None:
        self.code = code
        self.position = position
        where = "" if position is None else f" at row {position}"
        super().__init__(f"calibration evaluation refused: {code.value}{where}")


def _refuse(code: EvalRefusal, position: int | None = None) -> NoReturn:
    raise CalibrationEvalError(code, position)


# --- the report ---------------------------------------------------------------------------------


class EvalFold(ScoreModel):
    """One held-out UTC day: its start, the rows labelled by then, its own rows and their map."""

    start_ms: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    train_rows: Count
    test_rows: Annotated[Count, Field(ge=1)]
    a: Stat

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.start_ms % DAY_MS:
            raise ValueError("a fold starts at a UTC day boundary")
        if self.a not in A_GRID:
            raise ValueError("a is on the grid 0.20..1.50, step 0.01")
        return self


class ScoredRows(ScoreModel):
    """A set of rows scored once: its ``CellScore`` and its stated-against-realised table."""

    score: CellScore
    stated_confidence: Calibration | Literal["INSUFFICIENT_DATA"]


class PairedLogLoss(ScoreModel):
    """``brain_scoring.diebold_mariano`` of the held-out log loss, raw against mapped, paired on
    (cycle, symbol) with the cell's HAC lag: ``mean_diff`` is raw minus mapped, ``stat`` is
    positive when the mapped forecasts lose less. Reported as is; no threshold reads it."""

    n: Annotated[Count, Field(ge=2)]
    mean_diff: Stat
    stat: Stat


class HeldOutEvaluation(ScoreModel):
    """The held-out days: their maps, the stated confidence of their rows, and the same rows
    scored raw and mapped, and paired."""

    folds: Annotated[tuple[EvalFold, ...], Field(min_length=1)]
    eval_rows: Count
    gain_nats: Stat
    stated_confidence: Calibration | Literal["INSUFFICIENT_DATA"]
    raw: CellScore
    mapped: CellScore
    paired_log_loss: PairedLogLoss | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        starts = [fold.start_ms for fold in self.folds]
        if starts != sorted(set(starts)):
            raise ValueError("folds are in strictly increasing order of their day")
        if sum(fold.test_rows for fold in self.folds) != self.eval_rows:
            raise ValueError("the folds hold eval_rows rows in total")
        if not self.raw.n_forecast == self.mapped.n_forecast == self.eval_rows:
            raise ValueError("the raw and the mapped side both score the eval_rows rows")
        review = self.stated_confidence
        if isinstance(review, Calibration) and review.n_eff != int(self.raw.skill_all.n_eff):
            raise ValueError("the stated confidence is shown from the n_eff of the raw rows")
        if self.paired_log_loss is not None and self.paired_log_loss.n != self.eval_rows:
            raise ValueError("the pairs are the eval_rows rows")
        return self


def _total_n_eff(
    cell: ScoreCell, own: Decimal, prior: CalibrationPrior | None, *, as_of_ms: int
) -> Decimal:
    """The n_eff that ``calibrate_cell`` holds against the floor of 150: ``own`` plus the
    prior's (C32), summed by ``calibrate_cell`` itself (it needs no row for that)."""
    return calibrate_cell(cell, (), n_eff=own, as_of_ms=as_of_ms, prior=prior).n_eff


class CalibrationEvaluation(ScoreModel):
    """The offline calibration evaluation of one cell at ``as_of_ms``. Hash: ``sha256()``.

    ``prior`` is the predecessor's map given to ``calibrate_cell`` (None without one) and
    ``total_n_eff`` the n_eff that met or missed the floor of 150: the cohort's own plus the
    prior's. Held-out days exist only from a ``total_n_eff`` of 150.
    """

    schema_id: Literal["brain.calibration_eval.v1"] = EVAL_SCHEMA_ID
    cell: ScoreCell
    as_of_ms: Annotated[StrictInt, Field(ge=0, le=MAX_INT64)]
    qualification: EvidenceQualification
    prior: CalibrationPrior | None
    cohort_sha256: Sha256Hex
    cohort: ScoredRows
    total_n_eff: Annotated[Stat, Field(ge=0)]
    held_out: HeldOutEvaluation | Literal["INSUFFICIENT_DATA"]
    recommendation: CellCalibration | Literal["UNQUALIFIED"]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        recommended = isinstance(self.recommendation, CellCalibration)
        if (self.qualification is EvidenceQualification.QUALIFIED) != recommended:
            raise ValueError("a recommendation is given for QUALIFIED evidence and only for it")
        scores = [self.cohort.score]
        if isinstance(self.held_out, HeldOutEvaluation):
            scores += [self.held_out.raw, self.held_out.mapped]
        first = self.cohort.score
        expected = (self.cell, self.as_of_ms, first.cadence_s, first.half_life_days)
        if any(
            (score.cell, score.as_of_ms, score.cadence_s, score.half_life_days) != expected
            for score in scores
        ):
            raise ValueError("every score is of this cell, as_of_ms, cadence and half-life")
        own = first.skill_all.n_eff
        if self.total_n_eff != _total_n_eff(self.cell, own, self.prior, as_of_ms=self.as_of_ms):
            raise ValueError("total_n_eff is the cohort's n_eff plus the prior's")
        if isinstance(self.held_out, HeldOutEvaluation) and self.total_n_eff < DEFAULT_MIN_N_EFF:
            raise ValueError("held-out days are mapped from a total_n_eff of 150 only")
        if isinstance(self.recommendation, CellCalibration) and (
            (self.recommendation.cell, self.recommendation.as_of_ms, self.recommendation.n_eff)
            != (self.cell, self.as_of_ms, self.total_n_eff)
        ):
            raise ValueError("the recommendation is for this cell at as_of_ms, from total_n_eff")
        return self

    def canonical(self) -> bytes:
        """The canonical JSON bytes of the report."""
        return canonical_bytes(self.model_dump(mode="python"))

    def sha256(self) -> str:
        """The SHA-256 of ``canonical()``: one cohort in any order gives one hash."""
        return hashlib.sha256(self.canonical()).hexdigest()


# --- the cohort ---------------------------------------------------------------------------------

_Entry = tuple[ScoredForecast, CalibrationRow]


def _in_range(value: object, low: int) -> bool:
    return type(value) is int and low <= value <= MAX_INT64


def _cohort(
    observations: Sequence[ScoredForecast], *, as_of_ms: int, horizon_ms: int
) -> tuple[_Entry, ...]:
    """Each row with its ``CalibrationRow``, sorted by (cycle, symbol); every row a resolved
    FORECAST whose label is final within ``[cycle + horizon, as_of_ms]``, each (cycle, symbol)
    once."""
    offered: object = observations
    if isinstance(offered, str | bytes) or not isinstance(offered, Sequence):
        _refuse(EvalRefusal.INPUT)
    if len(observations) > MAX_REVIEW_COUNT:
        _refuse(EvalRefusal.INPUT)
    entries: dict[tuple[int, str], _Entry] = {}
    for position, item in enumerate(observations):
        if type(item) is not ScoredForecast:
            _refuse(EvalRefusal.INPUT, position)
        if item.label is not LabelStatus.RESOLVED:
            _refuse(_LABEL_REFUSALS.get(item.label, EvalRefusal.INPUT), position)
        if item.kind is not ScoreKind.FORECAST or item.probs is None or item.outcome is None:
            _refuse(EvalRefusal.NOT_FORECAST, position)
        if item.resolved_ms > as_of_ms:
            _refuse(EvalRefusal.FUTURE, position)
        if item.resolved_ms < item.cycle_ms + horizon_ms:
            _refuse(EvalRefusal.EARLY, position)
        key = (item.cycle_ms, item.symbol)
        if key in entries:
            _refuse(EvalRefusal.DUPLICATE, position)
        entries[key] = (
            item,
            CalibrationRow(
                cycle_ms=item.cycle_ms,
                symbol=item.symbol,
                resolved_ms=item.resolved_ms,
                probs=item.probs,
                outcome=item.outcome,
            ),
        )
    return tuple(entries[key] for key in sorted(entries))


def _fractions(probs: Probs | None) -> tuple[tuple[int, int], ...] | None:
    return None if probs is None else tuple((p.numerator, p.denominator) for p in probs)


def _cohort_sha256(cohort: Sequence[_Entry]) -> str:
    """The hash of the sorted cohort: every field of every row, a fraction as (num, den)."""
    return canonical_sha256(
        tuple(
            {
                "cycle_ms": item.cycle_ms,
                "symbol": item.symbol,
                "kind": item.kind,
                "label": item.label,
                "resolved_ms": item.resolved_ms,
                "probs": _fractions(item.probs),
                "clim": _fractions(item.clim),
                "outcome": item.outcome,
                "confidence_pct": item.confidence_pct,
            }
            for item, _ in cohort
        )
    )


# --- scoring ------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Scoring:
    """The arguments of ``cell_score`` that every score shares (internal)."""

    cell: ScoreCell
    as_of_ms: int
    cadence_s: int
    half_life_days: int

    def score(self, rows: Sequence[ScoredForecast]) -> CellScore:
        """``rows`` scored by ``cell_score``."""
        return cell_score(
            self.cell,
            rows,
            as_of_ms=self.as_of_ms,
            cadence_s=self.cadence_s,
            half_life_days=self.half_life_days,
        )

    def rows(self, rows: Sequence[ScoredForecast]) -> ScoredRows:
        """``rows`` scored, and their stated confidence shown from the n_eff of that score."""
        score = self.score(rows)
        review = confidence_review(rows, as_of_ms=self.as_of_ms, n_eff=score.skill_all.n_eff)
        return ScoredRows(score=score, stated_confidence=review)

    def paired(self, raw: Sequence[LossPoint], mapped: Sequence[LossPoint]) -> PairedLogLoss | None:
        """``diebold_mariano`` of the two log-loss series with the cell's HAC lag."""
        test = diebold_mariano(raw, mapped, hac_lag(self.cell.horizon_s, self.cadence_s))
        if test is None:
            return None
        return PairedLogLoss(n=test.n, mean_diff=test.mean_diff, stat=test.stat)


def _days(cohort: Sequence[_Entry]) -> list[tuple[int, list[_Entry]]]:
    """The rows of each UTC day of their cycle as (day start, rows), in order of the day."""
    by_day: dict[int, list[_Entry]] = defaultdict(list)
    for entry in cohort:
        by_day[entry[1].cycle_ms // DAY_MS].append(entry)
    return [(day * DAY_MS, by_day[day]) for day in sorted(by_day)]


def _held_out(
    scoring: _Scoring, cohort: Sequence[_Entry], *, eval_rows: int, gain_nats: Decimal
) -> HeldOutEvaluation:
    """Each day mapped by the fit over the labels resolved when it began (``walk_forward``)."""
    rows = [row for _, row in cohort]
    folds: list[EvalFold] = []
    raw: list[ScoredForecast] = []
    mapped: list[ScoredForecast] = []
    raw_log: list[LossPoint] = []
    mapped_log: list[LossPoint] = []
    for start, test in _days(cohort):
        train = [row for row in rows if row.resolved_ms <= start]
        if len(train) < DEFAULT_MIN_N_EFF:
            continue
        a = fit_power(train)
        folds.append(EvalFold(start_ms=start, train_rows=len(train), test_rows=len(test), a=a))
        maps: dict[Probs, Probs] = {}
        for item, row in test:
            if row.probs not in maps:
                maps[row.probs] = power_map(row.probs, a)
            probs = maps[row.probs]
            raw.append(item)
            mapped.append(replace(item, probs=probs))
            raw_log.append(LossPoint(row.cycle_ms, row.symbol, log_loss3(row.probs, row.outcome)))
            mapped_log.append(LossPoint(row.cycle_ms, row.symbol, log_loss3(probs, row.outcome)))
    as_forecast = scoring.rows(raw)
    return HeldOutEvaluation(
        folds=tuple(folds),
        eval_rows=eval_rows,
        gain_nats=gain_nats,
        stated_confidence=as_forecast.stated_confidence,
        raw=as_forecast.score,
        mapped=scoring.score(mapped),
        paired_log_loss=scoring.paired(raw_log, mapped_log),
    )


def evaluate_calibration(
    cell: ScoreCell,
    observations: Sequence[ScoredForecast],
    *,
    as_of_ms: int,
    cadence_s: int,
    qualification: EvidenceQualification,
    prior: CalibrationPrior | None = None,
    half_life_days: int = DEFAULT_HALF_LIFE_DAYS,
) -> CalibrationEvaluation:
    """The offline calibration evaluation of ``cell`` from its resolved FORECAST rows.

    ``qualification`` is required and is an ``EvidenceQualification`` (not a bool or a string);
    only QUALIFIED evidence carries a recommendation. ``prior`` is a predecessor's map (C32), as
    for ``calibrate_cell``; the report keeps it with the total n_eff it gave.

    Raises:
        CalibrationEvalError: a row is not a resolved FORECAST whose label became final between
            the end of its window and ``as_of_ms`` (FUTURE, EARLY, LATE, VOID, PENDING,
            NOT_FORECAST), a (cycle, symbol) occurs twice (DUPLICATE), there are more than
            ``brain_pack.MAX_REVIEW_COUNT`` rows, or an argument has the wrong type or range
            (INPUT).
    """
    if type(cell) is not ScoreCell or type(qualification) is not EvidenceQualification:
        _refuse(EvalRefusal.INPUT)
    if prior is not None and type(prior) is not CalibrationPrior:
        _refuse(EvalRefusal.INPUT)
    if not (_in_range(as_of_ms, 0) and _in_range(cadence_s, 1) and _in_range(half_life_days, 1)):
        _refuse(EvalRefusal.INPUT)
    cohort = _cohort(observations, as_of_ms=as_of_ms, horizon_ms=cell.horizon_s * SECOND_MS)
    scoring = _Scoring(cell, as_of_ms, cadence_s, half_life_days)
    whole = scoring.rows([item for item, _ in cohort])
    walked = calibrate_cell(
        cell,
        [row for _, row in cohort],
        n_eff=whole.score.skill_all.n_eff,
        as_of_ms=as_of_ms,
        prior=prior,
    )
    gain = walked.gain_nats
    held_out: HeldOutEvaluation | Literal["INSUFFICIENT_DATA"] = (
        INSUFFICIENT_DATA
        if gain is None
        else _held_out(scoring, cohort, eval_rows=walked.eval_rows, gain_nats=gain)
    )
    return CalibrationEvaluation(
        cell=cell,
        as_of_ms=as_of_ms,
        qualification=qualification,
        prior=prior,
        cohort_sha256=_cohort_sha256(cohort),
        cohort=whole,
        total_n_eff=walked.n_eff,
        held_out=held_out,
        recommendation=(
            walked if qualification is EvidenceQualification.QUALIFIED else UNQUALIFIED
        ),
    )
