"""Cash and margin kernels of the risk engine: the spot trade, its cash, inventory and bot-owned
sell capacity; the isolated-margin borrow rate, interest bound, liquidation prices, buffer law,
per-trade risk, stress and debt cap; and each venue's liquidation level converted to one
assets-to-liabilities level ML* (L0).

Owner document: the full-venue products plan of 2026-10-23 (.cache/fv-design/PLAN.md), sections 7.0
    (notation and rounding), 7.1 (Spot), 7.2 (Margin: the formulas, the ML* conversions and the
    pending-borrow debt cap), 7.9 (the class-H defaults, which every kernel takes as an argument),
    FV-L12 (only bot-owned lots are sold) and task FV2; RISK_PORTFOLIO.md RK-42 (the loss per unit);
    GLOSSARY.md 0.5 (money is Decimal).
Filled in: program FV (Phase 4 risk engine, AR-P-04), task FV2. Pure kernels only: FV9 wires them
    into decide() with the MarginModel rows and the risk codes, FV11 gives the guard its own twin.

The formulas (plan 7.1 and 7.2, in its notation; every rate, share and price is an argument):

* Spot. ``S_eff = min(S, P x (1 - g))`` (``spot_stop_eff``, the floored stop of sizing);
  ``W_spot = q x [(P - S_eff) + f x (P + S_eff) + a_s x S_eff]`` (``spot_trade_risk``), at most
  ``r_eff x E_v`` (``risk_budget_check``); ``W_stress = q x P x s_dn + 2 x f x q x P``
  (``spot_stress``); ``q x P x (1 + f) <= Cash_free`` with ``Cash_free`` = the bot's designated
  stable balance - the notional of our own resting BUYs - (on a unified account) the futures margin
  in use (``cash_free``, ``cash_ok``, ``RISK.CASH_INSUFFICIENT``); ``sum(lot qty x bid) + q x P <=
  share x E_v`` (``inventory_headroom``, ``inventory_ok``, ``RISK.LIMIT_INVENTORY``); a SELL of
  ``q <= L_bot - q_lock (+ the quantity of the order it replaces)`` (``sell_capacity``,
  ``sell_ok``, ``RISK.INVENTORY_NOT_OWNED``); a lot owns the filled quantity minus a fee charged in
  the base asset (``owned_quantity``); a spot pool's equity is its cash plus every lot at its price,
  a lot with no price counting 0 (``spot_pool_equity``); a short on spot is
  ``RISK.SPOT_SHORT_NEEDS_MARGIN``.
* Margin rates. ``r = max(current, next hourly rate) x rho``; refused when the raw annual rate
  ``max(current, next) x 8760`` exceeds ``margin.max_apr`` (``borrow_rate``,
  ``RISK.BORROW_RATE_TOO_HIGH``); Kraken's rollover fee per 4 h is divided by 4
  (``kraken_hourly_rate``); ``Int(X) = X x ((1 + r)^H - 1)`` with ``(1 + r)^H`` made by H integer
  multiplications (``interest_bound``; no power function, RSK-3).
* Margin long: ``D = q x P x (1 + f) - C_u``, ``q_net = q`` minus a base fee, ``P_liq,L = ML* x (D +
  Int(D)) / q_net``; short: ``K = C_u + q x P x (1 - f)``, ``P_liq,S = K / (ML* x (q + Int(q)))``
  (``margin_liq_price_long`` / ``_short``). Buffer law (the futures rule, same B): long ``P_liq,L <=
  P - (B + 1) x (P - S)``, short ``P_liq,S >= P + (B + 1) x (S - P)`` (``margin_buffer_ok``,
  ``RISK.LIMIT_LIQUIDATION_BUFFER``). ``L_m = q x P / C_u <= min(margin.max_leverage, the pair's
  maximum)`` (``margin_leverage_ok``, ``RISK.LIMIT_LEVERAGE``). A stop is mandatory
  (``margin_stop_refusal``, ``RISK.MARGIN_NEEDS_STOP``).
* Margin risk: ``W_long = q x [(P - S) + f x (P + S) + a x S] + Int(D) + fee_open`` and ``W_short =
  q x [(S - P) + f x (P + S) + a x S] + Int(q) x S + fee_open``; stress, with lambda the venue's
  liquidation fee rate: long ``min(q P s_dn, C_u + lambda D) + 2 f q P + Int(D)``, short ``min(q P
  s_up, C_u + lambda q P_liq,S) + 2 f q P + Int(q) x P x (1 + s_up)``.
* Debt cap: ``sum_j (D_j + I_j + (B_j + I_j^b) x index) + sum_pending (D_k + Int(D_k)) <=
  margin.max_debt_share x E_v`` (``debt_headroom``, ``debt_ok``, ``RISK.LIMIT_LIABILITY``): the
  pending term counts the borrow of EVERY resting or in-flight margin entry from its placement
  (``entry_borrow`` gives an entry's maximum borrow until the pair is read). A borrowable read below
  the need is ``RISK.BORROW_UNAVAILABLE`` (``borrow_available``; no partial borrow).
* ML*, an ASSETS-TO-LIABILITIES level: every venue's own ratio is converted to it, never copied.
  Binance's margin level already is one; its row is the one of L_m rounded UP to the next tier
  (``leverage_tier_ml``; the L0 venue rule VEN-4 keeps the venue's name out of identifiers). OKX
  liquidates when its own ratio ``equity / (mmr + liquidation fee)`` reaches 100 %, with ``mmr =
  liability x mmr_tier`` (``okx_margin_ratio``), so ``ML*_OKX = 1 + mmr_tier + lambda_eff``
  (``okx_ml_equivalent``). Kraken liquidates at ``equity / used margin`` = its margin_stop
  (``kraken_margin_level``, ``kraken_ml_long`` / ``_short``). Bybit spot margin is cross-scope
  (refused) and has no kernel.

Decisions taken here (each only tightens or is neutral):

* Exact rationals throughout (``fractions.Fraction`` built exactly from the Decimal inputs; the
  ``(1 + r)^H`` loop multiplies integers); a published value is turned into a Decimal ONCE: a loss,
  a cost, a debt, a reserve or an interest UP to ``MONEY_QUANTUM``, an equity or a headroom DOWN to
  it; a level ML* UP and a margin ratio DOWN to ``RATIO_QUANTUM``; a liquidation price to the pair's
  tick toward the entry (a long's up, a short's down), so it is reached no later than the exact one;
  a leverage DOWN in ``margin_leverage`` (the OKX reading falls as L_m grows, and the Binance row of
  a smaller L_m is never lower) and UP in ``margin_leverage_ok``. The interest bound ``Int(X)`` is
  rounded UP once and that value enters the liquidation price, W and the stress (the plan's
  "(1 + r)^H ... rounded up"); only the liquidation-fee term ``lambda x q x P_liq,S`` of the short
  stress takes the price with the exact interest, the larger one, so every term sits on its own safe
  side.
* A check (``LimitCheck``) reports the need rounded UP and the room rounded DOWN and refuses when
  the rounded need exceeds the rounded room: exactly the exact comparison when the room lies on the
  grid, and the safe side of it otherwise.
* OKX's liquidation-fee basis is UNVERIFIED (U-FV-34). On the position-value basis the plan's
  reading ``lambda_eff = lambda x L_m / (L_m - 1)`` (1.5 lambda at L_m = 3) is used, floored at the
  exact level ``(1 + mmr_tier) / (1 - lambda)`` at which OKX's own ratio reaches 100 % for a long
  (above about L_m = 20 the plan's entry-time reading alone would fall below it); UNVERIFIED takes
  the larger of both bases, as the plan says. On a short, position value and liability are the same
  coin value, so the liability reading is exact and the plan's is larger still.
* A pending borrow of a SHORT entry (a base coin) is counted like an open base debt, ``(q + Int(q))
  x index``: the plan's pending term names the quote debt of a long, and "counts the borrow of
  EVERY resting or in-flight margin entry".
* ``open_fee`` is an amount in the quote asset (Kraken's opening fee, 0 elsewhere unless read): its
  basis is the venue row's (FV9), never assumed here. Without a stop the kernels have no margin W,
  so a missing stop is refused outright.
* An inventory lot with no price fails closed (the cap cannot be bounded); in an equity sum the same
  lot counts 0 (the plan's rule, the low side).

Fail closed: a value that is not a finite Decimal of exactly that type (a float, an int, a bool, a
NaN, a subclass) or lies outside the project-wide Decimal range (more than ``DECIMAL_MAX_DIGITS``
digits, or its leading digit beyond 10^+-``DECIMAL_MAX_EXPONENT``, as every venue read is), a rate
outside [0, 1), a stop on the wrong side, a FLAT side, a level ML* at or below 1 or an engineering
bound passed raises ``ValueError``, and so does a result the exact context cannot hold (its
``decimal`` signal is re-raised as ``ValueError``): the engine's caller turns it into
``RISK.CALC_FAILURE``. The range also bounds the time of the ``(1 + r)^H`` loop (a rate has at most
70 decimals). No I/O, no clock, no float.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DecimalException,
    DivisionByZero,
    Inexact,
    InvalidOperation,
    Overflow,
)
from enum import StrEnum
from fractions import Fraction
from itertools import pairwise
from typing import Final

from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    PositionDirection,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import MAX_LEVERAGE_REQUEST
from trader_domain.risk_money import MONEY_QUANTUM
from trader_domain.risk_stats import RATIO_QUANTUM

# ---------------------------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------------------------

HOURS_PER_YEAR: Final = 8760
"""The plan's annual rate is the raw hourly rate x 8760 (7.2)."""
KRAKEN_ROLLOVER_HOURS: Final = 4
"""Kraken charges its rollover fee per 4 h; the hourly rate is that fee / 4 (7.2)."""
MAX_INTEREST_HOURS: Final = 744
"""Engineering bound, no document id: an interest horizon is at most 31 days of hours
(``margin.max_hold_hours`` is 72). With a rate of at most 70 decimals (the Decimal range of every
input) the exact ``(1 + r)^H`` stays below about 53,000 digits, a few hundredths of a second."""

