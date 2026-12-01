"""Protection as the guard counts it: VALID_STOP, COVER, S*_pos and X_pos.

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1 Notation: "VALID_STOP (ATK-03,
    QR-07)", "Cover and S*_pos (QR-01, QR-06)", "X_pos"; G14 PROTECTION FLOOR (1), (2), (5) and
    (6); B4's distance rule), section 6.D (KRAKEN: A_v with no known stop; B4 on
    liquidation_threshold) and task SI1 (the public names valid_stop, cover, s_star, x_pos; the
    mutation "B4 measured against the declared S instead of S*_pos": B4's arithmetic lives here,
    SI6's backstop runs it).
Filled in: task SI1 of the SAFE BOX plan (the pure guard kernel).

The venue forms are pinned by SI2 (data/allowlist/<venue>.json ``protect_forms``); this module
sees a conditional order already normalised to its properties (``Conditional``): which side it
closes, its kind, its execution, its trigger source, its trigger, its quantity or whole flag and
its flags. Only an acknowledged STOP that executes at MARKET on a MARK trigger, one-way, without
expiry, activation gate or price protection, reduce-only, on the loss side of the guard's mark
and at or tighter than the declared stop is a VALID_STOP. Every other reduce-only conditional
stays allowed as RISK_REDUCING but NEVER counts as protection.

Pure: no I/O, no clock (time is an input), no import outside the standard library and this
package.
"""

import math
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Final

from trader_safebox.guard.money import (
    ZERO,
    GuardInputError,
    Side,
    at_or_tighter,
    down,
    exact_decimal,
    nonnegative,
    on_loss_side,
    positive,
    rational,
    unit_share,
    up,
    whole,
)

NS_PER_SECOND: Final = 1_000_000_000
GROWTH_GRACE_NS: Final = 10 * NS_PER_SECOND
"""si 4.5 X_pos and G14 (5): for 10 s after a fill that grew a position, its uncovered quantity
counts at W to S; after 10 s without whole cover, entries on the venue are refused."""
TWO: Final = Fraction(2)


class StopKind(StrEnum):
    """The kind of a reduce-only conditional, after the venue form is normalised (SI2)."""

    STOP = "STOP"
    TAKE_PROFIT = "TAKE_PROFIT"
    TRAILING = "TRAILING"


class StopExecution(StrEnum):
    """How a triggered conditional executes."""

    MARKET = "MARKET"
    LIMIT = "LIMIT"


class TriggerSource(StrEnum):
    """The price a conditional triggers on."""

    MARK = "MARK"
    LAST = "LAST"
    CONTRACT = "CONTRACT"
    INDEX = "INDEX"


@dataclass(frozen=True, slots=True, kw_only=True)
class Conditional:
    """One conditional order of ours on a position, as sbox's own view shows it.

    ``closes`` is the side of the position it reduces (a SELL stop closes a LONG). ``trigger``
    None or zero is a cancel sentinel, never a price (Bybit stopLoss "0", OKX newSlTriggerPx "0").
    ``whole`` is closePosition, Bybit tpslMode Full or OKX closeFraction 1; otherwise
    ``quantity`` is its size in the position's unit. ``acknowledged``: sbox's own signed response
    or private stream shows it live.
    """

    client_id: str
    closes: Side
    kind: StopKind
    execution: StopExecution
    trigger_source: TriggerSource
    trigger: Decimal | None
    quantity: Decimal | None
    whole: bool
    reduce_only: bool
    price_protect: bool
    activation: bool
    expires: bool
    one_way: bool
    acknowledged: bool
    exchange_id: str | None = None

    def __post_init__(self) -> None:
        if self.whole == (self.quantity is not None):
            raise GuardInputError("a conditional has a quantity or the whole flag, not both")
        if self.quantity is not None:
            positive(self.quantity, "conditional quantity")
        if self.trigger is not None:
            nonnegative(self.trigger, "trigger")


def is_cancel_sentinel(order: Conditional) -> bool:
    """A zero or empty stop value is a CANCEL, never a tightening (GR-1 Effect)."""
    return order.trigger is None or order.trigger == 0


