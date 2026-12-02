"""The automatic live ladder kernel and the BACKTEST consistency check of PAPER forward (L0).

"Does the real-money ladder step up, hold or step down now, and is the PAPER forward result still
consistent with the backtest it came from?" Two pure kernels over facts the caller supplies.

* Ladder (BT21 as amended by Q15, the AUTOMATIC ladder): the ladder is a tuple of strictly
  increasing fractions in (0, 1] (the plan's 0.10, 0.25, 0.50, 1.00, passed explicitly).
  ``base_fraction`` is ``E_base`` as a FRACTION only: ``min(E as a share of the reference
  capital, the first ladder fraction)``; no amount is formed here. ``decide_step`` reads one
  frozen ``StepFacts`` record of the CURRENT step and four explicit gate inputs, none of them
  with a default: ``demotion`` (the demotion condition the caller observed, or None),
  ``learning_gates`` (the closed ``LearningGates`` outcome of the learning gates for a step up),
  ``brains_review`` (the closed ``BrainsReview`` outcome of the brains' discussion of a step up)
  and ``frozen`` (the Freeze switch is on). It returns a ``LadderDecision``:

  - STEP_UP to the step directly above the current one, only when ALL hold: whole days at the
    step (exchange-clock milliseconds, floor) >= ``step_min_days``; live trades at the step >=
    ``step_min_trades``; the live LCB95 at real costs >= 0; the drawdown as a fraction of E_base
    <= ``step_max_dd_of_base``; the slippage model error <= ``step_slip_model_error_max``; zero
    incidents; no loss event; the learning gates PASSED; the brains' review is NO_OBJECTION; the
    ladder is not frozen. A step is never skipped and nothing lies above the top step.
  - HOLD otherwise, with EVERY withholding reason in the fixed order of ``LadderReason``: the
    failing code criteria, then LEARNING_GATES_NOT_PASSED or LEARNING_GATES_UNKNOWN, then
    BRAINS_OBJECT or BRAINS_UNAVAILABLE, then FROZEN, then TOP_STEP at the last step. The
    learning gates, the review and the switch can only WITHHOLD a step up: they never grant or
    force one, and with a failing criterion the verdict and the other reasons are the same
    whatever they say.
  - DEMOTE at once when a ``DemotionCondition`` is given, whatever the learning gates, the review
    or the switch say (steps down are immediate): no waiting condition is read and no step up is
    returned with it.
    Its ``DemotionKind`` sets the target: ONE_STEP lands on the step directly below (None at the
    first step: the caller decides what leaving the first step means); DRAWDOWN_RESTART (the
    resume after a DRAWDOWN flatten) lands on the FIRST step from any step, the first step itself
    included, and the ladder climbs again only by the criteria above.

* The brains' review is fail-safe (docs/spec/readme-answers.md lines 195-197: nothing trades
  without the brains, the bot never increases risk on its own, the brains can delay a step up and
  never force one; .cache/p12-design/PLAN.md AMENDMENT 1, Q15). ``BrainsReview`` is closed:
  NO_OBJECTION (the discussion took place and does not object), OBJECTS, and UNAVAILABLE. The
  caller passes UNAVAILABLE for a discussion that is absent, failed or timed out, never
  NO_OBJECTION. A NO_OBJECTION counts only for THIS proposal: the same current step, the same
  target step and the same ``StepFacts`` window; a stale review or a review of another proposal
  is passed as UNAVAILABLE. Only NO_OBJECTION lets a step up through: OBJECTS withholds it as
  BRAINS_OBJECT and every other outcome as BRAINS_UNAVAILABLE. No review changes a DEMOTE.

* The learning gates are fail-safe the same way (Q15, docs/spec/readme-answers.md line 196: a
  step up needs the code criteria, "at least 45 days and 100 live trades at the current step with
  clean evidence and the learning gates passed", AND no objection from the brains). Because Q15
  counts the learning gates among the code criteria, their reasons follow LOSS_EVENT and precede
  the brains'. ``LearningGates`` is closed: PASSED, NOT_PASSED and UNKNOWN. The caller passes
  UNKNOWN for a result that is absent, stale or whose computation failed, never PASSED. Only
  PASSED lets a step up through: NOT_PASSED withholds it as LEARNING_GATES_NOT_PASSED and every
  other outcome as LEARNING_GATES_UNKNOWN. No outcome grants a step up or changes a DEMOTE.

* The decision is the SYSTEM's, under the pre-authorisation the user gives once at the single
  GO LIVE press: there is no tap per step and no step-up verb (the portal's ladder verbs are
  freeze and step down, both risk-reducing, and the typed unfreeze). The shell that calls this
  kernel writes the step it returns and sends the user the notice with Undo. This kernel has no
  writer and no port, names no settings key in its code, writes nothing and returns no HUMAN
  row. A ladder fraction is validated to the (0, 1] domain of the controlled live capital
  fraction limit (``trader_domain.risk_limits.Share``).

* Open debts of the shell that calls this kernel (recorded here; the kernel decides none of them
  and its behaviour does not depend on them):

  - Demotion mapping: the shell maps the failed quality criteria (LCB95_NEGATIVE,
    DRAWDOWN_ABOVE_MAX, SLIP_MODEL_ERROR_ABOVE_MAX, INCIDENTS_PRESENT, LOSS_EVENT) and the
    drawdown to a ``DemotionCondition`` and chooses its ``DemotionKind`` (readme-answers line
    196: steps DOWN are immediate and automatic on drawdown or failed criteria). DAYS_BELOW_MIN
    and TRADES_BELOW_MIN never demote: they only say the step is still young. Gating that mapping
    on sample size (an LCB95 over a handful of trades) is the shell's open design item. Without a
    ``DemotionCondition`` this kernel HOLDs on a failed criterion.
  - New window: every DEMOTE, the same-step DRAWDOWN_RESTART at the first step included, opens a
    new ``StepFacts`` window (``step_started_exchange_ms`` at the demotion, live trades 0), so the
    days and trades of the old window never count toward the next step up (P4 AMENDMENT 4: the
    ladder climbs again only by the ladder criteria).
  - Consumed key: the step the shell applies feeds risk.limits.controlled_live_capital_fraction
    (``RISK_CONTROLLED_LIVE_CAPITAL_FRACTION`` in src/trader/config/keys.py, a ``_share_key``
    with the default ``KeyClass.H``: a HUMAN-class key). A SYSTEM write of it under the GO LIVE
    pre-authorisation therefore needs an actor or key-class decision; that decision is open.
  - Learning gates mapping: the kernel reads Q15's "the learning gates passed" as the required
    ``learning_gates`` input; the shell maps the learning plan's gates to that outcome (which
    gates, for which lineage, over which window) and binds it to THIS proposal, passing UNKNOWN
    for a result that is absent, stale, of another step or window, or whose computation failed.
    That mapping is open and is decided outside this kernel.
  - Review binding: ``BrainsReview`` carries no reference to the proposal it reviewed, so the
    shell binds it. A review counts as NO_OBJECTION only for THIS proposal: the same current
    step, the same target step and the same ``StepFacts`` window (``step_started_exchange_ms``).
    Any other review is passed as UNAVAILABLE: one given for another step (0.10 -> 0.25 reused
    for 0.25 -> 0.50), one from before a DEMOTE opened a new window, or one older than the
    window it would approve (readme-answers line 196: the brains' discussion of THE step).

* Not this kernel's: the small-account rule (the bot trades the whole available balance with no
  ladder fraction below 1,000 USD) is P4 risk sizing; the return to the full balance below 950 is
  P4 Q-KR19's stated default, not a settled rule. The kernel reads only the step it is given.

* Lineage start (BT21): each lineage starts at a multiplier (0.5) until it has BOTH the minimum
  trades (100) and the minimum whole days (14), i.e. for the longer of the two. ``LineageStart``
  holds the three explicit values; ``lineage_start_active`` is the predicate and
  ``lineage_multiplier`` the factor (the start multiplier while active, else 1). The values stay
  explicit because the plans differ: the learning plan's LIVE probation to ACTIVE rule uses 50
  book trades and 5 days without alarm, BT21 uses 100 trades and 14 days. The caller that reads
  the settings settles which applies; it is open, not decided here.

* BACKTEST consistency (plan 4.2, PAPER forward): with the forward sample (m_f, s_f, n_f) and the
  backtest sample (m_b, s_b, n_b),
  ``z = (m_f - 0.5 m_b) / sqrt(s_f^2 / n_f + (0.5 s_b)^2 / n_b)``, computed on the means and
  deviations as floats (``_floats``: an int a sample accepts is never divided as an int, so a
  square too large for a float is NOT_FINITE instead of an OverflowError). The 0.5 is the
  formula's own haircut of the backtest (``BACKTEST_HAIRCUT``), not a setting. UNKNOWN with no z
  (never a pass) when a sample has fewer than two observations (SAMPLE_TOO_SMALL), the variance
  term is zero (ZERO_VARIANCE) or an intermediate is not finite (NOT_FINITE). With a z, the
  rules are read in this order:

  1. ``n_eff < min_n_eff``: UNKNOWN, N_EFF_BELOW_MIN with the z;
  2. ``z < z_min``: BACKTEST_INCONSISTENT with the action THROTTLE (the plan: z < -2.33 at
     n_eff >= 100 gives BACKTEST_INCONSISTENT and THROTTLE);
  3. ``min(n_eff, n_f) < min_n_eff``: UNKNOWN, N_EFF_BELOW_MIN with the z;
  4. otherwise CONSISTENT.

  The clamp of rule 3 is ASYMMETRIC, and that is what makes it fail-safe both ways. A pass
  (CONSISTENT) never reads more evidence than the forward sample has observations: it needs
  ``min(n_eff, n_f) >= min_n_eff``. The protective THROTTLE is never removed: rule 2 reads the
  n_eff as given, exactly as the plan states it, so the clamp can turn a would-be pass into
  UNKNOWN but never a THROTTLE into UNKNOWN or into a pass. A symmetric clamp read before rule 2
  (the r5a version, 40d6c1d9f) turned the plan's THROTTLE into UNKNOWN / NONE whenever
  ``n_f < min_n_eff <= n_eff``. Why an n_eff can exceed n_f: the learning plan's n_eff is
  Kish(weights) / DEFF_hat / HAC_factor (.cache/learning-design/PLAN.md section 5.2, lines
  411-413) and floors only DEFF_hat at 1; its Newey-West HAC_factor has no floor and is below 1
  when the estimated autocorrelations are net negative (rho_1 = -0.3 with L = 1 gives 0.7). A
  plan-legal n_eff can therefore exceed n_f (Kish about 0.998 n, DEFF 1 and HAC 0.98 give about
  1.02 n, e.g. 100.8 at n_f 99). It is never refused: a refusal would leave the lineage with no
  consistency result at all, the protective THROTTLE included. The asymmetric clamp is THIS
  kernel's rule, not a consequence of the plan, and adds no ``ConsistencyReason``; whether LE1
  floors HAC_factor at 1 is the learning plan's open question, and this kernel does not depend
  on the answer.

Thresholds are explicit validated arguments in frozen records (``LadderThresholds``,
``LineageStart``, ``ConsistencyThresholds``); this module has no default for them. Debt: the keys
``promo.live.ladder``, ``promo.live.step_min_days`` (45), ``promo.live.step_min_trades`` (100),
``promo.live.step_max_dd_of_base`` (0.10), ``promo.live.step_slip_model_error_max`` (0.25) and
``promo.paper.backtest_consistency_z`` (-2.33) are not registered in the settings registry yet;
the caller that reads them is a later task.

Owner document: .cache/p12-design/PLAN.md, the Live ladder paragraph of BT21 and its Keys
    (``promo.live.*``) as amended by AMENDMENT 1 ("Q15 LADDER IS AUTOMATIC": no tap per step;
    after a DRAWDOWN resume the ladder restarts at 10%), and the PAPER forward paragraph
    (BACKTEST consistency z); .cache/p4-design/PLAN.md AMENDMENT 4 (the DRAWDOWN resume restarts
    the allocation at the LOWEST ladder step); docs/spec/readme-answers.md, the rows "The bot
    raises the real money itself; how alerts reach him" and "One press of GO LIVE, then the bot
    runs everything", which supersede the same day's "each step up ... is his tap".
Filled in: Phase 13 (task BT21b, the L0 kernel), 2026-11-12; corrected the same day to the
    automatic ladder (the first version modelled the superseded tap per step and had no input
    for the brains' objection or the Freeze switch and no DRAWDOWN restart); corrected again
    the same day (r4d, the r3d review): the brains' input is the closed ``BrainsReview`` instead
    of a bool that could not say "no discussion", and the shell's open debts above are recorded;
    corrected again the same day (r5a, the r1d and r4d reviews): an int too large for a float
    is refused as ``LadderError`` instead of leaking ``OverflowError``, an ``n_eff`` above the
    forward count is read as the forward count, and the review binding of NO_OBJECTION is
    recorded as shell debt (the first r5a version refused that ``n_eff`` on an n_eff <= n_f bound
    the learning plan does not give: its HAC_factor has no floor; the r5a re-review); corrected
    again (r6a, the second r5a re-review): the n_eff clamp is asymmetric (rule 3 above, read
    after the THROTTLE rule; the symmetric clamp read before it removed the plan's THROTTLE when
    ``n_f < min_n_eff <= n_eff``), and the z is computed on floats (a deviation of ``10**155``
    passed the sample's finiteness check and then leaked ``OverflowError`` from an int division);
    corrected again (r6a, Q15): the learning gates are the closed required input
    ``LearningGates`` instead of a caller convention with no field in the kernel.
    Decisions taken here (the plan gives the conditions and the formula): days are WHOLE days
    (floor) between two exchange-clock millisecond readings; the ONE_STEP target is the step
    directly below and None at the first step; a DRAWDOWN_RESTART at the first step stays there
    with the verdict DEMOTE; the learning gates are reported after the other code criteria
    (LEARNING_GATES_NOT_PASSED or LEARNING_GATES_UNKNOWN), the review and the switch after them
    (BRAINS_OBJECT or BRAINS_UNAVAILABLE, then FROZEN), and none of them changes a DEMOTE; a
    held top step reports TOP_STEP last, after its other reasons; zero variance means the whole
    variance term is zero; UNKNOWN below ``min_n_eff`` in both directions; a pass reads
    ``min(n_eff, n_f)`` and the THROTTLE reads ``n_eff`` as given (the asymmetric clamp).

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
    """What the ladder kernel decides for the current step."""

    STEP_UP = "STEP_UP"
    HOLD = "HOLD"
    DEMOTE = "DEMOTE"


class LadderReason(StrEnum):
    """Why a step up is withheld; the declaration order is the order of ``reasons``."""

    DAYS_BELOW_MIN = "DAYS_BELOW_MIN"
    TRADES_BELOW_MIN = "TRADES_BELOW_MIN"
    LCB95_NEGATIVE = "LCB95_NEGATIVE"
    DRAWDOWN_ABOVE_MAX = "DRAWDOWN_ABOVE_MAX"
    SLIP_MODEL_ERROR_ABOVE_MAX = "SLIP_MODEL_ERROR_ABOVE_MAX"
    INCIDENTS_PRESENT = "INCIDENTS_PRESENT"
    LOSS_EVENT = "LOSS_EVENT"
    LEARNING_GATES_NOT_PASSED = "LEARNING_GATES_NOT_PASSED"
    LEARNING_GATES_UNKNOWN = "LEARNING_GATES_UNKNOWN"
    BRAINS_OBJECT = "BRAINS_OBJECT"
    BRAINS_UNAVAILABLE = "BRAINS_UNAVAILABLE"
    FROZEN = "FROZEN"
    TOP_STEP = "TOP_STEP"


class LearningGates(StrEnum):
    """The outcome of the learning gates for a step up, as the caller read it (Q15: "... and the
    learning gates passed").

    UNKNOWN is the outcome of a result that is absent, stale or whose computation failed: it is
    never passed as PASSED. Only PASSED lets a step up through; no outcome grants one.
    """

    PASSED = "PASSED"
    NOT_PASSED = "NOT_PASSED"
    UNKNOWN = "UNKNOWN"


class BrainsReview(StrEnum):
    """The outcome of the brains' discussion of a step up, as the caller read it.

    UNAVAILABLE is the outcome of a discussion that is absent, failed or timed out: it is never
    passed as NO_OBJECTION. NO_OBJECTION counts only for THIS proposal (the same current step,
    target step and ``StepFacts`` window); a stale review or a review of another proposal is
    passed as UNAVAILABLE. Only NO_OBJECTION lets a step up through.
    """

    NO_OBJECTION = "NO_OBJECTION"
    OBJECTS = "OBJECTS"
    UNAVAILABLE = "UNAVAILABLE"


class DemotionKind(StrEnum):
    """How far a demotion goes: one step down, or back to the first step after a DRAWDOWN."""

    ONE_STEP = "ONE_STEP"
    DRAWDOWN_RESTART = "DRAWDOWN_RESTART"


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
    """``value`` as a finite float (an int is accepted, a bool never). An int too large for a
    float (``10**400``) is refused like any other value that is not finite."""
    if isinstance(value, bool) or not isinstance(value, float | int):
        raise LadderError(f"{name} must be a number")
    try:
        number = float(value)
    except OverflowError:
        raise LadderError(f"{name} must be finite") from None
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
    """A demotion condition the caller observed: ``code`` names it (``[A-Z][A-Z0-9_]*``) and
    ``kind`` says how far it goes (explicit, no default)."""

    code: str
    kind: DemotionKind

    def __post_init__(self) -> None:
        """Validate the code and the kind."""
        if not _is(self.code, str) or _CODE.fullmatch(self.code) is None:
            raise LadderError("a demotion code is 1 to 64 characters of A-Z, 0-9 and _")
        if not _is(self.kind, DemotionKind):
            raise LadderError("a demotion kind is a DemotionKind")


@dataclass(frozen=True, slots=True)
class LadderDecision:
    """The kernel's decision for the shell to apply; nothing here is a settings row.

    ``target_fraction`` is the step directly above (STEP_UP); for DEMOTE the step directly below
    or None at the first step (ONE_STEP) or the first step (DRAWDOWN_RESTART); None for HOLD.
    ``reasons`` is empty unless the verdict is HOLD; ``demotion_code`` and ``demotion_kind`` are
    set only for DEMOTE.
    """

    verdict: LadderVerdict
    current_fraction: Decimal
    target_fraction: Decimal | None
    days_at_step: int
    reasons: tuple[LadderReason, ...]
    demotion_code: str | None
    demotion_kind: DemotionKind | None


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


def _learning_withheld(learning_gates: LearningGates) -> tuple[LadderReason, ...]:
    """The reason the learning gates add, in the fixed order of ``LadderReason``. Like the
    brains' review they can only withhold a step up; they never grant one.

    Only PASSED adds nothing: NOT_PASSED adds LEARNING_GATES_NOT_PASSED and every other outcome
    (the closed member UNKNOWN) adds LEARNING_GATES_UNKNOWN, so an outcome that is not a
    recognised pass never lets a step up through.
    """
    unsettled = (
        learning_gates is not LearningGates.PASSED
        and learning_gates is not LearningGates.NOT_PASSED
    )
    inputs = (
        (learning_gates is LearningGates.NOT_PASSED, LadderReason.LEARNING_GATES_NOT_PASSED),
        (unsettled, LadderReason.LEARNING_GATES_UNKNOWN),
    )
    return tuple(reason for withholds, reason in inputs if withholds)


def _withheld(*, brains_review: BrainsReview, frozen: bool) -> tuple[LadderReason, ...]:
    """The reasons the brains' review and the Freeze switch add, in the fixed order of
    ``LadderReason``. Each can only withhold a step up; neither ever grants one.

    Only NO_OBJECTION adds nothing: OBJECTS adds BRAINS_OBJECT and every other outcome (the
    closed member UNAVAILABLE) adds BRAINS_UNAVAILABLE, so an outcome that is not a recognised
    "no objection" never lets a step up through.
    """
    unheard = (
        brains_review is not BrainsReview.NO_OBJECTION and brains_review is not BrainsReview.OBJECTS
    )
    inputs = (
        (brains_review is BrainsReview.OBJECTS, LadderReason.BRAINS_OBJECT),
        (unheard, LadderReason.BRAINS_UNAVAILABLE),
        (frozen, LadderReason.FROZEN),
    )
    return tuple(reason for withholds, reason in inputs if withholds)


def _demotion_target(ladder: tuple[Decimal, ...], index: int, kind: DemotionKind) -> Decimal | None:
    """The step a demotion lands on: the FIRST step for DRAWDOWN_RESTART from any step (the
    first step itself included), else the step directly below (None at the first step)."""
    if kind is DemotionKind.DRAWDOWN_RESTART:
        return ladder[0]
    return ladder[index - 1] if index > 0 else None


def _check_inputs(
    thresholds: object,
    facts: object,
    demotion: object,
    *,
    learning_gates: object,
    brains_review: object,
    frozen: object,
) -> None:
    """Refuse an argument of ``decide_step`` that is not of its declared type."""
    if not _is(thresholds, LadderThresholds) or not _is(facts, StepFacts):
        raise LadderError("decide_step reads a LadderThresholds and a StepFacts")
    if demotion is not None and not _is(demotion, DemotionCondition):
        raise LadderError("a demotion is a DemotionCondition or None")
    if not _is(learning_gates, LearningGates):
        raise LadderError("a learning gates outcome is a LearningGates")
    if not _is(brains_review, BrainsReview):
        raise LadderError("a brains review is a BrainsReview")
    if not _is(frozen, bool):
        raise LadderError("frozen is a bool")


def decide_step(
    thresholds: LadderThresholds,
    facts: StepFacts,
    *,
    demotion: DemotionCondition | None,
    learning_gates: LearningGates,
    brains_review: BrainsReview,
    frozen: bool,
) -> LadderDecision:
    """Step up to the step directly above the current one, hold and say why, or demote at once.

    ``demotion`` is the demotion condition the caller observed (None when there is none);
    ``learning_gates`` is the outcome of the learning gates for THIS step up (UNKNOWN when the
    result is absent, stale or its computation failed, or was about another step or window);
    ``brains_review`` is the outcome of the brains' discussion of THIS step up (UNAVAILABLE when
    the discussion is absent, failed or timed out, or was about another step or window);
    ``frozen`` is True while the Freeze switch is on.
    All four are explicit (no default); see the module text.

    Raises:
        LadderError: an argument of the wrong type, or a ``current_fraction`` off the ladder.
    """
    _check_inputs(
        thresholds,
        facts,
        demotion,
        learning_gates=learning_gates,
        brains_review=brains_review,
        frozen=frozen,
    )
    ladder = thresholds.ladder
    index = _step_index(ladder, facts.current_fraction)
    current = ladder[index]
    days = facts.days_at_step
    if demotion is not None:
        return LadderDecision(
            verdict=LadderVerdict.DEMOTE,
            current_fraction=current,
            target_fraction=_demotion_target(ladder, index, demotion.kind),
            days_at_step=days,
            reasons=(),
            demotion_code=demotion.code,
            demotion_kind=demotion.kind,
        )
    failing = tuple(reason for holds, reason in _conditions(thresholds, facts) if not holds)
    learning = _learning_withheld(learning_gates)
    withheld = _withheld(brains_review=brains_review, frozen=frozen)
    above = ladder[index + 1] if index + 1 < len(ladder) else None
    if above is not None and not failing and not learning and not withheld:
        return LadderDecision(
            verdict=LadderVerdict.STEP_UP,
            current_fraction=current,
            target_fraction=above,
            days_at_step=days,
            reasons=(),
            demotion_code=None,
            demotion_kind=None,
        )
    top = (LadderReason.TOP_STEP,) if above is None else ()
    return LadderDecision(
        verdict=LadderVerdict.HOLD,
        current_fraction=current,
        target_fraction=None,
        days_at_step=days,
        reasons=(*failing, *learning, *withheld, *top),
        demotion_code=None,
        demotion_kind=None,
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
    """A sample of net R: its mean, its standard deviation (>= 0) and its size (>= 0). The size
    is a whole number the z formula divides by, so it must also be finite as a float. The mean
    and the deviation may be ints that are finite as floats; the z formula reads them as floats
    (``_floats``)."""

    mean: float
    deviation: float
    count: int

    def __post_init__(self) -> None:
        """Validate every field."""
        _number(self.mean, "mean")
        if _number(self.deviation, "deviation") < 0:
            raise LadderError("deviation must not be negative")
        _number(_whole(self.count, 0, "count"), "count")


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


def _floats(sample: SampleSummary) -> tuple[float, float]:
    """The validated mean and deviation of ``sample`` as floats. An int the sample accepted is
    finite as a float, but its square divided as an int is not: ``10**155 * 10**155 / 2`` (int
    true division) raises OverflowError, while ``1e155 * 1e155 / 2`` is inf, which the z rules
    report as NOT_FINITE."""
    return float(sample.mean), float(sample.deviation)


def _z_or_reason(
    forward: SampleSummary, backtest: SampleSummary
) -> tuple[float | None, ConsistencyReason | None]:
    """The z statistic, or None with the reason it could not be formed. The means and the
    deviations of both samples are read as floats (``_floats``)."""
    if forward.count < MIN_SAMPLE or backtest.count < MIN_SAMPLE:
        return None, ConsistencyReason.SAMPLE_TOO_SMALL
    forward_mean, forward_deviation = _floats(forward)
    backtest_mean, backtest_deviation = _floats(backtest)
    haircut_deviation = BACKTEST_HAIRCUT * backtest_deviation
    spread = (
        forward_deviation * forward_deviation / forward.count
        + haircut_deviation * haircut_deviation / backtest.count
    )
    if not math.isfinite(spread):
        return None, ConsistencyReason.NOT_FINITE
    if spread <= 0:
        return None, ConsistencyReason.ZERO_VARIANCE
    z = (forward_mean - BACKTEST_HAIRCUT * backtest_mean) / math.sqrt(spread)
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

    ``n_eff`` is the effective number of independent forward observations, a finite number
    >= 0. An ``n_eff`` above the forward count is plan-legal (the learning plan's HAC_factor has
    no floor at 1, see the module text) and is never refused. After the z rules, in order:
    ``n_eff`` below ``min_n_eff`` is UNKNOWN; ``z < z_min`` is BACKTEST_INCONSISTENT / THROTTLE
    with ``n_eff`` read as given; ``min(n_eff, forward.count)`` below ``min_n_eff`` is UNKNOWN;
    otherwise CONSISTENT. This asymmetric clamp is fail-safe both ways: a pass never reads more
    evidence than the forward sample has observations, and the protective THROTTLE is never
    removed. A sample without a z keeps its reason (SAMPLE_TOO_SMALL, ZERO_VARIANCE, NOT_FINITE)
    whatever ``n_eff`` says.

    Raises:
        LadderError: an argument of the wrong type, or an ``n_eff`` that is not a finite number
            >= 0.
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
    if min(effective, forward.count) < thresholds.min_n_eff:
        return _unknown(ConsistencyReason.N_EFF_BELOW_MIN, z)
    return ConsistencyResult(
        ConsistencyVerdict.CONSISTENT,
        ConsistencyAction.NONE,
        ConsistencyReason.Z_AT_OR_ABOVE_MIN,
        z,
    )