_EXACT: Final = Context(
    prec=400,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow, Inexact],
)
"""The only Decimal context of this module (never the global one): exact products of a whole count
and a quantum, and exact decimals of terminating rationals; ``Inexact`` traps a value that should be
exact and is not (``_grid`` and ``_exact`` re-raise every signal as ``ValueError``)."""
_ZERO: Final = Fraction(0)
_ONE: Final = Fraction(1)
_SIDES: Final = frozenset({PositionDirection.LONG, PositionDirection.SHORT})


# ---------------------------------------------------------------------------------------------
# Checks and exact conversions
# ---------------------------------------------------------------------------------------------


def _decimal(value: object, what: str) -> Fraction:
    """A finite Decimal of exactly that type in the project-wide range (at most
    ``DECIMAL_MAX_DIGITS`` digits, the leading one within 10^+-``DECIMAL_MAX_EXPONENT``; zero in
    any spelling), as an exact rational."""
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError(f"{what} must be a finite Decimal")
    exponent = abs(value.adjusted()) if value else 0
    if len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS or exponent > DECIMAL_MAX_EXPONENT:
        raise ValueError(f"{what} lies outside the supported Decimal range")
    return Fraction(value)


def _positive(value: object, what: str) -> Fraction:
    number = _decimal(value, what)
    if number <= 0:
        raise ValueError(f"{what} must be above zero")
    return number


def _not_negative(value: object, what: str) -> Fraction:
    number = _decimal(value, what)
    if number < 0:
        raise ValueError(f"{what} must not be negative")
    return number


def _rate(value: object, what: str) -> Fraction:
    """A fee, slippage, gap or interest rate: in [0, 1)."""
    number = _not_negative(value, what)
    if number >= 1:
        raise ValueError(f"{what} lies in [0, 1)")
    return number


def _share(value: object, what: str) -> Fraction:
    """A share of equity or a down move: in [0, 1]."""
    number = _not_negative(value, what)
    if number > 1:
        raise ValueError(f"{what} lies in [0, 1]")
    return number


def _level(value: object, what: str) -> Fraction:
    """A liquidation level ML*: above 1 (a level at or below 1 liquidates at no equity or less)."""
    number = _decimal(value, what)
    if number <= 1:
        raise ValueError(f"{what} is an assets-to-liabilities level above 1")
    return number


def _whole(value: object, minimum: int, maximum: int, what: str) -> int:
    """An int (never a bool) in [minimum, maximum]."""
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{what} is an integer in [{minimum}, {maximum}]")
    return value


def _side(value: object) -> PositionDirection:
    if type(value) is not PositionDirection or value not in _SIDES:
        raise ValueError("a side is LONG or SHORT")
    return value


def _flag(value: object, what: str) -> bool:
    if type(value) is not bool:
        raise ValueError(f"{what} is a bool")
    return value


def _grid(value: Fraction, quantum: Decimal, *, up: bool) -> Decimal:
    """``value`` as a whole number of ``quantum``, rounded up or down, exactly."""
    steps = value / Fraction(quantum)
    count = math.ceil(steps) if up else math.floor(steps)
    try:
        return _EXACT.multiply(Decimal(count), quantum)
    except DecimalException as error:
        raise ValueError("a result lies beyond the exact context") from error


def _up(value: Fraction) -> Decimal:
    """A loss, a cost, a debt, a reserve or an interest: UP to ``MONEY_QUANTUM``."""
    return _grid(value, MONEY_QUANTUM, up=True)


def _down(value: Fraction) -> Decimal:
    """An equity or a headroom: DOWN to ``MONEY_QUANTUM``."""
    return _grid(value, MONEY_QUANTUM, up=False)


def _exact(value: Fraction) -> Decimal:
    """The Decimal of a rational whose denominator divides a power of ten (else ``ValueError``)."""
    try:
        return _EXACT.divide(Decimal(value.numerator), Decimal(value.denominator))
    except DecimalException as error:
        raise ValueError("a result has no exact Decimal in the exact context") from error


def _sum(values: Sequence[Fraction]) -> Fraction:
    return sum(values, _ZERO)


# ---------------------------------------------------------------------------------------------
# Refusals and checks
# ---------------------------------------------------------------------------------------------


class CashMarginRefusal(StrEnum):
    """Why a cash or margin kernel refuses (plan 7.1, 7.2). The value is the risk code the engine
    gives: the codes Phase 4 already has keep their ``RiskCode`` value (the plan's "existing P4
    refusal" for a liquidation too close is ``RISK.LIMIT_LIQUIDATION_BUFFER``); the new ones are the
    plan's spelling, which FV9 appends to ``RiskCode`` (plan 7.7)."""

    SPOT_SHORT_NEEDS_MARGIN = "RISK.SPOT_SHORT_NEEDS_MARGIN"
    INVENTORY_NOT_OWNED = "RISK.INVENTORY_NOT_OWNED"
    CASH_INSUFFICIENT = "RISK.CASH_INSUFFICIENT"
    LIMIT_INVENTORY = "RISK.LIMIT_INVENTORY"
    LIMIT_RISK_PER_TRADE = RiskCode.LIMIT_RISK_PER_TRADE.value
    MARGIN_NEEDS_STOP = "RISK.MARGIN_NEEDS_STOP"
    BORROW_RATE_TOO_HIGH = "RISK.BORROW_RATE_TOO_HIGH"
    LIMIT_LEVERAGE = RiskCode.LIMIT_LEVERAGE.value
    LIMIT_LIQUIDATION_BUFFER = RiskCode.LIMIT_LIQUIDATION_BUFFER.value
    LIMIT_LIABILITY = "RISK.LIMIT_LIABILITY"
    BORROW_UNAVAILABLE = "RISK.BORROW_UNAVAILABLE"