def _protect_form(order: Conditional, *, side: Side, declared_stop: Decimal) -> bool:
    """The VALID_STOP conditions that do not depend on the mark: the pinned protect form
    (opposite side, one-way, no expiry, market on a mark trigger, no activation gate, no price
    protection, reduce-only or whole, acknowledged) at or tighter than the declared stop."""
    if is_cancel_sentinel(order) or order.trigger is None:
        return False
    form = (
        order.closes is side
        and order.kind is StopKind.STOP
        and order.execution is StopExecution.MARKET
        and order.trigger_source is TriggerSource.MARK
        and not order.price_protect
        and not order.activation
        and not order.expires
        and order.one_way
        and order.acknowledged
        and (order.reduce_only or order.whole)
    )
    trigger = Fraction(order.trigger)
    return form and at_or_tighter(side, trigger, positive(declared_stop, "declared_stop"))


def valid_stop(order: Conditional, *, side: Side, declared_stop: Decimal, mark: Decimal) -> bool:
    """VALID_STOP of a ``side`` position (si 4.5, ATK-03, QR-07): ALL of the conditions hold,
    the trigger on the loss side of the guard's mark included (a new stop: gate.replace_stop)."""
    if not _protect_form(order, side=side, declared_stop=declared_stop) or order.trigger is None:
        return False
    return on_loss_side(side, Fraction(order.trigger), positive(mark, "mark"))


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldPosition:
    """One open position of ours as sbox's own view shows it.

    ``qty`` is the base quantity (linear) or the number of contracts (inverse, with
    ``contract_size`` CS in USD). ``s_star`` is S*_pos as persisted (table s_star); ``grew_at_ns``
    is the exchange-corrected time of the last fill that grew it (its first fill included).
    """

    symbol: str
    side: Side
    qty: Decimal
    entry: Decimal
    contract_size: Decimal | None
    declared_stop: Decimal
    s_star: Decimal
    stops: tuple[Conditional, ...]
    mark: Decimal
    isolated_margin_usd: Decimal
    liquidation_fee_usd: Decimal
    grew_at_ns: int
    whole_close_in_flight: bool

    def __post_init__(self) -> None:
        for name in ("qty", "entry", "declared_stop", "s_star", "mark"):
            positive(getattr(self, name), name)
        if self.contract_size is not None:
            positive(self.contract_size, "contract_size")
        nonnegative(self.isolated_margin_usd, "isolated_margin_usd")
        nonnegative(self.liquidation_fee_usd, "liquidation_fee_usd")
        whole(self.grew_at_ns, "grew_at_ns")
        if not at_or_tighter(self.side, Fraction(self.s_star), Fraction(self.declared_stop)):
            raise GuardInputError("S*_pos is never looser than the declared stop")


def valid_stops(
    position: HeldPosition, stops: tuple[Conditional, ...] | None = None
) -> list[Conditional]:
    """The stops of ``stops`` (default: the position's own) that count as its protection.

    An acknowledged VALID_STOP keeps counting when the mark has since moved through it: X_pos then
    uses the mark (GR-1 X_pos), and B1 (c) closes the position if it stays open for 15 s.
    """
    return [
        order
        for order in (position.stops if stops is None else stops)
        if _protect_form(order, side=position.side, declared_stop=position.declared_stop)
    ]


def cover(
    position: HeldPosition, at_price: Decimal, stops: tuple[Conditional, ...] | None = None
) -> Fraction | None:
    """COVER at ``at_price``: the quantity of the VALID_STOPs at or tighter than it; None when a
    whole-position form (closePosition, tpslMode Full, closeFraction 1) is among them."""
    price = positive(at_price, "at_price")
    total = ZERO
    for order in valid_stops(position, stops):
        if order.trigger is None or not at_or_tighter(
            position.side, Fraction(order.trigger), price
        ):
            continue
        if order.whole or order.quantity is None:
            return None
        total += Fraction(order.quantity)
    return total


def has_whole_cover(
    position: HeldPosition, at_price: Decimal, stops: tuple[Conditional, ...] | None = None
) -> bool:
    """WHOLE COVER at ``at_price``: the cover sums to at least the position quantity."""
    quantity = cover(position, at_price, stops)
    return quantity is None or quantity >= Fraction(position.qty)


