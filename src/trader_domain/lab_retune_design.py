"""The declared study design of one bounded Lab re-tune: the LE12 numbers and their counts (L0).

Owner document: .cache/learning-design/PLAN.md, task LE12 "Lab bridge": the config rows
    ``lab.retune.window_days`` 365, ``.cpcv_groups`` 10, ``.cpcv_test_groups`` 2,
    ``.cscv_blocks`` 12, ``.max_candidates`` 81 and ``lab.slip.stress_multiple`` 2.0
    (PLAN.md:746-747), and the behaviour lines "+/-1 grid step on at most 4 parameters, so at
    most 81 candidates", "window 365 days, N = 10 groups, k = 2 (45 splits, 9 paths)", "2x cost
    stress" and "PBO <= 0.20 by CSCV with S = 12 (924 combinations). The paper prints 12,780 for
    S = 16; the correct value is 12,870" (PLAN.md:1386-1397). The Phase 12 plan quotes the same
    counts (.cache/p12-design/PLAN.md:517,527).
Filled in: Phase 15 (LE12), the study design slice.

``RetuneStudyDesign`` is DATA only: the declared numbers of one re-tune study and the counts the
plan derives from them, formed with ``math.comb`` and integer arithmetic (no float anywhere, no
true division):

* ``cpcv_split_count`` = C(N, k): 45 for N = 10, k = 2.
* ``cpcv_path_count`` = k * C(N, k) / N as an exact integer (9); a remainder is refused, never
  rounded. (The quotient always equals C(N-1, k-1); the remainder check guards the arithmetic.)
* ``cscv_combination_count`` = C(S, S/2): 924 for S = 12. For S = 16 it is 12,870 (the plan's
  erratum of the paper's 12,780), which exceeds the combination bound below, so S = 16 is refused
  and its refusal names that count.
* ``max_grid_params`` = log3(max_candidates): 4 for 81.
* ``window_ns`` = ``window_days`` whole UTC days, from the ``trader_domain.clock`` constants.

What this module deliberately does NOT do:

* It does not redefine the schedule keys ``lab.retune.interval_days`` and
  ``lab.retune.min_new_trades``; they stay in
  ``trader_domain.lab_retune_schedule.RetuneSchedulePolicy``, which ``check_design_consistency``
  only reads.
* It does not reimplement the CPCV group-shrink rule (fewer groups when a group is shorter than
  three embargoes) or the embargo formula max(max_hold, feature lookback, 1% of the window). Both
  belong to the Phase 12 split kernel, ``trader_domain.lab_splits._design_shape``, and nothing
  here computes either. The counts here are the DECLARED design's counts; the counts of an actual
  run come from that kernel, which may shrink N for a short window or answer NOT_APPLICABLE.

Decisions the plan leaves open, taken here (each only tightens or is neutral):

* ``max_candidates`` must be 3**k for k in 1..4: a whole +/-1 grid on k parameters has exactly
  3**k points, so any other cap would not be the cap of a whole grid.
* ``cpcv_groups`` is in 2..64 and C(N, k) is at most 10,000: the Phase 12 split kernel's
  ``MAX_GROUPS`` and ``MAX_FOLDS``, so a declared design is never one that kernel refuses for size.
* ``cscv_blocks`` is even (CSCV splits the blocks into two halves), in 2..16 (16 being the
  largest S the plan quotes; this bounds the input before any binomial is formed), and
  C(S, S/2) is at most 10,000: the Phase 12 PBO kernel's ``MAX_COMBINATIONS``
  (``trader_domain.lab_stats.pbo_cscv`` refuses more), so a declared design is never one that
  kernel refuses for size. That makes 14 the largest accepted S (C(14, 7) = 3,432); S = 16
  (C(16, 8) = 12,870) is refused by the combination bound.
* ``window_days`` is in 1..3,650.
* ``stress_multiple`` is exactly a ``Decimal``, finite, with 2 <= m <= 10. The floor 2 is the
  Phase 12 floor of the same key's consumer: ``trader_domain.cost_model.CostPolicy`` declares
  ``stress_multiple`` with ``Field(ge=2)`` (P12 BT9 reads ``lab.slip.stress_multiple`` 2.0 and
  lists mutation M12-25, stress multiple 1), so a declared design is never one that cost kernel
  refuses.
* ``check_design_consistency`` refuses a schedule whose ``interval_days`` is longer than the
  study window: a re-tune cadence longer than the window it studies would leave trades between
  two re-tunes that no study ever sees.

A bool is never an int here, and a wrong type is a ``TypeError``; a value outside its domain, or
a design that disagrees with a sibling policy, is a ``RetuneDesignError``. No I/O, no clock read,
no randomness.
"""

from dataclasses import dataclass
from decimal import Decimal
from math import comb
from typing import Final

