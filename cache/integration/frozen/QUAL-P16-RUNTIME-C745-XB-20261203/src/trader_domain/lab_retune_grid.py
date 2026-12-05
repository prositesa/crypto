"""The re-tune candidate grid of the Lab bridge: candidates, neighbours and plateau scores (L0).

Owner document: the learning plan of 2026-10-15, task LE12 ("Candidates: +/-1 grid step on at
    most 4 parameters, so at most 81 candidates"; "plateau selection on the neighbour mean";
    "Output: ORDERED proposals (priority = plateau score)"), its e-LOND numbering rule ("the Lab
    plateau score, then id") and its settings row ``lab.retune.max_candidates`` = 81;
    LEARNING_RESEARCH.md (parameter stability: the grid neighbourhood of radius
    ``lab.stability.radius`` = 1 grid step; an isolated peak fails); the Phase 12 plan,
    resolution C8 (every number that decides a gate is computed by an exact L0 kernel).
Filled in: Phase 15 (LE12), the re-tune grid slice.

"Which candidates does one bounded re-tune evaluate, which of them are neighbours, and how good
is the neighbourhood of each?" The answer is DATA only:

* ``retune_grid`` builds, for 1 to 4 axes, every combination of ``current - step``, ``current``
  and ``current + step`` (3^k points), drops a point when any of its values leaves the closed
  bounds of its axis, and flags the one point that is the status quo. A candidate id is
  ``content_id`` over the (name, value) pairs sorted by name, so it does not depend on the order
  in which the axes were given, and neither does the order of the candidates (axes sorted by
  name, each axis from ``-step`` to ``+step``, the first axis slowest).
* ``grid_neighbours`` gives the radius-1 neighbours of every candidate: the candidates that
  differ on exactly one axis by exactly one step. The relation is symmetric; a neighbour that
  the bounds dropped is simply absent.
* ``plateau_scores`` gives the neighbourhood mean of the objective J as an exact ``Fraction``;
  ``plateau_ranking`` orders the scored candidates by score (highest first), then id.

Everything is exact: values are ``Decimal`` sums formed under a context that traps ``Inexact``,
scores are ``Fraction``. No float, no rounding inside the ranking. A value that cannot be formed
is refused with ``RetuneGridError``; a J that was not supplied gives ``None`` for every score
that needs it. Nothing here returns a default number.

Decisions the plan leaves open, taken here (each only tightens or is neutral):

* The neighbourhood of the plateau score is CLOSED: the mean is over the candidate's own J and
  the J of its radius-1 neighbours. The plan says only "the neighbour mean". With an open
  neighbourhood (the neighbours alone) a score would ignore the candidate it ranks, so a hole
  between good neighbours would outrank them, and a candidate whose neighbours were all dropped
  by the bounds would have no score at all. With the closed one an isolated peak is still pulled
  down by its neighbours (the LEARNING_RESEARCH rule that it fails), and every candidate of a
  grid has a defined score.
* A score needs EVERY J of its neighbourhood. One missing J (the key absent, or ``None``) makes
  the score ``None``; the mean is never taken over the values that happen to exist, because that
  would let a failed neighbour raise a score.
* A J for an id that is not a candidate of the grid is refused (it cannot belong to this study).
* A point outside the bounds of any one of its axes is dropped whole; no value is clamped to a
  bound (a clamped value would be a candidate off the grid).
* Two axis values that are numerically equal give the same id (``1.50`` and ``1.5``): the id is
  formed from the canonical decimal text.
* ``quantize_plateau_score`` (1E-12, half even) exists only to WRITE a score into a record; the
  ranking always compares the exact fractions.

No I/O, no clock read, no randomness.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Context, Decimal, DecimalException, DivisionByZero, Inexact, InvalidOperation
from decimal import Overflow as DecimalOverflow
from fractions import Fraction
from itertools import product
from types import MappingProxyType
from typing import Final

from trader_domain.canonical_json import CanonicalJsonError, content_id

CANDIDATE_ID_PREFIX: Final = "rtc_"
"""Engineering name, no document id: the prefix of a re-tune candidate id."""

GRID_OFFSETS: Final = (-1, 0, 1)
"""LE12: "+/-1 grid step": the steps taken on one axis, in candidate order."""

PLATEAU_SCORE_QUANTUM: Final = Decimal("0.000000000001")
"""1E-12, the quantum at which a statistic crosses into a record (the D-21 quantum of Phase 4)."""

_SCORE_EXPONENT: Final = -12
_SCORE_SCALE: Final = 10**12
_EXACT: Final = Context(
    prec=120, traps=[InvalidOperation, Inexact, DecimalOverflow, DivisionByZero]
)


class RetuneGridError(ValueError):
    """An axis, a grid or an objective value that this module refuses."""


@dataclass(frozen=True, slots=True)
class RetuneGridPolicy:
    """The bounds of one re-tune grid (LE12 and ``lab.retune.max_candidates``).

    ``radius`` is ``lab.stability.radius`` in grid steps; only 1 is implemented, and any other
    value is refused by ``retune_grid`` rather than silently treated as 1.
    """

    max_params: int = 4
    max_candidates: int = 81
    radius: int = 1


RETUNE_GRID_POLICY: Final = RetuneGridPolicy()


def _finite_decimal(value: object, what: str) -> Decimal:
    if type(value) is not Decimal:
        raise RetuneGridError(f"{what} must be a Decimal, not {type(value).__name__}")
    if not value.is_finite():
        raise RetuneGridError(f"{what} must be finite")
    return value


@dataclass(frozen=True, slots=True)
class RetuneAxis:
    """One tunable parameter: where it is now, its grid step and its closed bounds."""

    name: str
    current: Decimal
    step: Decimal
    lower: Decimal
    upper: Decimal

    def __post_init__(self) -> None:
        if type(self.name) is not str or not self.name:
            raise RetuneGridError("an axis name must be non-empty text")
        current = _finite_decimal(self.current, f"{self.name}.current")
        step = _finite_decimal(self.step, f"{self.name}.step")
        lower = _finite_decimal(self.lower, f"{self.name}.lower")
        upper = _finite_decimal(self.upper, f"{self.name}.upper")
        if step <= 0:
            raise RetuneGridError(f"{self.name}.step must be greater than zero")
        if not lower <= current <= upper:
            raise RetuneGridError(f"{self.name}: lower <= current <= upper does not hold")


@dataclass(frozen=True, slots=True)
class RetuneCandidate:
    """One grid point. ``params`` and ``offsets`` follow the axes sorted by name."""

    candidate_id: str
    params: tuple[tuple[str, Decimal], ...]
    offsets: tuple[int, ...]
    is_status_quo: bool


@dataclass(frozen=True, slots=True)
class RetuneGrid:
    """The axes (sorted by name) and the candidates that are inside every bound, in grid order."""

    axes: tuple[RetuneAxis, ...]
    candidates: tuple[RetuneCandidate, ...]

    @property
    def status_quo(self) -> RetuneCandidate:
        """The candidate whose every value is the current one."""
        found = [candidate for candidate in self.candidates if candidate.is_status_quo]
        if len(found) != 1:
            raise RetuneGridError("a grid holds exactly one status quo candidate")
        return found[0]


def _axis_value(axis: RetuneAxis, offset: int) -> Decimal:
    try:
        return _EXACT.add(axis.current, _EXACT.multiply(axis.step, Decimal(offset)))
    except DecimalException as error:
        raise RetuneGridError(f"{axis.name}: the grid value cannot be formed exactly") from error


def _candidate_id(params: tuple[tuple[str, Decimal], ...]) -> str:
    try:
        return content_id(CANDIDATE_ID_PREFIX, [[name, value] for name, value in params])
    except CanonicalJsonError as error:
        raise RetuneGridError(f"a candidate has no canonical id: {error}") from error


def _sorted_axes(axes: Iterable[RetuneAxis], policy: RetuneGridPolicy) -> tuple[RetuneAxis, ...]:
    if type(policy) is not RetuneGridPolicy or type(policy.radius) is not int or policy.radius != 1:
        raise RetuneGridError("only a RetuneGridPolicy of radius 1 is implemented")
    if (
        type(policy.max_params) is not int
        or not 1 <= policy.max_params <= RETUNE_GRID_POLICY.max_params
    ):
        raise RetuneGridError("max_params must be an integer in 1..4")
    if (
        type(policy.max_candidates) is not int
        or not 1 <= policy.max_candidates <= RETUNE_GRID_POLICY.max_candidates
    ):
        raise RetuneGridError("max_candidates must be an integer in 1..81")
    given = tuple(axes)
    if any(type(axis) is not RetuneAxis for axis in given):
        raise RetuneGridError("every axis must be a RetuneAxis")
    if not 1 <= len(given) <= policy.max_params:
        raise RetuneGridError(f"a grid has 1 to {policy.max_params} axes, not {len(given)}")
    if len({axis.name for axis in given}) != len(given):
        raise RetuneGridError("two axes have the same name")
    return tuple(sorted(given, key=lambda axis: axis.name))


def retune_grid(
    axes: Iterable[RetuneAxis], policy: RetuneGridPolicy = RETUNE_GRID_POLICY
) -> RetuneGrid:
    """Every in-bounds combination of ``current - step``, ``current``, ``current + step``.

    Raises:
        RetuneGridError: no axis or more than ``policy.max_params``, a repeated name, a policy
            whose radius is not 1, more candidates than ``policy.max_candidates``, or a value
            that has no exact or canonical form.
    """
    ordered = _sorted_axes(axes, policy)
    options = tuple(
        tuple(
            (offset, value)
            for offset in GRID_OFFSETS
            if axis.lower <= (value := _axis_value(axis, offset)) <= axis.upper
        )
        for axis in ordered
    )
    count = 1
    for choices in options:
        count *= len(choices)
    if count > policy.max_candidates:
        raise RetuneGridError(f"{count} candidates exceed the bound of {policy.max_candidates}")
    candidates: list[RetuneCandidate] = []
    for point in product(*options):
        offsets = tuple(offset for offset, _ in point)
        values = tuple(value for _, value in point)
        params = tuple((axis.name, value) for axis, value in zip(ordered, values, strict=True))
        candidates.append(
            RetuneCandidate(
                candidate_id=_candidate_id(params),
                params=params,
                offsets=offsets,
                is_status_quo=not any(offsets),
            )
        )
    if len({candidate.candidate_id for candidate in candidates}) != len(candidates):
        raise RetuneGridError("two candidates have the same id")
    return RetuneGrid(axes=ordered, candidates=tuple(candidates))


def _is_one_step(left: tuple[int, ...], right: tuple[int, ...]) -> bool:
    if len(left) != len(right):
        raise RetuneGridError("two candidates of one grid have different axis counts")
    return sum(abs(a - b) for a, b in zip(left, right, strict=True)) == 1


def grid_neighbours(grid: RetuneGrid) -> Mapping[str, tuple[str, ...]]:
    """For every candidate id, the ids (in grid order) one step away on exactly one axis."""
    neighbours = {
        candidate.candidate_id: tuple(
            other.candidate_id
            for other in grid.candidates
            if _is_one_step(candidate.offsets, other.offsets)
        )
        for candidate in grid.candidates
    }
    if len(neighbours) != len(grid.candidates):
        raise RetuneGridError("two candidates have the same id")
    return MappingProxyType(neighbours)


def _objective(j_by_id: Mapping[str, Decimal | None], candidate_id: str) -> Fraction | None:
    value = j_by_id.get(candidate_id)
    if value is None:
        return None
    return Fraction(_finite_decimal(value, f"J of {candidate_id}"))


def plateau_scores(
    grid: RetuneGrid, j_by_id: Mapping[str, Decimal | None]
) -> Mapping[str, Fraction | None]:
    """The exact mean of J over each candidate and its radius-1 neighbours (closed neighbourhood).

    A score is ``None`` when the J of the candidate or of any one of its neighbours is missing
    (absent or ``None``).

    Raises:
        RetuneGridError: a J that is not a finite ``Decimal``, or a J for an id that is not a
            candidate of ``grid``.
    """
    neighbours = grid_neighbours(grid)
    unknown = sorted(str(key) for key in j_by_id if key not in neighbours)
    if unknown:
        raise RetuneGridError(f"J was given for an id outside the grid: {unknown[0][:40]!r}")
    objective = {candidate_id: _objective(j_by_id, candidate_id) for candidate_id in neighbours}
    scores: dict[str, Fraction | None] = {}
    for candidate_id, near in neighbours.items():
        values = [objective[candidate_id], *(objective[other] for other in near)]
        known = [value for value in values if value is not None]
        scores[candidate_id] = (
            sum(known, Fraction(0)) / len(known) if len(known) == len(values) else None
        )
    return MappingProxyType(scores)


def plateau_ranking(scores: Mapping[str, Fraction | None]) -> tuple[str, ...]:
    """The ids that have a score, best first: the highest score, then the id (LE12 priority).

    A candidate whose score is ``None`` is not ranked at all; it is never placed last with a
    stand-in number.
    """
    scored = [(score, candidate_id) for candidate_id, score in scores.items() if score is not None]
    for score, candidate_id in scored:
        if type(score) is not Fraction or type(candidate_id) is not str:
            raise RetuneGridError("a plateau score is a Fraction keyed by a candidate id")
    return tuple(
        candidate_id for score, candidate_id in sorted(scored, key=lambda row: (-row[0], row[1]))
    )


def quantize_plateau_score(score: Fraction) -> Decimal:
    """``score`` at ``PLATEAU_SCORE_QUANTUM`` (half even), for a record; never for the ranking.

    The scale step runs in the module's own exact context, never the ambient thread context, so
    the exponent is always -12 and no digit is dropped.

    Raises:
        RetuneGridError: ``score`` is not a ``Fraction``, or its quantized value has more digits
            than the exact context holds.
    """
    if type(score) is not Fraction:
        raise RetuneGridError("a plateau score is a Fraction")
    try:
        quantized = Decimal(round(score * _SCORE_SCALE)).scaleb(_SCORE_EXPONENT, _EXACT)
    except DecimalException as error:
        raise RetuneGridError("a plateau score has no exact 1E-12 form") from error
    if quantized.as_tuple().exponent != _SCORE_EXPONENT:
        raise RetuneGridError("a plateau score has no exact 1E-12 form")
    return quantized
