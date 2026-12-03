"""Position management (L0): the rules PM-1 to PM-9 over one open trade, ``decide_manage`` and
``manage_merge``.

Owner document: the Phase 10-11 plan of 2026-10-15 (.cache/p10-design/PLAN.md), task OP15 (PM-1
    to PM-9, property file 3, mutations M10-29 to M10-44) and section 4.2; the Phase 4 plan,
    AMENDMENT 6 (the user, 2026-10-16: the stop is ALWAYS on the exchange and never removed,
    break-even only after +1R, trailing only after +1.5R, a brain review may close an open trade
    only when its plan is INVALIDATED) and AMENDMENT 7 (isolated margin only); readme-answers row
    "Phase 10-11 plan and its defaults" (exchange-side stop always, never widened; break-even at
    1R; trailing after 1.5R plus an exchange-side trailing stop; a time stop fixed at entry; up
    to 3 partial targets; reviews close or tighten only).
Filled in: Phase 11 (AR-P-11), task OP15, the L0 part built early in lane E of the Phase 10-11
    plan (section 6.0). Not bound yet, by the lane's scope: P4's liquidation function (PM-1 reads
    the liquidation price and the P4 buffer as ``LiquidationFacts``; the recompute after funding,
    M10-43, belongs to that binding), the LE2 ParamSpecs (the parameters are plain frozen values)
    and P4 BookMetrics (PM-7 reads the cluster facts as values; property PP-9 needs the P4 limits).

The rules (``R`` is the price distance ``d_stop = |P_e - S_0|`` of the stop fixed at entry; ``s``
is +1 for a long and -1 for a short; ``MFE_R = s (best mark - P_e) / d_stop`` with the best mark
since the fill, the current one included; ``R_now = s (mark - P_e) / d_stop``):

* PM-1 liquidation safety: the stop must lie beyond the liquidation price by at least the P4
  buffer (``s (S - LP) > 0`` and ``s (S - LP) >= buffer``). When it does not, the stop is
  tightened to the nearest tick that does (rounded away from the liquidation price, which is
  toward the entry) if that stop is admissible, else the trade is CLOSED (reduce-only MARKET).
  Management never adds margin and never changes leverage: no action exists for either.
* PM-2 break-even: when ``MFE_R >= be_R`` (or a take-profit slice has filled and ``MFE_R >= 1``,
  AMENDMENT 6), ``S_new = P_e (1 + s (c_rt + 0.1 ATR / P_e))``, on the tick toward the entry. It is
  applied only if it tightens and is admissible; otherwise the old stop stays (never close because
  a tightening is impossible: it would be -2021).
* Admissible stop (every stop move, not only break-even): strictly on the loss side of the mark
  and ``|mark - S| / mark >= g_min = max(0.25 ATR / mark, 3 spread)``.
* PM-3 trailing: from ``MFE_R >= start_r``, at closed bars only, the chandelier ``S_t = max(S_{t-1},
  best - s m ATR)`` (on the tick toward the entry), moved only if the improvement is at least
  ``max(0.25 ATR, 5 ticks)`` and admissible. Plus ONE exchange TRAILING_STOP_MARKET (ADD_TRAIL,
  once): reduce-only on MARK_PRICE, ``activatePrice = P_e + s start_r R`` on the tick AWAY from
  the entry (so it never activates before ``start_r``; none when the mark is already beyond it),
  ``callbackRate = clamp(round1(100 m ATR / mark), 0.1, 10)`` percent, carried as a fraction
  (GLOSSARY 0.5). It never replaces the fixed stop: ``stop_after`` always names it.
* PM-4 time stops: CLOSE at ``min(t_fill + H, the expiry close)`` (the hard deadline, only ever
  shortened, never by a review: ReviewV1 has no horizon field); the soft stop CLOSES at ``t_fill
  + rho H`` if ``MFE_R < mu`` and ``R_now <= 0``; a TradFi trade CLOSES ``pre_close_s`` before a
  session close that precedes NO_TRADING unless weekend holding is allowed for a weekend close.
  Times are the exchange clock's (``ManageFacts.now_ns``), compared exactly.
* PM-5 partial exits: ``tp_ladder``: ``TP_k = P_e + s r_k d_stop`` or a level moved in front of
  it by ``max(1 tick, 0.05 ATR)``, on the tick toward the entry, and at least one tick beyond the
  target before it (the entry for the first: a level the ATR offset pushed back is clamped, never
  refused in the loop); ``q_k = floor_step(phi_k Q)`` with ``Q`` the entry quantity, clipped to
  the remaining quantity; a slice below the minimum quantity or notional merges into the next; a
  remainder below the minimum is closed by the last slice. Each slice says how many targets it
  uses up (``TpSlice.through``), and the ladder after fills starts after the targets used up
  (``ManageState.tp_filled`` counts targets, not slices: a merged target is never placed twice).
* PM-6 funding: ``F = s f_hat N_mark``; within ``[T_f - tau_f, T_f)``: CLOSE if ``F >= phi_hard
  R_usd``, or if ``F >= phi R_usd`` and the hard deadline falls before the funding after ``T_f``.
  ``funding_entry_cost`` (``E_fund``) and ``funding_entry_wait`` are the entry-side helpers.
* PM-7 correlated exposure: BTC SHOCK_DOWN with at least two longs in the cluster moves longs at
  ``R_now >= 1`` to break-even; a cluster-cap drift asks for a PORTFOLIO_RISK review and moves
  positions at ``R_now >= 1`` to break-even. The closing K19 amendment removes automatic
  cluster reduction; a thesis-invalidated validated review remains a legitimate reducing path.
* PM-8 ``manage_merge``: the tighter stop wins; CLOSE beats REDUCE (the larger REDUCE wins; a
  REDUCE that leaves less than the minimum becomes a CLOSE); a review never widens, never moves
  the hard deadline and never adds; only for the state version it was written for. AMENDMENT 6:
  without THESIS_INVALIDATED a review may neither close nor reduce, and may tighten only as far as
  the code's own rules go at the current MFE (no stop move before +1R; at most the break-even
  level before the trailing start; at most the tighter of it and the chandelier from it), so a
  review can never turn an ordinary dip inside the stop into a close.
* PM-9 invalidation: a DATA predicate TRUE CLOSES (reduce-only MARKET, PLAN_INVALIDATED); a
  SAMPLE or ESTIMATE one may only tighten: to break-even when ``R_now >= 1``, else nothing; UNKNOWN
  takes no action and is noted.

Decisions taken here (each only tightens or is neutral, and is recorded in the hand-off):
``P`` of ``0.1 ATR / P`` is the entry price (so the break-even offset is exactly ``0.1 ATR``) and
``P`` of ``g_min`` and of the callback is the mark; rounding "toward the entry" moves a level that
lies off the tick onto the neighbouring tick on the entry's side (a level exactly at the entry goes
to the loss side); ``R_usd`` of PM-6 is the R of the REMAINING quantity, so the funding test is
``s f_hat N >= phi R_usd`` for the quantity actually held; a review REDUCE that floors below the
minimum quantity is raised to it (a reduction is never silently dropped, PP-8); the trailing
activation is rounded AWAY from the entry (AMENDMENT 6: never before ``start_r``); the bar-close
entry wait covers ``[T_f - 300 s, T_f + 5 s)``, the settlement seconds included.

How a decision is executed (the contract for OP16): every TIGHTEN_STOP and ADD_TRAIL carries the
quantity HELD when it is sent, and ``cover_quantity`` says what the protection covers once the
decision's reductions have filled (``after_reduce`` then resizes it, P5 C-22), so a refused or
partial reduction never leaves part of the position unprotected. A CLOSE is sent first; the
tightest admissible stop move of the same evaluation (a PM-1 restore included) follows it as the
fallback in case the close is refused (reduce-only acceptance in NO_TRADING is UNVERIFIED, so no
exit plan depends on it) and is dropped once the position is flat; ``stop_after`` names it.

The P4 intent of a step (PLN-5: this module is OP15's ``TradeIntent`` home): ``management_intent``
translates one step through the real ``TradeIntent`` validator. ``rebased_exit`` re-bases a
decided REDUCE or CLOSE that was never sent on the state in force (PP-8: it is re-prepared, never
silently dropped; PP-4: a REDUCE that would leave less than the minimum quantity becomes a CLOSE).
``trader.positions.manager`` (OP16) calls them; it builds no intent itself.

Fail closed: a malformed input raises ``ValueError`` or ``TypeError`` at its boundary.
Exact rationals throughout, no float, no I/O, no clock read.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import (
    ROUND_DOWN,
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    Inexact,
    InvalidOperation,
    Overflow,
    localcontext,
)
from fractions import Fraction
from typing import Final

from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, PositionDirection
from trader_domain.manage_vocab import (
    BREAK_EVEN_MIN_R,
    INTENT_ACTION_OF,
    REASON_CATEGORY,
    STYLE_OF,
    ContinuousFundingFacts,
    EvidenceKind,
    ExitCategory,
    ExitProfile,
    HoldNote,
    ManageAction,
    ManageDecision,
    ManageFacts,
    ManageFilters,
    ManagementFill,
    ManagementFillKind,
    ManagementIntentState,
    ManageReason,
    ManageState,
    ManageStep,
    PlannedTakeProfit,
    ReviewDirective,
    ReviewOutcome,
    TakeProfitKind,
    TpAllocation,
    TpKind,
    TpSlice,
    TpTarget,
    TrailSpec,
    Truth,
)
from trader_domain.risk_intent import (
    NO_TARGET,
    IntentAction,
    OrderKind,
    ProtectionSpec,
    TradeIntent,
    WorkingType,
)
from trader_domain.risk_money import adverse_hourly_rate

# ---------------------------------------------------------------------------------------------
# The rules designer's constants (OP15)
# ---------------------------------------------------------------------------------------------

BREAK_EVEN_ATR_SHARE: Final = Fraction(1, 10)
"""PM-2: ``0.1 x ATR14_tf / P`` above the round-trip cost."""
GAP_ATR_SHARE: Final = Fraction(1, 4)
"""PM-2: ``g_min = max(0.25 x ATR14_tf / P, 3 x spread)``."""
GAP_SPREAD_MULTIPLE: Final = 3
TRAIL_STEP_ATR_SHARE: Final = Fraction(1, 4)
"""PM-3: the trail moves only by at least ``max(0.25 ATR, 5 ticks)``."""
TRAIL_STEP_TICKS: Final = 5
LEVEL_ATR_SHARE: Final = Fraction(1, 20)
"""PM-5: a level target sits in front of the level by ``max(1 tick, 0.05 ATR)`` (NIS-M05)."""
CALLBACK_MIN_TENTHS: Final = 1
CALLBACK_MAX_TENTHS: Final = 100
"""PM-3: ``callbackRate`` in [0.1, 10] percent, in tenths of a percent."""
TENTHS_PER_UNIT: Final = 1000
"""A callback of ``x`` as a fraction is ``1000 x`` tenths of a percent."""
FUNDING_WAIT_MIN_RATE: Final = Fraction(1, 10_000)
"""PM-6: a bar-close entry on the paying side with ``|f| >= 1 bps`` ..."""
FUNDING_WAIT_WINDOW_S: Final = 300
"""... from 300 s before ``T_f`` ..."""
FUNDING_WAIT_AFTER_S: Final = 5
"""... waits until ``T_f + 5 s``."""
MIN_CLUSTER_LONGS: Final = 2
"""PM-7: BTC SHOCK_DOWN acts with at least two longs in one cluster."""

_SIGNS: Final = {PositionDirection.LONG: 1, PositionDirection.SHORT: -1}
_EXACT: Final = Context(
    prec=400,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow, Inexact],
)
"""The context of exact conversions of tick and step multiples (traps ``Inexact``)."""
_REASON_ORDER: Final = tuple(ManageReason)
_ZERO: Final = Fraction(0)
_ONE_R: Final = Fraction(BREAK_EVEN_MIN_R)
"""P4 AMENDMENT 6: +1R, the floor of every break-even move."""


# ---------------------------------------------------------------------------------------------
# Exact arithmetic
# ---------------------------------------------------------------------------------------------


def side_sign(side: PositionDirection) -> int:
    """+1 for a long, -1 for a short.

    Raises:
        ValueError: ``side`` is FLAT or not a direction.
    """
    if side not in _SIGNS:
        raise ValueError("a side is LONG or SHORT")
    return _SIGNS[side]


def _exact(value: Fraction) -> Decimal:
    """The Decimal of a rational whose denominator divides a power of ten (else ``Inexact``)."""
    return _EXACT.divide(Decimal(value.numerator), Decimal(value.denominator))


def toward_entry(level: Fraction, entry: Fraction, tick: Fraction, sign: int) -> Fraction:
    """``level`` on the tick grid, moved toward ``entry`` (PP-3); a level exactly at an entry
    that lies off the grid goes to the loss side (down for a long, up for a short)."""
    count = level / tick
    if count.denominator == 1:
        return level
    if level > entry or (level == entry and sign > 0):
        return math.floor(count) * tick
    return math.ceil(count) * tick


def floor_step(quantity: Fraction, step: Fraction) -> Fraction:
    """``quantity`` cut DOWN to a whole number of steps."""
    return math.floor(quantity / step) * step


def ceil_step(quantity: Fraction, step: Fraction) -> Fraction:
    """``quantity`` raised UP to a whole number of steps."""
    return math.ceil(quantity / step) * step


def _on_step(quantity: Decimal, step: Decimal, what: str) -> Fraction:
    exact = Fraction(quantity)
    if (exact / Fraction(step)).denominator != 1:
        raise ValueError(f"{what} is a whole number of steps")
    return exact


# ---------------------------------------------------------------------------------------------
# R, notional and the admissible stop
# ---------------------------------------------------------------------------------------------


def risk_distance(profile: ExitProfile) -> Fraction:
    """``d_stop = |P_e - S_0|``, the price distance of one R (above zero by the profile)."""
    return abs(Fraction(profile.entry_price) - Fraction(profile.stop))


def r_multiple(profile: ExitProfile, price: Decimal) -> Fraction:
    """``s (price - P_e) / d_stop``: where ``price`` lies in R from the entry."""
    sign = side_sign(profile.side)
    return sign * (Fraction(price) - Fraction(profile.entry_price)) / risk_distance(profile)


def better_mark(side: PositionDirection, first: Decimal, second: Decimal) -> Decimal:
    """The mark more in the trade's favour (the higher for a long, the lower for a short)."""
    return max(first, second) if side_sign(side) > 0 else min(first, second)


