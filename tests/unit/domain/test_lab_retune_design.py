"""LE12 study design (.cache/learning-design/PLAN.md:746-747 and 1386-1397).

Every expected number is a literal from the plan or a written-out binomial; no clock is read and
nothing sleeps. Each boundary control shows the value at the bound and the adjacent value that is
refused, with the exact refusal (class and message) of the intended guard, so a refusal by a later
unrelated guard does not pass.

Each control has at least one mutant (lesson 81): an in-memory copy of the real module text with
one anchored replacement, executed into a throwaway module object (the file is never touched).
The control holds on the real module and on an unchanged copy, and fails with an AssertionError
on its mutant. A missing or repeated anchor is a ``MutantNotAppliedError``, never a kill.
"""

import ast
import sys
from collections.abc import Callable
from dataclasses import FrozenInstanceError
from decimal import Decimal
from functools import partial
from math import comb
from pathlib import Path
from types import ModuleType
from typing import Final, NamedTuple

import pytest

from trader_domain import lab_retune_design
from trader_domain.lab_retune_grid import RETUNE_GRID_POLICY, RetuneGridPolicy
from trader_domain.lab_retune_schedule import RetuneSchedulePolicy

type ModuleControl = Callable[[ModuleType], None]
type TextControl = Callable[[str], None]

SOURCE: Final = Path(str(lab_retune_design.__file__))
MUTANT_NAME: Final = "lab_retune_design_mutant"
_REFUSALS: Final = (TypeError, ValueError, ArithmeticError, AttributeError)

PLAN_FIELDS: Final = frozenset(
    {
        "window_days",
        "cpcv_groups",
        "cpcv_test_groups",
        "cscv_blocks",
        "max_candidates",
        "stress_multiple",
    }
)
INT_FIELDS: Final = (
    "window_days",
    "cpcv_groups",
    "cpcv_test_groups",
    "cscv_blocks",
    "max_candidates",
)
# Not ints: each value with the type name the refusal must report.
NOT_INTS: Final = (
    (True, "bool"),
    (False, "bool"),
    (10.0, "float"),
    ("10", "str"),
    (Decimal(10), "Decimal"),
    (None, "NoneType"),
)
# Rows of groups N, test groups k, splits C(N, k) and paths k * C(N, k) / N.
CPCV_TABLE: Final = (
    (10, 2, 45, 9),
    (6, 2, 15, 5),
    (10, 1, 10, 1),
    (12, 3, 220, 55),
    (2, 1, 2, 1),
    (64, 1, 64, 1),
    (40, 3, 9_880, 741),
)
# Words of the Phase 12 split rules (group shrink, embargo, purge) that this module must not own.
P12_OWNED_WORDS: Final = ("embargo", "shrink", "purge", "lookback", "max_hold", "min_groups")


class Refused(NamedTuple):
    """The refusal a call raised: its exact class and its message."""

    error: type[BaseException]
    message: str


class MutantNotAppliedError(LookupError):
    """An anchor that is missing or repeated; never an AssertionError, so never a kill."""


class _SubDecimal(Decimal):
    """A Decimal subclass: not exactly a Decimal."""


def _outcome(call: Callable[[], object]) -> object:
    """The value of ``call()``, or the refusal it raised."""
    try:
        value = call()
    except _REFUSALS as error:
        return Refused(type(error), str(error))
    return value


def _read(target: object, name: str) -> object:
    """The attribute ``name`` of ``target`` (a property is computed here), or its refusal."""
    return _outcome(partial(getattr, target, name))


def _make(module: ModuleType, **fields: object) -> object:
    """A design of ``module`` built from ``fields``, or the refusal of its constructor."""
    return _outcome(partial(module.RetuneStudyDesign, **fields))


def _derived(module: ModuleType, name: str, **fields: object) -> object:
    """``name`` of a design built from ``fields``, or the refusal of either step."""
    design = _make(module, **fields)
    if isinstance(design, Refused):
        return design
    return _read(design, name)


def _comb_plus_one(n: int, k: int) -> int:
    """A broken binomial: one more than C(n, k)."""
    return comb(n, k) + 1


def _source() -> str:
    return SOURCE.read_text(encoding="utf-8")


def _replace_once(text: str, anchor: str, replacement: str) -> str:
    if text.count(anchor) != 1:
        raise MutantNotAppliedError(anchor)
    return text.replace(anchor, replacement)


def _execute(monkeypatch: pytest.MonkeyPatch, text: str) -> ModuleType:
    """``text`` executed into a throwaway module object under the real module's file name."""
    module = ModuleType(MUTANT_NAME)
    module.__file__ = str(SOURCE)
    monkeypatch.setitem(sys.modules, MUTANT_NAME, module)
    exec(compile(text, str(SOURCE), "exec"), module.__dict__)  # noqa: S102 - the in-memory mutant
    return module


