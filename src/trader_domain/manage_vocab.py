"""The vocabulary of position management: the exit profile fixed at entry, the management actions
and their reasons, and the facts, state and decision values the evaluator works on (L0).

Owner document: the Phase 10-11 plan of 2026-10-15 (.cache/p10-design/PLAN.md): task OP15 (rules
    PM-1 to PM-9), section 4.2 ("manage_vocab.py and manage_eval.py: ExitProfile; ManageAction
    {TIGHTEN_STOP, ADD_TRAIL, REDUCE, CLOSE, CANCEL_ENTRY} (no ADD and no loosening member, by
    type); decide_manage; manage_merge; the liquidation-safe stop invariant"), OP0 rules PLN-8 and
    PLN-9, OP3 item 5 (the code-executed exit reasons and their M§23 category) and conflict K37
    (ADD exists only as a brain plan of kind ADD, never in management); master-prompt M§22 and
    M§23; GLOSSARY 2.8; the Phase 4 plan, AMENDMENT 6 (the user, 2026-10-16: the stop is ALWAYS on
    the exchange and never removed, break-even only after +1R, trailing only after +1.5R, a brain
    review may close an open trade only when its plan is INVALIDATED).
Filled in: Phase 11 (AR-P-11), task OP15, the L0 part built early in lane E of the Phase 10-11
    plan (section 6.0): the parameters are plain frozen dataclasses until OP15 binds them to the
    LE2 ParamSpecs, and P4's liquidation function is not bound yet (its price reaches the
    evaluator as a value, ``LiquidationFacts``).

What is fixed here (the plan's words, then the decisions taken, each only tightens or is neutral):

* ``ManageAction`` has no member that adds exposure, changes margin or leverage, or removes or
  loosens a stop: by type, management can only tighten, add the one trailing order, reduce, close
  or cancel a working entry (PM-1 "never adds margin; never lowers isolated leverage", PLN-9).
  ``INTENT_ACTION_OF`` maps each to the P4 intent action it becomes; none is an entry action.
* ``ExitCategory`` is the M§23 list verbatim (GLOSSARY 2.8 group A). ``ManageReason`` is the list
  of code-executed reasons, in precedence order (the first one wins a tie); ``REASON_CATEGORY``
  holds the six OP3 rows unchanged and the four reasons this task adds
  (``LIQUIDATION_BUFFER``, ``REVIEW_INVALIDATED``, ``INVALIDATION_TIGHTEN``,
  ``CLUSTER_DRIFT_TIGHTEN``; OP3 appends them to the P5 exit reasons at the merge). The routine
  stop moves (break-even, trail step, trail added) and a review's tightening carry no category of
  their own: the exit that follows a stop fill is STOP_LOSS_HIT or TRAILING_STOP_HIT (P5), and a
  review step carries the review's category.
* AMENDMENT 6 (later than the plan, the user's) narrows two of the plan's ranges: the break-even
  trigger ``be_R`` lies in [1.0, 2.0] (plan: 0.5..2.0) and the trailing start in [1.5, 3.0] R
  (plan: 1.0-3.0). The defaults are the plan's (1.0 and 1.5).
* ``ReviewDirective`` carries what ReviewV1 (plan 6.10) can say and nothing more: no horizon
  field, so a review never moves the time stop; ``ReviewOutcome`` names every refusal of the
  merge, AMENDMENT 6's two included (``BEFORE_ONE_R``, ``TIGHTER_THAN_RULES``).
* ``ExitProfile`` refuses at entry a ladder whose targets do not lie beyond the entry, each
  further than the one before (a later ATR cannot make a valid profile raise in the loop).
* ``Truth`` and ``EvidenceKind`` are the three-valued verdict and the evidence kind of an
  invalidation predicate (plan 6.6 semantics; PM-9 "only DATA kinds may close"). The predicates
  themselves belong to the trigger vocabulary of OP6, built in parallel in lane E and not merged
  yet; the evaluator here reads only their verdicts. At the lane E merge ``Truth`` is unified with
  OP6's three-valued verdict and ``EvidenceKind`` with OP6's data grade (any grade but DATA may
  only tighten).
* Money and prices are ``Decimal`` (finite) and are compared exactly; quantities are in BASE units
  for linear contracts and in CONTRACTS for inverse ones (``ManageFilters.contract_size``, USD per
  contract, as in GR-1 of P4 AMENDMENT 8).

Fail closed: a malformed value raises ``ValueError`` (a value of the wrong type ``TypeError``) at
construction. No I/O, no clock (the exchange-corrected time arrives as ``ManageFacts.now_ns``), no
randomness, no float.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from types import MappingProxyType
from typing import Annotated, Final

from pydantic import Field

from trader_domain.exchange_models import PositionDirection, to_decimal
from trader_domain.risk_intent import MAX_TAKE_PROFITS, IntentAction
from trader_domain.risk_money import FundingCaps, HourlyFunding

# ---------------------------------------------------------------------------------------------
# Plan constants (OP15; the formulas are the rules designer's)
# ---------------------------------------------------------------------------------------------

BREAK_EVEN_MIN_R: Final = Decimal(1)
"""P4 AMENDMENT 6: break-even only after +1R (the lowest ``be_R``, and the floor of the TP1
path of PM-2)."""
BREAK_EVEN_MAX_R: Final = Decimal(2)
"""OP15 PM-2: ``be_R`` at most 2.0."""
DEFAULT_BREAK_EVEN_R: Final = Decimal(1)
"""OP15 PM-2: ``be_R`` default 1.0 (LOOSEN when raised)."""
TRAIL_MIN_START_R: Final = Decimal("1.5")
"""P4 AMENDMENT 6: trailing only after +1.5R (the lowest trailing start)."""
TRAIL_MAX_START_R: Final = Decimal(3)
"""OP15 PM-3: the trailing start at most 3.0 R."""
DEFAULT_TRAIL_START_R: Final = Decimal("1.5")
"""OP15 PM-3: the trailing start default 1.5 R."""
TRAIL_MIN_ATR_MULTIPLE: Final = Decimal(2)
TRAIL_MAX_ATR_MULTIPLE: Final = Decimal(4)
DEFAULT_TRAIL_ATR_MULTIPLE: Final = Decimal(3)
"""OP15 PM-3: the chandelier multiple ``m`` in 2..4, default 3."""
FUNDING_MIN_LEAD_S: Final = 300
FUNDING_MAX_LEAD_S: Final = 1800
DEFAULT_FUNDING_LEAD_S: Final = 600
"""OP15 PM-6: ``tau_f`` in 300..1800 s, default 600."""
DEFAULT_FUNDING_CLOSE_FRACTION: Final = Decimal("0.10")
"""OP15 PM-6: ``phi`` default 0.10 of R_usd."""
DEFAULT_FUNDING_HARD_FRACTION: Final = Decimal("0.25")
"""OP15 PM-6: ``phi_hard`` default 0.25 of R_usd."""
ALGO_SLOTS_PER_POSITION: Final = 2
"""OP15 PM-3: at most 2 algo slots per position (the fixed STOP_MARKET and the one
TRAILING_STOP_MARKET; take-profits are REDUCE_ONLY_LIMIT and use none)."""

M22_ACTIONS: Final = ("HOLD", "ADD", "REDUCE", "PARTIAL CLOSE", "MOVE PROTECTION", "CLOSE")
"""Master-prompt M§22, verbatim and in its order (pinned)."""


# ---------------------------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------------------------


class ManageAction(StrEnum):
    """What management may do to an open trade (plan 4.2; PLN-8 pinned and append-only; PLN-9
    no risk-increasing member). There is no ADD, no margin or leverage change and no member that
    removes or loosens the stop."""

    TIGHTEN_STOP = "TIGHTEN_STOP"
    """Move the fixed exchange stop toward the mark (never away from it)."""
    ADD_TRAIL = "ADD_TRAIL"
    """Place the ONE extra exchange TRAILING_STOP_MARKET; it never replaces the fixed stop."""
    REDUCE = "REDUCE"
    """Reduce-only MARKET of part of the position (M§22 PARTIAL CLOSE)."""
    CLOSE = "CLOSE"
    """Reduce-only MARKET of the whole position."""
    CANCEL_ENTRY = "CANCEL_ENTRY"
    """Cancel the trade's working entry order (with a CLOSE only)."""