def s_star(position: HeldPosition, stops: tuple[Conditional, ...] | None = None) -> Decimal:
    """S*_pos: starts at the declared stop and moves only tighter, to the tightest X with whole
    cover (re-evaluated after every fill and every amend). It never moves looser here: only a
    RISK_INCREASING request admitted under G14 (3) moves it looser."""
    current = Fraction(position.s_star)
    best = current
    for order in valid_stops(position, stops):
        if order.trigger is None:
            continue
        price = Fraction(order.trigger)
        tighter = at_or_tighter(position.side, price, best) and price != best
        if tighter and has_whole_cover(position, exact_decimal(price), stops):
            best = price
    return position.s_star if best == current else exact_decimal(best)


def _exit_price(position: HeldPosition, star: Fraction) -> Fraction:
    """S*_pos, or the mark when the mark is already through S*_pos."""
    mark = Fraction(position.mark)
    through = mark <= star if position.side is Side.LONG else mark >= star
    return mark if through else star


def _realised_at(
    position: HeldPosition,
    quantity: Fraction,
    exit_price: Fraction,
    fee: Fraction,
    slip: Fraction,
) -> Fraction:
    """The PnL ``quantity`` realises at ``exit_price``, net of the exit costs.

    Linear: side q (X - P) - f_v q X - a q X (the exit fee and the slippage a x S* x q).
    Inverse (the coin PnL valued at the exit, QR-10 analogue): side n CS (X - P) / P - n CS (2 f_v
    + a); the plan's own coin-pool golden (QR2-15: X 19.80 for 15 BTCUSD at 80,000 to 79,200)
    fixes the inverse fee term at 2 f_v, which is the conservative reading.
    """
    entry, sign = Fraction(position.entry), position.side.sign
    if position.contract_size is None:
        return sign * quantity * (exit_price - entry) - (fee + slip) * quantity * exit_price
    usd = quantity * Fraction(position.contract_size)
    return sign * usd * (exit_price - entry) / entry - usd * (TWO * fee + slip)


def _w_unit(position: HeldPosition, fee: Fraction, slip: Fraction) -> Fraction:
    """W per unit of quantity to the declared stop S (linear or inverse)."""
    entry, stop = Fraction(position.entry), Fraction(position.declared_stop)
    if position.contract_size is None:
        return abs(entry - stop) + fee * (entry + stop) + slip * stop
    return Fraction(position.contract_size) * (
        abs(entry - stop) / min(entry, stop) + TWO * fee + slip
    )


def x_pos(position: HeldPosition, *, f_v: Decimal, a: Decimal, now_ns: int) -> Decimal:
    """X_pos: the PnL the position realises if it closes at S*_pos, rounded down (a loss is
    negative). The part of its quantity without whole cover at S*_pos counts as -(its share of
    the isolated margin + the liquidation fee), or, for 10 s after a fill that grew it, at W to
    S. A partial stop never moves S*_pos and never gives whole cover."""
    fee, slip = unit_share(f_v, "f_v"), unit_share(a, "a")
    qty, star = Fraction(position.qty), Fraction(position.s_star)
    covered = cover(position, position.s_star)
    covered_qty = qty if covered is None else min(qty, covered)
    if covered_qty == qty:
        return down(_realised_at(position, qty, _exit_price(position, star), fee, slip))
    if covered_qty > 0:
        realised = _realised_at(position, covered_qty, _exit_price(position, star), fee, slip)
    else:
        realised = ZERO
    open_qty = qty - covered_qty
    if whole(now_ns, "now_ns") - position.grew_at_ns < GROWTH_GRACE_NS:
        lost = open_qty * _w_unit(position, fee, slip)
    else:
        lost = (
            (
                rational(position.isolated_margin_usd, "isolated_margin")
                + rational(position.liquidation_fee_usd, "liquidation_fee")
            )
            * open_qty
            / qty
        )
    return down(realised - lost)


