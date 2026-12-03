"""The LE2 ParamSpecs of the position-management tunables and the builders that turn validated
parameter values into the frozen OP15 policy values (L0, pure).

Owner document: the Phase 10-11 plan of 2026-10-15 (.cache/p10-design/PLAN.md): task OP15
    ("Behaviour. Parameters are ParamSpecs; the formulas are the rules designer's", rules PM-2,
    PM-3, PM-4 and PM-6) and the OP16 table "Keys (class H; tunables are ParamSpecs)"; the
    learning plan LE2 (``ParamSpec``: name, lo, hi, grid step, default, direction when raised,
    frequency proxy; ``trader_domain.learn_adapt``).
Filled in: Phase 11 (AR-P-11), task OP15, the binding ``manage_vocab`` and ``manage_eval`` left
    open ("the parameters are plain frozen dataclasses until OP15 binds them to the LE2
    ParamSpecs").

Each of the thirteen retained ``manage.*`` keys is in exactly one of three closed tables,
with its approved default. The closing K19 amendment removes ``manage.cluster.auto_reduce``:

* ``MANAGE_PARAM_SPECS``: the tunables that HAVE a closed range, so a ParamSpec can be declared.
* ``MANAGE_FIXED_NUMBERS``: the numeric keys for which neither the plan nor a ``manage_vocab``
  validator gives a closed range. A ParamSpec needs a finite ``lo`` and ``hi``; inventing one
  would be a guess, so these stay fixed at the plan default until the rules designer states a
  range. They are NOT tunable through LE2.
* ``MANAGE_FIXED_FLAGS``: the two retained booleans. A ParamSpec is numeric; a flag is not a
  ParamSpec.

Where each ParamSpec field comes from (``MANAGE_SPEC_SOURCES`` records it per key):

* ``lo``/``hi``: the bounds the ``manage_vocab`` validator accepts, read from its own constants.
  For ``manage.be_r`` and ``manage.trail.activate_r`` these are the plan's ranges NARROWED by P4
  AMENDMENT 6 (1.0..2.0 instead of 0.5..2.0, and 1.5..3.0 instead of 1.0..3.0): the validator is
  the authority. ``manage.time.soft_rho`` has no plan range and its validator domain ``(0, 1]``
  is open at zero, so it has no ``lo``: it is a fixed number (see below), not a ParamSpec.
* ``default``: the OP16 table.
* ``direction_when_raised``: the plan states it only for ``manage.be_r`` (PM-2 "LOOSEN when
  raised": the protective move happens later). The other three are DERIVED in that same sense
  from the evaluator's own formulas and are pinned by tests that run those formulas at ``lo``
  and ``hi``: a later trailing start and a wider chandelier multiple leave the stop further
  away (LOOSEN), a longer funding lead opens the close window earlier (TIGHTEN).
* ``grid_step``: the plan gives none for these keys. The steps here are an engineering
  declaration with no source text, bounded by two checked constraints: every default and both
  bounds lie on the grid (``manage.funding.tau_s`` stays a whole number of seconds), and the
  real LE2 consumer can move between every pair of neighbouring grid points.
  ``learn_adapt.apply_change`` refuses a parameter change larger than one grid step OR larger
  than 20 percent of the old value (learning plan LE2: "at most 1 grid step and 20% relative"),
  so a grid point ``p`` can be left only when ``grid_step <= p/5``; on a uniform grid that is
  ``grid_step * 5 <= lo`` (``MAX_STEP_SHARE_OF_LO``). ``manage.trail.m`` (2..4, default 3)
  therefore steps by 0.25, the largest exact decimal step that is at most 2/5 and keeps 2, 3
  and 4 on the grid; a step of 0.5 would make 2.0 reachable but impossible to leave.
  ``manage.time.soft_rho`` cannot meet the rule on its validator domain: whatever the step,
  the points below five steps are unreachable, so its lower bound would only be a product of
  an invented step. It is left out until the rules designer states its range and grid.
* ``frequency_proxy``: false for all. Management acts on a trade that is already open; none of
  these keys changes how often an entry is taken, which is what LE2's paired frequency
  prediction measures.

Fail closed: the builders refuse a value set that is not exactly the declared keys in sorted
order, a value off its spec's grid or outside its bounds (``ValueError``), and the policy
constructors of ``manage_vocab`` validate again. No I/O, no clock, no float.
"""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.learn_adapt import ParamSpec, ParamValue
from trader_domain.learn_vocab import Direction
from trader_domain.manage_vocab import (
    BREAK_EVEN_MAX_R,
    BREAK_EVEN_MIN_R,
    FUNDING_MAX_LEAD_S,
    FUNDING_MIN_LEAD_S,
    TRAIL_MAX_ATR_MULTIPLE,
    TRAIL_MAX_START_R,
    TRAIL_MIN_ATR_MULTIPLE,
    TRAIL_MIN_START_R,
    BreakEvenSpec,
    FundingPolicy,
    SessionPolicy,
    TimeStopSpec,
    TrailSpec,
)