@dataclass(frozen=True, slots=True, kw_only=True)
class LimitCheck:
    """One limit: what the candidate needs (rounded up), the room it has (rounded down) and the
    refusal, set exactly when the need exceeds the room."""

    need: Decimal
    room: Decimal
    refusal: CashMarginRefusal | None

    def __post_init__(self) -> None:
        """Both numbers finite and not negative; the refusal agrees with them."""
        need = _not_negative(self.need, "the need")
        room = _not_negative(self.room, "the room")
        if self.refusal is not None and type(self.refusal) is not CashMarginRefusal:
            raise ValueError("a refusal is a CashMarginRefusal")
        if (need > room) != (self.refusal is not None):
            raise ValueError("a check refuses exactly when its need exceeds its room")

    @property
    def ok(self) -> bool:
        """True when the candidate fits."""
        return self.refusal is None


def _check(need: Decimal, room: Decimal, refusal: CashMarginRefusal) -> LimitCheck:
    return LimitCheck(need=need, room=room, refusal=refusal if need > room else None)


def risk_budget_check(*, risk: Decimal, risk_fraction: Decimal, equity: Decimal) -> LimitCheck:
    """``W <= r_eff x E_v`` (plan 7.1 and 7.2, the guard's G6): ``RISK.LIMIT_RISK_PER_TRADE``.

    Raises:
        ValueError: a risk or an equity below zero, a fraction outside [0, 1].
    """
    need = _up(_not_negative(risk, "the risk"))
    room = _down(_share(risk_fraction, "the risk fraction") * _not_negative(equity, "the equity"))
    return _check(need, room, CashMarginRefusal.LIMIT_RISK_PER_TRADE)


# ---------------------------------------------------------------------------------------------
# Spot (plan 7.1)
# ---------------------------------------------------------------------------------------------


def spot_side_refusal(side: PositionDirection) -> CashMarginRefusal | None:
    """A BUY opens or adds; a short on spot is a MARGIN product: ``RISK.SPOT_SHORT_NEEDS_MARGIN``.

    Raises:
        ValueError: ``side`` is FLAT or not a PositionDirection.
    """
    if _side(side) is PositionDirection.SHORT:
        return CashMarginRefusal.SPOT_SHORT_NEEDS_MARGIN
    return None


def spot_stop_eff(*, price: Decimal, stop: Decimal, min_stop_gap: Decimal) -> Decimal:
    """The stop of sizing ``S_eff = min(S, P x (1 - g))``: never nearer than ``g`` below the entry
    (``spot.min_stop_gap``), exactly.

    Raises:
        ValueError: a price or a stop not above zero, a stop not below the price, a gap outside
            [0, 1).
    """
    entry = _positive(price, "the price")
    requested = _positive(stop, "the stop")
    if requested >= entry:
        raise ValueError("a spot stop lies below the entry price")
    gap = _rate(min_stop_gap, "the minimum stop gap")
    return _exact(min(requested, entry * (1 - gap)))


def spot_trade_risk(
    *,
    quantity: Decimal,
    price: Decimal,
    stop: Decimal,
    fee_rate: Decimal,
    stop_slippage: Decimal,
    min_stop_gap: Decimal,
) -> Decimal:
    """``W_spot = q x [(P - S_eff) + f x (P + S_eff) + a_s x S_eff]``, UP to ``MONEY_QUANTUM``.

    Raises:
        ValueError: a quantity not above zero, a rate outside [0, 1), or as ``spot_stop_eff``.
    """
    q = _positive(quantity, "the quantity")
    p = _positive(price, "the price")
    f = _rate(fee_rate, "the fee rate")
    a = _rate(stop_slippage, "the stop slippage")
    s = Fraction(spot_stop_eff(price=price, stop=stop, min_stop_gap=min_stop_gap))
    return _up(q * ((p - s) + f * (p + s) + a * s))


def spot_stress(
    *, quantity: Decimal, price: Decimal, stress_down: Decimal, fee_rate: Decimal
) -> Decimal:
    """``W_stress = q x P x s_dn + 2 x f x q x P`` (cash has no leverage bound), UP.

    Raises:
        ValueError: a quantity or a price not above zero, a move outside [0, 1], a fee outside
            [0, 1).
    """
    q = _positive(quantity, "the quantity")
    p = _positive(price, "the price")
    move = _share(stress_down, "the down move")
    f = _rate(fee_rate, "the fee rate")
    return _up(q * p * move + 2 * f * q * p)


@dataclass(frozen=True, slots=True, kw_only=True)
class CashPool:
    """The stable pool a spot BUY is paid from (plan 7.1, FV-L12).

    ``bot_stable`` is the bot's designated stable balance of the pool (``bot_capital``, never his
    own coins); ``resting_buy_notional`` the notional of our own resting BUYs on it;
    ``futures_margin_in_use`` the futures margin that shares the collateral, given exactly on a
    unified account (Bybit MAIN, OKX) and zero on a separate wallet.
    """

    bot_stable: Decimal
    resting_buy_notional: Decimal
    unified: bool
    futures_margin_in_use: Decimal

    def __post_init__(self) -> None:
        """Every amount finite and not negative; futures margin only on a unified account."""
        _not_negative(self.bot_stable, "the bot's stable balance")
        _not_negative(self.resting_buy_notional, "the resting BUY notional")
        margin = _not_negative(self.futures_margin_in_use, "the futures margin in use")
        if not _flag(self.unified, "unified") and margin != 0:
            raise ValueError("a separate wallet has no futures margin in use")


def cash_free(pool: CashPool) -> Decimal:
    """``Cash_free`` = the bot's stable balance - resting BUYs - futures margin in use (0 when
    that is negative), DOWN.

    Raises:
        ValueError: ``pool`` is not a CashPool.
    """
    if type(pool) is not CashPool:
        raise ValueError("cash_free takes a CashPool")
    free = (
        Fraction(pool.bot_stable)
        - Fraction(pool.resting_buy_notional)
        - Fraction(pool.futures_margin_in_use)
    )
    return _down(max(_ZERO, free))


def cash_ok(*, quantity: Decimal, price: Decimal, fee_rate: Decimal, pool: CashPool) -> LimitCheck:
    """``q x P x (1 + f) <= Cash_free(pool)``: ``RISK.CASH_INSUFFICIENT``.

    Raises:
        ValueError: a quantity or a price not above zero, a fee outside [0, 1), a pool that is not
            a CashPool.
    """
    q = _positive(quantity, "the quantity")
    p = _positive(price, "the price")
    f = _rate(fee_rate, "the fee rate")
    return _check(_up(q * p * (1 + f)), cash_free(pool), CashMarginRefusal.CASH_INSUFFICIENT)


@dataclass(frozen=True, slots=True, kw_only=True)
class LotMark:
    """One open bot lot of a spot asset and the price it is valued at (the bid at most 3 s old,
    else the index; None when neither is known)."""

    quantity: Decimal
    price: Decimal | None

    def __post_init__(self) -> None:
        """A quantity of zero or more; a price above zero when given."""
        _not_negative(self.quantity, "the lot quantity")
        if self.price is not None:
            _positive(self.price, "the lot price")