def notional_usd(filters: ManageFilters, quantity: Fraction, price: Fraction) -> Fraction:
    """The USD notional: ``q P`` for a linear contract, ``n CS`` for an inverse one."""
    if filters.contract_size is None:
        return quantity * price
    return quantity * Fraction(filters.contract_size)


def risk_usd(profile: ExitProfile, filters: ManageFilters, quantity: Fraction) -> Fraction:
    """R in USD of ``quantity``: ``q d_stop`` (linear), ``n CS d_stop / min(P_e, S_0)``
    (inverse, as GR-1 of P4 AMENDMENT 8)."""
    distance = risk_distance(profile)
    if filters.contract_size is None:
        return quantity * distance
    nearer = min(Fraction(profile.entry_price), Fraction(profile.stop))
    return quantity * Fraction(filters.contract_size) * distance / nearer


def _below_minimum(filters: ManageFilters, quantity: Fraction, price: Fraction) -> bool:
    return quantity < Fraction(filters.min_qty) or notional_usd(
        filters, quantity, price
    ) < Fraction(filters.min_notional)


def mark_gap_floor(facts: ManageFacts) -> Fraction | None:
    """``g_min = max(0.25 ATR / mark, 3 spread)`` as a fraction of the mark (PM-2)."""
    if facts.atr is None:
        return None
    mark = Fraction(facts.mark)
    return max(
        GAP_ATR_SHARE * Fraction(facts.atr) / mark, GAP_SPREAD_MULTIPLE * Fraction(facts.spread)
    )


def stop_admissible(
    side: PositionDirection, stop: Fraction, mark: Fraction, floor: Fraction
) -> bool:
    """True when ``stop`` lies strictly on the loss side of ``mark`` and at least ``floor`` (a
    fraction of the mark) away from it: a stop the exchange accepts and that is not a close."""
    gap = side_sign(side) * (mark - stop)
    return gap > 0 and gap / mark >= floor


def stop_beyond_liquidation(
    side: PositionDirection, stop: Decimal, price: Decimal, buffer: Decimal
) -> bool:
    """PM-1: the stop lies beyond the liquidation ``price`` by at least ``buffer`` (and strictly
    beyond it): ``s (S - LP) > 0`` and ``s (S - LP) >= buffer``."""
    gap = side_sign(side) * (Fraction(stop) - Fraction(price))
    return gap > 0 and gap >= Fraction(buffer)


def liquidation_restore_level(
    side: PositionDirection, price: Decimal, buffer: Decimal, tick: Decimal
) -> Fraction | None:
    """The stop nearest to the liquidation price that meets PM-1: the first tick at least
    ``buffer`` beyond ``price`` and strictly beyond it; ``None`` when no positive price does."""
    sign = side_sign(side)
    step = Fraction(tick)
    target = Fraction(price) + sign * Fraction(buffer)
    if sign > 0:
        level = math.ceil(target / step) * step
        return level + step if level <= Fraction(price) else level
    level = math.floor(target / step) * step
    if level >= Fraction(price):
        level -= step
    return level if level > 0 else None


# ---------------------------------------------------------------------------------------------
# Levels: break-even, chandelier, the exchange trailing order, take-profits
# ---------------------------------------------------------------------------------------------


def break_even_level(
    profile: ExitProfile, *, cost_rt: Decimal, atr: Decimal, tick: Decimal
) -> Fraction:
    """PM-2: ``P_e (1 + s (c_rt + 0.1 ATR / P_e))`` on the tick toward the entry."""
    sign = side_sign(profile.side)
    entry = Fraction(profile.entry_price)
    raw = entry * (1 + sign * (Fraction(cost_rt) + BREAK_EVEN_ATR_SHARE * Fraction(atr) / entry))
    return toward_entry(raw, entry, Fraction(tick), sign)