from trader_domain.clock import NS_PER_S, SECONDS_PER_DAY
from trader_domain.lab_retune_grid import GRID_OFFSETS, RETUNE_GRID_POLICY, RetuneGridPolicy
from trader_domain.lab_retune_schedule import RetuneSchedulePolicy

NS_PER_DAY: Final = SECONDS_PER_DAY * NS_PER_S
"""One UTC day in nanoseconds, from the ``trader_domain.clock`` constants."""

GRID_BRANCHING: Final = len(GRID_OFFSETS)
"""The values of one +/-1 grid axis (``lab_retune_grid.GRID_OFFSETS``): -step, current, +step."""

PLAN_MAX_GRID_PARAMS: Final = 4
"""LE12: "+/-1 grid step on at most 4 parameters"."""

MAX_WINDOW_DAYS: Final = 3_650
"""Engineering bound, no document id: a study window of at most 3,650 days."""

MIN_CPCV_GROUPS: Final = 2
"""The Phase 12 ``CpcvSpec.groups`` minimum: one test group and at least one training group."""

MAX_CPCV_GROUPS: Final = 64
"""The Phase 12 split kernel's ``MAX_GROUPS`` (``trader_domain.lab_splits``)."""

MAX_CPCV_SPLITS: Final = 10_000
"""The Phase 12 split kernel's ``MAX_FOLDS``: the most CPCV splits one design may declare."""

MIN_CSCV_BLOCKS: Final = 2
"""The smallest even S: one block in each half."""

MAX_CSCV_BLOCKS: Final = 16
"""The largest S the plan quotes (LE12: "12,870 for S = 16"); a bound on the input only."""

MAX_CSCV_COMBINATIONS: Final = 10_000
"""The Phase 12 PBO kernel's ``MAX_COMBINATIONS`` (``trader_domain.lab_stats``): most C(S, S/2)."""

CSCV_HALVES: Final = 2
"""CSCV splits the S blocks into two halves of S/2 blocks (in-sample and out-of-sample)."""

MIN_STRESS_MULTIPLE: Final = Decimal(2)
"""Inclusive: the Phase 12 ``CostPolicy.stress_multiple`` floor ``Field(ge=2)`` (``cost_model``)."""

MAX_STRESS_MULTIPLE: Final = Decimal(10)
"""Engineering bound, no document id: the largest cost multiple a stress may declare."""


class RetuneDesignError(ValueError):
    """A study design value, or a design that disagrees with a sibling policy, that is refused."""


def _exact_int(name: str, value: object) -> int:
    """Return ``value`` when it is exactly an ``int``; a ``bool`` or any other type is refused."""
    if type(value) is not int:
        raise TypeError(f"{name} must be an int, not {type(value).__name__}")
    return value


def _require_int(name: str, value: object, low: int, high: int) -> int:
    """Return ``value`` when it is exactly an ``int`` in ``low..high``."""
    number = _exact_int(name, value)
    if not low <= number <= high:
        raise RetuneDesignError(f"{name} must be in {low}..{high}, not {number}")
    return number


def _grid_exponent(max_candidates: int) -> int:
    """k when ``max_candidates`` is 3**k for k in 1..PLAN_MAX_GRID_PARAMS; refused otherwise."""
    for exponent in range(1, PLAN_MAX_GRID_PARAMS + 1):
        if GRID_BRANCHING**exponent == max_candidates:
            return exponent
    raise RetuneDesignError(
        f"max_candidates must be {GRID_BRANCHING}**k for k in 1..{PLAN_MAX_GRID_PARAMS}, "
        f"not {max_candidates}"
    )


def _check_cpcv(groups: object, test_groups: object) -> None:
    n = _require_int("cpcv_groups", groups, MIN_CPCV_GROUPS, MAX_CPCV_GROUPS)
    k = _require_int("cpcv_test_groups", test_groups, 1, MAX_CPCV_GROUPS)
    if k >= n:
        raise RetuneDesignError(f"cpcv_test_groups {k} must be fewer than cpcv_groups {n}")
    if comb(n, k) > MAX_CPCV_SPLITS:
        raise RetuneDesignError(f"C({n}, {k}) = {comb(n, k)} splits exceed {MAX_CPCV_SPLITS}")