INTENT_ACTION_OF: Final = MappingProxyType(
    {
        ManageAction.TIGHTEN_STOP: IntentAction.MOVE_PROTECTION,
        ManageAction.ADD_TRAIL: IntentAction.MOVE_PROTECTION,
        ManageAction.REDUCE: IntentAction.REDUCE,
        ManageAction.CLOSE: IntentAction.CLOSE,
        ManageAction.CANCEL_ENTRY: IntentAction.CANCEL_ENTRY,
    }
)
"""The P4 intent action each management action becomes (GLOSSARY 2.8); none is an entry or an
ADD."""

M22_COVERAGE: Final = MappingProxyType(
    {
        "HOLD": (),
        "ADD": (),
        "REDUCE": (ManageAction.REDUCE,),
        "PARTIAL CLOSE": (ManageAction.REDUCE,),
        "MOVE PROTECTION": (ManageAction.TIGHTEN_STOP, ManageAction.ADD_TRAIL),
        "CLOSE": (ManageAction.CLOSE,),
    }
)
"""How each M§22 decision is carried by management: HOLD is a decision with no step; ADD is
never a management step (K37: only a brain plan of kind ADD, through the full P4 chain)."""


class ExitCategory(StrEnum):
    """The exit reasons of master-prompt M§23, verbatim (GLOSSARY 2.8 group A; pinned)."""

    THESIS_INVALIDATED = "THESIS_INVALIDATED"
    REGIME_CHANGE = "REGIME_CHANGE"
    TARGET_REACHED = "TARGET_REACHED"
    MOMENTUM_EXHAUSTION = "MOMENTUM_EXHAUSTION"
    REVERSAL = "REVERSAL"
    RISK_INCREASE = "RISK_INCREASE"
    LIQUIDITY_CHANGE = "LIQUIDITY_CHANGE"
    BETTER_OPPORTUNITY = "BETTER_OPPORTUNITY"
    PORTFOLIO_RISK = "PORTFOLIO_RISK"
    EMERGENCY = "EMERGENCY"


class ManageReason(StrEnum):
    """Why management acts, in PRECEDENCE order: when two candidates tie (two closes, or two
    stops at the same price), the one defined first names the step. The approved K19 retirement
    removes the unused automatic-reduction reason; historical P5 wire values remain intact."""

    LIQUIDATION_BUFFER = "LIQUIDATION_BUFFER"
    """PM-1: the stop no longer lies beyond the liquidation price plus the P4 buffer."""
    PLAN_INVALIDATED = "PLAN_INVALIDATED"
    """PM-9: a DATA invalidation predicate is TRUE."""
    REVIEW_INVALIDATED = "REVIEW_INVALIDATED"
    """PM-8 with AMENDMENT 6: a brain review closes or reduces because the thesis broke."""
    TIME_STOP_HIT = "TIME_STOP_HIT"
    """PM-4: the hard or the soft time stop (dated contracts: the expiry close too)."""
    TRADFI_SESSION_CLOSE = "TRADFI_SESSION_CLOSE"
    """PM-4: a TradFi session close that precedes NO_TRADING."""
    FUNDING_AVOIDANCE = "FUNDING_AVOIDANCE"
    """PM-6: the next funding payment is too large against R."""
    INVALIDATION_TIGHTEN = "INVALIDATION_TIGHTEN"
    """PM-9: a SAMPLE or ESTIMATE invalidation is TRUE: tighten only."""
    BTC_SHOCK_TIGHTEN = "BTC_SHOCK_TIGHTEN"
    """PM-7: BTC SHOCK_DOWN with at least two longs in the cluster: break-even at +1R."""
    CLUSTER_DRIFT_TIGHTEN = "CLUSTER_DRIFT_TIGHTEN"
    """PM-7: a cluster-cap drift: break-even at +1R and a PORTFOLIO_RISK review."""
    REVIEW_TIGHTEN = "REVIEW_TIGHTEN"
    """PM-8: a brain review's tightening, accepted after its checks."""
    TRAIL_STEP = "TRAIL_STEP"
    """PM-3: the chandelier moved the stop."""
    BREAK_EVEN = "BREAK_EVEN"
    """PM-2: the stop moved to break-even."""
    TRAIL_ADDED = "TRAIL_ADDED"
    """PM-3: the one exchange TRAILING_STOP_MARKET is placed."""