def trail_level(profile: ExitProfile, *, best: Decimal, atr: Decimal, tick: Decimal) -> Fraction:
    """PM-3: the chandelier ``best - s m ATR`` on the tick toward the entry."""
    sign = side_sign(profile.side)
    raw = Fraction(best) - sign * Fraction(profile.trail.atr_multiple) * Fraction(atr)
    return toward_entry(raw, Fraction(profile.entry_price), Fraction(tick), sign)


def trail_min_step(atr: Decimal, tick: Decimal) -> Fraction:
    """PM-3: ``max(0.25 ATR, 5 ticks)``, the smallest move of the chandelier."""
    return max(TRAIL_STEP_ATR_SHARE * Fraction(atr), TRAIL_STEP_TICKS * Fraction(tick))


def trailing_callback(trail: TrailSpec, *, atr: Decimal, mark: Decimal) -> Decimal:
    """PM-3: ``clamp(round1(100 m ATR / mark), 0.1, 10)`` percent (half to even), as a
    fraction."""
    tenths = round(TENTHS_PER_UNIT * Fraction(trail.atr_multiple) * Fraction(atr) / Fraction(mark))
    clamped = min(max(tenths, CALLBACK_MIN_TENTHS), CALLBACK_MAX_TENTHS)
    return _exact(Fraction(clamped, TENTHS_PER_UNIT))


def trail_activation_level(profile: ExitProfile, *, tick: Decimal) -> Fraction:
    """PM-3: ``activatePrice = P_e + s start_r d_stop`` on the tick AWAY from the entry (up for a
    long, down for a short), so the exchange trail never activates before ``start_r`` R (P4
    AMENDMENT 6); zero or below for a short means the start can never be reached: no exchange
    trail is placed."""
    sign = side_sign(profile.side)
    raw = Fraction(profile.entry_price) + sign * Fraction(profile.trail.start_r) * risk_distance(
        profile
    )
    count = raw / Fraction(tick)
    return (math.ceil(count) if sign > 0 else math.floor(count)) * Fraction(tick)


def tp_price(
    profile: ExitProfile, target: TpTarget, *, atr: Decimal | None, tick: Decimal
) -> Fraction:
    """PM-5: the target's price on the tick toward the entry."""
    sign = side_sign(profile.side)
    entry = Fraction(profile.entry_price)
    step = Fraction(tick)
    if target.kind is TpKind.R_MULTIPLE:
        raw = entry + sign * Fraction(target.value) * risk_distance(profile)
    else:
        if atr is None:
            raise ValueError("an initial LEVEL take-profit price needs the actual ATR")
        raw = Fraction(target.value) - sign * max(step, LEVEL_ATR_SHARE * Fraction(atr))
    return toward_entry(raw, entry, step, sign)


def tp_prices(profile: ExitProfile, *, atr: Decimal | None, tick: Decimal) -> tuple[Fraction, ...]:
    """PM-5: every target's price (``tp_price``), each at least one tick beyond the one before
    (the entry for the first). ``ExitProfile`` orders the anchors at entry; only the level offset
    ``max(1 tick, 0.05 ATR)`` and the rounding can bring two prices together later, and then the
    later target is clamped one tick further instead of raising inside the management loop."""
    sign = side_sign(profile.side)
    step = Fraction(tick)
    floor = Fraction(profile.entry_price)
    prices: list[Fraction] = []
    for target in profile.take_profits:
        price = tp_price(profile, target, atr=atr, tick=tick)
        if sign * (price - floor) <= 0:
            count = floor / step
            price = (math.floor(count) + 1 if sign > 0 else math.ceil(count) - 1) * step
        prices.append(price)
        floor = price
    return tuple(prices)


def _tp_parts(parts: Sequence[Fraction], quantity: Fraction) -> tuple[Fraction, ...]:
    """The captured planner parts consumed by one native cumulative quantity."""
    left = quantity
    result: list[Fraction] = []
    for part in parts:
        used = min(part, left)
        result.append(used)
        left -= used
    if left:
        raise ValueError("a native TP quantity exceeds its original planned parts")
    return tuple(result)


def tp_price_vector(
    profile: ExitProfile, *, atr: Decimal | None, tick: Decimal
) -> tuple[Decimal, ...]:
    """The exact original PM-5 planner prices, before any targets are merged."""
    return tuple(_exact(price) for price in tp_prices(profile, atr=atr, tick=tick))


def _tp_plans(
    filters: ManageFilters,
    *,
    prices: tuple[Fraction, ...],
    quantities: tuple[Fraction, ...],
    held: Fraction,
    filled: int,
    completed: tuple[bool, ...] | None = None,
) -> tuple[PlannedTakeProfit, ...]:
    """The single PM-5 clipping/carry/minimum/dust loop, with original parts."""
    slices: list[PlannedTakeProfit] = []
    pending: list[Fraction] = []
    prior, total = filled, _ZERO
    for index in range(filled, len(prices)):
        price = prices[index]
        pending.append(quantities[index])
        if completed is not None and completed[index]:
            # Preserve interval/zero parts while carrying only to an unfinished
            # target's original price. A completed price is never rearmed.
            continue
        size = min(sum(pending, _ZERO), held - total)
        parts = _tp_parts(pending, size)
        if size <= 0:
            pending = [_ZERO for _ in pending]
            continue
        if _below_minimum(filters, size, price):
            pending = list(parts)
            continue
        slices.append(
            PlannedTakeProfit(
                target=TpSlice(price=_exact(price), quantity=_exact(size), through=index + 1),
                prior_through=prior,
                target_quantities=tuple(_exact(part) for part in parts),
            )
        )
        total += size
        prior, pending = index + 1, []
    remainder = held - total
    if (
        slices
        and remainder > 0
        and _below_minimum(filters, remainder, Fraction(slices[-1].target.price))
    ):
        last = slices[-1]
        slices[-1] = replace(
            last,
            target=replace(
                last.target, quantity=_exact(Fraction(last.target.quantity) + remainder)
            ),
            target_quantities=(
                *last.target_quantities[:-1],
                _exact(Fraction(last.target_quantities[-1]) + remainder),
            ),
        )
    return tuple(slices)


def _tp_allocation(
    profile: ExitProfile, filters: ManageFilters, allocation: TpAllocation
) -> TpAllocation:
    if type(allocation) is not TpAllocation:
        raise TypeError("the actual original TP allocation is required")
    if len(allocation.prices) != len(profile.take_profits):
        raise ValueError("TP allocation belongs to the complete original target vector")
    floor = Fraction(profile.entry_price)
    sign = side_sign(profile.side)
    for price in allocation.prices:
        actual = _on_step(price, filters.tick, "the original TP price")
        if sign * (actual - floor) <= 0:
            raise ValueError("original TP prices remain ordered beyond entry")
        floor = actual
    for values in (
        allocation.quantities,
        allocation.committed_quantities,
        allocation.filled_quantities,
    ):
        for quantity in values:
            _on_step(quantity, filters.step, "the original TP budget")
    return allocation


def initial_tp_allocation(
    profile: ExitProfile,
    filters: ManageFilters,
    *,
    prices: tuple[Decimal, ...],
    kind: TakeProfitKind,
    committed_quantities: tuple[Decimal, ...],
    filled_quantities: tuple[Decimal, ...],
) -> TpAllocation:
    """Build from explicit original planner prices and actual budget/fill facts.

    In particular, neither committed nor filled zero is supplied by this API.
    The source must prove it from its complete original publication.
    """
    whole = _on_step(profile.quantity, filters.step, "the first-fill quantity")
    step = Fraction(filters.step)
    return _tp_allocation(
        profile,
        filters,
        TpAllocation(
            prices=prices,
            quantities=tuple(
                _exact(floor_step(Fraction(target.fraction) * whole, step))
                for target in profile.take_profits
            ),
            committed_quantities=committed_quantities,
            filled_quantities=filled_quantities,
            completed_targets=tuple(False for _ in prices),
            kind=kind,
        ),
    )


def reallocate_take_profits(
    profile: ExitProfile,
    allocation: TpAllocation,
    *,
    entry_delta: Decimal,
    completed_through: int,
    step: Decimal,
) -> TpAllocation:
    """Assign only new OWN entry quantity to targets not already completed."""
    if type(entry_delta) is not Decimal or not entry_delta.is_finite() or entry_delta < 0:
        raise ValueError("actual nonnegative OWN entry delta required")
    if type(step) is not Decimal or not step.is_finite() or step <= 0:
        raise ValueError("actual positive quantity step required")
    delta = _on_step(entry_delta, step, "the OWN entry delta")
    count = len(profile.take_profits)
    if (
        type(allocation) is not TpAllocation
        or len(allocation.prices) != count
        or type(completed_through) is not int
        or not 0 <= completed_through <= count
    ):
        raise ValueError("original allocation and actual completed-target prefix required")
    if not all(allocation.completed_targets[:completed_through]):
        raise ValueError("the completed prefix differs from the original full-order proofs")
    unfinished = tuple(index for index in range(count) if not allocation.completed_targets[index])
    if not delta or not unfinished:
        return allocation
    weights = tuple(Fraction(target.fraction) for target in profile.take_profits)
    remaining_weight = sum((weights[index] for index in unfinished), _ZERO)
    if remaining_weight <= 0:
        raise ValueError("unfinished original targets have positive relative shares")
    quantities = list(allocation.quantities)
    assigned = _ZERO
    for index in unfinished:
        part = (
            delta - assigned
            if index == unfinished[-1]
            else floor_step(delta * weights[index] / remaining_weight, Fraction(step))
        )
        quantities[index] = _exact(Fraction(quantities[index]) + part)
        assigned += part
    return replace(allocation, quantities=tuple(quantities))


