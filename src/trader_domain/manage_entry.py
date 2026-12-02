"""The exit profile FIXED AT ENTRY, built from the brain's decision and the actual first fill (L0).

Owner document: the Phase 10-11 plan of 2026-10-15 (.cache/p10-design/PLAN.md): task OP15
    ("ExitProfile per trade, fixed at entry": the stop, the TP ladder of at most 3 with fractions
    summing to at most 1, the trailing and break-even rules, the hard and soft time stops, the
    funding and cluster policies), PM-4 (time stops, quarterlies closed by their expiry, TradFi
    sessions) and PM-5 (partial exits), and the OP16 key table (the ``manage.*`` values, bound in
    ``trader_domain.manage_params``).
Filled in: Phase 11 (AR-P-11), tasks OP15/OP16.

What is fixed here:

* The profile's entry price, quantity and side are the ACTUAL first fill's, never the decision's
  planned entry price: R is ``|P_fill - S_0|`` with the decision's stop ``S_0``.
* Take-profits are ``TpKind.LEVEL`` targets at the decision's own prices. Reading of
  ``manage_vocab.ExitProfile``/``TpTarget``: a LEVEL target's ``value`` is an absolute price
  (``ExitProfile._reach`` measures it from the entry on the profit side), an R_MULTIPLE target's
  ``value`` is a multiple of ``d_stop`` from the entry. The decision states absolute prices, so
  LEVEL keeps them exactly; an R multiple would have to be derived by an inexact division from
  the fill and would move the decision's target with every slippage. The quantity of each slice
  and the level offset of PM-5 stay with ``manage_eval.tp_ladder``/``tp_price``.
* ``fraction_pct`` becomes the share ``fraction_pct / 100`` of the entry quantity.
* The hard time stop ``H`` is the decision's ``horizon.max_hold_min``; a dated contract's
  ``expiry_close_ns`` and the TradFi session policy are the caller's facts about the instrument.
* The break-even, trailing, time-stop, funding and session values come only through the checked
  ``manage_params`` builders. The closing K19 amendment removes the automatic-reduction
  switch and path; cluster drift remains a review and protective-tightening observation.

Refusals are explicit values (``EntryRefusal``), never a repair: a decision that is not an entry,
a side that is not LONG or SHORT or does not match the decision, a missing price, a stop on the
wrong side of the fill or through it, more than three take-profits, fractions summing above one, a
take-profit on the wrong side of the fill or out of order, a hold that is not above zero. A value of
the wrong type raises ``TypeError``; a malformed number ``ValueError``. No I/O, no clock, no float.
"""

from collections.abc import Sequence
from decimal import Decimal
from enum import StrEnum
from itertools import pairwise
from typing import Final

from trader_domain.brain_outputs import (
    PERCENT,
    DecisionAction,
    DecisionV1,
    DecisionV2,
    price_value,
)
from trader_domain.clock import NS_PER_S
from trader_domain.exchange_models import PositionDirection
from trader_domain.learn_adapt import ParamValue
from trader_domain.manage_params import (
    KEY_BTC_SHOCK_BE,
    KEY_TRADFI_WEEKEND_HOLD,
    MANAGE_FIXED_FLAGS,
    break_even_spec,
    funding_policy,
    session_policy,
    time_stop_spec,
    trail_spec,
)
from trader_domain.manage_vocab import (
    ExitProfile,
    TpKind,
    TpTarget,
)
from trader_domain.risk_intent import MAX_TAKE_PROFITS

NS_PER_MIN: Final = 60 * NS_PER_S

_SIDE_OF: Final = {
    DecisionAction.ENTER_LONG: PositionDirection.LONG,
    DecisionAction.ENTER_SHORT: PositionDirection.SHORT,
}


class EntryRefusal(StrEnum):
    """Why no exit profile is built at entry (checked in this order; the first one wins)."""

    NOT_AN_ENTRY = "NOT_AN_ENTRY"
    """The decision is NO_TRADE: it carries no plan."""
    SIDE_NOT_TRADING = "SIDE_NOT_TRADING"
    """The fill side is not LONG or SHORT."""
    SIDE_MISMATCH = "SIDE_MISMATCH"
    """The fill side is not the decision's (ENTER_LONG is LONG, ENTER_SHORT is SHORT)."""
    PRICE_MISSING = "PRICE_MISSING"
    """The stop or a take-profit has no price."""
    STOP_WRONG_SIDE = "STOP_WRONG_SIDE"
    """The stop is at the fill or beyond it on the profit side (the fill went through it)."""
    TOO_MANY_TAKE_PROFITS = "TOO_MANY_TAKE_PROFITS"
    """More than three take-profits."""
    FRACTIONS_ABOVE_ONE = "FRACTIONS_ABOVE_ONE"
    """The take-profit fractions sum above one (100 percent)."""
    TP_WRONG_SIDE = "TP_WRONG_SIDE"
    """A take-profit at the fill or on its loss side."""
    TP_NOT_ORDERED = "TP_NOT_ORDERED"
    """A take-profit not further from the fill than the one before."""
    HOLD_NOT_POSITIVE = "HOLD_NOT_POSITIVE"
    """The decision's longest hold is not above zero."""


def _fill_number(value: object, what: str) -> Decimal:
    if not isinstance(value, Decimal):
        raise TypeError(f"{what} is a Decimal")
    if not value.is_finite() or value <= 0:
        raise ValueError(f"{what} is a finite Decimal above zero")
    return value