def _mutant(monkeypatch: pytest.MonkeyPatch, anchor: str, replacement: str) -> ModuleType:
    """An executed in-memory copy of the real module text with one anchored replacement."""
    return _execute(monkeypatch, _replace_once(_source(), anchor, replacement))


# --- module controls: each runs the subject of ``module`` on concrete input ----------------------


def plan_values(module: ModuleType) -> None:
    """PLAN.md:746-747: 365, 10, 2, 12, 81 and 2.0, with 2.0 kept as written."""
    design = module.RETUNE_STUDY_DESIGN
    assert design == _make(
        module,
        window_days=365,
        cpcv_groups=10,
        cpcv_test_groups=2,
        cscv_blocks=12,
        max_candidates=81,
        stress_multiple=Decimal("2.0"),
    )
    assert (
        design.window_days,
        design.cpcv_groups,
        design.cpcv_test_groups,
        design.cscv_blocks,
        design.max_candidates,
    ) == (365, 10, 2, 12, 81)
    assert type(design.stress_multiple) is Decimal
    assert design.stress_multiple.as_tuple() == (0, (2, 0), -1)


def plan_counts(module: ModuleType) -> None:
    """PLAN.md:1386-1397: 45 splits, 9 paths, 924 CSCV combinations, 4 parameters, 365 days."""
    design = module.RETUNE_STUDY_DESIGN
    assert _read(design, "cpcv_split_count") == 45
    assert _read(design, "cpcv_path_count") == 9
    assert _read(design, "cscv_combination_count") == 924
    assert _read(design, "max_grid_params") == 4
    # 365 days of 86,400 s of 1,000,000,000 ns.
    assert _read(design, "window_ns") == 31_536_000_000_000_000


def cpcv_counts(module: ModuleType) -> None:
    """C(N, k) and k * C(N, k) / N on a table; the paths also equal C(N-1, k-1)."""
    for groups, tests, splits, paths in CPCV_TABLE:
        fields = {"cpcv_groups": groups, "cpcv_test_groups": tests}
        assert _derived(module, "cpcv_split_count", **fields) == splits
        assert _derived(module, "cpcv_path_count", **fields) == paths
        assert paths == comb(groups - 1, tests - 1)


def path_remainder_is_refused(module: ModuleType) -> None:
    """A k * C(N, k) that N does not divide is refused, never floored (a broken binomial)."""
    design = module.RetuneStudyDesign()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(module, "comb", _comb_plus_one)
        assert _read(design, "cpcv_split_count") == 46
        assert _read(design, "cpcv_path_count") == Refused(
            module.RetuneDesignError, "k * C(N, k) / N is not a whole number of paths"
        )


def cscv_counts(module: ModuleType) -> None:
    """C(S, S/2) for every accepted even S: 924 for the plan's 12, 3,432 for the largest, 14.

    S = 16 is refused (``cscv_bounds``); its refusal names C(16, 8) = 12,870, the erratum value.
    """
    for blocks, combinations in (
        (12, 924),
        (2, 2),
        (4, 6),
        (6, 20),
        (8, 70),
        (10, 252),
        (14, 3_432),
    ):
        assert _derived(module, "cscv_combination_count", cscv_blocks=blocks) == combinations


def grid_params(module: ModuleType) -> None:
    """log3(max_candidates): 1, 2, 3 and 4 parameters for 3, 9, 27 and 81 candidates."""
    for candidates, params in ((3, 1), (9, 2), (27, 3), (81, 4)):
        assert _derived(module, "max_grid_params", max_candidates=candidates) == params


def window_bounds(module: ModuleType) -> None:
    """window_days 1..3650: each bound is accepted and its outer neighbour refused."""
    error = module.RetuneDesignError
    assert _derived(module, "window_ns", window_days=1) == 86_400_000_000_000
    assert _make(module, window_days=0) == Refused(error, "window_days must be in 1..3650, not 0")
    assert _derived(module, "window_days", window_days=3_650) == 3_650
    assert _make(module, window_days=3_651) == Refused(
        error, "window_days must be in 1..3650, not 3651"
    )


def cpcv_bounds(module: ModuleType) -> None:
    """cpcv_groups 2..64 and cpcv_test_groups from 1: each bound and its outer neighbour."""
    error = module.RetuneDesignError
    assert _derived(module, "cpcv_split_count", cpcv_groups=2, cpcv_test_groups=1) == 2
    assert _make(module, cpcv_groups=1, cpcv_test_groups=1) == Refused(
        error, "cpcv_groups must be in 2..64, not 1"
    )
    assert _derived(module, "cpcv_split_count", cpcv_groups=64, cpcv_test_groups=1) == 64
    assert _make(module, cpcv_groups=65, cpcv_test_groups=1) == Refused(
        error, "cpcv_groups must be in 2..64, not 65"
    )
    assert _derived(module, "cpcv_test_groups", cpcv_test_groups=1) == 1
    assert _make(module, cpcv_test_groups=0) == Refused(
        error, "cpcv_test_groups must be in 1..64, not 0"
    )