def tp_ladder(
    profile: ExitProfile,
    filters: ManageFilters,
    *,
    atr: Decimal | None,
    quantity: Decimal,
    filled: int,
    allocation: TpAllocation | None = None,
) -> tuple[TpSlice, ...]:
    """PM-5: the take-profit slices still to place for ``quantity`` (the remaining position)
    once ``filled`` TARGETS are used up (``ManageState.tp_filled``): on the tick and the step,
    together at most ``quantity``, none below the minimums, no remainder below them (PP-4), each
    with the count of targets it uses up (``through``).

    Raises:
        ValueError: a nonpositive quantity, a quantity off the step, a nonempty ladder above
            the entry quantity, or ``filled`` out of range (the order of the targets is the
            profile's, checked at entry).
    """
    step = Fraction(filters.step)
    held = _on_step(quantity, filters.step, "the remaining quantity")
    whole = _on_step(profile.quantity, filters.step, "the entry quantity")
    if held <= 0 or (allocation is None and profile.take_profits and held > whole):
        raise ValueError("the remaining quantity lies in (0, the entry quantity]")
    count: object = filled
    if not isinstance(count, int) or not 0 <= filled <= len(profile.take_profits):
        raise ValueError("filled counts the targets used up")
    if allocation is None:
        prices = tp_prices(profile, atr=atr, tick=filters.tick)
        quantities = tuple(
            floor_step(Fraction(target.fraction) * whole, step) for target in profile.take_profits
        )
    else:
        allocation = _tp_allocation(profile, filters, allocation)
        prices = tuple(Fraction(price) for price in allocation.prices)
        quantities = tuple(
            Fraction(assigned) - Fraction(used)
            for assigned, used in zip(
                allocation.quantities, allocation.filled_quantities, strict=True
            )
        )
    return tuple(
        plan.target
        for plan in _tp_plans(
            filters,
            prices=prices,
            quantities=quantities,
            held=held,
            filled=filled,
            completed=None if allocation is None else allocation.completed_targets,
        )
    )


def planned_tp_ladder(
    profile: ExitProfile,
    filters: ManageFilters,
    *,
    quantity: Decimal,
    filled: int,
    allocation: TpAllocation,
) -> tuple[TpAllocation, tuple[PlannedTakeProfit, ...]]:
    """Plan only the uncovered target budget, retaining actual working quantities.

    A last-slice dust adjustment is explicit in the returned allocation and must
    be committed with its reservations before any request can be dispatched.
    """
    allocation = _tp_allocation(profile, filters, allocation)
    held = _on_step(quantity, filters.step, "the actual remaining quantity")
    if held <= 0 or type(filled) is not int or not 0 <= filled <= len(profile.take_profits):
        raise ValueError("actual positive remaining quantity and completed prefix required")
    outstanding = sum(
        (
            Fraction(committed) - Fraction(used)
            for committed, used in zip(
                allocation.committed_quantities, allocation.filled_quantities, strict=True
            )
        ),
        _ZERO,
    )
    available = max(_ZERO, held - outstanding)
    if not available or filled == len(profile.take_profits):
        return allocation, ()
    quantities = tuple(
        _ZERO if completed else Fraction(assigned) - Fraction(committed)
        for assigned, committed, completed in zip(
            allocation.quantities,
            allocation.committed_quantities,
            allocation.completed_targets,
            strict=True,
        )
    )
    plans = _tp_plans(
        filters,
        prices=tuple(Fraction(price) for price in allocation.prices),
        quantities=quantities,
        held=available,
        filled=filled,
        completed=allocation.completed_targets,
    )
    required = list(allocation.committed_quantities)
    for plan in plans:
        for index, part in enumerate(plan.target_quantities, start=plan.prior_through):
            required[index] = _exact(Fraction(required[index]) + Fraction(part))
    assigned = tuple(
        max(original, needed)
        for original, needed in zip(allocation.quantities, required, strict=True)
    )
    return (
        allocation
        if assigned == allocation.quantities
        else replace(allocation, quantities=assigned),
        plans,
    )


def reserve_take_profits(
    allocation: TpAllocation, plans: tuple[PlannedTakeProfit, ...]
) -> TpAllocation:
    """Reserve actual new Pending requests in their SAME Core FULL, once."""
    committed = list(allocation.committed_quantities)
    for plan in plans:
        if plan.target.through > len(committed):
            raise ValueError("planned TP interval exceeds the original target vector")
        for index, part in enumerate(plan.target_quantities, start=plan.prior_through):
            committed[index] = _exact(Fraction(committed[index]) + Fraction(part))
    result = replace(allocation, committed_quantities=tuple(committed))
    return allocation if result == allocation else result


def _tp_fill_parts(plan: PlannedTakeProfit, quantity: Decimal) -> tuple[Fraction, ...]:
    if type(quantity) is not Decimal or not quantity.is_finite() or quantity < 0:
        raise ValueError("actual nonnegative cumulative native TP quantity required")
    return _tp_parts(tuple(Fraction(part) for part in plan.target_quantities), Fraction(quantity))


def consume_take_profit(
    allocation: TpAllocation,
    plan: PlannedTakeProfit,
    *,
    prior_filled: Decimal,
    cumulative_filled: Decimal,
) -> TpAllocation:
    """Debit actual native cumulative deltas against the original captured parts.

    Both cumulative values come from this request's original fill history; the
    aggregate target vector is never used to guess this request's prior fills.
    Completion/through is deliberately not produced by this function.
    """
    if cumulative_filled < prior_filled or plan.target.through > len(allocation.prices):
        raise ValueError("original native TP cumulative fills regressed or changed target")
    before, after = _tp_fill_parts(plan, prior_filled), _tp_fill_parts(plan, cumulative_filled)
    filled = list(allocation.filled_quantities)
    for index, (old, new) in enumerate(zip(before, after, strict=True), start=plan.prior_through):
        filled[index] = _exact(Fraction(filled[index]) + new - old)
    result = replace(allocation, filled_quantities=tuple(filled))
    return allocation if result == allocation else result


def release_take_profit(
    allocation: TpAllocation, plan: PlannedTakeProfit, *, cumulative_filled: Decimal
) -> TpAllocation:
    """Release only the actual terminal unfilled portion; not an unknown/ACK fate."""
    used = _tp_fill_parts(plan, cumulative_filled)
    committed = list(allocation.committed_quantities)
    for index, (part, filled) in enumerate(
        zip(plan.target_quantities, used, strict=True), start=plan.prior_through
    ):
        committed[index] = _exact(Fraction(committed[index]) - Fraction(part) + filled)
    result = replace(allocation, committed_quantities=tuple(committed))
    return allocation if result == allocation else result


def completed_take_profit_through(
    allocation: TpAllocation, plan: PlannedTakeProfit, *, cumulative_filled: Decimal
) -> tuple[TpAllocation, int]:
    """Record completed targets only with this original full-order/parts proof."""
    _tp_fill_parts(plan, cumulative_filled)
    completed = list(allocation.completed_targets)
    if cumulative_filled == plan.target.quantity:
        for index in range(plan.prior_through, plan.target.through):
            if allocation.filled_quantities[index] == allocation.quantities[index]:
                completed[index] = True
    result = (
        allocation
        if tuple(completed) == allocation.completed_targets
        else replace(allocation, completed_targets=tuple(completed))
    )
    through = next(
        (index for index, done in enumerate(result.completed_targets) if not done), len(completed)
    )
    return result, through