REASON_CATEGORY: Final = MappingProxyType(
    {
        ManageReason.LIQUIDATION_BUFFER: ExitCategory.RISK_INCREASE,
        ManageReason.PLAN_INVALIDATED: ExitCategory.THESIS_INVALIDATED,
        ManageReason.REVIEW_INVALIDATED: ExitCategory.THESIS_INVALIDATED,
        ManageReason.TIME_STOP_HIT: ExitCategory.MOMENTUM_EXHAUSTION,
        ManageReason.TRADFI_SESSION_CLOSE: ExitCategory.LIQUIDITY_CHANGE,
        ManageReason.FUNDING_AVOIDANCE: ExitCategory.RISK_INCREASE,
        ManageReason.INVALIDATION_TIGHTEN: ExitCategory.THESIS_INVALIDATED,
        ManageReason.BTC_SHOCK_TIGHTEN: ExitCategory.RISK_INCREASE,
        ManageReason.CLUSTER_DRIFT_TIGHTEN: ExitCategory.PORTFOLIO_RISK,
    }
)
"""The M§23 category of each reason that has one (OP3 item 5 and this task's four)."""


class ExitStyle(StrEnum):
    """How a step reaches the exchange (OP15 PM-3, PM-5 and PM-9)."""

    STOP_MARKET = "STOP_MARKET"
    """The fixed protective stop on MARK_PRICE, closing the position (an algo slot)."""
    TRAILING_STOP_MARKET = "TRAILING_STOP_MARKET"
    """The one extra trailing order: reduce-only, MARK_PRICE (an algo slot)."""
    REDUCE_ONLY_LIMIT = "REDUCE_ONLY_LIMIT"
    """A take-profit slice (no algo slot)."""
    REDUCE_ONLY_MARKET = "REDUCE_ONLY_MARKET"
    """A reduction or a close, emergencies included (M10-40: never anything else)."""
    CANCEL = "CANCEL"
    """The cancel of a working entry order."""


ALGO_STYLES: Final = frozenset({ExitStyle.STOP_MARKET, ExitStyle.TRAILING_STOP_MARKET})
"""The styles that take an algo slot."""

STYLE_OF: Final = MappingProxyType(
    {
        ManageAction.TIGHTEN_STOP: ExitStyle.STOP_MARKET,
        ManageAction.ADD_TRAIL: ExitStyle.TRAILING_STOP_MARKET,
        ManageAction.REDUCE: ExitStyle.REDUCE_ONLY_MARKET,
        ManageAction.CLOSE: ExitStyle.REDUCE_ONLY_MARKET,
        ManageAction.CANCEL_ENTRY: ExitStyle.CANCEL,
    }
)
"""The one style of each action (a step with another style is refused at construction)."""


class Truth(StrEnum):
    """A three-valued predicate verdict (plan 6.6: UNKNOWN is a missing, stale or warming input;
    after entry, UNKNOWN takes no action and is logged)."""

    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"


class EvidenceKind(StrEnum):
    """The evidence kind of a predicate (plan L15): only DATA may close (PM-9)."""

    DATA = "DATA"
    SAMPLE = "SAMPLE"
    ESTIMATE = "ESTIMATE"


class TpKind(StrEnum):
    """How a take-profit target is given (PM-5)."""

    R_MULTIPLE = "R_MULTIPLE"
    """``TP_k = P_e + side x r_k x d_stop``."""
    LEVEL = "LEVEL"
    """A structural level; the target sits just in front of it (NIS-M05)."""


class TakeProfitKind(StrEnum):
    """The existing exec.tp.kind, frozen with an actual TP allocation."""

    REDUCE_ONLY_LIMIT = "REDUCE_ONLY_LIMIT"
    TAKE_PROFIT_MARKET = "TAKE_PROFIT_MARKET"


class HoldNote(StrEnum):
    """Why a rule that applied did not act (refusals as values; recorded with the decision)."""

    LIQUIDATION_UNKNOWN = "LIQUIDATION_UNKNOWN"
    """PM-1 not checked: no liquidation price was given."""
    INVALIDATION_UNKNOWN = "INVALIDATION_UNKNOWN"
    """A predicate is UNKNOWN: no action, logged (plan 6.6)."""
    INVALIDATION_NO_TIGHTEN = "INVALIDATION_NO_TIGHTEN"
    """A SAMPLE or ESTIMATE predicate is TRUE below +1R: nothing it may tighten to."""
    BREAK_EVEN_GAP = "BREAK_EVEN_GAP"
    """The break-even stop lies through or too near the mark: the old stop stays (PM-2)."""
    TRAIL_WAITS_FOR_BAR = "TRAIL_WAITS_FOR_BAR"
    """Trailing is due but the timeframe bar is not closed (PM-3)."""
    TRAIL_STEP_TOO_SMALL = "TRAIL_STEP_TOO_SMALL"
    """The chandelier improvement is below ``max(0.25 ATR, 5 ticks)`` (PM-3)."""
    TRAIL_GAP = "TRAIL_GAP"
    """The chandelier stop lies through or too near the mark: the old stop stays."""
    FUNDING_UNKNOWN = "FUNDING_UNKNOWN"
    """Continuous PM-6 lacks complete current publication or cumulative cost facts."""
    ATR_UNKNOWN = "ATR_UNKNOWN"
    """No actual ATR is available for a stop gap, break-even or trail."""
    BTC_SHOCK_UNKNOWN = "BTC_SHOCK_UNKNOWN"
    """The applicable BTC shock predicate is unavailable."""
    CLUSTER_UNKNOWN = "CLUSTER_UNKNOWN"
    """An applicable cluster count or cap-drift reading is unavailable."""