def _cscv_combinations(blocks: int) -> int:
    """C(S, S/2): the ways to split S blocks into two halves of S/2 blocks."""
    return comb(blocks, blocks // CSCV_HALVES)


def _check_cscv(blocks: object) -> None:
    s = _require_int("cscv_blocks", blocks, MIN_CSCV_BLOCKS, MAX_CSCV_BLOCKS)
    if s % CSCV_HALVES:
        raise RetuneDesignError(f"cscv_blocks must be even, not {s}")
    combinations = _cscv_combinations(s)
    if combinations > MAX_CSCV_COMBINATIONS:
        raise RetuneDesignError(
            f"C({s}, {s // CSCV_HALVES}) = {combinations} CSCV combinations exceed "
            f"{MAX_CSCV_COMBINATIONS}"
        )


def _check_stress(multiple: object) -> None:
    if type(multiple) is not Decimal:
        raise TypeError(f"stress_multiple must be a Decimal, not {type(multiple).__name__}")
    if not multiple.is_finite() or not MIN_STRESS_MULTIPLE <= multiple <= MAX_STRESS_MULTIPLE:
        raise RetuneDesignError(
            f"stress_multiple must be finite with {MIN_STRESS_MULTIPLE} <= m <= "
            f"{MAX_STRESS_MULTIPLE}, not {multiple}"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RetuneStudyDesign:
    """The declared numbers of one LE12 re-tune study; the defaults are the plan's values.

    The schedule keys are not fields here (see the module docstring); the derived counts are
    read-only properties computed from the fields on every read.
    """

    window_days: int = 365
    cpcv_groups: int = 10
    cpcv_test_groups: int = 2
    cscv_blocks: int = 12
    max_candidates: int = 81
    stress_multiple: Decimal = Decimal("2.0")

    def __post_init__(self) -> None:
        _require_int("window_days", self.window_days, 1, MAX_WINDOW_DAYS)
        _check_cpcv(self.cpcv_groups, self.cpcv_test_groups)
        _check_cscv(self.cscv_blocks)
        _grid_exponent(_exact_int("max_candidates", self.max_candidates))
        _check_stress(self.stress_multiple)

    @property
    def cpcv_split_count(self) -> int:
        """C(N, k): the number of CPCV train/test splits (45 for the plan's N = 10, k = 2)."""
        return comb(self.cpcv_groups, self.cpcv_test_groups)

    @property
    def cpcv_path_count(self) -> int:
        """k * C(N, k) / N, the number of CPCV backtest paths (9 for the plan); exact or refused.

        Raises:
            RetuneDesignError: the product is not a whole multiple of N.
        """
        paths, remainder = divmod(self.cpcv_test_groups * self.cpcv_split_count, self.cpcv_groups)
        if remainder:
            raise RetuneDesignError("k * C(N, k) / N is not a whole number of paths")
        return paths

    @property
    def cscv_combination_count(self) -> int:
        """C(S, S/2): the number of CSCV combinations (924 for the plan's S = 12)."""
        return _cscv_combinations(self.cscv_blocks)

    @property
    def max_grid_params(self) -> int:
        """log3(max_candidates): the most parameters one whole +/-1 grid holds (4 for 81)."""
        return _grid_exponent(self.max_candidates)

    @property
    def window_ns(self) -> int:
        """The study window in nanoseconds: ``window_days`` whole UTC days."""
        return self.window_days * NS_PER_DAY


RETUNE_STUDY_DESIGN: Final = RetuneStudyDesign()


def check_design_consistency(
    design: RetuneStudyDesign,
    *,
    grid_policy: RetuneGridPolicy = RETUNE_GRID_POLICY,
    schedule_policy: RetuneSchedulePolicy | None = None,
) -> None:
    """Refuse a design that disagrees with the re-tune grid policy or the re-tune schedule policy.

    ``schedule_policy`` ``None`` stands for ``RetuneSchedulePolicy()``, the schedule module's own
    defaults (the plan's values); this module keeps no copy of them.

    Raises:
        TypeError: an argument that is not exactly its class.
        RetuneDesignError: ``design.max_candidates`` differs from ``grid_policy.max_candidates``;
            ``design.max_grid_params`` differs from ``grid_policy.max_params``; or the schedule's
            ``interval_days`` is longer than ``design.window_days``.
    """
    schedule = RetuneSchedulePolicy() if schedule_policy is None else schedule_policy
    if type(design) is not RetuneStudyDesign:
        raise TypeError("design must be a RetuneStudyDesign")
    if type(grid_policy) is not RetuneGridPolicy:
        raise TypeError("grid_policy must be a RetuneGridPolicy")
    if type(schedule) is not RetuneSchedulePolicy:
        raise TypeError("schedule_policy must be a RetuneSchedulePolicy")
    if design.max_candidates != grid_policy.max_candidates:
        raise RetuneDesignError(
            f"max_candidates {design.max_candidates} differs from the grid policy's "
            f"{grid_policy.max_candidates}"
        )
    if design.max_grid_params != grid_policy.max_params:
        raise RetuneDesignError(
            f"the parameter cap {design.max_grid_params} differs from the grid policy's "
            f"max_params {grid_policy.max_params}"
        )
    if schedule.interval_days > design.window_days:
        raise RetuneDesignError(
            f"the re-tune interval of {schedule.interval_days} days is longer than the "
            f"{design.window_days}-day study window"
        )