def observe_take_profit_fills(
    profile: ExitProfile,
    state: ManageState,
    filters: ManageFilters,
    fills: tuple[ManagementFill, ...],
    *,
    after: tuple[str, str] | None,
) -> tuple[ManageState, tuple[str, str] | None]:
    """Fold the actual ordered native suffix without rebasing prices or policy.

    ``after`` is the original durable allocation cursor. Legacy absence is
    UNKNOWN, even when a current history happens to be empty. A TP without its
    original planner binding stops only this semantic fold; the manager still
    records the publication's independent actual position quantity.
    """
    if state.tp_allocation is None or after is None:
        return state, after
    if type(fills) is not tuple or any(type(fill) is not ManagementFill for fill in fills):
        raise TypeError("the complete original ordered owned fill tuple is required")
    identities = tuple(fill.identity for fill in fills)
    if len(set(identities)) != len(identities) or after not in identities:
        raise ValueError("the original allocation fill cursor is absent from native history")
    allocation, through, cursor = state.tp_allocation, state.tp_filled, after
    for fill in fills[identities.index(after) + 1 :]:
        if fill.kind is ManagementFillKind.ENTRY:
            allocation = reallocate_take_profits(
                profile,
                allocation,
                entry_delta=fill.quantity,
                completed_through=through,
                step=filters.step,
            )
        elif fill.kind is ManagementFillKind.TAKE_PROFIT:
            if fill.plan is None:
                break
            # The closed constructor requires both actual cumulative facts.
            if fill.prior_filled is None or fill.cumulative_filled is None:
                raise ValueError("the actual original TP cumulative facts are missing")
            allocation = consume_take_profit(
                allocation,
                fill.plan,
                prior_filled=fill.prior_filled,
                cumulative_filled=fill.cumulative_filled,
            )
            allocation, completed = completed_take_profit_through(
                allocation, fill.plan, cumulative_filled=fill.cumulative_filled
            )
            through = max(through, completed)
        cursor = fill.identity
    if allocation == state.tp_allocation and through == state.tp_filled:
        return state, cursor
    return (
        replace(
            state,
            tp_allocation=allocation,
            tp_filled=through,
            state_ver=state.state_ver
            + int(
                through != state.tp_filled
                or allocation.completed_targets != state.tp_allocation.completed_targets
            ),
        ),
        cursor,
    )


# ---------------------------------------------------------------------------------------------
# Time, session and funding
# ---------------------------------------------------------------------------------------------


def hard_deadline(profile: ExitProfile, state: ManageState) -> int:
    """PM-4: the state's hard deadline, or the expiry close of a dated contract when earlier."""
    expiry = profile.time_stop.expiry_close_ns
    return state.hard_deadline_ns if expiry is None else min(state.hard_deadline_ns, expiry)


def time_stop_due(
    profile: ExitProfile, state: ManageState, *, now_ns: int, mfe_r: Fraction, r_now: Fraction
) -> bool:
    """PM-4: the hard deadline is reached, or the soft one with ``MFE_R < mu`` and ``R_now <= 0``
    (both on the exchange clock, exactly: ``now >= t_fill + rho H``)."""
    if now_ns >= hard_deadline(profile, state):
        return True
    spec = profile.time_stop
    soft = state.fill_ns + Fraction(spec.soft_fraction) * spec.hard_hold_ns
    return now_ns >= soft and mfe_r < Fraction(spec.soft_mfe_r) and r_now <= 0


def session_close_due(profile: ExitProfile, facts: ManageFacts) -> bool:
    """PM-4, TradFi: ``pre_close_s`` before a session close that precedes NO_TRADING, unless the
    close starts a weekend and weekend holding is allowed."""
    policy = profile.session
    if policy is None or facts.session_close_ns is None:
        return False
    if facts.session_close_weekend and policy.weekend_hold:
        return False
    return facts.now_ns >= facts.session_close_ns - policy.pre_close_s * NS_PER_S


def funding_payment(side: PositionDirection, rate: Decimal, notional: Fraction) -> Fraction:
    """PM-6: ``F = s f_hat N`` (positive: the position pays)."""
    return side_sign(side) * Fraction(rate) * notional


def continuous_funding_close_due(
    profile: ExitProfile, state: ManageState, facts: ManageFacts, filters: ManageFilters
) -> Truth:
    """KR 4.5 / P10 amendment 4: signed cumulative net cost plus the next adverse hourly cost.

    Complete normalized current-publication facts are required. Missing costs,
    the hourly publication, its caps or times are UNKNOWN, never an observed
    zero. The next-hour adverse rate is risk_money's ``adverse_hourly_rate``
    (its clamp, its rate-alone rule for a missing prediction and its
    ``-max_rate`` lower bound for a missing instrument minimum). The hard
    fraction alone applies; the discrete pre-funding window and short-hold
    rule do not.
    """
    funding = facts.funding
    if not isinstance(funding, ContinuousFundingFacts):
        return Truth.UNKNOWN
    paid, unrealised = funding.paid_since_entry_usd, funding.unrealised_usd
    hourly, caps = funding.hourly, funding.caps
    published, next_publication = funding.published_ns, funding.next_publication_ns
    if (
        paid is None
        or unrealised is None
        or hourly is None
        or caps is None
        or published is None
        or next_publication is None
    ):
        return Truth.UNKNOWN
    if not published <= facts.now_ns < next_publication:
        return Truth.UNKNOWN
    adverse_next = Fraction(adverse_hourly_rate(profile.side, hourly, caps))
    held = Fraction(state.quantity)
    notional = notional_usd(filters, held, Fraction(facts.mark))
    total = Fraction(paid) + Fraction(unrealised) + adverse_next * notional
    budget = risk_usd(profile, filters, held)
    return Truth.TRUE if total >= Fraction(profile.funding.hard_fraction) * budget else Truth.FALSE


def funding_close_due(
    profile: ExitProfile, state: ManageState, facts: ManageFacts, filters: ManageFilters
) -> bool:
    """PM-6: inside ``[T_f - tau_f, T_f)``, ``F >= phi_hard R_usd``, or ``F >= phi R_usd`` with the
    hard deadline before the funding after ``T_f``."""
    funding = facts.funding
    if isinstance(funding, ContinuousFundingFacts):
        return continuous_funding_close_due(profile, state, facts, filters) is Truth.TRUE
    if funding is None:
        return False
    policy = profile.funding
    if (
        not funding.funding_time_ns - policy.lead_s * NS_PER_S
        <= facts.now_ns
        < funding.funding_time_ns
    ):
        return False
    held = Fraction(state.quantity)
    pay = funding_payment(
        profile.side, funding.rate, notional_usd(filters, held, Fraction(facts.mark))
    )
    budget = risk_usd(profile, filters, held)
    if pay >= Fraction(policy.hard_fraction) * budget:
        return True
    planned_exit = hard_deadline(profile, state)
    return (
        pay >= Fraction(policy.close_fraction) * budget and planned_exit < funding.following_time_ns
    )


def funding_entry_cost(
    side: PositionDirection,
    *,
    rate: Decimal,
    notional: Decimal,
    funding_times_ns: Sequence[int],
    start_ns: int,
    hold_ns: int,
) -> Fraction:
    """PM-6: ``E_fund``, the sum of ``max(0, s f_hat N)`` over the funding times in ``(t, t + H]``
    (an ESTIMATE that enters C_rt, G8)."""
    each = max(_ZERO, funding_payment(side, rate, Fraction(notional)))
    count = sum(1 for moment in funding_times_ns if start_ns < moment <= start_ns + hold_ns)
    return count * each


def funding_entry_wait(
    side: PositionDirection, *, bar_plan: bool, rate: Decimal, now_ns: int, funding_time_ns: int
) -> int | None:
    """PM-6: the time a bar-close plan on the paying side with ``|f| >= 1 bps`` waits until
    (``T_f + 5 s``) when ``now`` lies in ``[T_f - 300 s, T_f + 5 s)`` (the settlement seconds
    after ``T_f`` included: they are what the wait avoids); ``None`` when it does not wait (FAST
    plans never do)."""
    pays = side_sign(side) * Fraction(rate) > 0
    lead = funding_time_ns - now_ns
    near = -FUNDING_WAIT_AFTER_S * NS_PER_S < lead <= FUNDING_WAIT_WINDOW_S * NS_PER_S
    if bar_plan and pays and abs(Fraction(rate)) >= FUNDING_WAIT_MIN_RATE and near:
        return funding_time_ns + FUNDING_WAIT_AFTER_S * NS_PER_S
    return None


# ---------------------------------------------------------------------------------------------
# State transitions (each but ``observe_mark`` bumps ``state_ver``: see ``ManageState``)
# ---------------------------------------------------------------------------------------------


def start_state(profile: ExitProfile, *, fill_ns: int) -> ManageState:
    """The state at the fill: the entry quantity, the entry stop, the hard deadline ``t + H``."""
    return ManageState(
        quantity=profile.quantity,
        stop=profile.stop,
        best_mark=profile.entry_price,
        best_at_ns=fill_ns,
        worst_mark=profile.entry_price,
        worst_at_ns=fill_ns,
        fill_ns=fill_ns,
        hard_deadline_ns=fill_ns + profile.time_stop.hard_hold_ns,
        tp_filled=0,
        exchange_trail_placed=False,
        state_ver=0,
    )


def observe_mark(
    state: ManageState, profile: ExitProfile, *, mark: Decimal, at_ns: int
) -> ManageState:
    """The state with ``mark`` folded into the MFE and MAE extremes (unchanged if neither moves);
    ``state_ver`` stays: a new extreme does not make a pending review stale.

    Raises:
        ValueError: ``at_ns`` lies before the fill.
    """
    if at_ns < state.fill_ns:
        raise ValueError("a mark before the fill")
    sign = side_sign(profile.side)
    better = sign * (mark - state.best_mark) > 0
    worse = sign * (mark - state.worst_mark) < 0
    if not better and not worse:
        return state
    return replace(
        state,
        best_mark=mark if better else state.best_mark,
        best_at_ns=at_ns if better else state.best_at_ns,
        worst_mark=mark if worse else state.worst_mark,
        worst_at_ns=at_ns if worse else state.worst_at_ns,
    )