class ReviewOutcome(StrEnum):
    """What ``manage_merge`` did with a brain review directive (PM-8)."""

    NONE = "NONE"
    """No review."""
    APPLIED = "APPLIED"
    """Accepted into the merge (the tighter of it and the code still wins)."""
    SUPERSEDED = "SUPERSEDED"
    """The code already closes the trade."""
    STALE = "STALE"
    """The review was written for another state version (M10-42)."""
    NOT_INVALIDATED = "NOT_INVALIDATED"
    """A close or reduce without THESIS_INVALIDATED (P4 AMENDMENT 6)."""
    NOT_TIGHTER = "NOT_TIGHTER"
    """A stop at or looser than the stop in force (a review never widens)."""
    STOP_GAP = "STOP_GAP"
    """A tighter stop through or too near the mark: the old stop stays."""
    BEFORE_ONE_R = "BEFORE_ONE_R"
    """A stop move without THESIS_INVALIDATED before MFE reaches +1R (P4 AMENDMENT 6: no stop
    move before +1R, so an ordinary dip inside the stop never closes the trade)."""
    TIGHTER_THAN_RULES = "TIGHTER_THAN_RULES"
    """A stop without THESIS_INVALIDATED tighter than the code's own rules allow at this MFE: the
    break-even level before the trailing start, the tighter of it and the chandelier from it."""
    CODE_ONLY = "CODE_ONLY"
    """ADD_TRAIL and CANCEL_ENTRY are code actions; a review cannot ask for them."""
    FACTS_UNKNOWN = "FACTS_UNKNOWN"
    """A stop move requires an unavailable actual gap or ATR reading."""


# ---------------------------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------------------------