def _marks(lots: Sequence[LotMark]) -> tuple[LotMark, ...]:
    marks = tuple(lots)
    if any(type(lot) is not LotMark for lot in marks):
        raise ValueError("the lots are LotMark records")
    return marks


def owned_quantity(*, filled: Decimal, base_fee: Decimal) -> Decimal:
    """What a fill adds to the bot's lot: the filled quantity minus a fee charged in the base
    asset (the fill's commission fields), exactly.

    Raises:
        ValueError: a filled quantity not above zero, a fee below zero or above the fill.
    """
    fill = _positive(filled, "the filled quantity")
    fee = _not_negative(base_fee, "the base fee")
    if fee > fill:
        raise ValueError("a base fee is at most the filled quantity")
    return _exact(fill - fee)


def _lot_value(lot: LotMark) -> Fraction:
    """A lot's quantity at its price, 0 for a lot with no price."""
    return _ZERO if lot.price is None else Fraction(lot.quantity) * Fraction(lot.price)


def spot_pool_equity(*, cash: Decimal, lots: Sequence[LotMark]) -> Decimal:
    """The equity of a spot pool: the bot's designated stable cash + every bot lot at its price, a
    lot with no price counting 0 (plan 7.1), DOWN.

    Raises:
        ValueError: cash below zero, a lot that is not a LotMark.
    """
    held = _sum([_lot_value(lot) for lot in _marks(lots)])
    return _down(_not_negative(cash, "the cash") + held)


def inventory_headroom(
    *, lots: Sequence[LotMark], max_inventory_share: Decimal, equity: Decimal
) -> Decimal:
    """The notional the venue's bot spot holdings may still grow by: ``share x E_v - sum(lot qty x
    price)`` (0 when that is negative), DOWN (``spot.max_inventory_share``).

    Raises:
        ValueError: a lot with no price (the cap cannot be bounded), a share outside [0, 1], an
            equity below zero.
    """
    marks = _marks(lots)
    if any(lot.price is None for lot in marks):
        raise ValueError("every lot of the inventory cap has a price")
    held = _sum([_lot_value(lot) for lot in marks])
    cap = _share(max_inventory_share, "the inventory share") * _not_negative(equity, "the equity")
    return _down(max(_ZERO, cap - held))


def inventory_ok(*, quantity: Decimal, price: Decimal, headroom: Decimal) -> LimitCheck:
    """``q x P <= inventory_headroom``: ``RISK.LIMIT_INVENTORY``.

    Raises:
        ValueError: a quantity or a price not above zero, a headroom below zero.
    """
    need = _up(_positive(quantity, "the quantity") * _positive(price, "the price"))
    room = _down(_not_negative(headroom, "the headroom"))
    return _check(need, room, CashMarginRefusal.LIMIT_INVENTORY)


def sell_capacity(
    *, lots: Sequence[Decimal], locked: Decimal, replaced: Decimal = Decimal(0)
) -> Decimal:
    """What a SELL of the asset may sell: ``L_bot - q_lock + (the quantity of the own order it
    replaces)``, never below 0 and never above the bot's lots (FV-L12: his coins are never sold).

    ``lots`` are the bot's open lot quantities of the asset; ``locked`` (``q_lock``) the quantity of
    our own resting SELLs and spot stops on it; ``replaced`` the quantity of the one of those
    orders this SELL replaces.

    Raises:
        ValueError: a quantity below zero, or a replaced quantity above the locked one (the
            replaced order is one of the locking orders).
    """
    owned = _sum([_not_negative(lot, "a lot quantity") for lot in lots])
    lock = _not_negative(locked, "the locked quantity")
    rep = _not_negative(replaced, "the replaced quantity")
    if rep > lock:
        raise ValueError("the replaced order is one of the locking orders")
    return _exact(max(_ZERO, min(owned, owned - lock + rep)))


def sell_ok(*, quantity: Decimal, capacity: Decimal) -> LimitCheck:
    """``q <= sell_capacity``: ``RISK.INVENTORY_NOT_OWNED`` (exact quantities, no rounding).

    Raises:
        ValueError: a quantity not above zero, a capacity below zero.
    """
    need = _exact(_positive(quantity, "the quantity"))
    room = _exact(_not_negative(capacity, "the capacity"))
    return _check(need, room, CashMarginRefusal.INVENTORY_NOT_OWNED)


# ---------------------------------------------------------------------------------------------
# Margin: rate, interest, the entry and its terms (plan 7.2)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class BorrowRate:
    """The borrow rate of a pair: ``raw_hourly = max(current, next)``, the stressed ``hourly = raw
    x rho`` (the r of ``Int``), the raw ``annual = raw x 8760`` and its refusal."""

    raw_hourly: Decimal
    hourly: Decimal
    annual: Decimal
    refusal: CashMarginRefusal | None


def borrow_rate(
    *,
    current_hourly: Decimal,
    next_hourly: Decimal,
    rate_stress: Decimal,
    max_apr: Decimal,
) -> BorrowRate:
    """The stressed hourly rate and the APR rule: refused (``RISK.BORROW_RATE_TOO_HIGH``) when the
    raw annual rate exceeds ``margin.max_apr``; ``rho = margin.rate_stress``. Exact.

    Raises:
        ValueError: a rate outside [0, 1), a stress below 1, an APR limit below zero.
    """
    raw = max(
        _rate(current_hourly, "the current hourly rate"),
        _rate(next_hourly, "the next hourly rate"),
    )
    stress = _decimal(rate_stress, "the rate stress")
    if stress < 1:
        raise ValueError("the rate stress is at least 1")
    stressed = raw * stress
    if stressed >= 1:
        raise ValueError("the stressed hourly rate lies in [0, 1)")
    annual = raw * HOURS_PER_YEAR
    refused = annual > _not_negative(max_apr, "the APR limit")
    return BorrowRate(
        raw_hourly=_exact(raw),
        hourly=_exact(stressed),
        annual=_exact(annual),
        refusal=CashMarginRefusal.BORROW_RATE_TOO_HIGH if refused else None,
    )


def kraken_hourly_rate(*, rollover_rate: Decimal) -> Decimal:
    """Kraken's hourly rate: its rollover fee per 4 h divided by 4, exactly.

    Raises:
        ValueError: a rollover rate outside [0, 1).
    """
    return _exact(_rate(rollover_rate, "the rollover rate") / KRAKEN_ROLLOVER_HOURS)


def _growth(rate: Fraction, hours: int) -> Fraction:
    """``(1 + r)^H`` by H multiplications of integers (no power function, RSK-3)."""
    top = 1
    bottom = 1
    for _ in range(hours):
        top *= rate.denominator + rate.numerator
        bottom *= rate.denominator
    return Fraction(top, bottom)


def _interest_exact(amount: Fraction, rate: Fraction, hours: int) -> Fraction:
    return amount * (_growth(rate, hours) - 1)


def _interest_up(amount: Fraction, rate: Fraction, hours: int) -> Fraction:
    """``Int(X)`` UP to ``MONEY_QUANTUM``, as the rational the formulas take."""
    return Fraction(_up(_interest_exact(amount, rate, hours)))


def interest_bound(*, amount: Decimal, hourly_rate: Decimal, hours: int) -> Decimal:
    """``Int(X) = X x ((1 + r)^H - 1)``: the interest of X at the stressed hourly rate over the
    hold horizon (``margin.max_hold_hours``), UP to ``MONEY_QUANTUM``.

    Raises:
        ValueError: an amount below zero, a rate outside [0, 1), hours outside [1,
            ``MAX_INTEREST_HOURS``].
    """
    x = _not_negative(amount, "the amount")
    r = _rate(hourly_rate, "the hourly rate")
    h = _whole(hours, 1, MAX_INTEREST_HOURS, "the hours")
    return _up(_interest_exact(x, r, h))