def tighten_state_stop(state: ManageState, profile: ExitProfile, stop: Decimal) -> ManageState:
    """The state with a strictly tighter stop (PP-2: protective moves only tighten).

    Raises:
        ValueError: ``stop`` is not tighter than the stop in force.
    """
    if side_sign(profile.side) * (stop - state.stop) <= 0:
        raise ValueError("a stop only tightens")
    return replace(state, stop=stop, state_ver=state.state_ver + 1)


def after_reduce(
    state: ManageState, *, quantity: Decimal, take_profit: TpSlice | None
) -> ManageState:
    """The state after ``quantity`` was reduced; ``take_profit`` is the ladder slice that filled
    (its targets are used up: ``tp_filled`` becomes its ``through``), ``None`` for any other
    reduction. The protected quantity follows the remaining position (P5 C-22).

    Raises:
        ValueError: ``quantity`` is not in (0, the quantity held) (a full exit ends the trade), or
            the slice does not use up a target that was still open.
    """
    if not Decimal(0) < quantity < state.quantity:
        raise ValueError("a reduction lies in (0, the quantity held)")
    used = state.tp_filled
    if take_profit is not None:
        if take_profit.through <= used:
            raise ValueError("a filled slice uses up a target that was still open")
        used = take_profit.through
    return replace(
        state,
        quantity=state.quantity - quantity,
        tp_filled=used,
        state_ver=state.state_ver + 1,
    )


def shorten_hold(state: ManageState, *, deadline_ns: int) -> ManageState:
    """The state with an earlier hard deadline (PM-4: time stops can only be shortened).

    Raises:
        ValueError: ``deadline_ns`` is not earlier than the one in force.
    """
    if deadline_ns >= state.hard_deadline_ns:
        raise ValueError("a time stop is only shortened")
    return replace(state, hard_deadline_ns=deadline_ns, state_ver=state.state_ver + 1)


def trail_placed(state: ManageState) -> ManageState:
    """The state once the exchange trailing order is acknowledged."""
    return replace(state, exchange_trail_placed=True, state_ver=state.state_ver + 1)


# ---------------------------------------------------------------------------------------------
# The evaluator
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Context:
    """One evaluation's inputs and the derived numbers every rule reads."""

    profile: ExitProfile
    state: ManageState
    facts: ManageFacts
    filters: ManageFilters
    sign: int
    best: Decimal
    mfe_r: Fraction
    r_now: Fraction
    gap_floor: Fraction | None


def _context(
    profile: ExitProfile, state: ManageState, facts: ManageFacts, filters: ManageFilters
) -> _Context:
    if facts.now_ns < state.fill_ns:
        raise ValueError("an evaluation before the fill")
    best = better_mark(profile.side, state.best_mark, facts.mark)
    return _Context(
        profile=profile,
        state=state,
        facts=facts,
        filters=filters,
        sign=side_sign(profile.side),
        best=best,
        mfe_r=r_multiple(profile, best),
        r_now=r_multiple(profile, facts.mark),
        gap_floor=mark_gap_floor(facts),
    )


def _admissible(ctx: _Context, stop: Fraction) -> bool:
    return ctx.gap_floor is not None and stop_admissible(
        ctx.profile.side, stop, Fraction(ctx.facts.mark), ctx.gap_floor
    )


def _stop_step(
    ctx: _Context, reason: ManageReason, stop: Fraction, category: ExitCategory | None
) -> ManageStep:
    return ManageStep(
        action=ManageAction.TIGHTEN_STOP,
        reason=reason,
        category=category,
        style=STYLE_OF[ManageAction.TIGHTEN_STOP],
        stop=_exact(stop),
        quantity=ctx.state.quantity,
        activate_price=None,
        callback_rate=None,
    )


def _exit_step(
    action: ManageAction,
    reason: ManageReason,
    category: ExitCategory | None,
    quantity: Decimal | None,
) -> ManageStep:
    return ManageStep(
        action=action,
        reason=reason,
        category=category,
        style=STYLE_OF[action],
        stop=None,
        quantity=quantity,
        activate_price=None,
        callback_rate=None,
    )


def _full_exit(ctx: _Context, reason: ManageReason, category: ExitCategory | None) -> ManageStep:
    return _exit_step(ManageAction.CLOSE, reason, category, ctx.state.quantity)


def _partial_exit(
    ctx: _Context,
    reason: ManageReason,
    share: Decimal,
    category: ExitCategory | None,
) -> ManageStep:
    """A review REDUCE of ``share`` of the quantity held, rounded DOWN to the step and raised
    to the smallest placeable quantity; a CLOSE when it would leave less than the minimum."""
    step = Fraction(ctx.filters.step)
    held = Fraction(ctx.state.quantity)
    smallest = ceil_step(max(Fraction(ctx.filters.min_qty), step), step)
    rounded = floor_step(Fraction(share) * held, step)
    size = max(rounded, smallest)
    if size >= held or _below_minimum(ctx.filters, held - size, Fraction(ctx.facts.mark)):
        return _full_exit(ctx, reason, category)
    return _exit_step(ManageAction.REDUCE, reason, category, _exact(size))


def _break_even_candidate(
    ctx: _Context, reason: ManageReason, steps: list[ManageStep], notes: set[HoldNote]
) -> None:
    if ctx.facts.atr is None:
        notes.add(HoldNote.ATR_UNKNOWN)
        return
    level = break_even_level(
        ctx.profile, cost_rt=ctx.facts.cost_rt, atr=ctx.facts.atr, tick=ctx.filters.tick
    )
    if ctx.sign * (level - Fraction(ctx.state.stop)) <= 0:
        return
    if _admissible(ctx, level):
        steps.append(_stop_step(ctx, reason, level, REASON_CATEGORY.get(reason)))
    else:
        notes.add(HoldNote.BREAK_EVEN_GAP)


def _liquidation_rule(ctx: _Context, steps: list[ManageStep], notes: set[HoldNote]) -> None:
    """PM-1."""
    facts = ctx.facts.liquidation
    reason = ManageReason.LIQUIDATION_BUFFER
    if facts is None:
        notes.add(HoldNote.LIQUIDATION_UNKNOWN)
        return
    side = ctx.profile.side
    if stop_beyond_liquidation(side, ctx.state.stop, facts.price, facts.buffer):
        return
    if ctx.gap_floor is None:
        notes.add(HoldNote.ATR_UNKNOWN)
        return
    level = liquidation_restore_level(side, facts.price, facts.buffer, ctx.filters.tick)
    if (
        level is not None
        and ctx.sign * (level - Fraction(ctx.state.stop)) > 0
        and _admissible(ctx, level)
    ):
        steps.append(_stop_step(ctx, reason, level, REASON_CATEGORY[reason]))
    else:
        steps.append(_full_exit(ctx, reason, REASON_CATEGORY[reason]))


def _invalidation_rule(ctx: _Context, steps: list[ManageStep], notes: set[HoldNote]) -> None:
    """PM-9."""
    readings = ctx.facts.invalidation
    if any(reading.truth is Truth.UNKNOWN for reading in readings):
        notes.add(HoldNote.INVALIDATION_UNKNOWN)
    true = [reading for reading in readings if reading.truth is Truth.TRUE]
    if any(reading.evidence is EvidenceKind.DATA for reading in true):
        reason = ManageReason.PLAN_INVALIDATED
        steps.append(_full_exit(ctx, reason, REASON_CATEGORY[reason]))
    elif true:
        if ctx.r_now >= _ONE_R:
            _break_even_candidate(ctx, ManageReason.INVALIDATION_TIGHTEN, steps, notes)
        else:
            notes.add(HoldNote.INVALIDATION_NO_TIGHTEN)


def _time_rules(ctx: _Context, steps: list[ManageStep]) -> None:
    """PM-4 and PM-6 (the closes that depend on the clock)."""
    profile, state, facts = ctx.profile, ctx.state, ctx.facts
    if time_stop_due(profile, state, now_ns=facts.now_ns, mfe_r=ctx.mfe_r, r_now=ctx.r_now):
        reason = ManageReason.TIME_STOP_HIT
        steps.append(_full_exit(ctx, reason, REASON_CATEGORY[reason]))
    if session_close_due(profile, facts):
        reason = ManageReason.TRADFI_SESSION_CLOSE
        steps.append(_full_exit(ctx, reason, REASON_CATEGORY[reason]))
    if funding_close_due(profile, state, facts, ctx.filters):
        reason = ManageReason.FUNDING_AVOIDANCE
        steps.append(_full_exit(ctx, reason, REASON_CATEGORY[reason]))