def k_below_n(module: ModuleType) -> None:
    """k = N - 1 leaves one training group; k = N and k = N + 1 leave none and are refused."""
    error = module.RetuneDesignError
    assert _derived(module, "cpcv_path_count", cpcv_groups=10, cpcv_test_groups=9) == 9
    assert _make(module, cpcv_groups=10, cpcv_test_groups=10) == Refused(
        error, "cpcv_test_groups 10 must be fewer than cpcv_groups 10"
    )
    assert _make(module, cpcv_groups=10, cpcv_test_groups=11) == Refused(
        error, "cpcv_test_groups 11 must be fewer than cpcv_groups 10"
    )


def split_bound(module: ModuleType) -> None:
    """At most 10,000 splits: C(40, 3) = 9,880 is accepted, C(41, 3) = 10,660 is refused."""
    assert _derived(module, "cpcv_split_count", cpcv_groups=40, cpcv_test_groups=3) == 9_880
    assert _make(module, cpcv_groups=41, cpcv_test_groups=3) == Refused(
        module.RetuneDesignError, "C(41, 3) = 10660 splits exceed 10000"
    )


def cscv_bounds(module: ModuleType) -> None:
    """cscv_blocks 2..16 and C(S, S/2) <= 10,000 (the P12 PBO kernel's MAX_COMBINATIONS).

    2 and 14 (C(14, 7) = 3,432) are accepted; 16 is refused by the combination bound with
    C(16, 8) = 12,870 (PLAN.md:1397, not the paper's 12,780); 0, 1, 17 and 18 by the range.
    """
    error = module.RetuneDesignError
    assert _derived(module, "cscv_combination_count", cscv_blocks=2) == 2
    assert _make(module, cscv_blocks=1) == Refused(error, "cscv_blocks must be in 2..16, not 1")
    assert _make(module, cscv_blocks=0) == Refused(error, "cscv_blocks must be in 2..16, not 0")
    assert _derived(module, "cscv_combination_count", cscv_blocks=14) == 3_432
    assert _make(module, cscv_blocks=16) == Refused(
        error, "C(16, 8) = 12870 CSCV combinations exceed 10000"
    )
    assert _make(module, cscv_blocks=17) == Refused(error, "cscv_blocks must be in 2..16, not 17")
    assert _make(module, cscv_blocks=18) == Refused(error, "cscv_blocks must be in 2..16, not 18")


def cscv_even(module: ModuleType) -> None:
    """S = 12 is accepted; its odd neighbours 11 and 13 are refused by the parity rule."""
    error = module.RetuneDesignError
    assert _derived(module, "cscv_combination_count", cscv_blocks=12) == 924
    assert _make(module, cscv_blocks=11) == Refused(error, "cscv_blocks must be even, not 11")
    assert _make(module, cscv_blocks=13) == Refused(error, "cscv_blocks must be even, not 13")


def candidate_cap_powers(module: ModuleType) -> None:
    """max_candidates is 3**k for k in 1..4; its neighbours and 3**0, 3**5 are refused."""
    for good in (3, 9, 27, 81):
        assert _derived(module, "max_candidates", max_candidates=good) == good
    for bad in (1, 2, 4, 8, 10, 26, 28, 80, 82, 243):
        assert _make(module, max_candidates=bad) == Refused(
            module.RetuneDesignError, f"max_candidates must be 3**k for k in 1..4, not {bad}"
        )


def stress_bounds(module: ModuleType) -> None:
    """stress_multiple: finite, 2 <= m <= 10 (P12 CostPolicy ge=2); 1.99 and past 10 refused."""
    for good in ("2", "2.0", "2.00", "10", "10.00"):
        assert _derived(module, "stress_multiple", stress_multiple=Decimal(good)) == Decimal(good)
    for bad in (
        "1.99",
        "1.01",
        "1",
        "1.00",
        "0",
        "-2.0",
        "10.01",
        "NaN",
        "sNaN",
        "Infinity",
        "-Infinity",
    ):
        assert _make(module, stress_multiple=Decimal(bad)) == Refused(
            module.RetuneDesignError, f"stress_multiple must be finite with 2 <= m <= 10, not {bad}"
        )


def int_fields_are_exact_ints(module: ModuleType) -> None:
    """A bool, a float, a str, a Decimal or None in an int field is a TypeError of that field."""
    for field in INT_FIELDS:
        for value, name in NOT_INTS:
            assert _make(module, **{field: value}) == Refused(
                TypeError, f"{field} must be an int, not {name}"
            )


def stress_is_an_exact_decimal(module: ModuleType) -> None:
    """stress_multiple is exactly a Decimal: a float, int, str, bool, None or subclass is not."""
    for value, name in (
        (2.0, "float"),
        (2, "int"),
        ("2.0", "str"),
        (True, "bool"),
        (None, "NoneType"),
        (_SubDecimal("2.0"), "_SubDecimal"),
    ):
        assert _make(module, stress_multiple=value) == Refused(
            TypeError, f"stress_multiple must be a Decimal, not {name}"
        )