@dataclass(frozen=True, slots=True, kw_only=True)
class MarginEntry:
    """One isolated-margin entry (plan 7.2): ``side``, ``quantity`` q of the base asset at
    ``price`` P with the mandatory ``stop`` S, the own ``collateral`` C_u (stable) it uses, the
    taker ``fee_rate`` f, the ``base_fee`` a long's buy pays in the base asset (``q_net = q -
    base_fee``; zero for a short, whose sale pays in quote), the futures stop ``stop_slippage`` a
    and the venue's borrow ``open_fee`` (an amount in the quote asset)."""

    side: PositionDirection
    quantity: Decimal
    price: Decimal
    stop: Decimal
    collateral: Decimal
    fee_rate: Decimal
    base_fee: Decimal
    stop_slippage: Decimal
    open_fee: Decimal

    def __post_init__(self) -> None:
        """A LONG or SHORT entry with its stop on the loss side and every number in range."""
        side = _side(self.side)
        q = _positive(self.quantity, "the quantity")
        p = _positive(self.price, "the price")
        s = _positive(self.stop, "the stop")
        if (side is PositionDirection.LONG and s >= p) or (
            side is PositionDirection.SHORT and s <= p
        ):
            raise ValueError("a margin stop lies on the loss side of the entry")
        _positive(self.collateral, "the collateral")
        _rate(self.fee_rate, "the fee rate")
        _rate(self.stop_slippage, "the stop slippage")
        _not_negative(self.open_fee, "the opening fee")
        fee = _not_negative(self.base_fee, "the base fee")
        if side is PositionDirection.SHORT and fee != 0:
            raise ValueError("a short pays its fee in the quote asset")
        if fee >= q:
            raise ValueError("a base fee is below the quantity")


@dataclass(frozen=True, slots=True, kw_only=True)
class MarginTerms:
    """The pair's terms: the stressed ``hourly_rate`` r (``borrow_rate``), the horizon ``hours`` H
    and the venue's liquidation level ``liquidation_level`` ML* (assets / liabilities)."""

    hourly_rate: Decimal
    hours: int
    liquidation_level: Decimal

    def __post_init__(self) -> None:
        """A rate in [0, 1), hours in [1, MAX_INTEREST_HOURS], a level above 1."""
        _rate(self.hourly_rate, "the hourly rate")
        _whole(self.hours, 1, MAX_INTEREST_HOURS, "the hours")
        _level(self.liquidation_level, "the liquidation level")


@dataclass(frozen=True, slots=True, kw_only=True)
class _Entry:
    """The exact rationals of a checked entry and its terms."""

    q: Fraction
    p: Fraction
    s: Fraction
    c: Fraction
    f: Fraction
    a: Fraction
    fee_open: Fraction
    q_net: Fraction
    r: Fraction
    h: int
    ml: Fraction


def _entry(entry: object, terms: object, side: PositionDirection) -> _Entry:
    if type(entry) is not MarginEntry or type(terms) is not MarginTerms:
        raise ValueError("a margin kernel takes a MarginEntry and its MarginTerms")
    if entry.side is not side:
        raise ValueError(f"this kernel computes a {side} entry")
    return _Entry(
        q=Fraction(entry.quantity),
        p=Fraction(entry.price),
        s=Fraction(entry.stop),
        c=Fraction(entry.collateral),
        f=Fraction(entry.fee_rate),
        a=Fraction(entry.stop_slippage),
        fee_open=Fraction(entry.open_fee),
        q_net=Fraction(entry.quantity) - Fraction(entry.base_fee),
        r=Fraction(terms.hourly_rate),
        h=terms.hours,
        ml=Fraction(terms.liquidation_level),
    )


def _long_debt(e: _Entry) -> Fraction:
    """``D = q x P x (1 + f) - C_u`` (0 when the own collateral pays it all)."""
    return max(_ZERO, e.q * e.p * (1 + e.f) - e.c)


def margin_debt(entry: MarginEntry) -> Decimal:
    """What the entry borrows: a long's quote debt ``D = q x P x (1 + f) - C_u`` (0 when its own
    collateral pays it all), UP; a short's base debt q, exactly.

    Raises:
        ValueError: ``entry`` is not a MarginEntry.
    """
    if type(entry) is not MarginEntry:
        raise ValueError("margin_debt takes a MarginEntry")
    q = Fraction(entry.quantity)
    if entry.side is PositionDirection.SHORT:
        return _exact(q)
    cost = q * Fraction(entry.price) * (1 + Fraction(entry.fee_rate))
    return _up(max(_ZERO, cost - Fraction(entry.collateral)))


def margin_stop_refusal(stop: Decimal | None) -> CashMarginRefusal | None:
    """A margin entry without a stop: ``RISK.MARGIN_NEEDS_STOP`` (``margin.require_stop``; the
    kernels have no stopless margin risk).

    Raises:
        ValueError: a stop that is neither None nor a Decimal above zero.
    """
    if stop is None:
        return CashMarginRefusal.MARGIN_NEEDS_STOP
    _positive(stop, "the stop")
    return None


def margin_leverage(entry: MarginEntry) -> Decimal:
    """``L_m = q x P / C_u`` DOWN to ``RATIO_QUANTUM`` (never above L_m: the input of
    ``okx_ml_equivalent`` and ``leverage_tier_ml``, whose levels never fall for a smaller L_m).

    Raises:
        ValueError: ``entry`` is not a MarginEntry.
    """
    if type(entry) is not MarginEntry:
        raise ValueError("margin_leverage takes a MarginEntry")
    ratio = Fraction(entry.quantity) * Fraction(entry.price) / Fraction(entry.collateral)
    return _grid(ratio, RATIO_QUANTUM, up=False)


def margin_leverage_ok(
    entry: MarginEntry, *, max_leverage: int, venue_max_leverage: int
) -> LimitCheck:
    """``L_m <= min(margin.max_leverage, the pair's maximum)``: ``RISK.LIMIT_LEVERAGE``. The need
    is L_m UP to ``RATIO_QUANTUM``; the integer room makes that the exact comparison.

    Raises:
        ValueError: ``entry`` is not a MarginEntry, a leverage limit below 1.
    """
    if type(entry) is not MarginEntry:
        raise ValueError("margin_leverage_ok takes a MarginEntry")
    room = min(
        _whole(max_leverage, 1, MAX_LEVERAGE_REQUEST, "the leverage ceiling"),
        _whole(venue_max_leverage, 1, MAX_LEVERAGE_REQUEST, "the pair's maximum leverage"),
    )
    ratio = Fraction(entry.quantity) * Fraction(entry.price) / Fraction(entry.collateral)
    need = _grid(ratio, RATIO_QUANTUM, up=True)
    return _check(need, Decimal(room), CashMarginRefusal.LIMIT_LEVERAGE)


# ---------------------------------------------------------------------------------------------
# Margin: liquidation, buffer, risk and stress (plan 7.2)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class MarginLiquidation:
    """The liquidation of an isolated pair at the END of the horizon: the ``debt`` (a long's quote
    D, UP; a short's base q), the ``interest`` Int of it over H at the stressed rate (UP) and the
    liquidation ``price`` on the tick toward the entry. A long whose own collateral pays the whole
    buy has no debt and no price (None: never liquidated); a price at or beyond the entry means at
    once (the buffer law refuses it)."""

    side: PositionDirection
    debt: Decimal
    interest: Decimal
    price: Decimal | None

    def __post_init__(self) -> None:
        """Amounts not negative; a price above zero, absent only for a long without debt."""
        side = _side(self.side)
        debt = _not_negative(self.debt, "the debt")
        _not_negative(self.interest, "the interest")
        if self.price is None:
            if side is PositionDirection.SHORT or debt != 0:
                raise ValueError("only a long without debt has no liquidation price")
        else:
            _positive(self.price, "the liquidation price")