def _cluster_rules(
    ctx: _Context, steps: list[ManageStep], notes: set[HoldNote]
) -> ExitCategory | None:
    """PM-7."""
    facts = ctx.facts
    at_one_r = ctx.r_now >= _ONE_R
    long = ctx.profile.side is PositionDirection.LONG
    if ctx.profile.btc_shock_be and long and at_one_r:
        if facts.btc_shock_down is None:
            notes.add(HoldNote.BTC_SHOCK_UNKNOWN)
        if facts.cluster_longs is None:
            notes.add(HoldNote.CLUSTER_UNKNOWN)
    if (
        ctx.profile.btc_shock_be
        and facts.btc_shock_down is True
        and long
        and facts.cluster_longs is not None
        and facts.cluster_longs >= MIN_CLUSTER_LONGS
        and at_one_r
    ):
        _break_even_candidate(ctx, ManageReason.BTC_SHOCK_TIGHTEN, steps, notes)
    requested = None
    if facts.cluster_cap_drift is None:
        notes.add(HoldNote.CLUSTER_UNKNOWN)
    if facts.cluster_cap_drift is True:
        requested = ExitCategory.PORTFOLIO_RISK
        if at_one_r:
            _break_even_candidate(ctx, ManageReason.CLUSTER_DRIFT_TIGHTEN, steps, notes)
    return requested


def _protection_rules(ctx: _Context, steps: list[ManageStep], notes: set[HoldNote]) -> None:
    """PM-2 and PM-3."""
    profile, state, facts = ctx.profile, ctx.state, ctx.facts
    early_target = state.tp_filled >= 1 and ctx.mfe_r >= _ONE_R
    if ctx.mfe_r >= Fraction(profile.break_even.trigger_r) or early_target:
        _break_even_candidate(ctx, ManageReason.BREAK_EVEN, steps, notes)
    if facts.atr is None:
        if ctx.mfe_r >= Fraction(profile.trail.start_r) or (
            profile.trail.exchange_trail and not state.exchange_trail_placed
        ):
            notes.add(HoldNote.ATR_UNKNOWN)
        return
    if ctx.mfe_r >= Fraction(profile.trail.start_r):
        if not facts.bar_closed:
            notes.add(HoldNote.TRAIL_WAITS_FOR_BAR)
        else:
            level = trail_level(profile, best=ctx.best, atr=facts.atr, tick=ctx.filters.tick)
            gain = ctx.sign * (level - Fraction(state.stop))
            if gain > 0 and gain < trail_min_step(facts.atr, ctx.filters.tick):
                notes.add(HoldNote.TRAIL_STEP_TOO_SMALL)
            elif gain > 0 and _admissible(ctx, level):
                steps.append(_stop_step(ctx, ManageReason.TRAIL_STEP, level, None))
            elif gain > 0:
                notes.add(HoldNote.TRAIL_GAP)
    if not profile.trail.exchange_trail or state.exchange_trail_placed:
        return
    activation = trail_activation_level(profile, tick=ctx.filters.tick)
    if activation <= 0:
        return
    reached = ctx.sign * (Fraction(facts.mark) - activation) >= 0
    steps.append(
        ManageStep(
            action=ManageAction.ADD_TRAIL,
            reason=ManageReason.TRAIL_ADDED,
            category=None,
            style=STYLE_OF[ManageAction.ADD_TRAIL],
            stop=None,
            quantity=state.quantity,
            activate_price=None if reached else _exact(activation),
            callback_rate=trailing_callback(profile.trail, atr=facts.atr, mark=facts.mark),
        )
    )


def _precedence(step: ManageStep) -> int:
    return _REASON_ORDER.index(step.reason)


def _amount(value: Decimal | None) -> Decimal:
    """A step's stop or quantity, present by the step's shape check."""
    if value is None:
        raise ValueError("a step lacks the value its action needs")
    return value


def _assemble(
    ctx: _Context,
    candidates: Sequence[ManageStep],
    *,
    notes: set[HoldNote],
    review: ReviewOutcome,
    requested: ExitCategory | None,
    deadline_ns: int,
) -> ManageDecision:
    """PM-8: the tightest stop move (the stop in force is never removed or loosened), then:
    CLOSE beats everything (sent first, with the cancel of a working entry; the stop move stays as
    the fallback until the position is flat); otherwise the largest reduction and the one trailing
    order. Stop and trail carry the quantity held; the cover shrinks after the fill."""
    state = ctx.state
    ordered_notes = tuple(note for note in HoldNote if note in notes)
    stops = [step for step in candidates if step.action is ManageAction.TIGHTEN_STOP]
    tightest = None
    stop_after = state.stop
    if stops:
        tightest = max(stops, key=lambda step: (ctx.sign * _amount(step.stop), -_precedence(step)))
        stop_after = _amount(tightest.stop)
    closes = [step for step in candidates if step.action is ManageAction.CLOSE]
    if closes:
        winner = min(closes, key=_precedence)
        steps = [replace(winner, quantity=state.quantity)]
        if ctx.facts.entry_working:
            steps.append(
                _exit_step(ManageAction.CANCEL_ENTRY, winner.reason, winner.category, None)
            )
        if tightest is not None:
            steps.append(tightest)
        return ManageDecision(
            steps=tuple(steps),
            stop_after=stop_after,
            cover_quantity=Decimal(0),
            hard_deadline_ns=deadline_ns,
            notes=ordered_notes,
            review=review,
            review_requested=requested,
        )
    reduces = [step for step in candidates if step.action is ManageAction.REDUCE]
    trails = [step for step in candidates if step.action is ManageAction.ADD_TRAIL]
    cover = state.quantity
    chosen: list[ManageStep] = []
    if tightest is not None:
        chosen.append(tightest)
    if reduces:
        reduction = max(reduces, key=lambda step: (_amount(step.quantity), -_precedence(step)))
        cover = state.quantity - _amount(reduction.quantity)
        chosen.append(reduction)
    if trails:
        chosen.append(trails[0])
    return ManageDecision(
        steps=tuple(chosen),
        stop_after=stop_after,
        cover_quantity=cover,
        hard_deadline_ns=deadline_ns,
        notes=ordered_notes,
        review=review,
        review_requested=requested,
    )


def decide_manage(
    profile: ExitProfile, state: ManageState, facts: ManageFacts, filters: ManageFilters
) -> ManageDecision:
    """The code's decision for one open trade at one evaluation (PM-1 to PM-7 and PM-9, merged
    by the PM-8 rules); HOLD is a decision without steps.

    Raises:
        ValueError: an evaluation before the fill, or a malformed level (see the helpers).
    """
    ctx = _context(profile, state, facts, filters)
    candidates: list[ManageStep] = []
    notes: set[HoldNote] = set()
    _liquidation_rule(ctx, candidates, notes)
    _invalidation_rule(ctx, candidates, notes)
    _time_rules(ctx, candidates)
    if (
        isinstance(facts.funding, ContinuousFundingFacts)
        and continuous_funding_close_due(profile, state, facts, filters) is Truth.UNKNOWN
    ):
        notes.add(HoldNote.FUNDING_UNKNOWN)
    requested = _cluster_rules(ctx, candidates, notes)
    _protection_rules(ctx, candidates, notes)
    return _assemble(
        ctx,
        candidates,
        notes=notes,
        review=ReviewOutcome.NONE,
        requested=requested,
        deadline_ns=hard_deadline(profile, state),
    )


_CODE_ONLY: Final = frozenset({ManageAction.ADD_TRAIL, ManageAction.CANCEL_ENTRY})
_EXITS: Final = frozenset({ManageAction.CLOSE, ManageAction.REDUCE})


def rule_stop_ceiling(
    profile: ExitProfile, *, mfe_r: Fraction, best: Decimal, facts: ManageFacts, tick: Decimal
) -> Fraction | None:
    """P4 AMENDMENT 6 for a review without THESIS_INVALIDATED: the tightest stop the code's own
    rules reach at this MFE. ``None`` before +1R (no stop move at all: an ordinary dip inside the
    stop never closes the trade); the break-even level before the trailing start; from it, the
    tighter of the break-even level and the chandelier of the best mark."""
    if mfe_r < _ONE_R:
        return None
    if facts.atr is None:
        return None
    level = break_even_level(profile, cost_rt=facts.cost_rt, atr=facts.atr, tick=tick)
    if mfe_r < Fraction(profile.trail.start_r):
        return level
    chandelier = trail_level(profile, best=best, atr=facts.atr, tick=tick)
    return max(level, chandelier) if side_sign(profile.side) > 0 else min(level, chandelier)


def _review_tightening(
    ctx: _Context, review: ReviewDirective, stop: Decimal
) -> ManageStep | ReviewOutcome:
    """A review's stop on the tick toward the entry, if it tightens, stays within the code's own
    rules unless the thesis is invalidated (AMENDMENT 6), and is admissible."""
    entry = Fraction(ctx.profile.entry_price)
    level = toward_entry(Fraction(stop), entry, Fraction(ctx.filters.tick), ctx.sign)
    if ctx.sign * (level - Fraction(ctx.state.stop)) <= 0:
        return ReviewOutcome.NOT_TIGHTER
    if ctx.gap_floor is None:
        return ReviewOutcome.FACTS_UNKNOWN
    if review.category is not ExitCategory.THESIS_INVALIDATED:
        ceiling = rule_stop_ceiling(
            ctx.profile, mfe_r=ctx.mfe_r, best=ctx.best, facts=ctx.facts, tick=ctx.filters.tick
        )
        if ceiling is None:
            return ReviewOutcome.BEFORE_ONE_R
        if ctx.sign * (level - ceiling) > 0:
            return ReviewOutcome.TIGHTER_THAN_RULES
    if not _admissible(ctx, level):
        return ReviewOutcome.STOP_GAP
    return _stop_step(ctx, ManageReason.REVIEW_TIGHTEN, level, review.category)


