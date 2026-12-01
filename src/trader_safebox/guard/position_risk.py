"""Exact risk of a temporary stop for an already-open linear position.

This pure calculation consumes only observed instrument and account facts. It does not grant
entry permission, fill missing history, place an order, or establish exchange coverage.
"""

import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction

from trader_safebox.guard.accounting import Leg, w_exact_legs
from trader_safebox.guard.economic_metadata import normalize_instrument
from trader_safebox.guard.money import (
    GuardInputError,
    Side,
    exact_decimal,
    nonnegative,
    positive,
    unit_share,
)
from trader_safebox.guard.rules import CANARY_CAP_SHARE
from trader_safebox.wire import Venue


@dataclass(frozen=True, slots=True)
class ProtectionTerms:
    """Only independently observed terms needed to protect an existing position."""

    tick: Decimal
    quantity_multiplier: Decimal
    minimum_order_quantity: Decimal | None
    minimum_price: Decimal | None
    maximum_price: Decimal | None


def _decimal(value: object, name: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise GuardInputError(f"native {name} is missing")
    try:
        number = Decimal(value)
        positive(number, name)
    except (InvalidOperation, ValueError) as error:
        raise GuardInputError(f"native {name} is invalid") from error
    return number


def protection_terms(venue: Venue, symbol: str, body: bytes) -> ProtectionTerms:  # noqa: C901, PLR0912, PLR0915 -- Keep the bounded operation together
    """Decode the venue's own catalog row; never build a full entry Instrument from it."""
    try:
        document = json.loads(body, parse_float=Decimal)
    except (ValueError, UnicodeError) as error:
        raise GuardInputError("native instrument catalog is not JSON") from error
    if not isinstance(document, dict):
        raise GuardInputError("native instrument catalog is not an object")
    if venue is Venue.BINANCE:
        rows = document.get("symbols")
    elif venue is Venue.BYBIT:
        result = document.get("result")
        if document.get("retCode") != 0 or not isinstance(result, dict):
            raise GuardInputError("native Bybit instrument catalog failed")
        if result.get("nextPageCursor") not in (None, ""):
            raise GuardInputError("native Bybit instrument result is incomplete")
        rows = result.get("list")
    elif venue is Venue.OKX:
        if document.get("code") != "0":
            raise GuardInputError("native OKX instrument catalog failed")
        rows = document.get("data")
    else:
        if document.get("result") != "success":
            raise GuardInputError("native Kraken instrument catalog failed")
        rows = document.get("instruments")
    if not isinstance(rows, list):
        raise GuardInputError("native instrument catalog has no rows")
    name = "instId" if venue is Venue.OKX else "symbol"
    matches = [row for row in rows if isinstance(row, dict) and row.get(name) == symbol]
    if len(matches) != 1:
        raise GuardInputError("native instrument is missing or repeated")
    row = matches[0]
    instrument = normalize_instrument(venue, row)
    multiplier = exact_decimal(instrument.quantity_multiplier)
    minimum: Decimal | None
    low: Decimal | None
    high: Decimal | None
    if venue is Venue.BINANCE:
        if row.get("status") != "TRADING" or not isinstance(row.get("filters"), list):
            raise GuardInputError("native Binance instrument is not trading")
        filters = row["filters"]
        price = [
            v for v in filters if isinstance(v, dict) and v.get("filterType") == "PRICE_FILTER"
        ]
        lots = [v for v in filters if isinstance(v, dict) and v.get("filterType") == "LOT_SIZE"]
        if len(price) != 1 or len(lots) != 1:
            raise GuardInputError("native Binance instrument filters are missing or repeated")
        tick = _decimal(price[0].get("tickSize"), "tickSize")
        minimum = _decimal(lots[0].get("minQty"), "minQty")
        low = _decimal(price[0].get("minPrice"), "minPrice")
        high = _decimal(price[0].get("maxPrice"), "maxPrice")
    elif venue is Venue.BYBIT:
        price_terms, lot_terms = row.get("priceFilter"), row.get("lotSizeFilter")
        if (
            row.get("status") != "Trading"
            or not isinstance(price_terms, dict)
            or not isinstance(lot_terms, dict)
        ):
            raise GuardInputError("native Bybit instrument terms are unavailable")
        tick = _decimal(price_terms.get("tickSize"), "tickSize")
        minimum = _decimal(lot_terms.get("minOrderQty"), "minOrderQty")
        low = _decimal(price_terms.get("minPrice"), "minPrice")
        high = _decimal(price_terms.get("maxPrice"), "maxPrice")
    elif venue is Venue.OKX:
        if row.get("state") != "live":
            raise GuardInputError("native OKX instrument is not live")
        tick = _decimal(row.get("tickSz"), "tickSz")
        minimum = _decimal(row.get("minSz"), "minSz")
        low = high = None
    else:
        if row.get("tradeable") is not True:
            raise GuardInputError("native Kraken instrument is not tradeable")
        tick = _decimal(row.get("tickSize"), "tickSize")
        minimum = low = high = None
    base_minimum = (
        None if minimum is None else exact_decimal(Fraction(minimum) * Fraction(multiplier))
    )
    if low is not None and high is not None and low > high:
        raise GuardInputError("native price bounds are inverted")
    return ProtectionTerms(tick, multiplier, base_minimum, low, high)


@dataclass(frozen=True, slots=True, kw_only=True)
class PositionRiskFacts:
    """The actual signed position and observed terms, with an already bounded risk fraction.

    ``quantity_multiplier`` converts native quantity to base units; the optional canary minimum
    is also in base units. The fraction applies the known user and ladder caps. Missing required
    facts are not defaulted; unknown history remains separately UNKNOWN and keeps entry on HOLD.
    """

    side: Side
    entry: Decimal
    mark: Decimal
    quantity: Decimal
    quantity_multiplier: Decimal
    tick: Decimal
    fee: Decimal
    slippage: Decimal
    equity: Decimal
    risk_fraction: Decimal
    entry_basis_proven: bool = False
    single_leg_proven: bool = False
    # When G16 is active, both are the actual ladder step and base-unit minimum order size.
    canary_step: Decimal | None = None
    minimum_order_quantity: Decimal | None = None
    known_budget_usd: Decimal | None = None
    liquidation_price: Decimal | None = None
    liquidation_buffer_mult: int | None = None
    minimum_price: Decimal | None = None
    maximum_price: Decimal | None = None


@dataclass(frozen=True, slots=True)
class TemporaryStop:
    price: Decimal
    w: Fraction
    budget: Fraction
    within_budget: bool | None
    within_liquidation_buffer: bool | None


def _ceil(value: Fraction) -> int:
    return -((-value.numerator) // value.denominator)


def _interval(
    lower: int,
    upper: int | None,
    intercept: Fraction,
    slope: Fraction,
    ceiling: Fraction,
) -> tuple[int, int | None] | None:
    """Intersect integer ticks with one exact affine W inequality."""
    if slope > 0:
        bound = (ceiling - intercept) // slope
        upper = bound if upper is None else min(upper, bound)
    elif slope < 0:
        lower = max(lower, _ceil((ceiling - intercept) / slope))
    elif intercept > ceiling:
        return None
    return None if upper is not None and lower > upper else (lower, upper)


def temporary_stop(facts: PositionRiskFacts) -> TemporaryStop:  # noqa: C901, PLR0912, PLR0915 -- Keep the bounded operation together
    """Choose a stop from observed facts and report only supported conclusions about W.

    Both sides of the supplied entry are solved with exact rational inequalities. Without proof
    that it is the relevant remaining-inventory basis, the resulting W is only an estimate; with
    basis but without individual legs it is a lower bound. A passed budget requires a proved
    single leg. The caller rechecks facts and other known limits before any exchange write.
    """
    if not isinstance(facts.side, Side):
        raise GuardInputError("the signed position side is required")
    entry_basis: object = facts.entry_basis_proven
    single_leg: object = facts.single_leg_proven
    if type(entry_basis) is not bool or type(single_leg) is not bool:
        raise GuardInputError("entry basis evidence must be boolean")
    if facts.single_leg_proven and not facts.entry_basis_proven:
        raise GuardInputError("a single leg needs its original entry basis")
    entry = positive(facts.entry, "entry")
    mark = positive(facts.mark, "mark")
    qty = positive(facts.quantity, "quantity") * positive(
        facts.quantity_multiplier, "quantity_multiplier"
    )
    tick = positive(facts.tick, "tick")
    fee = unit_share(facts.fee, "fee")
    slip = unit_share(facts.slippage, "slippage")
    budget = nonnegative(facts.equity, "equity") * unit_share(facts.risk_fraction, "risk_fraction")
    if (facts.canary_step is None) != (facts.minimum_order_quantity is None):
        raise GuardInputError("canary needs its actual risk step and minimum order quantity")
    if facts.canary_step is not None and facts.minimum_order_quantity is not None:
        canary_step = unit_share(facts.canary_step, "canary_step")
        minimum_qty = positive(facts.minimum_order_quantity, "minimum_order_quantity")
        budget = min(budget, nonnegative(facts.equity, "equity") * canary_step)
        # G16 cap = min(step, max(step/4, W_min/equity)). Both W values use the same
        # candidate price and are proportional to quantity. For an actual quantity above
        # the minimum, W <= W_min can hold only when W is zero; otherwise W must fit the
        # step/4 term. At or below the minimum, W <= W_min is true for every candidate.
        if qty > minimum_qty:
            budget = min(
                budget, nonnegative(facts.equity, "equity") * canary_step * CANARY_CAP_SHARE
            )
    if facts.known_budget_usd is not None:
        budget = min(budget, nonnegative(facts.known_budget_usd, "known_budget_usd"))
    lower = 1
    upper: int | None = None
    if facts.minimum_price is not None:
        lower = max(lower, _ceil(positive(facts.minimum_price, "minimum_price") / tick))
    if facts.maximum_price is not None:
        upper = positive(facts.maximum_price, "maximum_price") // tick
    if facts.side is Side.LONG:
        mark_upper = _ceil(mark / tick) - 1
        upper = mark_upper if upper is None else min(upper, mark_upper)
    else:
        lower = max(lower, mark // tick + 1)
    if upper is not None and lower > upper:
        raise GuardInputError("no positive stop tick exists on the loss side of mark")

    liquidation_ok: bool | None = None
    if facts.liquidation_price is not None:
        liquidation = positive(facts.liquidation_price, "liquidation_price")
        multiplier = facts.liquidation_buffer_mult
        if type(multiplier) is not int or multiplier < 1:
            raise GuardInputError("the actual liquidation buffer is required")
        # The B4 rule requires LP beyond S by B * abs(entry - S), unless S is at or
        # beyond entry. This is the same closed threshold used by cover.b4_stop.
        boundary = (multiplier * entry + liquidation) / (multiplier + 1)
        if facts.side is Side.LONG:
            safe_lower = max(lower, _ceil(min(boundary, entry) / tick))
            liquidation_ok = upper is None or safe_lower <= upper
            if liquidation_ok:
                lower = safe_lower
            elif upper is not None:
                lower = upper  # nearest executable mark tick minimizes this known breach
        else:
            safe_upper = max(boundary, entry) // tick
            if upper is not None:
                safe_upper = min(upper, safe_upper)
            liquidation_ok = safe_upper >= lower
            if liquidation_ok:  # noqa: SIM108 -- Keep the existing risk-bound branches explicit
                upper = safe_upper
            else:
                upper = lower
    elif facts.liquidation_buffer_mult is not None:
        raise GuardInputError("liquidation price is required for the buffer")

    # W/q is affine on either side of entry (GR-1's existing linear formula).
    left_upper = entry // tick
    right_lower = _ceil(entry / tick)
    regions = (
        (
            lower,
            left_upper if upper is None else min(upper, left_upper),
            (1 + fee) * entry,
            (fee + slip - 1) * tick,
        ),
        (max(lower, right_lower), upper, (fee - 1) * entry, (1 + fee + slip) * tick),
    )
    feasible: list[int] = []
    candidates: set[int] = {lower}
    if upper is not None:
        candidates.add(upper)
    for start, end, intercept, slope in regions:
        if end is not None and start > end:
            continue
        candidates.add(start)
        if end is not None:
            candidates.add(end)
        allowed = _interval(start, end, intercept, slope, budget / qty)
        if allowed is not None:
            lo, hi = allowed
            # A right-hand feasible interval always has a finite bound because W grows.
            if facts.side is Side.LONG:
                feasible.append(lo)
            elif hi is not None:
                feasible.append(hi)

    leg = Leg(price=facts.entry, size=exact_decimal(qty), contract_size=None)

    def measure(n: int) -> Fraction:
        return w_exact_legs((leg,), stop=exact_decimal(n * tick), f_v=facts.fee, a=facts.slippage)

    if feasible:
        chosen = min(feasible) if facts.side is Side.LONG else max(feasible)
    else:
        chosen = min(
            candidates,
            key=lambda n: (measure(n), n if facts.side is Side.LONG else -n),
        )
    w = measure(chosen)
    within = (
        None
        if not facts.entry_basis_proven
        else False
        if w > budget
        else True
        if facts.single_leg_proven
        else None
    )
    return TemporaryStop(exact_decimal(chosen * tick), w, budget, within, liquidation_ok)


def temporary_price_valid(facts: PositionRiskFacts, price: Decimal) -> bool:  # noqa: PLR0911 -- Each refusal preserves its specific safety condition
    """Recheck the actual pending price, without requiring it to remain the optimal tick."""
    best = temporary_stop(facts)  # Validates all supplied inputs and computes current limits.
    candidate = positive(price, "stop")
    tick = positive(facts.tick, "tick")
    if (candidate / tick).denominator != 1:
        return False
    if facts.minimum_price is not None and candidate < Fraction(facts.minimum_price):
        return False
    if facts.maximum_price is not None and candidate > Fraction(facts.maximum_price):
        return False
    mark = Fraction(facts.mark)
    if (facts.side is Side.LONG and candidate >= mark) or (
        facts.side is Side.SHORT and candidate <= mark
    ):
        return False
    if facts.liquidation_price is not None:
        entry = Fraction(facts.entry)
        liquidation = Fraction(facts.liquidation_price)
        multiplier = facts.liquidation_buffer_mult
        assert multiplier is not None  # noqa: S101 -- Validated by temporary_stop above.
        boundary = (multiplier * entry + liquidation) / (multiplier + 1)
        if best.within_liquidation_buffer:
            if facts.side is Side.LONG and candidate < min(boundary, entry):
                return False
            if facts.side is Side.SHORT and candidate > max(boundary, entry):
                return False
        elif candidate != Fraction(best.price):
            return False  # No feasible buffer: keep the nearest executable risk-reducing tick.
    quantity = positive(facts.quantity, "quantity") * positive(
        facts.quantity_multiplier, "quantity_multiplier"
    )
    actual_w = w_exact_legs(
        (Leg(price=facts.entry, size=exact_decimal(quantity), contract_size=None),),
        stop=price,
        f_v=facts.fee,
        a=facts.slippage,
    )
    return actual_w <= best.budget or (best.w > best.budget and actual_w <= best.w)


def assess_temporary_price(facts: PositionRiskFacts, price: Decimal) -> TemporaryStop | None:
    """Report current risk for the actual pending tick, if all its current limits permit it."""
    if not temporary_price_valid(facts, price):
        return None
    best = temporary_stop(facts)
    quantity = positive(facts.quantity, "quantity") * positive(
        facts.quantity_multiplier, "quantity_multiplier"
    )
    w = w_exact_legs(
        (Leg(price=facts.entry, size=exact_decimal(quantity), contract_size=None),),
        stop=price,
        f_v=facts.fee,
        a=facts.slippage,
    )
    within = (
        None
        if not facts.entry_basis_proven
        else False
        if w > best.budget
        else True
        if facts.single_leg_proven
        else None
    )
    return TemporaryStop(price, w, best.budget, within, best.within_liquidation_buffer)