def margin_liq_price_long(
    entry: MarginEntry, terms: MarginTerms, *, tick: Decimal
) -> MarginLiquidation:
    """``P_liq,L = ML* x (D + Int(D)) / q_net``, UP to the tick (toward the entry).

    Raises:
        ValueError: a SHORT entry, a tick not above zero, inputs that are not the record types.
    """
    e = _entry(entry, terms, PositionDirection.LONG)
    _positive(tick, "the tick")
    debt = _long_debt(e)
    if debt == 0:
        return MarginLiquidation(
            side=PositionDirection.LONG, debt=Decimal(0), interest=Decimal(0), price=None
        )
    interest = _interest_up(debt, e.r, e.h)
    price = e.ml * (debt + interest) / e.q_net
    return MarginLiquidation(
        side=PositionDirection.LONG,
        debt=_up(debt),
        interest=_exact(interest),
        price=_grid(price, tick, up=True),
    )


def _short_liq_exact(e: _Entry, interest: Fraction) -> Fraction:
    """``P_liq,S = K / (ML* x (q + Int(q)))`` with ``K = C_u + q x P x (1 - f)``, exactly."""
    collateral_after_sale = e.c + e.q * e.p * (1 - e.f)
    return collateral_after_sale / (e.ml * (e.q + interest))


def margin_liq_price_short(
    entry: MarginEntry, terms: MarginTerms, *, tick: Decimal
) -> MarginLiquidation:
    """``P_liq,S = K / (ML* x (q + Int(q)))``, DOWN to the tick (toward the entry).

    Raises:
        ValueError: a LONG entry, a tick not above zero, a price below the first tick, inputs that
            are not the record types.
    """
    e = _entry(entry, terms, PositionDirection.SHORT)
    _positive(tick, "the tick")
    interest = _interest_up(e.q, e.r, e.h)
    price = _grid(_short_liq_exact(e, interest), tick, up=False)
    if price <= 0:
        raise ValueError("the liquidation price falls below the first tick")
    return MarginLiquidation(
        side=PositionDirection.SHORT, debt=_exact(e.q), interest=_exact(interest), price=price
    )


def margin_buffer_ok(
    *,
    side: PositionDirection,
    price: Decimal,
    stop: Decimal,
    liquidation_price: Decimal | None,
    buffer: Decimal,
) -> CashMarginRefusal | None:
    """The buffer law, the futures rule with the same B (``LIQ_BUFFER_MULT``): long ``P_liq,L <= P
    - (B + 1) x (P - S)``, short ``P_liq,S >= P + (B + 1) x (S - P)``; else
    ``RISK.LIMIT_LIQUIDATION_BUFFER``. A long with no liquidation price (no debt) passes. Exact.

    Raises:
        ValueError: a FLAT side, a stop on the wrong side, a buffer below zero, a short without a
            liquidation price.
    """
    direction = _side(side)
    p = _positive(price, "the price")
    s = _positive(stop, "the stop")
    b = _not_negative(buffer, "the buffer")
    if direction is PositionDirection.LONG:
        if s >= p:
            raise ValueError("a long's stop lies below the entry")
        if liquidation_price is None:
            return None
        safe = _positive(liquidation_price, "the liquidation price") <= p - (b + 1) * (p - s)
    else:
        if s <= p:
            raise ValueError("a short's stop lies above the entry")
        if liquidation_price is None:
            raise ValueError("a short always has a liquidation price")
        safe = _positive(liquidation_price, "the liquidation price") >= p + (b + 1) * (s - p)
    return None if safe else CashMarginRefusal.LIMIT_LIQUIDATION_BUFFER


def margin_trade_risk_long(entry: MarginEntry, terms: MarginTerms) -> Decimal:
    """``W_long = q x [(P - S) + f x (P + S) + a x S] + Int(D) + fee_open``, UP.

    Raises:
        ValueError: a SHORT entry, inputs that are not the record types.
    """
    e = _entry(entry, terms, PositionDirection.LONG)
    loss = e.q * ((e.p - e.s) + e.f * (e.p + e.s) + e.a * e.s)
    return _up(loss + _interest_up(_long_debt(e), e.r, e.h) + e.fee_open)


def margin_trade_risk_short(entry: MarginEntry, terms: MarginTerms) -> Decimal:
    """``W_short = q x [(S - P) + f x (P + S) + a x S] + Int(q) x S + fee_open``, UP: the base
    interest is bought back at the stop.

    Raises:
        ValueError: a LONG entry, inputs that are not the record types.
    """
    e = _entry(entry, terms, PositionDirection.SHORT)
    loss = e.q * ((e.s - e.p) + e.f * (e.p + e.s) + e.a * e.s)
    base_interest = _interest_up(e.q, e.r, e.h)
    return _up(loss + base_interest * e.s + e.fee_open)


def margin_stress_long(
    entry: MarginEntry,
    terms: MarginTerms,
    *,
    stress_down: Decimal,
    liquidation_fee_rate: Decimal,
) -> Decimal:
    """``min(q x P x s_dn, C_u + lambda x D) + 2 x f x q x P + Int(D)``, UP: the loss is bounded
    by the collateral plus the liquidation fee on the debt.

    Raises:
        ValueError: a SHORT entry, a move outside [0, 1], a fee rate outside [0, 1).
    """
    e = _entry(entry, terms, PositionDirection.LONG)
    move = _share(stress_down, "the down move")
    lam = _rate(liquidation_fee_rate, "the liquidation fee rate")
    debt = _long_debt(e)
    bounded = min(e.q * e.p * move, e.c + lam * debt)
    return _up(bounded + 2 * e.f * e.q * e.p + _interest_up(debt, e.r, e.h))


def margin_stress_short(
    entry: MarginEntry,
    terms: MarginTerms,
    *,
    stress_up: Decimal,
    liquidation_fee_rate: Decimal,
) -> Decimal:
    """``min(q x P x s_up, C_u + lambda x q x P_liq,S) + 2 x f x q x P + Int(q) x P x (1 +
    s_up)``, UP. The liquidation-fee term takes ``P_liq,S`` with the exact interest (the larger
    price, the larger fee); the base interest is the rounded-up ``Int(q)``.

    Raises:
        ValueError: a LONG entry, a move below zero, a fee rate outside [0, 1).
    """
    e = _entry(entry, terms, PositionDirection.SHORT)
    move = _not_negative(stress_up, "the up move")
    lam = _rate(liquidation_fee_rate, "the liquidation fee rate")
    liquidation = _short_liq_exact(e, _interest_exact(e.q, e.r, e.h))
    bounded = min(e.q * e.p * move, e.c + lam * e.q * liquidation)
    base_interest = _interest_up(e.q, e.r, e.h)
    return _up(bounded + 2 * e.f * e.q * e.p + base_interest * e.p * (1 + move))


# ---------------------------------------------------------------------------------------------
# Margin: the debt cap with pending borrows, and the borrowable read (plan 7.2)
# ---------------------------------------------------------------------------------------------


class BorrowAsset(StrEnum):
    """Which asset a borrow is in: a long's QUOTE debt or a short's BASE coin."""

    QUOTE = "QUOTE"
    BASE = "BASE"