def _check_inputs(
    decision: object,
    fill_side: object,
    expiry_close_ns: object,
    tradfi_session: object,
    exchange_trail: object,
    tradfi_weekend_hold: object,
    btc_shock_be: object,
) -> None:
    if not isinstance(decision, DecisionV1 | DecisionV2):
        raise TypeError("the decision is a DecisionV1 or DecisionV2")
    if not isinstance(fill_side, PositionDirection):
        raise TypeError("the fill side is a PositionDirection")
    if expiry_close_ns is not None and (
        not isinstance(expiry_close_ns, int) or isinstance(expiry_close_ns, bool)
    ):
        raise TypeError("the expiry close is an int of nanoseconds or None")
    if not isinstance(tradfi_session, bool) or not isinstance(exchange_trail, bool):
        raise TypeError("tradfi_session and exchange_trail are bools")
    if not isinstance(tradfi_weekend_hold, bool) or not isinstance(btc_shock_be, bool):
        raise TypeError("tradfi_weekend_hold and btc_shock_be are bools")


def _ladder_refusal(
    sign: int, fill: Decimal, stop: Decimal, targets: Sequence[Decimal | None], pct_sum: int
) -> EntryRefusal | None:
    """The first refusal of the stop and the ladder against the actual fill, or None."""
    if sign * (fill - stop) <= 0:
        return EntryRefusal.STOP_WRONG_SIDE
    if len(targets) > MAX_TAKE_PROFITS:
        return EntryRefusal.TOO_MANY_TAKE_PROFITS
    if pct_sum > PERCENT:
        return EntryRefusal.FRACTIONS_ABOVE_ONE
    reaches = [sign * (target - fill) for target in targets if target is not None]
    if any(reach <= 0 for reach in reaches):
        return EntryRefusal.TP_WRONG_SIDE
    if any(first >= second for first, second in pairwise(reaches)):
        return EntryRefusal.TP_NOT_ORDERED
    return None


def _side_refusal(
    decision: DecisionV1 | DecisionV2, fill_side: PositionDirection
) -> EntryRefusal | None:
    """NO_TRADE, a side that is not LONG or SHORT, or not the decision's side; or None."""
    side = _SIDE_OF.get(decision.action)
    if side is None:
        return EntryRefusal.NOT_AN_ENTRY
    if fill_side not in {PositionDirection.LONG, PositionDirection.SHORT}:
        return EntryRefusal.SIDE_NOT_TRADING
    if fill_side is not side:
        return EntryRefusal.SIDE_MISMATCH
    return None


def _decision_refusal(
    decision: DecisionV1 | DecisionV2, fill_side: PositionDirection, fill: Decimal
) -> EntryRefusal | None:
    """The first refusal of the decision against the actual fill, or None."""
    side_refusal = _side_refusal(decision, fill_side)
    if side_refusal is not None:
        return side_refusal
    side = _SIDE_OF[decision.action]
    stop = price_value(decision.stop.price)
    targets = [price_value(item.price) for item in decision.take_profits]
    if stop is None or any(target is None for target in targets):
        return EntryRefusal.PRICE_MISSING
    pct_sum = sum(item.fraction_pct for item in decision.take_profits)
    sign = 1 if side is PositionDirection.LONG else -1
    refusal = _ladder_refusal(sign, fill, stop, targets, pct_sum)
    if refusal is not None:
        return refusal
    if decision.horizon.max_hold_min <= 0:
        return EntryRefusal.HOLD_NOT_POSITIVE
    return None


def entry_exit_profile(  # noqa: PLR0913 - the plan's inputs of a profile fixed at entry
    decision: DecisionV1 | DecisionV2,
    *,
    fill_price: Decimal,
    fill_quantity: Decimal,
    fill_side: PositionDirection,
    values: Sequence[ParamValue],
    expiry_close_ns: int | None = None,
    tradfi_session: bool = False,
    exchange_trail: bool = True,
    tradfi_weekend_hold: bool = MANAGE_FIXED_FLAGS[KEY_TRADFI_WEEKEND_HOLD],
    btc_shock_be: bool = MANAGE_FIXED_FLAGS[KEY_BTC_SHOCK_BE],
) -> ExitProfile | EntryRefusal:
    """OP15: the ExitProfile fixed at entry from ``decision`` and the ACTUAL first fill
    (``fill_price``, ``fill_quantity``, ``fill_side``), with the policies built from the
    management ``values`` (``manage_params.checked_values`` checks them), or the refusal.

    Raises:
        TypeError: a value of the wrong type.
        ValueError: a fill price or quantity not above zero, or management values the
            ``manage_params`` builders refuse.
    """
    _check_inputs(
        decision,
        fill_side,
        expiry_close_ns,
        tradfi_session,
        exchange_trail,
        tradfi_weekend_hold,
        btc_shock_be,
    )
    fill = _fill_number(fill_price, "the fill price")
    quantity = _fill_number(fill_quantity, "the fill quantity")
    break_even = break_even_spec(values)
    trail = trail_spec(values, exchange_trail=exchange_trail)
    funding = funding_policy(values)
    refusal = _decision_refusal(decision, fill_side, fill)
    if refusal is not None:
        return refusal
    side = _SIDE_OF[decision.action]
    return ExitProfile(
        side=side,
        entry_price=fill,
        stop=Decimal(decision.stop.price),
        quantity=quantity,
        take_profits=tuple(
            TpTarget(
                kind=TpKind.LEVEL,
                value=Decimal(item.price),
                fraction=Decimal(item.fraction_pct) / PERCENT,
            )
            for item in decision.take_profits
        ),
        break_even=break_even,
        trail=trail,
        time_stop=time_stop_spec(
            hard_hold_ns=decision.horizon.max_hold_min * NS_PER_MIN, expiry_close_ns=expiry_close_ns
        ),
        funding=funding,
        session=session_policy(weekend_hold=tradfi_weekend_hold) if tradfi_session else None,
        btc_shock_be=btc_shock_be,
    )