def design_is_frozen(module: ModuleType) -> None:
    """A design is immutable: assigning a field is refused and leaves the value."""
    design = module.RetuneStudyDesign()
    outcome = _outcome(partial(setattr, design, "window_days", 1))
    assert isinstance(outcome, Refused)
    assert outcome.error is FrozenInstanceError
    assert design.window_days == 365


def schedule_keys_stay_in_the_schedule(module: ModuleType) -> None:
    """The design's fields are the plan rows only; no schedule key is a field."""
    fields = frozenset(module.RetuneStudyDesign.__dataclass_fields__)
    assert fields == PLAN_FIELDS
    assert fields.isdisjoint(RetuneSchedulePolicy.__dataclass_fields__)


def plan_design_is_consistent(module: ModuleType) -> None:
    """The plan design agrees with the plan grid and schedule policies, default or explicit."""
    check = module.check_design_consistency
    design = module.RETUNE_STUDY_DESIGN
    assert _outcome(partial(check, design)) is None
    explicit = partial(
        check, design, grid_policy=RETUNE_GRID_POLICY, schedule_policy=RetuneSchedulePolicy()
    )
    assert _outcome(explicit) is None
    # The adjacent consistent pair: a 3-parameter design against a 3-parameter grid policy.
    small = module.RetuneStudyDesign(max_candidates=27)
    small_grid = RetuneGridPolicy(max_params=3, max_candidates=27)
    assert _outcome(partial(check, small, grid_policy=small_grid)) is None


def candidate_cap_matches_the_grid(module: ModuleType) -> None:
    """A max_candidates that differs from the grid policy's is refused (parameter caps equal)."""
    check, error = module.check_design_consistency, module.RetuneDesignError
    design = module.RETUNE_STUDY_DESIGN
    for cap in (27, 80, 82):
        assert _outcome(
            partial(check, design, grid_policy=RetuneGridPolicy(max_candidates=cap))
        ) == Refused(error, f"max_candidates 81 differs from the grid policy's {cap}")
    assert _outcome(partial(check, module.RetuneStudyDesign(max_candidates=27))) == Refused(
        error, "max_candidates 27 differs from the grid policy's 81"
    )


def parameter_cap_matches_the_grid(module: ModuleType) -> None:
    """A parameter cap that differs from the grid policy's max_params is refused (caps equal)."""
    check, error = module.check_design_consistency, module.RetuneDesignError
    design = module.RETUNE_STUDY_DESIGN
    for params in (3, 5):
        assert _outcome(
            partial(check, design, grid_policy=RetuneGridPolicy(max_params=params))
        ) == Refused(
            error, f"the parameter cap 4 differs from the grid policy's max_params {params}"
        )


def interval_fits_the_window(module: ModuleType) -> None:
    """The schedule interval may equal the window; one day longer than the window is refused."""
    check, error = module.check_design_consistency, module.RetuneDesignError
    fortnight = RetuneSchedulePolicy(interval_days=14)
    equal = module.RetuneStudyDesign(window_days=14)
    assert _outcome(partial(check, equal, schedule_policy=fortnight)) is None
    shorter = module.RetuneStudyDesign(window_days=13)
    assert _outcome(partial(check, shorter, schedule_policy=fortnight)) == Refused(
        error, "the re-tune interval of 14 days is longer than the 13-day study window"
    )
    # No schedule policy stands for the schedule module's own defaults: interval_days 7.
    assert _outcome(partial(check, module.RetuneStudyDesign(window_days=7))) is None
    assert _outcome(partial(check, module.RetuneStudyDesign(window_days=6))) == Refused(
        error, "the re-tune interval of 7 days is longer than the 6-day study window"
    )


def arguments_are_exact_classes(module: ModuleType) -> None:
    """Each argument of the consistency check must be exactly its class."""
    check = module.check_design_consistency
    design = module.RETUNE_STUDY_DESIGN
    assert _outcome(partial(check, object())) == Refused(
        TypeError, "design must be a RetuneStudyDesign"
    )
    assert _outcome(partial(check, design, grid_policy=object())) == Refused(
        TypeError, "grid_policy must be a RetuneGridPolicy"
    )
    assert _outcome(partial(check, design, schedule_policy=object())) == Refused(
        TypeError, "schedule_policy must be a RetuneSchedulePolicy"
    )