@dataclass(frozen=True, slots=True, kw_only=True)
class OpenLiability:
    """The liability of one open isolated pair j: the quote debt D_j and its accrued interest I_j,
    the base debt B_j and its accrued interest I_j^b, and the base's index price (given exactly
    when there is a base liability)."""

    quote_debt: Decimal
    quote_interest: Decimal
    base_debt: Decimal
    base_interest: Decimal
    index_price: Decimal | None

    def __post_init__(self) -> None:
        """Amounts not negative; an index above zero when a base liability exists."""
        _not_negative(self.quote_debt, "the quote debt")
        _not_negative(self.quote_interest, "the quote interest")
        base = _not_negative(self.base_debt, "the base debt") + _not_negative(
            self.base_interest, "the base interest"
        )
        if self.index_price is None:
            if base != 0:
                raise ValueError("a base liability needs its index price")
        else:
            _positive(self.index_price, "the index price")


@dataclass(frozen=True, slots=True, kw_only=True)
class PendingBorrow:
    """The borrow of one resting or in-flight margin entry k (or of a candidate): ``amount`` in the
    borrowed ``asset`` (sbox's own read of the pair, or until read the entry's maximum borrow,
    ``entry_borrow``), the index of a BASE borrow (None for QUOTE), and the pair's stressed
    ``hourly_rate`` and horizon ``hours``, whose ``Int`` covers it from placement."""

    asset: BorrowAsset
    amount: Decimal
    index_price: Decimal | None
    hourly_rate: Decimal
    hours: int

    def __post_init__(self) -> None:
        """An amount not negative; an index exactly for a BASE borrow; the rate and the hours."""
        if type(self.asset) is not BorrowAsset:
            raise ValueError("a borrow asset is a BorrowAsset")
        _not_negative(self.amount, "the borrowed amount")
        if self.asset is BorrowAsset.BASE:
            if self.index_price is None:
                raise ValueError("a BASE borrow needs its index price")
            _positive(self.index_price, "the index price")
        elif self.index_price is not None:
            raise ValueError("a QUOTE borrow has no index price")
        _rate(self.hourly_rate, "the hourly rate")
        _whole(self.hours, 1, MAX_INTEREST_HOURS, "the hours")


def _open_value(liability: object) -> Fraction:
    """``D_j + I_j + (B_j + I_j^b) x index``, exactly."""
    if type(liability) is not OpenLiability:
        raise ValueError("an open liability is an OpenLiability")
    value = Fraction(liability.quote_debt) + Fraction(liability.quote_interest)
    if liability.index_price is not None:
        base = Fraction(liability.base_debt) + Fraction(liability.base_interest)
        value += base * Fraction(liability.index_price)
    return value


def _pending_value(borrow: object) -> Fraction:
    """``(D_k + Int(D_k)) x price`` (price 1 for a QUOTE borrow), with ``Int`` rounded up."""
    if type(borrow) is not PendingBorrow:
        raise ValueError("a pending borrow is a PendingBorrow")
    amount = Fraction(borrow.amount)
    interest = _interest_up(amount, Fraction(borrow.hourly_rate), borrow.hours)
    price = _ONE if borrow.index_price is None else Fraction(borrow.index_price)
    return (amount + interest) * price


def open_liability_value(liability: OpenLiability) -> Decimal:
    """One open pair's ``D_j + I_j + (B_j + I_j^b) x index``, UP.

    Raises:
        ValueError: ``liability`` is not an OpenLiability.
    """
    return _up(_open_value(liability))


def pending_liability_value(borrow: PendingBorrow) -> Decimal:
    """One pending borrow's ``(D_k + Int(D_k)) x price``, UP.

    Raises:
        ValueError: ``borrow`` is not a PendingBorrow.
    """
    return _up(_pending_value(borrow))


def debt_headroom(
    *,
    open_liabilities: Sequence[OpenLiability],
    pending: Sequence[PendingBorrow],
    max_debt_share: Decimal,
    equity: Decimal,
) -> Decimal:
    """``margin.max_debt_share x E_v - sum(open liabilities) - sum(pending borrows with their
    interest reserve)`` (0 when that is negative), DOWN: the liability a new margin entry may
    still add (plan 7.2, in core and in sbox).

    Raises:
        ValueError: a record of the wrong type, a share outside [0, 1], an equity below zero.
    """
    cap = _share(max_debt_share, "the debt share") * _not_negative(equity, "the equity")
    open_sum = _sum([_open_value(liability) for liability in open_liabilities])
    pending_sum = _sum([_pending_value(borrow) for borrow in pending])
    used = open_sum + pending_sum
    return _down(max(_ZERO, cap - used))


def debt_ok(candidate: PendingBorrow, *, headroom: Decimal) -> LimitCheck:
    """The candidate's borrow with its interest reserve within ``debt_headroom``:
    ``RISK.LIMIT_LIABILITY``.

    Raises:
        ValueError: ``candidate`` is not a PendingBorrow, a headroom below zero.
    """
    need = pending_liability_value(candidate)
    room = _down(_not_negative(headroom, "the headroom"))
    return _check(need, room, CashMarginRefusal.LIMIT_LIABILITY)


def entry_borrow(
    entry: MarginEntry, terms: MarginTerms, *, index_price: Decimal | None = None
) -> PendingBorrow:
    """The maximum borrow of an entry, counted from its placement until sbox reads the pair: a
    long's quote ``D = q x P x (1 + f) - C_u`` (UP), a short's base q at ``index_price``.

    Raises:
        ValueError: inputs that are not the record types; a short without, or a long with, an index.
    """
    if type(entry) is not MarginEntry or type(terms) is not MarginTerms:
        raise ValueError("entry_borrow takes a MarginEntry and its MarginTerms")
    short = entry.side is PositionDirection.SHORT
    return PendingBorrow(
        asset=BorrowAsset.BASE if short else BorrowAsset.QUOTE,
        amount=margin_debt(entry),
        index_price=index_price,
        hourly_rate=terms.hourly_rate,
        hours=terms.hours,
    )


def borrow_available(*, need: Decimal, borrowable: Decimal) -> LimitCheck:
    """The venue's borrowable read covers the whole borrow (no partial borrow):
    ``RISK.BORROW_UNAVAILABLE``. Exact amounts.

    Raises:
        ValueError: an amount below zero.
    """
    want = _exact(_not_negative(need, "the borrow need"))
    room = _exact(_not_negative(borrowable, "the borrowable amount"))
    return _check(want, room, CashMarginRefusal.BORROW_UNAVAILABLE)


# ---------------------------------------------------------------------------------------------
# ML*: each venue's liquidation ratio converted to an assets-to-liabilities level (plan 7.2)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class MarginLevelRow:
    """One row of a venue's leverage-tiered liquidation level (Binance isolated: the margin level,
    assets / liabilities, of pairs up to ``max_leverage``; the rows themselves are FV9's,
    VERIFY)."""

    max_leverage: int
    level: Decimal

    def __post_init__(self) -> None:
        """A leverage of at least 1 and a level above 1."""
        _whole(self.max_leverage, 1, MAX_LEVERAGE_REQUEST, "the row's leverage")
        _level(self.level, "the row's level")


def leverage_tier_ml(*, leverage: Decimal, rows: Sequence[MarginLevelRow]) -> Decimal:
    """Binance's isolated liquidation level for ``L_m``: the row of L_m rounded UP to the next
    tier (plan 7.2, DOC BN P2/P3). Binance's margin level already is assets / liabilities.

    Raises:
        ValueError: a leverage not above zero, no rows, rows not strictly rising in leverage, or a
            leverage above the last row.
    """
    lm = _positive(leverage, "the leverage")
    table = tuple(rows)
    if not table or any(type(row) is not MarginLevelRow for row in table):
        raise ValueError("the level table is a non-empty sequence of MarginLevelRow")
    tiers = [row.max_leverage for row in table]
    if any(lower >= upper for lower, upper in pairwise(tiers)):
        raise ValueError("the rows rise strictly in leverage")
    for row in table:
        if lm <= row.max_leverage:
            return row.level
    raise ValueError("the leverage is above the last row")