# ---------------------------------------------------------------------------------------------
# The retained OP16 keys, in table order after the closing K19 amendment
# ---------------------------------------------------------------------------------------------

KEY_BE_R: Final = "manage.be_r"
KEY_TRAIL_ACTIVATE_R: Final = "manage.trail.activate_r"
KEY_TRAIL_M: Final = "manage.trail.m"
KEY_TRAIL_MIN_STEP_ATR: Final = "manage.trail.min_step_atr"
KEY_TRAIL_MIN_INTERVAL_S: Final = "manage.trail.min_interval_s"
KEY_TIME_SOFT_RHO: Final = "manage.time.soft_rho"
KEY_TIME_SOFT_MU: Final = "manage.time.soft_mu"
KEY_FUNDING_TAU_S: Final = "manage.funding.tau_s"
KEY_FUNDING_PHI_HARD: Final = "manage.funding.phi_hard"
KEY_FUNDING_PHI: Final = "manage.funding.phi"
KEY_TRADFI_PRE_CLOSE_S: Final = "manage.tradfi.pre_close_s"
KEY_TRADFI_WEEKEND_HOLD: Final = "manage.tradfi.weekend_hold"
KEY_BTC_SHOCK_BE: Final = "manage.btc_shock_be"

MANAGE_KEYS: Final = (
    KEY_BE_R,
    KEY_TRAIL_ACTIVATE_R,
    KEY_TRAIL_M,
    KEY_TRAIL_MIN_STEP_ATR,
    KEY_TRAIL_MIN_INTERVAL_S,
    KEY_TIME_SOFT_RHO,
    KEY_TIME_SOFT_MU,
    KEY_FUNDING_TAU_S,
    KEY_FUNDING_PHI_HARD,
    KEY_FUNDING_PHI,
    KEY_TRADFI_PRE_CLOSE_S,
    KEY_TRADFI_WEEKEND_HOLD,
    KEY_BTC_SHOCK_BE,
)
"""The retained OP16 "Keys" rows after K19 removes automatic cluster reduction."""


class SpecSource(StrEnum):
    """Where one ParamSpec field was read from."""

    PLAN = "PLAN"
    """The plan text states it and the ``manage_vocab`` validator agrees."""
    AMENDED = "AMENDED"
    """The plan states a range that P4 AMENDMENT 6 narrowed; the validator's bounds are used."""
    EVALUATOR = "EVALUATOR"
    """The plan is silent; derived from the ``manage_eval`` formula and pinned by a test."""


# ---------------------------------------------------------------------------------------------
# The ParamSpecs (sorted by name, as RuleVersion.params requires)
# ---------------------------------------------------------------------------------------------

MAX_STEP_SHARE_OF_LO: Final = 5
"""LE2 moves a parameter by at most one grid step and at most a fifth of its old value
(``learn_adapt``: "parameter change exceeds one grid step or 20 percent relative"), so every
spec here keeps ``grid_step * 5 <= lo``: each grid point can be reached and left."""