MODULE_CONTROLS: Final[tuple[ModuleControl, ...]] = (
    plan_values,
    plan_counts,
    cpcv_counts,
    path_remainder_is_refused,
    cscv_counts,
    grid_params,
    window_bounds,
    cpcv_bounds,
    k_below_n,
    split_bound,
    cscv_bounds,
    cscv_even,
    candidate_cap_powers,
    stress_bounds,
    int_fields_are_exact_ints,
    stress_is_an_exact_decimal,
    design_is_frozen,
    schedule_keys_stay_in_the_schedule,
    plan_design_is_consistent,
    candidate_cap_matches_the_grid,
    parameter_cap_matches_the_grid,
    interval_fits_the_window,
    arguments_are_exact_classes,
)

_SPLITS: Final = "return comb(self.cpcv_groups, self.cpcv_test_groups)"
_PATHS: Final = "self.cpcv_test_groups * self.cpcv_split_count, self.cpcv_groups)"
_HALF: Final = "return comb(blocks, blocks // CSCV_HALVES)"
_COMBINATIONS_CHECK: Final = "if combinations > MAX_CSCV_COMBINATIONS:"
_POWERS: Final = "range(1, PLAN_MAX_GRID_PARAMS + 1)"
_STRESS_RANGE: Final = "MIN_STRESS_MULTIPLE <= multiple <= MAX_STRESS_MULTIPLE"
_EXCLUSIVE_FLOOR: Final = "MIN_STRESS_MULTIPLE < multiple <= MAX_STRESS_MULTIPLE"
_PLAN_STRESS: Final = 'stress_multiple: Decimal = Decimal("2.0")'
_CAP_CHECK: Final = "if design.max_candidates != grid_policy.max_candidates:"
_PARAMS_CHECK: Final = "if design.max_grid_params != grid_policy.max_params:"
_INTERVAL_CHECK: Final = "if schedule.interval_days > design.window_days:"