class OkxFeeBasis(StrEnum):
    """What OKX's isolated-margin liquidation fee is charged on (UNVERIFIED, U-FV-34)."""

    LIABILITY = "LIABILITY"
    POSITION_VALUE = "POSITION_VALUE"
    UNVERIFIED = "UNVERIFIED"


def _okx_terms(mmr_tier: object, fee_rate: object, fee_basis: object) -> tuple[Fraction, Fraction]:
    mmr = _positive(mmr_tier, "the tier's maintenance rate")
    if mmr >= 1:
        raise ValueError("the tier's maintenance rate lies in (0, 1)")
    if type(fee_basis) is not OkxFeeBasis:
        raise ValueError("a fee basis is an OkxFeeBasis")
    return mmr, _rate(fee_rate, "the liquidation fee rate")


def okx_ml_equivalent(
    *, mmr_tier: Decimal, fee_rate: Decimal, fee_basis: OkxFeeBasis, leverage: Decimal
) -> Decimal:
    """``ML*_OKX = 1 + mmr_tier + lambda_eff``, UP to ``RATIO_QUANTUM``: OKX starts liquidating at
    equity = maintenance margin + liquidation fee, not at zero equity, so ML*_OKX is above 1.

    LIABILITY: ``lambda_eff = lambda``, whatever L_m is (a long whose own collateral covers q x P
    but not its fee borrows the fee at an L_m at or below 1). POSITION_VALUE: the plan's ``lambda x
    L_m / (L_m - 1)``, which needs L_m above 1, never below the exact long level ``(1 + mmr_tier) /
    (1 - lambda)``. UNVERIFIED: the larger of the two. ``leverage`` is L_m or a value below it
    (``margin_leverage``).

    Raises:
        ValueError: a maintenance rate outside (0, 1), a fee rate outside [0, 1), a leverage not
            above zero, or at or below 1 on the POSITION_VALUE and UNVERIFIED readings, a basis that
            is not an OkxFeeBasis.
    """
    mmr, lam = _okx_terms(mmr_tier, fee_rate, fee_basis)
    lm = _positive(leverage, "the leverage")
    on_liability = 1 + mmr + lam
    if fee_basis is OkxFeeBasis.LIABILITY:
        level = on_liability
    else:
        if lm <= 1:
            raise ValueError("the position-value reading needs a leverage L_m above 1")
        level = max(1 + mmr + lam * lm / (lm - 1), (1 + mmr) / (1 - lam))
        if fee_basis is OkxFeeBasis.UNVERIFIED:
            level = max(on_liability, level)
    return _grid(level, RATIO_QUANTUM, up=True)


def _okx_ratio(
    side: PositionDirection,
    assets: Fraction,
    liability: Fraction,
    mmr: Fraction,
    lam: Fraction,
    basis: OkxFeeBasis,
    price: Fraction,
) -> Fraction:
    if side is PositionDirection.LONG:
        equity = assets * price - liability
        maintenance = liability * mmr
        fee = lam * (liability if basis is OkxFeeBasis.LIABILITY else assets * price)
    else:
        owed = liability * price
        equity = assets - owed
        maintenance = owed * mmr
        fee = lam * owed
    return equity / (maintenance + fee)


def okx_margin_ratio(
    *,
    side: PositionDirection,
    assets: Decimal,
    liability: Decimal,
    mmr_tier: Decimal,
    fee_rate: Decimal,
    fee_basis: OkxFeeBasis,
    price: Decimal,
) -> Decimal:
    """OKX's own isolated margin ratio ``equity / (mmr + liquidation fee)`` at ``price``, with
    ``mmr = |liability + interest| x mmr_tier`` valued at the price; OKX liquidates at 1 (100 %).
    DOWN to ``RATIO_QUANTUM``.

    A long holds ``assets`` of base and owes ``liability`` of quote (interest included); a short
    holds ``assets`` of quote and owes ``liability`` of base. UNVERIFIED takes the smaller ratio of
    the two bases (the nearer liquidation).

    Raises:
        ValueError: a FLAT side, assets below zero, a liability or a price not above zero, or as
            ``okx_ml_equivalent``.
    """
    direction = _side(side)
    mmr, lam = _okx_terms(mmr_tier, fee_rate, fee_basis)
    held = _not_negative(assets, "the assets")
    owed = _positive(liability, "the liability")
    at = _positive(price, "the price")
    if fee_basis is OkxFeeBasis.UNVERIFIED:
        ratio = min(
            _okx_ratio(direction, held, owed, mmr, lam, basis, at)
            for basis in (OkxFeeBasis.LIABILITY, OkxFeeBasis.POSITION_VALUE)
        )
    else:
        ratio = _okx_ratio(direction, held, owed, mmr, lam, fee_basis, at)
    return _grid(ratio, RATIO_QUANTUM, up=False)


def _kraken_stop(margin_stop: object, used_margin: object) -> Fraction:
    """``margin_stop x used margin``: the equity at which Kraken liquidates."""
    stop = _positive(margin_stop, "the margin stop")
    if stop > 1:
        raise ValueError("the margin stop lies in (0, 1]")
    return stop * _positive(used_margin, "the used margin")


def kraken_ml_long(*, margin_stop: Decimal, used_margin: Decimal, liability: Decimal) -> Decimal:
    """A long's ML* from Kraken's margin_stop (equity / used margin, 40 % DOC KR P10): liquidation
    at ``equity = margin_stop x used margin`` gives ``1 + margin_stop x used margin / L``, UP.
    ``liability`` is the quote debt the level applies to (D + Int(D) gives Kraken's own price, a
    smaller one a price nearer the entry).

    Raises:
        ValueError: a margin stop outside (0, 1], a used margin or a liability not above zero.
    """
    floor_equity = _kraken_stop(margin_stop, used_margin)
    return _grid(1 + floor_equity / _positive(liability, "the liability"), RATIO_QUANTUM, up=True)


def kraken_ml_short(*, margin_stop: Decimal, used_margin: Decimal, assets: Decimal) -> Decimal:
    """A short's ML* from Kraken's margin_stop: with K the quote it holds, liquidation at ``K -
    owed = margin_stop x used margin`` gives ``K / (K - margin_stop x used margin)``, UP.

    Raises:
        ValueError: a margin stop outside (0, 1], a used margin not above zero, or assets not above
            the liquidation equity.
    """
    floor_equity = _kraken_stop(margin_stop, used_margin)
    held = _positive(assets, "the assets")
    if held <= floor_equity:
        raise ValueError("the assets lie above the liquidation equity")
    return _grid(held / (held - floor_equity), RATIO_QUANTUM, up=True)


def kraken_margin_level(
    *,
    side: PositionDirection,
    assets: Decimal,
    liability: Decimal,
    used_margin: Decimal,
    price: Decimal,
) -> Decimal:
    """Kraken's own margin level ``equity / used margin`` at ``price`` (liquidation at its
    margin_stop), DOWN to ``RATIO_QUANTUM``; assets and liability as ``okx_margin_ratio``.

    Raises:
        ValueError: a FLAT side, assets below zero, a liability, a used margin or a price not above
            zero.
    """
    direction = _side(side)
    held = _not_negative(assets, "the assets")
    owed = _positive(liability, "the liability")
    at = _positive(price, "the price")
    used = _positive(used_margin, "the used margin")
    equity = held * at - owed if direction is PositionDirection.LONG else held - owed * at
    return _grid(equity / used, RATIO_QUANTUM, up=False)