MANAGE_PARAM_SPECS: Final[tuple[ParamSpec, ...]] = (
    ParamSpec(
        name=KEY_BE_R,
        lo=BREAK_EVEN_MIN_R,
        hi=BREAK_EVEN_MAX_R,
        grid_step=Decimal("0.1"),
        default=Decimal("1.0"),
        direction_when_raised=Direction.LOOSEN,
        frequency_proxy=False,
    ),
    ParamSpec(
        name=KEY_FUNDING_TAU_S,
        lo=Decimal(FUNDING_MIN_LEAD_S),
        hi=Decimal(FUNDING_MAX_LEAD_S),
        grid_step=Decimal(60),
        default=Decimal(600),
        direction_when_raised=Direction.TIGHTEN,
        frequency_proxy=False,
    ),
    ParamSpec(
        name=KEY_TRAIL_ACTIVATE_R,
        lo=TRAIL_MIN_START_R,
        hi=TRAIL_MAX_START_R,
        grid_step=Decimal("0.1"),
        default=Decimal("1.5"),
        direction_when_raised=Direction.LOOSEN,
        frequency_proxy=False,
    ),
    ParamSpec(
        name=KEY_TRAIL_M,
        lo=TRAIL_MIN_ATR_MULTIPLE,
        hi=TRAIL_MAX_ATR_MULTIPLE,
        grid_step=Decimal("0.25"),
        default=Decimal(3),
        direction_when_raised=Direction.LOOSEN,
        frequency_proxy=False,
    ),
)
"""One ParamSpec per tunable that has a closed range, in sorted name order."""

MANAGE_SPEC_NAMES: Final = tuple(spec.name for spec in MANAGE_PARAM_SPECS)

MANAGE_SPEC_SOURCES: Final[Mapping[str, tuple[SpecSource, SpecSource]]] = MappingProxyType(
    {
        KEY_BE_R: (SpecSource.AMENDED, SpecSource.PLAN),
        KEY_FUNDING_TAU_S: (SpecSource.PLAN, SpecSource.EVALUATOR),
        KEY_TRAIL_ACTIVATE_R: (SpecSource.AMENDED, SpecSource.EVALUATOR),
        KEY_TRAIL_M: (SpecSource.PLAN, SpecSource.EVALUATOR),
    }
)
"""Per spec: the source of its range, then the source of its direction."""

# ---------------------------------------------------------------------------------------------
# What is NOT a ParamSpec
# ---------------------------------------------------------------------------------------------

MANAGE_FIXED_NUMBERS: Final[Mapping[str, Decimal]] = MappingProxyType(
    {
        KEY_TRAIL_MIN_STEP_ATR: Decimal("0.25"),
        KEY_TRAIL_MIN_INTERVAL_S: Decimal(60),
        KEY_TIME_SOFT_RHO: Decimal("0.5"),
        KEY_TIME_SOFT_MU: Decimal("0.5"),
        KEY_FUNDING_PHI_HARD: Decimal("0.25"),
        KEY_FUNDING_PHI: Decimal("0.10"),
        KEY_TRADFI_PRE_CLOSE_S: Decimal(900),
    }
)
"""The numeric keys with no closed range in the plan or in a ``manage_vocab`` validator
(``0 < soft_rho <= 1`` is open at zero, so LE2's 20 percent rule leaves it no sourced lower
bound; ``soft_mu >= 0``, ``0 < phi <= phi_hard``, ``pre_close_s >= 0`` have no upper bound; the two
trail limits have no policy field at all: ``manage_eval.TRAIL_STEP_ATR_SHARE`` is a constant and
the interval is the manager's ``stop_interval_ns`` argument). Fixed at the OP16 default."""

MANAGE_FIXED_FLAGS: Final[Mapping[str, bool]] = MappingProxyType(
    {
        KEY_TRADFI_WEEKEND_HOLD: False,
        KEY_BTC_SHOCK_BE: True,
    }
)
"""The retained OP16 flag defaults, outside numeric LE2 ParamSpecs. Class H settings select
their values before the entry profile is frozen. K19 removes the old cluster-reduction switch;
cluster drift still requests review and permitted break-even protection under P4's entry limits."""