MODULE_MUTANTS: Final = (
    pytest.param(
        plan_values, "window_days: int = 365", "window_days: int = 364", id="plan_values-window"
    ),
    pytest.param(
        plan_values, "cpcv_groups: int = 10", "cpcv_groups: int = 9", id="plan_values-groups"
    ),
    pytest.param(
        plan_values,
        "cpcv_test_groups: int = 2",
        "cpcv_test_groups: int = 1",
        id="plan_values-test_groups",
    ),
    pytest.param(
        plan_values, "cscv_blocks: int = 12", "cscv_blocks: int = 14", id="plan_values-blocks"
    ),
    pytest.param(
        plan_values,
        "max_candidates: int = 81",
        "max_candidates: int = 27",
        id="plan_values-candidates",
    ),
    pytest.param(
        plan_values,
        _PLAN_STRESS,
        'stress_multiple: Decimal = Decimal("2")',
        id="plan_values-stress_digits",
    ),
    pytest.param(
        plan_counts,
        _SPLITS,
        "return comb(self.cpcv_groups, self.cpcv_test_groups + 1)",
        id="plan_counts-splits",
    ),
    pytest.param(
        plan_counts,
        _PATHS,
        "self.cpcv_test_groups * self.cpcv_split_count, self.cpcv_test_groups)",
        id="plan_counts-paths",
    ),
    pytest.param(
        plan_counts,
        _HALF,
        "return comb(blocks, blocks // CSCV_HALVES - 1)",
        id="plan_counts-cscv",
    ),
    pytest.param(plan_counts, "return exponent", "return exponent + 1", id="plan_counts-log3"),
    pytest.param(
        plan_counts,
        "return self.window_days * NS_PER_DAY",
        "return (self.window_days - 1) * NS_PER_DAY",
        id="plan_counts-window_ns",
    ),
    pytest.param(
        cpcv_counts,
        _SPLITS,
        "return comb(self.cpcv_groups - 1, self.cpcv_test_groups)",
        id="cpcv_counts-splits",
    ),
    pytest.param(
        path_remainder_is_refused,
        "if remainder:",
        "if remainder < 0:",
        id="path_remainder-floored",
    ),
    pytest.param(
        cscv_counts,
        _HALF,
        "return comb(blocks, blocks // CSCV_HALVES + 1)",
        id="cscv_counts-half",
    ),
    pytest.param(
        grid_params,
        "GRID_BRANCHING**exponent == max_candidates",
        "GRID_BRANCHING**exponent == max_candidates and exponent > 1",
        id="grid_params-no_k1",
    ),
    pytest.param(
        window_bounds,
        '_require_int("window_days", self.window_days, 1, MAX_WINDOW_DAYS)',
        '_require_int("window_days", self.window_days, 0, MAX_WINDOW_DAYS)',
        id="window_bounds-low",
    ),
    pytest.param(
        window_bounds,
        "NS_PER_DAY: Final = SECONDS_PER_DAY * NS_PER_S",
        "NS_PER_DAY: Final = (SECONDS_PER_DAY - 1) * NS_PER_S",
        id="window_bounds-day",
    ),
    pytest.param(
        window_bounds,
        "if not low <= number <= high:",
        "if not low <= number <= high + 1:",
        id="window_bounds-high",
    ),
    pytest.param(
        cpcv_bounds,
        "MIN_CPCV_GROUPS: Final = 2",
        "MIN_CPCV_GROUPS: Final = 1",
        id="cpcv_bounds-groups_low",
    ),
    pytest.param(
        cpcv_bounds,
        "MAX_CPCV_GROUPS: Final = 64",
        "MAX_CPCV_GROUPS: Final = 65",
        id="cpcv_bounds-groups_high",
    ),
    pytest.param(
        cpcv_bounds,
        '_require_int("cpcv_test_groups", test_groups, 1, MAX_CPCV_GROUPS)',
        '_require_int("cpcv_test_groups", test_groups, 0, MAX_CPCV_GROUPS)',
        id="cpcv_bounds-tests_low",
    ),
    pytest.param(k_below_n, "if k >= n:", "if k > n:", id="k_below_n-equal"),
    pytest.param(
        split_bound,
        "MAX_CPCV_SPLITS: Final = 10_000",
        "MAX_CPCV_SPLITS: Final = 10_660",
        id="split_bound-high",
    ),
    pytest.param(
        cscv_bounds,
        "MIN_CSCV_BLOCKS: Final = 2",
        "MIN_CSCV_BLOCKS: Final = 0",
        id="cscv_bounds-low",
    ),
    pytest.param(
        cscv_bounds,
        "MAX_CSCV_BLOCKS: Final = 16",
        "MAX_CSCV_BLOCKS: Final = 18",
        id="cscv_bounds-high",
    ),
    pytest.param(
        cscv_bounds,
        "MAX_CSCV_COMBINATIONS: Final = 10_000",
        "MAX_CSCV_COMBINATIONS: Final = 12_870",
        id="cscv_bounds-combinations_raised",
    ),
    pytest.param(
        cscv_bounds,
        _COMBINATIONS_CHECK,
        "if combinations < 0:",
        id="cscv_bounds-combinations_removed",
    ),
    pytest.param(cscv_even, "if s % CSCV_HALVES:", "if s % CSCV_HALVES < 0:", id="cscv_even-odd"),
    pytest.param(
        candidate_cap_powers,
        _POWERS,
        "range(1, PLAN_MAX_GRID_PARAMS + 2)",
        id="candidate_cap-k5",
    ),
    pytest.param(
        candidate_cap_powers, _POWERS, "range(0, PLAN_MAX_GRID_PARAMS + 1)", id="candidate_cap-k0"
    ),
    pytest.param(
        candidate_cap_powers,
        "GRID_BRANCHING**exponent == max_candidates",
        "GRID_BRANCHING**exponent >= max_candidates",
        id="candidate_cap-not_power",
    ),
    pytest.param(
        stress_bounds,
        "MIN_STRESS_MULTIPLE: Final = Decimal(2)",
        "MIN_STRESS_MULTIPLE: Final = Decimal(1)",
        id="stress_bounds-floor_one",
    ),
    pytest.param(
        stress_bounds,
        _STRESS_RANGE,
        "multiple <= MAX_STRESS_MULTIPLE",
        id="stress_bounds-floor_removed",
    ),
    pytest.param(
        stress_bounds, _STRESS_RANGE, "MIN_STRESS_MULTIPLE <= multiple", id="stress_bounds-high"
    ),
    pytest.param(stress_bounds, "not multiple.is_finite() or ", "", id="stress_bounds-not_finite"),
    pytest.param(
        int_fields_are_exact_ints,
        "if type(value) is not int:",
        "if not isinstance(value, int):",
        id="int_fields-bool",
    ),
    pytest.param(
        int_fields_are_exact_ints,
        "if type(value) is not int:",
        "if value is None:",
        id="int_fields-any_type",
    ),
    pytest.param(
        stress_is_an_exact_decimal,
        "if type(multiple) is not Decimal:",
        "if not isinstance(multiple, Decimal):",
        id="stress_type-subclass",
    ),
    pytest.param(
        design_is_frozen,
        "@dataclass(frozen=True, slots=True, kw_only=True)",
        "@dataclass(slots=True, kw_only=True)",
        id="frozen-mutable",
    ),
    pytest.param(
        schedule_keys_stay_in_the_schedule,
        "    window_days: int = 365",
        "    interval_days: int = 7\n    window_days: int = 365",
        id="schedule_keys-interval_field",
    ),
    pytest.param(
        plan_design_is_consistent,
        "grid_policy: RetuneGridPolicy = RETUNE_GRID_POLICY,",
        "grid_policy: RetuneGridPolicy = RetuneGridPolicy(max_candidates=27, max_params=3),",
        id="consistent-default_grid",
    ),
    pytest.param(
        plan_design_is_consistent,
        _CAP_CHECK,
        "if design.max_candidates == grid_policy.max_candidates:",
        id="consistent-inverted",
    ),
    pytest.param(
        candidate_cap_matches_the_grid,
        _CAP_CHECK,
        "if design.max_candidates < grid_policy.max_candidates:",
        id="candidate_cap_grid-one_sided",
    ),
    pytest.param(
        parameter_cap_matches_the_grid,
        _PARAMS_CHECK,
        "if design.max_grid_params < grid_policy.max_params:",
        id="parameter_cap_grid-one_sided",
    ),
    pytest.param(
        interval_fits_the_window,
        _INTERVAL_CHECK,
        "if schedule.interval_days >= design.window_days:",
        id="interval-equal_refused",
    ),
    pytest.param(
        interval_fits_the_window,
        "RetuneSchedulePolicy() if schedule_policy is None",
        "RetuneSchedulePolicy(interval_days=14) if schedule_policy is None",
        id="interval-default_schedule",
    ),
    pytest.param(
        arguments_are_exact_classes,
        "if type(design) is not RetuneStudyDesign:",
        "if design is None:",
        id="classes-design",
    ),
    pytest.param(
        arguments_are_exact_classes,
        "if type(grid_policy) is not RetuneGridPolicy:",
        "if grid_policy is None:",
        id="classes-grid",
    ),
    pytest.param(
        arguments_are_exact_classes,
        "if type(schedule) is not RetuneSchedulePolicy:",
        "if schedule is None:",
        id="classes-schedule",
    ),
)


