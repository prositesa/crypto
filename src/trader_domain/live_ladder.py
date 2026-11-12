"""The live ladder proposal kernel and the BACKTEST consistency check of PAPER forward (L0).

"May the program PROPOSE the following ladder step to the user, and is the PAPER forward result
still consistent with the backtest it came from?" Two pure kernels over facts the caller supplies.

* Ladder (BT21): the ladder is a tuple of strictly increasing fractions in (0, 1] (the plan's
  0.10, 0.25, 0.50, 1.00, passed explicitly). ``base_fraction`` is ``E_base`` as a FRACTION only:
  ``min(E as a share of the reference capital, the first ladder fraction)``; no amount is formed
  here. ``propose_step`` reads one frozen ``StepFacts`` record of the CURRENT step and returns a
  ``LadderProposal``:

  - PROPOSE_STEP of the step directly above the current one, only when ALL hold: whole days at
    the step (exchange-clock milliseconds, floor) >= ``step_min_days``; live trades at the step
    >= ``step_min_trades``; the live LCB95 at real costs >= 0; the drawdown as a fraction of
    E_base <= ``step_max_dd_of_base``; the slippage model error <= ``step_slip_model_error_max``;
    zero incidents; no loss event. A step is never skipped and nothing lies above the top step.
  - NO_PROPOSAL otherwise, with EVERY failing reason in the fixed order of ``LadderReason``
    (TOP_STEP included when the current step is the last one).
  - DEMOTE at once when a ``DemotionCondition`` is given: no waiting condition is read, the
    target is the step directly below (None at the first step: the caller decides what leaving
    the first step means) and no proposal upwards is ever returned with it.

* The kernel only PROPOSES. It has no writer and no port, it names no settings key as an output
  target, and it returns no HUMAN row: applying a step is the user's one tap in the shell, which
  writes the HUMAN row of the controlled live capital fraction limit. That limit's own domain is
  (0, 1] (``trader_domain.risk_limits.Share``); a ladder fraction is validated to the same domain.

* Lineage start (BT21): each lineage starts at a multiplier (0.5) until it has BOTH the minimum
  trades (100) and the minimum whole days (14), i.e. for the longer of the two. ``LineageStart``
  holds the three explicit values; ``lineage_start_active`` is the predicate and
  ``lineage_multiplier`` the factor (the start multiplier while active, else 1).

* BACKTEST consistency (plan 4.2, PAPER forward): with the forward sample (m_f, s_f, n_f) and the
  backtest sample (m_b, s_b, n_b),
  ``z = (m_f - 0.5 m_b) / sqrt(s_f^2 / n_f + (0.5 s_b)^2 / n_b)``. BACKTEST_INCONSISTENT with the
  action THROTTLE when ``z < z_min`` and ``n_eff >= min_n_eff``; CONSISTENT only when
  ``n_eff >= min_n_eff`` and ``z >= z_min``; UNKNOWN (never a pass) when a sample has fewer than
  two observations, the variance term is zero, an intermediate is not finite, or ``n_eff`` is
  below ``min_n_eff``. The 0.5 is the formula's own haircut of the backtest (``BACKTEST_HAIRCUT``),
  not a setting.

Thresholds are explicit validated arguments in frozen records (``LadderThresholds``,
``LineageStart``, ``ConsistencyThresholds``); this module has no default for them. Debt: the keys
``promo.live.ladder``, ``promo.live.step_min_days`` (45), ``promo.live.step_min_trades`` (100),
``promo.live.step_max_dd_of_base`` (0.10), ``promo.live.step_slip_model_error_max`` (0.25) and
``promo.paper.backtest_consistency_z`` (-2.33) are not registered in the settings registry yet;
the caller that reads them is a later task.

Owner document: .cache/p12-design/PLAN.md, the Live ladder paragraph of BT21 and its Keys
    (``promo.live.*``), and the PAPER forward paragraph (BACKTEST consistency z).
Filled in: Phase 13 (task BT21b, the L0 kernel), 2026-11-12. Decisions taken here (the plan gives
    the conditions and the formula): days are WHOLE days (floor) between two exchange-clock
    millisecond readings; the demotion target is the step directly below and None at the first
    step; a failing top step reports TOP_STEP together with its failing conditions; zero variance
    means the whole variance term is zero; UNKNOWN below ``min_n_eff`` in both directions.

Pure L0: no I/O, no clock, no randomness.
"""

import math
import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from itertools import pairwise
from typing import Final

from trader_domain.clock import NS_PER_MS, NS_PER_S, SECONDS_PER_DAY