def _decimal(value: object, what: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{what} must be a finite Decimal")
    return value


def _positive(value: object, what: str) -> Decimal:
    number = _decimal(value, what)
    if number <= 0:
        raise ValueError(f"{what} must be above zero")
    return number


def _not_negative(value: object, what: str) -> Decimal:
    number = _decimal(value, what)
    if number < 0:
        raise ValueError(f"{what} must not be negative")
    return number


def _within(value: object, low: Decimal, high: Decimal, what: str) -> Decimal:
    number = _decimal(value, what)
    if not low <= number <= high:
        raise ValueError(f"{what} lies in [{low}, {high}]")
    return number


def _share(value: object, what: str) -> Decimal:
    """A share in (0, 1]."""
    number = _positive(value, what)
    if number > 1:
        raise ValueError(f"{what} lies in (0, 1]")
    return number


def _integer(value: object, minimum: int, what: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValueError(f"{what} is an integer of at least {minimum}")
    return value


def _flag(value: object, what: str) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"{what} is a bool")
    return value


def _member[T](value: object, kind: type[T], what: str) -> T:
    if not isinstance(value, kind):
        raise TypeError(f"{what} is a {kind.__name__}")
    return value


def _trading_side(side: object) -> PositionDirection:
    if side not in {PositionDirection.LONG, PositionDirection.SHORT}:
        raise ValueError("a side is LONG or SHORT")
    return _member(side, PositionDirection, "the side")


def _optional_time(value: object, what: str) -> None:
    if value is not None:
        _integer(value, 0, what)


# ---------------------------------------------------------------------------------------------
# Instrument and parameters (plain frozen values until the LE2 ParamSpec binding)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class ManageFilters:
    """The instrument rules management rounds with: the price tick, the quantity step, the
    minimum quantity and notional (zero disables a rule, BX-FLT-02), and for an INVERSE contract
    its size in USD per contract (``None`` for linear contracts, whose quantity is in base
    units)."""

    tick: Decimal
    step: Decimal
    min_qty: Decimal
    min_notional: Decimal
    contract_size: Decimal | None

    def __post_init__(self) -> None:
        """Tick and step above zero, the minimums zero or more, a contract size above zero."""
        _positive(self.tick, "the tick")
        _positive(self.step, "the step")
        _not_negative(self.min_qty, "the minimum quantity")
        _not_negative(self.min_notional, "the minimum notional")
        if self.contract_size is not None:
            _positive(self.contract_size, "the contract size")


@dataclass(frozen=True, slots=True, kw_only=True)
class TpTarget:
    """One take-profit target: an R multiple or a level price, and the share ``phi_k`` of the
    ENTRY quantity it closes (PM-5)."""

    kind: TpKind
    value: Decimal
    fraction: Decimal

    def __post_init__(self) -> None:
        """A known kind, a value above zero and a share in (0, 1]."""
        _member(self.kind, TpKind, "the take-profit kind")
        _positive(self.value, "the take-profit value")
        _share(self.fraction, "the take-profit fraction")


@dataclass(frozen=True, slots=True, kw_only=True)
class BreakEvenSpec:
    """PM-2: the stop moves to break-even once MFE reaches ``trigger_r`` R (P4 AMENDMENT 6:
    never below 1R)."""

    trigger_r: Decimal = DEFAULT_BREAK_EVEN_R

    def __post_init__(self) -> None:
        """``be_R`` in [1.0, 2.0]."""
        _within(self.trigger_r, BREAK_EVEN_MIN_R, BREAK_EVEN_MAX_R, "the break-even trigger")


@dataclass(frozen=True, slots=True, kw_only=True)
class TrailSpec:
    """PM-3: the chandelier on mark from ``start_r`` R (P4 AMENDMENT 6: never below 1.5R) with
    ``atr_multiple`` ``m``, and whether the one exchange trailing order is placed."""

    start_r: Decimal = DEFAULT_TRAIL_START_R
    atr_multiple: Decimal = DEFAULT_TRAIL_ATR_MULTIPLE
    exchange_trail: bool = True

    def __post_init__(self) -> None:
        """The start in [1.5, 3.0] R and ``m`` in [2, 4]."""
        _within(self.start_r, TRAIL_MIN_START_R, TRAIL_MAX_START_R, "the trailing start")
        _within(
            self.atr_multiple,
            TRAIL_MIN_ATR_MULTIPLE,
            TRAIL_MAX_ATR_MULTIPLE,
            "the trailing ATR multiple",
        )
        _flag(self.exchange_trail, "exchange_trail")


@dataclass(frozen=True, slots=True, kw_only=True)
class TimeStopSpec:
    """PM-4: the hard time stop ``H`` (locked at entry), the soft one at ``rho x H`` when MFE
    stays below ``mu`` R and the trade is not in profit, and for a dated contract the moment it
    must be closed by (Binance quarterlies: 07:00 UTC on delivery day), which shortens ``H``."""

    hard_hold_ns: int
    soft_fraction: Decimal
    soft_mfe_r: Decimal
    expiry_close_ns: int | None

    def __post_init__(self) -> None:
        """``H`` above zero, ``rho`` in (0, 1], ``mu`` zero or more."""
        _integer(self.hard_hold_ns, 1, "the hard time stop")
        _share(self.soft_fraction, "the soft time-stop fraction")
        _not_negative(self.soft_mfe_r, "the soft time-stop MFE")
        _optional_time(self.expiry_close_ns, "the expiry close")


@dataclass(frozen=True, slots=True, kw_only=True)
class FundingPolicy:
    """PM-6: the lead ``tau_f`` before a funding time and the shares of R_usd that close."""

    lead_s: int = DEFAULT_FUNDING_LEAD_S
    close_fraction: Decimal = DEFAULT_FUNDING_CLOSE_FRACTION
    hard_fraction: Decimal = DEFAULT_FUNDING_HARD_FRACTION

    def __post_init__(self) -> None:
        """``tau_f`` in 300..1800 s; ``0 < phi <= phi_hard``."""
        lead = _integer(self.lead_s, FUNDING_MIN_LEAD_S, "the funding lead")
        if lead > FUNDING_MAX_LEAD_S:
            raise ValueError("the funding lead lies in 300..1800 s")
        close = _positive(self.close_fraction, "the funding close fraction")
        if _positive(self.hard_fraction, "the funding hard fraction") < close:
            raise ValueError("the hard funding fraction is at least the close fraction")


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionPolicy:
    """PM-4, TradFi: close ``pre_close_s`` (``manage.tradfi.pre_close_s``) before a session
    close that precedes NO_TRADING, unless weekend holding is allowed (default false)."""

    pre_close_s: int
    weekend_hold: bool = False

    def __post_init__(self) -> None:
        """A lead of zero or more seconds and a bool."""
        _integer(self.pre_close_s, 0, "the session pre-close")
        _flag(self.weekend_hold, "weekend_hold")


def _default_btc_shock_be(value: object) -> bool:
    """Omit only the newly explicit default, preserving the original profile wire."""
    return value is True


@dataclass(frozen=True, slots=True, kw_only=True)
class ExitProfile:
    """Everything management needs about one trade, FIXED AT ENTRY (OP15): the side, the average
    entry price ``P_e``, the stop that defines R (``d_stop = |P_e - S_0|``), the entry quantity,
    the take-profit ladder (at most 3, shares summing to at most 1), the break-even and trailing
    rules, the time stops and the funding and (TradFi only) session policies."""

    side: PositionDirection
    entry_price: Decimal
    stop: Decimal
    quantity: Decimal
    take_profits: tuple[TpTarget, ...]
    break_even: BreakEvenSpec
    trail: TrailSpec
    time_stop: TimeStopSpec
    funding: FundingPolicy
    session: SessionPolicy | None
    btc_shock_be: Annotated[bool, Field(strict=True, exclude_if=_default_btc_shock_be)] = True

    def __post_init__(self) -> None:
        """A trading side, the stop on the loss side of the entry, a ladder within the position
        whose targets lie beyond the entry, each further from it than the one before."""
        side = _trading_side(self.side)
        entry = _positive(self.entry_price, "the entry price")
        stop = _positive(self.stop, "the stop")
        _positive(self.quantity, "the quantity")
        if (entry - stop if side is PositionDirection.LONG else stop - entry) <= 0:
            raise ValueError("the stop lies on the loss side of the entry")
        targets: object = self.take_profits
        if not isinstance(targets, tuple) or len(targets) > MAX_TAKE_PROFITS:
            raise ValueError("at most three take-profit targets, as a tuple")
        for target in self.take_profits:
            _member(target, TpTarget, "a take-profit target")
        if sum((target.fraction for target in self.take_profits), Decimal(0)) > 1:
            raise ValueError("the take-profit fractions sum to at most 1")
        reaches = [self._reach(target) for target in self.take_profits]
        if any(reach <= 0 for reach in reaches) or any(
            first >= second for first, second in pairwise(reaches)
        ):
            raise ValueError(
                "take-profit targets lie beyond the entry, each further than the one before"
            )
        if side is PositionDirection.SHORT and any(reach >= Fraction(entry) for reach in reaches):
            raise ValueError("a short's take-profit targets lie above zero")
        _member(self.break_even, BreakEvenSpec, "the break-even rule")
        _member(self.trail, TrailSpec, "the trailing rule")
        _member(self.time_stop, TimeStopSpec, "the time stops")
        _member(self.funding, FundingPolicy, "the funding policy")
        if self.session is not None:
            _member(self.session, SessionPolicy, "the session policy")
        _flag(self.btc_shock_be, "btc_shock_be")

    def _reach(self, target: TpTarget) -> Fraction:
        """How far beyond the entry, on the profit side, the target's anchor lies (its R price, or
        the level itself; the tick and the ATR offset of PM-5 come later, in ``tp_ladder``)."""
        entry = Fraction(self.entry_price)
        if target.kind is TpKind.R_MULTIPLE:
            return Fraction(target.value) * abs(entry - Fraction(self.stop))
        sign = 1 if self.side is PositionDirection.LONG else -1
        return sign * (Fraction(target.value) - entry)


# ---------------------------------------------------------------------------------------------
# Facts, state and the review directive
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class InvalidationReading:
    """The verdict of one invalidation predicate after entry and its evidence kind."""

    truth: Truth
    evidence: EvidenceKind

    def __post_init__(self) -> None:
        """Known members."""
        _member(self.truth, Truth, "the truth")
        _member(self.evidence, EvidenceKind, "the evidence kind")


@dataclass(frozen=True, slots=True, kw_only=True)
class FundingFacts:
    """PM-6 inputs: the predicted rate ``f_hat`` (positive: longs pay), the next funding time
    ``T_f`` and the one after it (from data; the interval is never a constant)."""

    rate: Decimal
    funding_time_ns: int
    following_time_ns: int

    def __post_init__(self) -> None:
        """A finite rate and two increasing times."""
        _decimal(self.rate, "the funding rate")
        first = _integer(self.funding_time_ns, 0, "the funding time")
        if _integer(self.following_time_ns, 0, "the following funding time") <= first:
            raise ValueError("the following funding time is after the funding time")


@dataclass(frozen=True, slots=True, kw_only=True)
class ContinuousFundingFacts:
    """Normalized current hourly publication and signed net trade cost, in USD.

    Positive cost is paid funding; negative cost is received funding. The producer
    sums settled account-log funding net of credits since entry and supplies the
    non-overlapping unrealised cost at the same publication separately. Account
    cash-flow signs are normalized once at that boundary. The hourly rates and
    the instrument's caps are risk_money's
    ``HourlyFunding`` (RELATIVE rates, never the absolute USD fundingRate) and
    ``FundingCaps``, whose rules apply unchanged: a missing prediction means the
    rate alone and a missing instrument minimum means ``-max_rate``. This DTO
    authenticates no feed. A missing read stays None; zero is an explicit
    observed value. The market producer resolves documented wire omission and
    fallback semantics before here.
    """

    paid_since_entry_usd: Decimal | None
    unrealised_usd: Decimal | None
    hourly: HourlyFunding | None
    caps: FundingCaps | None
    published_ns: int | None
    next_publication_ns: int | None

    def __post_init__(self) -> None:
        for name in ("paid_since_entry_usd", "unrealised_usd"):
            value = getattr(self, name)
            if value is not None:
                to_decimal(_decimal(value, name))
        if self.hourly is not None:
            if not isinstance(self.hourly, HourlyFunding):
                raise TypeError("the hourly funding is a risk_money HourlyFunding")
            to_decimal(self.hourly.relative_rate)
            if self.hourly.relative_prediction is not None:
                to_decimal(self.hourly.relative_prediction)
        if self.caps is not None:
            if not isinstance(self.caps, FundingCaps):
                raise TypeError("the funding caps are a risk_money FundingCaps")
            to_decimal(self.caps.max_rate)
            if self.caps.min_rate is not None:
                to_decimal(self.caps.min_rate)
        for name in ("published_ns", "next_publication_ns"):
            value = getattr(self, name)
            if value is not None:
                _integer(value, 0, name)
        if (
            self.published_ns is not None
            and self.next_publication_ns is not None
            and self.published_ns >= self.next_publication_ns
        ):
            raise ValueError("next funding publication must follow this publication")


@dataclass(frozen=True, slots=True, kw_only=True)
class LiquidationFacts:
    """PM-1 input until the P4 binding: the position's liquidation price and the P4 buffer (a
    price distance) the stop must keep beyond it."""

    price: Decimal
    buffer: Decimal

    def __post_init__(self) -> None:
        """A price above zero and a buffer of zero or more."""
        _positive(self.price, "the liquidation price")
        _not_negative(self.buffer, "the liquidation buffer")


@dataclass(frozen=True, slots=True, kw_only=True)
class ManageFacts:
    """What the evaluator reads at one evaluation, all on the exchange-corrected clock.

    ``spread`` and ``cost_rt`` are fractions of the price (the relative spread; ``c_rt`` the
    round-trip cost). ``bar_closed`` says that this evaluation runs at the close of a bar of the
    plan's timeframe (the trail moves only then). ``cluster_longs`` counts the open longs of this
    position's cluster, itself included. A cluster-cap drift asks for a PORTFOLIO_RISK review
    and permits break-even tightening at +1R; it never creates an automatic reduction (K19).
    ``entry_working`` says that an entry order of the trade still works on the exchange.
    Missing ATR, BTC shock and cluster readings are explicitly None, never false or zero.
    Only rules that require the missing reading defer; independent exits remain available.
    """

    now_ns: int
    mark: Decimal
    atr: Decimal | None
    spread: Decimal
    cost_rt: Decimal
    bar_closed: bool
    invalidation: tuple[InvalidationReading, ...]
    funding: FundingFacts | ContinuousFundingFacts | None
    session_close_ns: int | None
    session_close_weekend: bool
    btc_shock_down: bool | None
    cluster_longs: int | None
    cluster_cap_drift: bool | None
    liquidation: LiquidationFacts | None
    entry_working: bool

    def __post_init__(self) -> None:
        """Every field checked; a cost below one."""
        _integer(self.now_ns, 0, "now")
        _positive(self.mark, "the mark")
        if self.atr is not None:
            _positive(self.atr, "the ATR")
        _not_negative(self.spread, "the spread")
        if _not_negative(self.cost_rt, "the round-trip cost") >= 1:
            raise ValueError("the round-trip cost is a fraction below one")
        for name in (
            "bar_closed",
            "session_close_weekend",
            "entry_working",
        ):
            _flag(getattr(self, name), name)
        for name in ("btc_shock_down", "cluster_cap_drift"):
            value = getattr(self, name)
            if value is not None:
                _flag(value, name)
        readings: object = self.invalidation
        if not isinstance(readings, tuple):
            raise TypeError("the invalidation readings are a tuple")
        for reading in self.invalidation:
            _member(reading, InvalidationReading, "an invalidation reading")
        if self.funding is not None and not isinstance(
            self.funding, FundingFacts | ContinuousFundingFacts
        ):
            raise TypeError("the funding facts have a native discrete or continuous model")
        _optional_time(self.session_close_ns, "the session close")
        if self.cluster_longs is not None:
            _integer(self.cluster_longs, 0, "the cluster longs")
        if self.liquidation is not None:
            _member(self.liquidation, LiquidationFacts, "the liquidation facts")


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagementIntentState:
    """Actual current facts needed only to translate a bounded management action.

    The caller supplies its governing version; this view neither creates it nor
    substitutes absent quantity, stop or version with a default.
    """

    quantity: Decimal
    stop: Decimal
    state_ver: int

    def __post_init__(self) -> None:
        """Use the same quantity, stop and version bounds as ManageState."""
        _positive(self.quantity, "the quantity")
        _positive(self.stop, "the stop")
        _integer(self.state_ver, 0, "the state version")


@dataclass(frozen=True, slots=True, kw_only=True)
class TpAllocation:
    """Original prices and the bounded target budgets of one managed trade.

    Committed quantities include the SAME Core FULL's reserved requests and
    their actual outstanding/filled native requests. They are never an ACK or
    completion claim. Filled quantities debit the original planner's captured
    parts; only the actual full-order proof may advance ``tp_filled``.
    """

    prices: tuple[Decimal, ...]
    quantities: tuple[Decimal, ...]
    committed_quantities: tuple[Decimal, ...]
    filled_quantities: tuple[Decimal, ...]
    completed_targets: tuple[bool, ...]
    kind: TakeProfitKind

    def __post_init__(self) -> None:
        _member(self.kind, TakeProfitKind, "the original take-profit kind")
        if type(self.prices) is not tuple or len(self.prices) > MAX_TAKE_PROFITS:
            raise ValueError("at most three original take-profit prices required")
        count = len(self.prices)
        if (
            type(self.completed_targets) is not tuple
            or len(self.completed_targets) != count
            or any(type(value) is not bool for value in self.completed_targets)
        ):
            raise ValueError("the original completed-target mask must match the price vector")
        for price in self.prices:
            _positive(price, "the original take-profit price")
        for values in (self.quantities, self.committed_quantities, self.filled_quantities):
            if type(values) is not tuple or len(values) != count:
                raise ValueError("take-profit budget vectors match the original prices")
            for value in values:
                _not_negative(value, "the take-profit budget quantity")
        if any(
            not filled <= committed <= quantity
            for quantity, committed, filled in zip(
                self.quantities, self.committed_quantities, self.filled_quantities, strict=True
            )
        ):
            raise ValueError("filled take-profits lie within their committed and assigned budgets")
        if any(
            completed and filled != quantity
            for completed, filled, quantity in zip(
                self.completed_targets, self.filled_quantities, self.quantities, strict=True
            )
        ):
            raise ValueError("a completed original target has its entire assigned budget filled")


@dataclass(frozen=True, slots=True, kw_only=True)
class ManageState:
    """One open trade's management state: the remaining quantity, the fixed stop in force, the
    best and worst mark since the fill (MFE and MAE extremes) with their times, the fill time,
    the hard deadline (only ever shortened), ``tp_filled`` (how many of the profile's take-profit
    TARGETS are used up: a slice that filled uses up every target merged into it, so this counts
    targets, not slices), whether the one exchange trailing order is placed, and ``state_ver``.

    ``state_ver`` is bumped by every change a review depends on (the stop, the quantity and the
    targets used, the hard deadline, the trailing order) and NOT by a new best or worst mark: a
    review takes minutes, and every check of the merge is made against the marks of its own
    evaluation, so new extremes must not make every review stale (M10-42 is about the trade, not
    the tape)."""

    quantity: Decimal
    stop: Decimal
    best_mark: Decimal
    best_at_ns: int
    worst_mark: Decimal
    worst_at_ns: int
    fill_ns: int
    hard_deadline_ns: int
    tp_filled: int
    exchange_trail_placed: bool
    state_ver: int
    tp_allocation: Annotated[TpAllocation | None, Field(exclude_if=lambda value: value is None)] = (
        None
    )

    def __post_init__(self) -> None:
        """Prices and quantity above zero, times ordered, counts in range."""
        _positive(self.quantity, "the quantity")
        _positive(self.stop, "the stop")
        _positive(self.best_mark, "the best mark")
        _positive(self.worst_mark, "the worst mark")
        fill = _integer(self.fill_ns, 0, "the fill time")
        _integer(self.best_at_ns, fill, "the best-mark time")
        _integer(self.worst_at_ns, fill, "the worst-mark time")
        _integer(self.hard_deadline_ns, fill + 1, "the hard deadline")
        if _integer(self.tp_filled, 0, "the filled take-profits") > MAX_TAKE_PROFITS:
            raise ValueError("at most three take-profit slices fill")
        _flag(self.exchange_trail_placed, "exchange_trail_placed")
        _integer(self.state_ver, 0, "the state version")
        if self.tp_allocation is not None:
            _member(self.tp_allocation, TpAllocation, "the original take-profit allocation")


@dataclass(frozen=True, slots=True, kw_only=True)
class ReviewDirective:
    """A brain review's directive for one trade, as the ReviewV1 validator passes it (PM-8):
    an action (``None`` holds), its M§23 category, the state version it was written for, the
    stop of a TIGHTEN_STOP and the share of a REDUCE.

    There is no horizon field (plan 6.10: ReviewV1 has "no ADD, no widening and no horizon field:
    by schema"), so a review can neither extend nor shorten the time stop. ReviewV1's SET_TRAIL
    has no directive here: the one exchange trailing order is the code's (ADD_TRAIL is CODE_ONLY);
    whether OP17's validator refuses SET_TRAIL or maps it is agreed with the brain lead (open)."""

    action: ManageAction | None
    category: ExitCategory
    state_ver: int
    stop: Decimal | None
    reduce_fraction: Decimal | None

    def __post_init__(self) -> None:
        """The fields the action needs and only those."""
        if self.action is not None:
            _member(self.action, ManageAction, "the review action")
        _member(self.category, ExitCategory, "the review category")
        _integer(self.state_ver, 0, "the review state version")
        wants_stop = self.action is ManageAction.TIGHTEN_STOP
        if (self.stop is not None) != wants_stop:
            raise ValueError("a review stop belongs to TIGHTEN_STOP only")
        if self.stop is not None:
            _positive(self.stop, "the review stop")
        wants_fraction = self.action is ManageAction.REDUCE
        if (self.reduce_fraction is not None) != wants_fraction:
            raise ValueError("a review fraction belongs to REDUCE only")
        if (
            self.reduce_fraction is not None
            and not 0 < _decimal(self.reduce_fraction, "the review fraction") < 1
        ):
            raise ValueError("a review reduces a share in (0, 1)")


# ---------------------------------------------------------------------------------------------
# Decision values
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class TpSlice:
    """One take-profit order: a REDUCE_ONLY_LIMIT price on the tick, a quantity on the step, and
    ``through``: how many of the profile's targets are used up once it fills (its own target and
    every one merged into it; ``after_reduce`` stores it as ``ManageState.tp_filled``)."""

    price: Decimal
    quantity: Decimal
    through: int

    def __post_init__(self) -> None:
        """Price and quantity above zero; ``through`` in 1..3."""
        _positive(self.price, "the take-profit price")
        _positive(self.quantity, "the take-profit quantity")
        if _integer(self.through, 1, "the targets a slice uses up") > MAX_TAKE_PROFITS:
            raise ValueError("a slice uses up at most three targets")


@dataclass(frozen=True, slots=True, kw_only=True)
class PlannedTakeProfit:
    """The original planner's ordered target parts, before any native I/O."""

    target: TpSlice
    prior_through: int
    target_quantities: tuple[Decimal, ...]

    def __post_init__(self) -> None:
        _member(self.target, TpSlice, "the original take-profit slice")
        prior = _integer(self.prior_through, 0, "the preceding completed targets")
        if prior >= self.target.through:
            raise ValueError("an original take-profit slice consumes new targets")
        if (
            type(self.target_quantities) is not tuple
            or len(self.target_quantities) != self.target.through - prior
        ):
            raise ValueError("take-profit parts match its original target interval")
        for quantity in self.target_quantities:
            _not_negative(quantity, "the original take-profit part")
        if sum((Fraction(value) for value in self.target_quantities), Fraction(0)) != Fraction(
            self.target.quantity
        ):
            raise ValueError("original take-profit parts sum to the exact request quantity")


class ManagementFillKind(StrEnum):
    """The original dispatch's role in one complete owned native fill history."""

    ENTRY = "ENTRY"
    TAKE_PROFIT = "TAKE_PROFIT"
    OTHER = "OTHER"


def validate_management_fill_identity(value: object) -> None:
    """Validate the venue's original (order id, trade id) pair."""
    if (
        type(value) is not tuple
        or len(value) != len(("order_id", "trade_id"))
        or any(type(part) is not str or not part for part in value)
    ):
        raise ValueError("the original native fill identity is required")


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagementFill:
    """One actual native fill and, when known, its original TP planner parts.

    Identity and quantity come from the native fill. TP cumulative values come
    from the SAME request's preceding actual fills in that complete history.
    A missing plan is unknown semantic metadata, never an inferred target.
    """

    identity: tuple[str, str]
    kind: ManagementFillKind
    quantity: Decimal
    plan: PlannedTakeProfit | None = None
    prior_filled: Decimal | None = None
    cumulative_filled: Decimal | None = None
    intent_id: str | None = None

    def __post_init__(self) -> None:
        validate_management_fill_identity(self.identity)
        _member(self.kind, ManagementFillKind, "the owned fill dispatch role")
        _positive(self.quantity, "the actual native fill quantity")
        if self.kind is ManagementFillKind.TAKE_PROFIT:
            if self.intent_id is not None and (
                type(self.intent_id) is not str or not self.intent_id
            ):
                raise ValueError("the actual original TP command identity is required")
            if self.prior_filled is None or self.cumulative_filled is None:
                raise ValueError("actual original-request cumulative TP fills required")
            _not_negative(self.prior_filled, "the preceding native TP fill cumulative")
            _positive(self.cumulative_filled, "the native TP fill cumulative")
            if Fraction(self.cumulative_filled) - Fraction(self.prior_filled) != Fraction(
                self.quantity
            ):
                raise ValueError("the native TP cumulative delta must equal this actual fill")
            if self.plan is not None:
                _member(self.plan, PlannedTakeProfit, "the original TP plan")
                if self.cumulative_filled > self.plan.target.quantity:
                    raise ValueError("native TP fills exceed their original request")
        elif any(
            value is not None
            for value in (self.plan, self.prior_filled, self.cumulative_filled, self.intent_id)
        ):
            raise ValueError("TP planner metadata belongs only to an actual TP fill")


@dataclass(frozen=True, slots=True, kw_only=True)
class ManageStep:
    """One action of a decision, with its reason, its M§23 category (if any), its exchange style
    and the fields the action needs: the new stop and the protected quantity of TIGHTEN_STOP
    (the quantity HELD when it is sent: the cover shrinks only after a reduction fills, P5 C-22);
    the quantity of REDUCE and CLOSE; the quantity, the activation price (``None``: active at
    once) and the callback (a fraction, GLOSSARY 0.5) of ADD_TRAIL; nothing for CANCEL_ENTRY."""

    action: ManageAction
    reason: ManageReason
    category: ExitCategory | None
    style: ExitStyle
    stop: Decimal | None
    quantity: Decimal | None
    activate_price: Decimal | None
    callback_rate: Decimal | None

    def __post_init__(self) -> None:
        """The style of the action and the shape of its fields."""
        action = _member(self.action, ManageAction, "the action")
        _member(self.reason, ManageReason, "the reason")
        if self.category is not None:
            _member(self.category, ExitCategory, "the category")
        if self.style is not STYLE_OF[action]:
            raise ValueError(f"{action} is sent as {STYLE_OF[action]}")
        if (self.stop is not None) != (action is ManageAction.TIGHTEN_STOP):
            raise ValueError("a stop belongs to TIGHTEN_STOP only")
        if (self.quantity is None) != (action is ManageAction.CANCEL_ENTRY):
            raise ValueError("every action but CANCEL_ENTRY carries a quantity")
        trail = action is ManageAction.ADD_TRAIL
        if (self.callback_rate is not None) != trail or (
            self.activate_price is not None and not trail
        ):
            raise ValueError("the activation price and the callback belong to ADD_TRAIL")
        for name in ("stop", "quantity", "activate_price", "callback_rate"):
            value = getattr(self, name)
            if value is not None:
                _positive(value, name)


@dataclass(frozen=True, slots=True, kw_only=True)
class ManageDecision:
    """The outcome of one evaluation (an empty ``steps`` is HOLD).

    ``stop_after`` is the fixed stop in force after the decision and is never absent (the stop
    is never removed, also while a close or the trailing order works; with a CLOSE it is the
    tightest admissible stop move, kept as the fallback in case the close is refused);
    ``cover_quantity`` is the quantity it protects once the decision's reductions have filled
    (P5 C-22: the remaining position, 0 after a CLOSE); ``hard_deadline_ns`` the hard deadline in
    force (a dated contract's expiry close included); ``notes`` why rules that applied did not
    act; ``review`` what became of a review; ``review_requested`` the category of a review the
    code asks the brains for (a cluster-cap drift: PORTFOLIO_RISK).
    """

    steps: tuple[ManageStep, ...]
    stop_after: Decimal
    cover_quantity: Decimal
    hard_deadline_ns: int
    notes: tuple[HoldNote, ...]
    review: ReviewOutcome
    review_requested: ExitCategory | None

    def __post_init__(self) -> None:
        """A stop always in force, a cover of zero or more, notes distinct and ordered."""
        for step in self.steps:
            _member(step, ManageStep, "a step")
        _positive(self.stop_after, "the stop in force")
        _not_negative(self.cover_quantity, "the protected quantity")
        _integer(self.hard_deadline_ns, 1, "the hard deadline")
        order = tuple(HoldNote)
        if tuple(sorted(set(self.notes), key=order.index)) != self.notes:
            raise ValueError("notes are distinct and in definition order")
        _member(self.review, ReviewOutcome, "the review outcome")
        if self.review_requested is not None:
            _member(self.review_requested, ExitCategory, "the requested review")

    @property
    def is_hold(self) -> bool:
        """True when the decision changes nothing on the exchange."""
        return not self.steps

    def action_set(self) -> frozenset[ManageAction]:
        """The actions of the decision."""
        return frozenset(step.action for step in self.steps)