def _review_step(ctx: _Context, review: ReviewDirective) -> ManageStep | ReviewOutcome | None:
    """The review's own candidate, or why it is refused (``None``: a review that only holds)."""
    action = review.action
    outcome: ManageStep | ReviewOutcome | None = None
    if action in _CODE_ONLY:
        outcome = ReviewOutcome.CODE_ONLY
    elif action in _EXITS and review.category is not ExitCategory.THESIS_INVALIDATED:
        outcome = ReviewOutcome.NOT_INVALIDATED
    elif action is ManageAction.CLOSE:
        outcome = _full_exit(ctx, ManageReason.REVIEW_INVALIDATED, review.category)
    elif action is ManageAction.REDUCE and review.reduce_fraction is not None:
        outcome = _partial_exit(
            ctx,
            ManageReason.REVIEW_INVALIDATED,
            review.reduce_fraction,
            review.category,
        )
    elif action is ManageAction.TIGHTEN_STOP and review.stop is not None:
        outcome = _review_tightening(ctx, review, review.stop)
    return outcome


def manage_merge(
    code: ManageDecision,
    review: ReviewDirective | None,
    *,
    profile: ExitProfile,
    state: ManageState,
    facts: ManageFacts,
    filters: ManageFilters,
) -> ManageDecision:
    """PM-8: ``code`` (``decide_manage`` of the same inputs) merged with a brain review.

    The review is refused whole, as a value in ``ManageDecision.review``, when it was written for
    another state version, when the code already closes, when it asks for a code-only action,
    when it closes or reduces without THESIS_INVALIDATED (P4 AMENDMENT 6), or when its stop does
    not tighten, goes further than the code's own rules at this MFE without THESIS_INVALIDATED
    (``rule_stop_ceiling``) or is not admissible. Otherwise its step joins the code's and the
    tighter wins; CLOSE beats REDUCE. The hard deadline is the code's: a review has no horizon.
    """
    if review is None:
        return code
    if review.state_ver != state.state_ver:
        return replace(code, review=ReviewOutcome.STALE)
    if ManageAction.CLOSE in code.action_set():
        return replace(code, review=ReviewOutcome.SUPERSEDED)
    ctx = _context(profile, state, facts, filters)
    own = _review_step(ctx, review)
    if isinstance(own, ReviewOutcome):
        return replace(code, review=own)
    candidates = [step for step in code.steps if step.action is not ManageAction.CANCEL_ENTRY]
    if own is not None:
        candidates.append(own)
    return _assemble(
        ctx,
        candidates,
        notes=set(code.notes),
        review=ReviewOutcome.APPLIED,
        requested=code.review_requested,
        deadline_ns=code.hard_deadline_ns,
    )


def _reduce_fraction(quantity: Decimal, held: Decimal) -> Decimal:
    with localcontext(Context(prec=DECIMAL_MAX_DIGITS, rounding=ROUND_DOWN)):
        return quantity / held


def management_intent(  # noqa: PLR0913 -- The single intent factory also accepts the original TP order kind.
    entry: TradeIntent,
    *,
    trade_ref: str,
    entry_client_id: str | None,
    state: ManageState | ManagementIntentState,
    step: ManageStep | PlannedTakeProfit,
    trigger_ref: str,
    now_ns: int,
    take_profit_kind: TakeProfitKind | None = None,
) -> TradeIntent:
    """Translate OP15's bounded action set through the real TradeIntent validator.

    PLN-5 (.cache/p10-design/PLAN.md OP0): a TradeIntent is built only in its exact homes, and
    this module is OP15's; the OP16 runtime (trader.positions.manager) calls this and builds none
    itself. ``entry`` is the original validated entry intent, ``trade_ref`` and
    ``entry_client_id`` the actual trade identity bound after the first fill.
    """
    protection: ProtectionSpec | None = None
    fraction: Decimal | None = None
    target: str | None
    order_kind: OrderKind | None
    order_price: str | None
    tif: str | None
    if isinstance(step, PlannedTakeProfit):
        if type(take_profit_kind) is not TakeProfitKind or step.target.quantity > state.quantity:
            raise ValueError("an actual TP plan, frozen kind and held quantity are required")
        action = (
            IntentAction.CLOSE if step.target.quantity == state.quantity else IntentAction.REDUCE
        )
        target = NO_TARGET
        leg = state.state_ver * len(ManageAction) + step.target.through - 1
        limit = take_profit_kind is TakeProfitKind.REDUCE_ONLY_LIMIT
        order_kind = OrderKind.LIMIT if limit else OrderKind.MARKET
        order_price = decimal_text(step.target.price) if limit else None
        tif = "GTC" if limit else None
        if action is IntentAction.REDUCE:
            fraction = _reduce_fraction(step.target.quantity, state.quantity)
    else:
        if take_profit_kind is not None:
            raise ValueError("a TP kind belongs only to the original TP planner branch")
        action = INTENT_ACTION_OF[step.action]
        target = entry_client_id if action is IntentAction.CANCEL_ENTRY else NO_TARGET
        if target is None:
            raise ValueError("a cancel needs the actual owned entry client id")
        leg = state.state_ver * len(ManageAction) + tuple(ManageAction).index(step.action)
        order_kind = (
            OrderKind.MARKET if action in {IntentAction.CLOSE, IntentAction.REDUCE} else None
        )
        order_price, tif = None, None
        if action is IntentAction.MOVE_PROTECTION:
            protection = ProtectionSpec.model_validate(
                {
                    "stop": {
                        "trigger_price": decimal_text(
                            step.stop if step.stop is not None else state.stop
                        ),
                        "working_type": WorkingType.MARK_PRICE.value,
                    },
                    "take_profits": [],
                    "trailing": {
                        "activation_price": decimal_text(step.activate_price)
                        if step.activate_price is not None
                        else None,
                        "callback_rate": decimal_text(step.callback_rate),
                    }
                    if step.callback_rate is not None
                    else None,
                }
            )
        if action is IntentAction.REDUCE:
            if step.quantity is None:
                raise ValueError("a reduction needs its OP15 quantity")
            fraction = _reduce_fraction(step.quantity, state.quantity)
    return TradeIntent.model_validate(
        entry.model_dump(mode="json")
        | {
            "action": action,
            "trade_ref": trade_ref,
            "target_ref": target,
            "trigger_ref": trigger_ref,
            # Both stop tightening and the additional trail map to MOVE_PROTECTION.
            # Their existing IntentKey legs must remain distinct in this version.
            "leg": leg,
            "order_kind": order_kind,
            "entry_price": order_price,
            "time_in_force": tif,
            "sizing": None,
            "reduce_fraction": decimal_text(fraction) if fraction is not None else None,
            "leverage_request": None,
            "margin_type_pref": None,
            "protection": protection,
            "invalidation_price": None,
            "timeframe": entry.timeframe if protection is not None else None,
            "authority_ref": None,
            "authority_kind": None,
            "authority_valid_until_utc_ns": None,
            "authority_scope": None,
            # This reducing operation is not another conditional FIRE. The
            # unchanged original entry retains all seven OP2 facts; only its
            # lineage/adaptation attribution carries into this management intent.
            # Its own operation horizon is supplied by the management owner.
            "plan_id": None,
            "budget_class": None,
            "authority_size_factor": None,
            "not_after_utc_ns": None,
            "fire_ref_price": None,
            "created_utc_ns": now_ns,
        }
    )


def rebased_exit(step: ManageStep, state: ManageState, filters: ManageFilters) -> ManageStep:
    """A decided REDUCE or CLOSE re-based on the quantity ``state`` holds now (PP-8: an exit that
    was never sent while the state version moved is re-prepared, never silently dropped).

    A CLOSE covers the whole remaining quantity. A REDUCE keeps its decided quantity while it is
    a strict part of the remaining quantity that leaves at least ``filters.min_qty`` held. A
    REDUCE that reaches the whole remaining position (what a reduce-only order of the decided
    size does at the venue; a REDUCE intent is a strict part of the position), or that would
    leave less than the minimum quantity (dust, PP-4 and M10-33: the min_qty half of the
    minimum-remainder rule of ``_partial_exit``), is a CLOSE of the whole remaining position. It
    never adds and never exceeds the quantity held; the reason and the category stay the
    decision's. Only the min_notional half of that rule needs the mark of an evaluation; it is
    left to the next one.

    Raises:
        ValueError: ``step`` is not a REDUCE or a CLOSE.
    """
    closes = step.action is ManageAction.CLOSE
    if step.action is ManageAction.REDUCE:
        left = Fraction(state.quantity) - Fraction(_amount(step.quantity))
        closes = left <= 0 or left < Fraction(filters.min_qty)
    if closes:
        close = ManageAction.CLOSE
        return replace(step, action=close, style=STYLE_OF[close], quantity=state.quantity)
    if step.action is not ManageAction.REDUCE:
        raise ValueError("only a decided REDUCE or CLOSE is re-based")
    return replace(step)