MS_PER_DAY: Final = SECONDS_PER_DAY * (NS_PER_S // NS_PER_MS)
"""Milliseconds in one day of the exchange clock."""
BACKTEST_HAIRCUT: Final = 0.5
"""The formula's haircut of the backtest mean and deviation (plan: ``0.5 m_b``, ``0.5 s_b``)."""
MIN_SAMPLE: Final = 2
"""The fewest observations a sample needs for a deviation."""
_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
_CODE: Final = re.compile(r"[A-Z][A-Z0-9_]{0,63}")


class LadderError(ValueError):
    """An input the kernel cannot read: a malformed ladder, threshold, fact or sample."""


class LadderVerdict(StrEnum):
    """What the ladder kernel says about the current step."""

    PROPOSE_STEP = "PROPOSE_STEP"
    NO_PROPOSAL = "NO_PROPOSAL"
    DEMOTE = "DEMOTE"


class LadderReason(StrEnum):
    """Why no step is proposed; the declaration order is the order of ``reasons``."""

    DAYS_BELOW_MIN = "DAYS_BELOW_MIN"
    TRADES_BELOW_MIN = "TRADES_BELOW_MIN"
    LCB95_NEGATIVE = "LCB95_NEGATIVE"
    DRAWDOWN_ABOVE_MAX = "DRAWDOWN_ABOVE_MAX"
    SLIP_MODEL_ERROR_ABOVE_MAX = "SLIP_MODEL_ERROR_ABOVE_MAX"
    INCIDENTS_PRESENT = "INCIDENTS_PRESENT"
    LOSS_EVENT = "LOSS_EVENT"
    TOP_STEP = "TOP_STEP"


class ConsistencyVerdict(StrEnum):
    """The BACKTEST consistency of a PAPER forward sample."""

    CONSISTENT = "CONSISTENT"
    BACKTEST_INCONSISTENT = "BACKTEST_INCONSISTENT"
    UNKNOWN = "UNKNOWN"


class ConsistencyAction(StrEnum):
    """What the verdict asks for: THROTTLE only with BACKTEST_INCONSISTENT."""

    NONE = "NONE"
    THROTTLE = "THROTTLE"


class ConsistencyReason(StrEnum):
    """Why the consistency verdict is what it is."""

    Z_AT_OR_ABOVE_MIN = "Z_AT_OR_ABOVE_MIN"
    Z_BELOW_MIN = "Z_BELOW_MIN"
    SAMPLE_TOO_SMALL = "SAMPLE_TOO_SMALL"
    ZERO_VARIANCE = "ZERO_VARIANCE"
    NOT_FINITE = "NOT_FINITE"
    N_EFF_BELOW_MIN = "N_EFF_BELOW_MIN"


# ---------------------------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------------------------


def _is(value: object, kind: type[object]) -> bool:
    """``isinstance`` for a value whose annotation the caller may have ignored."""
    return isinstance(value, kind)


def _whole(value: object, minimum: int, name: str) -> int:
    """``value`` as an int (never a bool) of at least ``minimum``."""
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise LadderError(f"{name} must be an integer of at least {minimum}")
    return value


def _decimal(value: object, name: str) -> Decimal:
    """``value`` as a finite Decimal (a float or an int is refused: no silent conversion)."""
    if not isinstance(value, Decimal) or not value.is_finite():
        raise LadderError(f"{name} must be a finite Decimal")
    return value


def _share(value: object, name: str) -> Decimal:
    """A finite Decimal in (0, 1], the domain of the controlled live capital fraction."""
    number = _decimal(value, name)
    if not _ZERO < number <= _ONE:
        raise LadderError(f"{name} must lie in (0, 1]")
    return number


def _non_negative(value: object, name: str) -> Decimal:
    number = _decimal(value, name)
    if number < _ZERO:
        raise LadderError(f"{name} must not be negative")
    return number


def _number(value: object, name: str) -> float:
    """``value`` as a finite float (an int is accepted, a bool never)."""
    if isinstance(value, bool) or not isinstance(value, float | int):
        raise LadderError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise LadderError(f"{name} must be finite")
    return number


def _ladder(value: object) -> tuple[Decimal, ...]:
    """A ladder: a non-empty tuple of strictly increasing Decimal fractions in (0, 1]."""
    if not isinstance(value, tuple) or not value:
        raise LadderError("a ladder must be a non-empty tuple")
    steps = tuple(_share(step, "a ladder fraction") for step in value)
    if any(low >= high for low, high in pairwise(steps)):
        raise LadderError("ladder fractions must be strictly increasing")
    return steps


def whole_days(start_exchange_ms: int, now_exchange_ms: int) -> int:
    """The whole days (floor) from ``start_exchange_ms`` to ``now_exchange_ms``, two readings of
    the exchange clock in milliseconds since the Unix epoch.

    Raises:
        LadderError: a reading that is not an int of at least 0, or a ``now`` before ``start``.
    """
    start = _whole(start_exchange_ms, 0, "start_exchange_ms")
    now = _whole(now_exchange_ms, 0, "now_exchange_ms")
    if now < start:
        raise LadderError("now_exchange_ms must not precede start_exchange_ms")
    return (now - start) // MS_PER_DAY


# ---------------------------------------------------------------------------------------------
# The ladder
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LadderThresholds:
    """The ladder and its step conditions, every value explicit (no module default)."""

    ladder: tuple[Decimal, ...]
    step_min_days: int
    step_min_trades: int
    step_max_dd_of_base: Decimal
    step_slip_model_error_max: Decimal

    def __post_init__(self) -> None:
        """Validate every field; a malformed record is never built."""
        _ladder(self.ladder)
        _whole(self.step_min_days, 1, "step_min_days")
        _whole(self.step_min_trades, 1, "step_min_trades")
        _share(self.step_max_dd_of_base, "step_max_dd_of_base")
        if _decimal(self.step_slip_model_error_max, "step_slip_model_error_max") <= _ZERO:
            raise LadderError("step_slip_model_error_max must be above zero")


@dataclass(frozen=True, slots=True)
class StepFacts:
    """The measured facts of the CURRENT ladder step.

    ``step_started_exchange_ms`` and ``now_exchange_ms`` are exchange-clock milliseconds;
    ``live_lcb95`` is the lower 95% confidence bound of the live result at real costs;
    ``drawdown_of_base`` is the drawdown as a fraction of E_base; ``slip_model_error`` is the
    slippage model error.
    """

    current_fraction: Decimal
    step_started_exchange_ms: int
    now_exchange_ms: int
    live_trades: int
    live_lcb95: Decimal
    drawdown_of_base: Decimal
    slip_model_error: Decimal
    incidents: int
    loss_event: bool

    def __post_init__(self) -> None:
        """Validate every field; a malformed record is never built."""
        _share(self.current_fraction, "current_fraction")
        whole_days(self.step_started_exchange_ms, self.now_exchange_ms)
        _whole(self.live_trades, 0, "live_trades")
        _decimal(self.live_lcb95, "live_lcb95")
        _non_negative(self.drawdown_of_base, "drawdown_of_base")
        _non_negative(self.slip_model_error, "slip_model_error")
        _whole(self.incidents, 0, "incidents")
        if not isinstance(self.loss_event, bool):
            raise LadderError("loss_event must be a bool")

    @property
    def days_at_step(self) -> int:
        """Whole exchange-clock days at the current step."""
        return whole_days(self.step_started_exchange_ms, self.now_exchange_ms)


@dataclass(frozen=True, slots=True)
class DemotionCondition:
    """A demotion condition the caller observed; ``code`` names it (``[A-Z][A-Z0-9_]*``)."""

    code: str

    def __post_init__(self) -> None:
        """Validate the code."""
        if not _is(self.code, str) or _CODE.fullmatch(self.code) is None:
            raise LadderError("a demotion code is 1 to 64 characters of A-Z, 0-9 and _")


@dataclass(frozen=True, slots=True)
class LadderProposal:
    """The kernel's answer. It is a proposal only: nothing here is a settings row.

    ``target_fraction`` is the step directly above (PROPOSE_STEP), the step directly below or
    None at the first step (DEMOTE), and None for NO_PROPOSAL. ``reasons`` is empty unless the
    verdict is NO_PROPOSAL; ``demotion_code`` is set only for DEMOTE.
    """

    verdict: LadderVerdict
    current_fraction: Decimal
    target_fraction: Decimal | None
    days_at_step: int
    reasons: tuple[LadderReason, ...]
    demotion_code: str | None


def base_fraction(ladder: tuple[Decimal, ...], equity_share: Decimal) -> Decimal:
    """``E_base`` as a fraction of the reference capital: ``min(equity_share, ladder[0])``.

    ``equity_share`` is the equity E over the reference capital (above zero; it may exceed 1).

    Raises:
        LadderError: a malformed ladder or an ``equity_share`` that is not a Decimal above zero.
    """
    steps = _ladder(ladder)
    share = _decimal(equity_share, "equity_share")
    if share <= _ZERO:
        raise LadderError("equity_share must be above zero")
    return min(share, steps[0])


def _step_index(ladder: tuple[Decimal, ...], fraction: Decimal) -> int:
    """The position of ``fraction`` on the ladder (by value)."""
    for index, step in enumerate(ladder):
        if step == fraction:
            return index
    raise LadderError("current_fraction is not a step of the ladder")


def _conditions(
    thresholds: LadderThresholds, facts: StepFacts
) -> tuple[tuple[bool, LadderReason], ...]:
    """Each step condition with the reason reported when it does not hold."""
    return (
        (facts.days_at_step >= thresholds.step_min_days, LadderReason.DAYS_BELOW_MIN),
        (facts.live_trades >= thresholds.step_min_trades, LadderReason.TRADES_BELOW_MIN),
        (facts.live_lcb95 >= _ZERO, LadderReason.LCB95_NEGATIVE),
        (
            facts.drawdown_of_base <= thresholds.step_max_dd_of_base,
            LadderReason.DRAWDOWN_ABOVE_MAX,
        ),
        (
            facts.slip_model_error <= thresholds.step_slip_model_error_max,
            LadderReason.SLIP_MODEL_ERROR_ABOVE_MAX,
        ),
        (facts.incidents == 0, LadderReason.INCIDENTS_PRESENT),
        (not facts.loss_event, LadderReason.LOSS_EVENT),
    )


def propose_step(
    thresholds: LadderThresholds,
    facts: StepFacts,
    demotion: DemotionCondition | None = None,
) -> LadderProposal:
    """Propose the step directly above the current one, say why not, or demote at once.

    Raises:
        LadderError: an argument of the wrong type, or a ``current_fraction`` off the ladder.
    """
    if not _is(thresholds, LadderThresholds) or not _is(facts, StepFacts):
        raise LadderError("propose_step reads a LadderThresholds and a StepFacts")
    if demotion is not None and not isinstance(demotion, DemotionCondition):
        raise LadderError("a demotion is a DemotionCondition or None")
    ladder = thresholds.ladder
    index = _step_index(ladder, facts.current_fraction)
    current = ladder[index]
    days = facts.days_at_step
    if demotion is not None:
        return LadderProposal(
            verdict=LadderVerdict.DEMOTE,
            current_fraction=current,
            target_fraction=ladder[index - 1] if index > 0 else None,
            days_at_step=days,
            reasons=(),
            demotion_code=demotion.code,
        )
    conditions = _conditions(thresholds, facts)
    above = ladder[index + 1] if index + 1 < len(ladder) else None
    if above is not None and all(holds for holds, _ in conditions):
        return LadderProposal(
            verdict=LadderVerdict.PROPOSE_STEP,
            current_fraction=current,
            target_fraction=above,
            days_at_step=days,
            reasons=(),
            demotion_code=None,
        )
    failing = tuple(reason for holds, reason in conditions if not holds)
    if above is None:
        failing = (*failing, LadderReason.TOP_STEP)
    return LadderProposal(
        verdict=LadderVerdict.NO_PROPOSAL,
        current_fraction=current,
        target_fraction=None,
        days_at_step=days,
        reasons=failing,
        demotion_code=None,
    )


# ---------------------------------------------------------------------------------------------
# The per-lineage start
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LineageStart:
    """The start of a lineage: ``multiplier`` (in (0, 1]) until BOTH minimums are reached."""

    multiplier: Decimal
    min_trades: int
    min_days: int

    def __post_init__(self) -> None:
        """Validate every field."""
        _share(self.multiplier, "multiplier")
        _whole(self.min_trades, 1, "min_trades")
        _whole(self.min_days, 1, "min_days")


def lineage_start_active(start: LineageStart, lineage_trades: int, lineage_days: int) -> bool:
    """True while the lineage is still in its start: fewer than ``min_trades`` trades OR fewer
    than ``min_days`` whole days (the start lasts for the longer of the two).

    Raises:
        LadderError: an argument of the wrong type or a negative count.
    """
    if not isinstance(start, LineageStart):
        raise LadderError("lineage_start_active reads a LineageStart")
    trades = _whole(lineage_trades, 0, "lineage_trades")
    days = _whole(lineage_days, 0, "lineage_days")
    return trades < start.min_trades or days < start.min_days


def lineage_multiplier(start: LineageStart, lineage_trades: int, lineage_days: int) -> Decimal:
    """The lineage factor: ``start.multiplier`` while the start is active, else 1."""
    return start.multiplier if lineage_start_active(start, lineage_trades, lineage_days) else _ONE


# ---------------------------------------------------------------------------------------------
# BACKTEST consistency of PAPER forward
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SampleSummary:
    """A sample of net R: its mean, its standard deviation (>= 0) and its size (>= 0)."""

    mean: float
    deviation: float
    count: int

    def __post_init__(self) -> None:
        """Validate every field."""
        _number(self.mean, "mean")
        if _number(self.deviation, "deviation") < 0:
            raise LadderError("deviation must not be negative")
        _whole(self.count, 0, "count")


@dataclass(frozen=True, slots=True)
class ConsistencyThresholds:
    """``z_min`` (at most 0, e.g. -2.33) and ``min_n_eff`` (e.g. 100), both explicit."""

    z_min: float
    min_n_eff: int

    def __post_init__(self) -> None:
        """Validate every field."""
        if _number(self.z_min, "z_min") > 0:
            raise LadderError("z_min must not be above zero")
        _whole(self.min_n_eff, 1, "min_n_eff")


@dataclass(frozen=True, slots=True)
class ConsistencyResult:
    """The consistency verdict; ``z`` is None when it could not be formed."""

    verdict: ConsistencyVerdict
    action: ConsistencyAction
    reason: ConsistencyReason
    z: float | None


def _unknown(reason: ConsistencyReason, z: float | None = None) -> ConsistencyResult:
    return ConsistencyResult(ConsistencyVerdict.UNKNOWN, ConsistencyAction.NONE, reason, z)


def _z_or_reason(
    forward: SampleSummary, backtest: SampleSummary
) -> tuple[float | None, ConsistencyReason | None]:
    """The z statistic, or None with the reason it could not be formed."""
    if forward.count < MIN_SAMPLE or backtest.count < MIN_SAMPLE:
        return None, ConsistencyReason.SAMPLE_TOO_SMALL
    haircut_deviation = BACKTEST_HAIRCUT * backtest.deviation
    spread = (
        forward.deviation * forward.deviation / forward.count
        + haircut_deviation * haircut_deviation / backtest.count
    )
    if not math.isfinite(spread):
        return None, ConsistencyReason.NOT_FINITE
    if spread <= 0:
        return None, ConsistencyReason.ZERO_VARIANCE
    z = (forward.mean - BACKTEST_HAIRCUT * backtest.mean) / math.sqrt(spread)
    if not math.isfinite(z):
        return None, ConsistencyReason.NOT_FINITE
    return z, None


def consistency_z(forward: SampleSummary, backtest: SampleSummary) -> float | None:
    """``(m_f - 0.5 m_b) / sqrt(s_f^2 / n_f + (0.5 s_b)^2 / n_b)``, or None when a sample has
    fewer than two observations, the variance term is zero or an intermediate is not finite."""
    return _z_or_reason(forward, backtest)[0]


def backtest_consistency(
    thresholds: ConsistencyThresholds,
    forward: SampleSummary,
    backtest: SampleSummary,
    n_eff: float,
) -> ConsistencyResult:
    """The BACKTEST consistency of a PAPER forward sample (see the module text).

    ``n_eff`` is the effective number of independent forward observations (>= 0).

    Raises:
        LadderError: an argument of the wrong type, or an ``n_eff`` that is not a number >= 0.
    """
    if not isinstance(thresholds, ConsistencyThresholds):
        raise LadderError("backtest_consistency reads a ConsistencyThresholds")
    if not _is(forward, SampleSummary) or not _is(backtest, SampleSummary):
        raise LadderError("backtest_consistency reads two SampleSummary records")
    effective = _number(n_eff, "n_eff")
    if effective < 0:
        raise LadderError("n_eff must not be negative")
    z, no_z = _z_or_reason(forward, backtest)
    if z is None or no_z is not None:
        return _unknown(no_z if no_z is not None else ConsistencyReason.NOT_FINITE)
    if effective < thresholds.min_n_eff:
        return _unknown(ConsistencyReason.N_EFF_BELOW_MIN, z)
    if z < thresholds.z_min:
        return ConsistencyResult(
            ConsistencyVerdict.BACKTEST_INCONSISTENT,
            ConsistencyAction.THROTTLE,
            ConsistencyReason.Z_BELOW_MIN,
            z,
        )
    return ConsistencyResult(
        ConsistencyVerdict.CONSISTENT,
        ConsistencyAction.NONE,
        ConsistencyReason.Z_AT_OR_ABOVE_MIN,
        z,
    )