def unprotected(position: HeldPosition, now_ns: int) -> bool:
    """G14 (5): 10 s after a fill that grew it, the position still has no whole VALID_STOP cover
    at S*_pos and no whole-position reduce-only close of ours is in flight."""
    if position.whole_close_in_flight:
        return False
    late = whole(now_ns, "now_ns") - position.grew_at_ns >= GROWTH_GRACE_NS
    return late and not has_whole_cover(position, position.s_star)


def cover_kept(position: HeldPosition, after: tuple[Conditional, ...]) -> bool:
    """G14 (3): after a cancel or amend, cover at or tighter than S*_pos still sums to at least
    the whole quantity, or a whole-position reduce-only close of ours is in flight."""
    return position.whole_close_in_flight or has_whole_cover(position, position.s_star, after)


def whole_cover_price(position: HeldPosition, after: tuple[Conditional, ...]) -> Decimal | None:
    """The tightest price with whole VALID_STOP cover among ``after`` (G14 (3): where S*_pos moves
    when a looser change is admitted), or None when no price has whole cover."""
    prices = sorted(
        {Fraction(order.trigger) for order in valid_stops(position, after) if order.trigger},
        reverse=position.side is Side.LONG,
    )
    for price in prices:
        if has_whole_cover(position, exact_decimal(price), after):
            return exact_decimal(price)
    return None


def loss_to_price_exact(
    position: HeldPosition, price: Decimal, *, f_v: Decimal, a: Decimal
) -> Fraction:
    """The loss (>= 0) of the whole position closed at ``price`` (G14 (3)'s re-evaluation of G9 at
    a new whole-cover price, and B4's distance), net of exit fee and slippage."""
    fee, slip = unit_share(f_v, "f_v"), unit_share(a, "a")
    pnl = _realised_at(position, Fraction(position.qty), positive(price, "price"), fee, slip)
    return max(ZERO, -pnl)


def loss_to_price(position: HeldPosition, price: Decimal, *, f_v: Decimal, a: Decimal) -> Decimal:
    """``loss_to_price_exact`` rounded up."""
    return up(loss_to_price_exact(position, price, f_v=f_v, a=a))


# ---------------------------------------------------------------------------------------------
# B4 LIQ_BUFFER's arithmetic (4.5 backstops, QR-08, QR2-07; 6.D B4). SI6's backstop runs it: the
# two reads at least 10 s apart, the per-position lock, the placement and the attribution.
# ---------------------------------------------------------------------------------------------


def b4_breached(position: HeldPosition, *, liquidation_price: Decimal, buffer_mult: int) -> bool:
    """One read of B4's trigger: the venue's liquidation price (KRAKEN: liquidation_threshold)
    lies less than B x abs(entry - S*_pos) beyond S*_pos. Measured against S*_pos, never the
    declared stop, and never when S*_pos is at or beyond the entry (QR2-07)."""
    b = whole(buffer_mult, "buffer_mult", 1)
    sign = position.side.sign
    entry, star = Fraction(position.entry), Fraction(position.s_star)
    distance = sign * (entry - star)
    if distance <= 0:
        return False
    beyond = sign * (star - positive(liquidation_price, "liquidation_price"))
    return beyond < b * distance


def b4_stop(
    position: HeldPosition, *, liquidation_price: Decimal, buffer_mult: int, tick: Decimal
) -> Decimal | None:
    """B4's new VALID_STOP S': abs(entry - S') = abs(entry - LP_venue) / (B + 1), rounded to the
    tick toward the entry; None unless S' is tighter than S*_pos (B4 then places nothing)."""
    b = whole(buffer_mult, "buffer_mult", 1)
    step = positive(tick, "tick")
    entry, star = Fraction(position.entry), Fraction(position.s_star)
    gap = abs(entry - positive(liquidation_price, "liquidation_price")) / (b + 1)
    ticks = (entry - position.side.sign * gap) / step
    price = (math.ceil(ticks) if position.side is Side.LONG else math.floor(ticks)) * step
    if price == star or not at_or_tighter(position.side, price, star):
        return None
    return exact_decimal(price)


def b4_mark_through(position: HeldPosition, stop: Decimal) -> bool:
    """True if the mark is already at or through B4's S': B4 then closes reduce-only as B1 does
    instead of placing the stop."""
    return _exit_price(position, positive(stop, "stop")) == Fraction(position.mark)