# ---------------------------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------------------------


def default_values() -> tuple[ParamValue, ...]:
    """The plan defaults as ParamValues, in sorted name order."""
    return tuple(ParamValue(name=spec.name, value=spec.default) for spec in MANAGE_PARAM_SPECS)


def checked_values(values: Sequence[ParamValue]) -> Mapping[str, Decimal]:
    """The values by key, after checking that they are exactly the declared keys in sorted
    order, each on its spec's grid and inside its bounds.

    Raises:
        ValueError: a missing, extra, repeated or misordered key, or a value off its grid or
            outside ``[lo, hi]``.
    """
    checked = tuple(ParamValue.model_validate(value) for value in values)
    if tuple(value.name for value in checked) != MANAGE_SPEC_NAMES:
        raise ValueError("management values are exactly the declared keys in sorted order")
    for spec, value in zip(MANAGE_PARAM_SPECS, checked, strict=True):
        if not spec.contains(value.value):
            raise ValueError(f"{spec.name} is outside its ParamSpec grid or bounds")
    return MappingProxyType({value.name: value.value for value in checked})


def _whole(value: Decimal, what: str) -> int:
    if value != value.to_integral_value():
        raise ValueError(f"{what} is a whole number")
    return int(value)


# ---------------------------------------------------------------------------------------------
# Builders of the frozen policy values
# ---------------------------------------------------------------------------------------------


def break_even_spec(values: Sequence[ParamValue]) -> BreakEvenSpec:
    """PM-2 from ``manage.be_r``."""
    return BreakEvenSpec(trigger_r=checked_values(values)[KEY_BE_R])


def trail_spec(values: Sequence[ParamValue], *, exchange_trail: bool = True) -> TrailSpec:
    """PM-3 from ``manage.trail.activate_r`` and ``manage.trail.m``; ``exchange_trail`` is the
    trade's own choice, not a key."""
    checked = checked_values(values)
    return TrailSpec(
        start_r=checked[KEY_TRAIL_ACTIVATE_R],
        atr_multiple=checked[KEY_TRAIL_M],
        exchange_trail=exchange_trail,
    )


def time_stop_spec(*, hard_hold_ns: int, expiry_close_ns: int | None) -> TimeStopSpec:
    """PM-4: both of its keys are fixed (``manage.time.soft_rho`` and ``manage.time.soft_mu``
    have no closed range), so it takes no values; the hard time stop ``H`` and a dated
    contract's expiry close belong to the trade, fixed at entry."""
    return TimeStopSpec(
        hard_hold_ns=hard_hold_ns,
        soft_fraction=MANAGE_FIXED_NUMBERS[KEY_TIME_SOFT_RHO],
        soft_mfe_r=MANAGE_FIXED_NUMBERS[KEY_TIME_SOFT_MU],
        expiry_close_ns=expiry_close_ns,
    )


def funding_policy(values: Sequence[ParamValue]) -> FundingPolicy:
    """PM-6 from ``manage.funding.tau_s`` and the fixed ``phi`` and ``phi_hard``."""
    return FundingPolicy(
        lead_s=_whole(checked_values(values)[KEY_FUNDING_TAU_S], KEY_FUNDING_TAU_S),
        close_fraction=MANAGE_FIXED_NUMBERS[KEY_FUNDING_PHI],
        hard_fraction=MANAGE_FIXED_NUMBERS[KEY_FUNDING_PHI_HARD],
    )


def session_policy(
    *, weekend_hold: bool = MANAGE_FIXED_FLAGS[KEY_TRADFI_WEEKEND_HOLD]
) -> SessionPolicy:
    """PM-4, TradFi: the numeric lead stays fixed; the class H flag is frozen at entry."""
    return SessionPolicy(
        pre_close_s=_whole(MANAGE_FIXED_NUMBERS[KEY_TRADFI_PRE_CLOSE_S], KEY_TRADFI_PRE_CLOSE_S),
        weekend_hold=weekend_hold,
    )