# --- text controls: static facts of the module source -------------------------------------------


def _code_names(tree: ast.Module) -> frozenset[str]:
    """Every identifier the code binds or reads; docstrings and messages are prose, not names."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, ast.Attribute):
            names.add(node.attr)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.arg | ast.keyword) and node.arg is not None:
            names.add(node.arg)
        elif isinstance(node, ast.alias):
            names.add(node.asname or node.name)
    return frozenset(names)


def _bound_names(tree: ast.Module) -> frozenset[str]:
    """The names the module binds: assignment targets, functions, classes and their arguments."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
    return frozenset(names)


def exact_integer_arithmetic(text: str) -> None:
    """No float constant, no true division, no float or log helper; math gives comb only."""
    tree = ast.parse(text)
    nodes = tuple(ast.walk(tree))
    inexact = [
        ast.dump(node)
        for node in nodes
        if isinstance(node, ast.Constant) and type(node.value) in {float, complex}
    ]
    divisions = [
        ast.dump(node)
        for node in nodes
        if isinstance(node, ast.BinOp | ast.AugAssign) and isinstance(node.op, ast.Div)
    ]
    helpers = sorted(_code_names(tree) & {"float", "log", "log2", "log10", "sqrt", "isqrt"})
    from_math = sorted(
        alias.name
        for node in nodes
        if isinstance(node, ast.ImportFrom) and node.module == "math"
        for alias in node.names
    )
    plain_imports = [
        alias.name for node in nodes if isinstance(node, ast.Import) for alias in node.names
    ]
    assert inexact == []
    assert divisions == []
    assert helpers == []
    assert from_math == ["comb"]
    assert plain_imports == []


def no_p12_split_rule_here(text: str) -> None:
    """The group-shrink, embargo and purge rules stay in the Phase 12 split kernel."""
    names = [name.lower() for name in _code_names(ast.parse(text))]
    assert [word for word in P12_OWNED_WORDS if any(word in name for name in names)] == []


def no_schedule_key_is_bound(text: str) -> None:
    """No name the module binds is a schedule key (in any case): they stay in the schedule."""
    keys = frozenset(RetuneSchedulePolicy.__dataclass_fields__)
    bound = {name.lower() for name in _bound_names(ast.parse(text))}
    assert sorted(bound & keys) == []


def docstring_names_the_p12_owner(text: str) -> None:
    """The module docstring says that the shrink rule and the embargo belong to Phase 12."""
    doc = ast.get_docstring(ast.parse(text)) or ""
    assert "group-shrink rule" in doc
    assert "embargo formula" in doc
    assert "``trader_domain.lab_splits._design_shape``" in doc


TEXT_CONTROLS: Final[tuple[TextControl, ...]] = (
    exact_integer_arithmetic,
    no_p12_split_rule_here,
    no_schedule_key_is_bound,
    docstring_names_the_p12_owner,
)

_LAST_LINE: Final = "RETUNE_STUDY_DESIGN: Final = RetuneStudyDesign()"

