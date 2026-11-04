"""The arithmetic of the ceiling guard: exact rationals inside, one directed rounding outside.

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1, "Notation per venue v (Decimal;
    losses rounded up, equity and headroom rounded down)" and the USD-pool conversion through the
    guard's own PF_USDTUSD index p), section 6.D ("Over all venues": conv, USDT_USD_BASIS_B and
    p_last) and task SI1 ("Decimal context precision 34; losses rounded with ROUND_CEILING; equity
    and headroom with ROUND_FLOOR").
Filled in: task SI1 of the SAFE BOX plan (the pure guard kernel).

Every input amount is a finite ``Decimal`` (``bool``, ``int`` and ``float`` are refused: a float
has no exact decimal value and a bool is not an amount). A formula is evaluated on exact
``Fraction`` values and rounded ONCE, to 34 significant digits: a loss, a reserve or an exposure
with ROUND_CEILING (``up``) and an equity, a budget or a headroom with ROUND_FLOOR (``down``). The
rounding is therefore always in the guard's favour and never accumulates.

Pure: no I/O, no clock, no import outside the standard library.
"""

from dataclasses import dataclass
from decimal import (
    ROUND_CEILING,
    ROUND_FLOOR,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
)
from enum import StrEnum
from fractions import Fraction
from typing import Final

PRECISION: Final = 34
"""si-design SI1: the Decimal context precision of every guard figure."""
LOSS_CONTEXT: Final = Context(
    prec=PRECISION, rounding=ROUND_CEILING, traps=[InvalidOperation, DivisionByZero, Overflow]
)
"""Losses, reserves and exposures round toward +infinity (GR-1 Notation)."""
EQUITY_CONTEXT: Final = Context(
    prec=PRECISION, rounding=ROUND_FLOOR, traps=[InvalidOperation, DivisionByZero, Overflow]
)
"""Equity, budgets and headroom round toward -infinity (GR-1 Notation)."""
ZERO: Final = Fraction(0)
ONE: Final = Fraction(1)


class GuardInputError(ValueError):
    """An input the guard cannot judge. The caller refuses the request (fail closed)."""


def rational(value: object, name: str) -> Fraction:
    """The exact value of a finite ``Decimal``; anything else is refused."""
    if type(value) is not Decimal or not value.is_finite():
        raise GuardInputError(f"{name} must be a finite Decimal")
    return Fraction(value)


def nonnegative(value: object, name: str) -> Fraction:
    """A finite ``Decimal`` that is at least zero."""
    number = rational(value, name)
    if number < 0:
        raise GuardInputError(f"{name} must not be negative")
    return number


def positive(value: object, name: str) -> Fraction:
    """A finite ``Decimal`` above zero."""
    number = rational(value, name)
    if number <= 0:
        raise GuardInputError(f"{name} must be positive")
    return number


def unit_share(value: object, name: str) -> Fraction:
    """A finite ``Decimal`` in [0, 1] (a fraction of equity, a fee rate)."""
    number = nonnegative(value, name)
    if number > 1:
        raise GuardInputError(f"{name} must lie in [0, 1]")
    return number


def whole(value: object, name: str, minimum: int = 0) -> int:
    """A native ``int`` (never a ``bool``) of at least ``minimum``."""
    if type(value) is not int or value < minimum:
        raise GuardInputError(f"{name} must be an int of at least {minimum}")
    return value


def exact_decimal(value: Fraction) -> Decimal:
    """An exact terminating rational as a Decimal, without the ambient Decimal context.

    This is for input prices, lot quantities and exact intermediate pool PnL, not for a
    rounded monetary answer. Money answers still use up/down at precision 34. Only factors
    two and five may occur in the denominator of a terminating decimal.
    """
    if type(value) is not Fraction:
        raise GuardInputError("exact_decimal needs a Fraction")
    remaining = value.denominator
    twos = 0
    while remaining % 2 == 0:
        remaining //= 2
        twos += 1
    fives = 0
    while remaining % 5 == 0:
        remaining //= 5
        fives += 1
    if remaining != 1:
        raise GuardInputError("the Fraction does not have a terminating decimal")
    places = max(twos, fives)
    coefficient = abs(value.numerator) * 2 ** (places - twos) * 5 ** (places - fives)
    digits = tuple(int(character) for character in str(coefficient))
    return Decimal((int(value.numerator < 0), digits, -places))


def up(value: Fraction) -> Decimal:
    """``value`` rounded toward +infinity to 34 significant digits (a loss or a reserve)."""
    return LOSS_CONTEXT.divide(Decimal(value.numerator), Decimal(value.denominator))


def down(value: Fraction) -> Decimal:
    """``value`` rounded toward -infinity to 34 significant digits (equity or headroom)."""
    return EQUITY_CONTEXT.divide(Decimal(value.numerator), Decimal(value.denominator))


class Side(StrEnum):
    """The side of a position or of the position an order opens (GR-1: side +1 long, -1 short)."""

    LONG = "LONG"
    SHORT = "SHORT"

    @property
    def sign(self) -> int:
        """+1 for a long, -1 for a short."""
        return 1 if self is Side.LONG else -1


def at_or_tighter(side: Side, price: Fraction, reference: Fraction) -> bool:
    """True if a stop at ``price`` is at or tighter than one at ``reference`` for ``side``.

    A long's stop is below the price, so tighter means higher; a short's is above, so lower.
    """
    return price >= reference if side is Side.LONG else price <= reference


def on_loss_side(side: Side, stop: Fraction, price: Fraction) -> bool:
    """True if ``stop`` lies strictly on the loss side of ``price`` (GR-1 G4 STOP_SIDE)."""
    return stop < price if side is Side.LONG else stop > price


@dataclass(frozen=True, slots=True, kw_only=True)
class UsdFactors:
    """The factors that bring a USD-pool amount into the cross-venue sums (si 4.5, 6.D conv).

    ``equity`` multiplies an equity (min(1, 1/p)); ``loss`` multiplies an exposure or a loss
    (max(1, 1/p)). A USDT pool uses (1, 1).
    """

    equity: Fraction
    loss: Fraction


PAR: Final = UsdFactors(equity=ONE, loss=ONE)
"""The factors of a USDT (or USDC) pool, and of a USD pool at p = 1."""


def usd_factors(*, p_last: Decimal | None, fresh: bool, basis: Decimal) -> UsdFactors:
    """conv for G9's headroom (6.D "Over all venues").

    With a fresh p: equity x min(1, 1/p), loss x max(1, 1/p). With p older than 120 s, or none
    since start: the worse of the worst case within USDT_USD_BASIS_B (equity 1/(1 + B), loss
    1/(1 - B)) and the factor at p_last.
    """
    b = unit_share(basis, "basis")
    if b >= 1:
        raise GuardInputError("basis must lie below one")
    if p_last is None:
        if fresh:
            raise GuardInputError("a fresh FX view needs its price p")
        return UsdFactors(equity=1 / (1 + b), loss=1 / (1 - b))
    p = positive(p_last, "p_last")
    at_p = UsdFactors(equity=min(ONE, 1 / p), loss=max(ONE, 1 / p))
    if fresh:
        return at_p
    return UsdFactors(equity=min(at_p.equity, 1 / (1 + b)), loss=max(at_p.loss, 1 / (1 - b)))


def latch_factors(p_last: Decimal | None) -> UsdFactors:
    """conv for the total latch and its B2: judged at p_last, par if no fresh p since start."""
    if p_last is None:
        return PAR
    p = positive(p_last, "p_last")
    return UsdFactors(equity=min(ONE, 1 / p), loss=max(ONE, 1 / p))
