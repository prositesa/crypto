"""Independent Fraction re-evaluations of the OP15 rules (plan law L10: expected values come from
reference implementations under tests/, never from product output).

Each function restates one rule of .cache/p10-design/PLAN.md OP15 (with the decisions of
``trader_domain.manage_eval``'s docstring) in plain rationals and takes a different path from
the product: rounding by ``divmod`` instead of floor and ceil, the break-even level as an
offset instead of a product, the callback through the decimal module's own half-even quantize,
the take-profit ladder as an explicit loop over integer step counts, the liquidation restore by
walking ticks. Nothing here imports ``trader_domain.manage_eval``.
"""

from decimal import ROUND_HALF_EVEN, Context, Decimal
from fractions import Fraction

_TENTH = Decimal("0.1")
_CTX = Context(prec=60)


def round_toward(level: Fraction, entry: Fraction, tick: Fraction, *, long: bool) -> Fraction:
    """The neighbouring tick of ``level`` on the entry's side (at the entry: the loss side)."""
    whole, rest = divmod(level, tick)
    if rest == 0:
        return level
    below = whole * tick
    above = below + tick
    if entry > level:
        return above
    if entry < level:
        return below
    return below if long else above


def break_even(
    entry: Fraction, cost: Fraction, atr: Fraction, tick: Fraction, *, long: bool
) -> Fraction:
    """PM-2: the entry moved by ``c_rt P_e + 0.1 ATR`` to the profit side, then rounded."""
    offset = cost * entry + atr / 10
    raw = entry + offset if long else entry - offset
    return round_toward(raw, entry, tick, long=long)


def gap_floor(mark: Fraction, atr: Fraction, spread: Fraction) -> Fraction:
    """PM-2: ``g_min`` as a fraction of the mark."""
    first = atr / (4 * mark)
    second = 3 * spread
    return max(first, second)


def admissible(stop: Fraction, mark: Fraction, floor: Fraction, *, long: bool) -> bool:
    """A stop strictly on the loss side of the mark, at least ``floor x mark`` away."""
    distance = mark - stop if long else stop - mark
    return distance > 0 and distance >= floor * mark


def chandelier(
    best: Fraction,
    multiple: Fraction,
    atr: Fraction,
    entry: Fraction,
    tick: Fraction,
    *,
    long: bool,
) -> Fraction:
    """PM-3: the chandelier level, rounded."""
    raw = best - multiple * atr if long else best + multiple * atr
    return round_toward(raw, entry, tick, long=long)


def callback_fraction(multiple: Fraction, atr: Fraction, mark: Fraction) -> Decimal:
    """PM-3: ``clamp(round1(100 m ATR / mark), 0.1, 10)`` percent as a fraction."""
    exact = 100 * multiple * atr / mark
    percent = _CTX.divide(Decimal(exact.numerator), Decimal(exact.denominator))
    rounded = percent.quantize(_TENTH, rounding=ROUND_HALF_EVEN)
    rounded = min(max(rounded, Decimal("0.1")), Decimal(10))
    return rounded / 100


def ladder(
    prices: list[Fraction],
    shares: list[Fraction],
    entry_quantity: Fraction,
    held: Fraction,
    step: Fraction,
    min_qty: Fraction,
    min_notional: Fraction,
) -> list[tuple[Fraction, Fraction, int]]:
    """PM-5 in integer step counts: floor each share of the entry quantity, merge a slice below
    a minimum into the next, clip to the quantity held, and let the last slice take a remainder
    below the minimum. Each slice comes with the number (1-based) of the last target it takes,
    merged ones included (the ladder after ``k`` used-up targets is this over the rest, numbers
    shifted by ``k``)."""

    def too_small(steps: int, price: Fraction) -> bool:
        size = steps * step
        return size < min_qty or size * price < min_notional

    left = int(held / step)
    out: list[tuple[Fraction, int, int]] = []
    pending = 0
    for number, (price, share) in enumerate(zip(prices, shares, strict=True), start=1):
        steps = int(share * entry_quantity // step) + pending
        steps = min(steps, left - sum(n for _, n, _ in out))
        pending = 0
        if steps <= 0:
            continue
        if too_small(steps, price):
            pending = steps
            continue
        out.append((price, steps, number))
    rest = left - sum(n for _, n, _ in out)
    if out and rest > 0 and too_small(rest, out[-1][0]):
        out[-1] = (out[-1][0], out[-1][1] + rest, out[-1][2])
    return [(price, steps * step, number) for price, steps, number in out]


def clamp_prices(
    prices: list[Fraction], entry: Fraction, tick: Fraction, *, long: bool
) -> list[Fraction]:
    """PM-5: a price not beyond the one before (the entry for the first) moves to the first tick
    strictly beyond it."""
    out: list[Fraction] = []
    last = entry
    for wanted in prices:
        placed = wanted
        if not (wanted > last if long else wanted < last):
            whole, rest = divmod(last, tick)
            next_long = (whole + 1) * tick
            next_short = whole * tick if rest else (whole - 1) * tick
            placed = next_long if long else next_short
        out.append(placed)
        last = placed
    return out


def activation(
    entry: Fraction, distance: Fraction, start_r: Fraction, tick: Fraction, *, long: bool
) -> Fraction:
    """PM-3: ``P_e + side x start_r x R`` on the neighbouring tick away from the entry."""
    raw = entry + start_r * distance if long else entry - start_r * distance
    whole, rest = divmod(raw, tick)
    if rest == 0:
        return raw
    return (whole + 1) * tick if long else whole * tick


def restore(price: Fraction, buffer: Fraction, tick: Fraction, *, long: bool) -> Fraction:
    """PM-1: walk ticks away from the liquidation price until the buffer is met."""
    index = int(price // tick)
    while True:
        level = index * tick
        distance = level - price if long else price - level
        if distance > 0 and distance >= buffer:
            return level
        index += 1 if long else -1


def funding_closes(
    *,
    long: bool,
    rate: Fraction,
    notional: Fraction,
    risk: Fraction,
    hard: Fraction,
    soft: Fraction,
    exit_before_next: bool,
) -> bool:
    """PM-6 at a moment inside the lead window."""
    paid = rate * notional if long else -rate * notional
    return paid >= hard * risk or (paid >= soft * risk and exit_before_next)