TEXT_MUTANTS: Final = (
    pytest.param(
        exact_integer_arithmetic,
        _HALF,
        "return comb(blocks, blocks / CSCV_HALVES)",
        id="integer-true_division",
    ),
    pytest.param(
        exact_integer_arithmetic,
        "MAX_CPCV_SPLITS: Final = 10_000",
        "MAX_CPCV_SPLITS: Final = 1e4",
        id="integer-float_constant",
    ),
    pytest.param(
        exact_integer_arithmetic,
        "from math import comb",
        "from math import comb, log",
        id="integer-log_import",
    ),
    pytest.param(
        no_p12_split_rule_here,
        _LAST_LINE,
        _LAST_LINE + "\n\n\ndef embargo_ns(window_ns: int) -> int:\n    return window_ns // 100",
        id="p12_rule-embargo",
    ),
    pytest.param(
        no_schedule_key_is_bound,
        _LAST_LINE,
        _LAST_LINE + "\nINTERVAL_DAYS: Final = 7",
        id="schedule_key-constant",
    ),
    pytest.param(
        docstring_names_the_p12_owner,
        "lab_splits._design_shape",
        "lab_splits",
        id="p12_owner-unnamed",
    ),
)


# --- the tests ----------------------------------------------------------------------------------


def _control_id(control: object) -> str:
    return str(getattr(control, "__name__", control))


@pytest.mark.parametrize("control", MODULE_CONTROLS, ids=_control_id)
def test_the_control_holds_on_the_real_module(control: ModuleControl) -> None:
    control(lab_retune_design)


@pytest.mark.parametrize("control", TEXT_CONTROLS, ids=_control_id)
def test_the_text_control_holds_on_the_real_source(control: TextControl) -> None:
    control(_source())


@pytest.mark.parametrize(("control", "anchor", "replacement"), MODULE_MUTANTS)
def test_the_control_kills_its_mutant(
    monkeypatch: pytest.MonkeyPatch, control: ModuleControl, anchor: str, replacement: str
) -> None:
    control(lab_retune_design)
    mutant = _mutant(monkeypatch, anchor, replacement)
    with pytest.raises(AssertionError):
        control(mutant)


@pytest.mark.parametrize(("control", "anchor", "replacement"), TEXT_MUTANTS)
def test_the_text_control_kills_its_mutant(
    control: TextControl, anchor: str, replacement: str
) -> None:
    control(_source())
    mutated = _replace_once(_source(), anchor, replacement)
    with pytest.raises(AssertionError):
        control(mutated)


def test_stress_bounds_kills_the_exclusive_floor(monkeypatch: pytest.MonkeyPatch) -> None:
    # `<=` -> `<` at the floor 2 also refuses the plan's own 2.0, so that copy cannot build
    # RETUNE_STUDY_DESIGN: its import refusal is the copy's own stress guard and message.
    with pytest.raises(
        ValueError, match=r"^stress_multiple must be finite with 2 <= m <= 10, not 2\.0$"
    ) as refused:
        _mutant(monkeypatch, _STRESS_RANGE, _EXCLUSIVE_FLOOR)
    assert refused.type.__name__ == "RetuneDesignError"
    assert refused.type.__module__ == MUTANT_NAME
    # The same mutant with only the default moved off the floor imports; stress_bounds kills it.
    exclusive = _replace_once(_source(), _STRESS_RANGE, _EXCLUSIVE_FLOOR)
    off_floor = 'stress_multiple: Decimal = Decimal("3")'
    mutant = _execute(monkeypatch, _replace_once(exclusive, _PLAN_STRESS, off_floor))
    stress_bounds(lab_retune_design)
    with pytest.raises(AssertionError):
        stress_bounds(mutant)


def test_every_control_has_a_mutant() -> None:
    assert {row.values[0] for row in MODULE_MUTANTS} == set(MODULE_CONTROLS)
    assert {row.values[0] for row in TEXT_MUTANTS} == set(TEXT_CONTROLS)


def test_an_unchanged_copy_passes_every_control(monkeypatch: pytest.MonkeyPatch) -> None:
    # The executed copy behaves as the real module, so a kill above is the replacement's doing.
    copy = _mutant(monkeypatch, _LAST_LINE, _LAST_LINE)
    assert copy is not lab_retune_design
    assert copy.RetuneStudyDesign is not lab_retune_design.RetuneStudyDesign
    for control in MODULE_CONTROLS:
        control(copy)


def test_a_missing_or_repeated_anchor_is_never_a_kill(monkeypatch: pytest.MonkeyPatch) -> None:
    assert SOURCE.name == "lab_retune_design.py"
    assert SOURCE.is_file()
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "no such text in the module", "x")
    with pytest.raises(MutantNotAppliedError):
        _mutant(monkeypatch, "RetuneDesignError", "x")


def test_the_plan_design_is_the_real_constant() -> None:
    # The constant and a design built from the plan literals are equal and of the real class.
    assert type(lab_retune_design.RETUNE_STUDY_DESIGN) is lab_retune_design.RetuneStudyDesign
    literal = lab_retune_design.RetuneStudyDesign(
        window_days=365,
        cpcv_groups=10,
        cpcv_test_groups=2,
        cscv_blocks=12,
        max_candidates=81,
        stress_multiple=Decimal("2.0"),
    )
    assert literal == lab_retune_design.RETUNE_STUDY_DESIGN
    lab_retune_design.check_design_consistency(lab_retune_design.RETUNE_STUDY_DESIGN)
