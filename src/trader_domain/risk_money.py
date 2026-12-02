"""Money and margin arithmetic of the risk engine: rounding, notional, PnL, brackets, the
liquidation estimate and what a trade costs (L0).

Owner document: RISK_PORTFOLIO.md RK-42 (the loss per unit and its costs), RK-43 (an unknown fee,
    funding or bracket is never defaulted) and RK-44 (the pre-trade liquidation estimate);
    research/binance.md BX-ACC-08 (the exchange's ``liquidationPrice`` is the authority after a
    fill) and BX-FLT-01 to BX-FLT-03 (tick and step); GLOSSARY.md 0.5 (money is Decimal); the
    Phase 4 plan of 2026-10-15 (task R4, decisions D-11 and D-21); the Kraken plan of 2026-10-16
    (.cache/kr-design/PLAN.md sections 4.4 and 4.5, task KR1) and P4 AMENDMENT 10.
Filled in: Phase 4 (AR-P-04), task R4; Kraken task KR1 gave KRAKEN_PF its row (the liquidation
    line, the CONTINUOUS_HOURLY funding model, its loss-per-unit terms and reserve, and the venue's
    position caps).

The formulas (evidence tags of the Phase 4 design, 2026-10-15):

* USD-M (linear), one-way mode, VERIFIED (a LIVE reproduction of the Binance FAQ example gives
  1153.2565 and 26316.8933): ``LP = (WB - TMM1 + UPNL1 + cum - side x |Q| x EP) / (|Q| x MMR -
  side x |Q|)``. ISOLATED: WB is the isolated wallet and TMM1 = UPNL1 = 0; CROSSED: WB is the
  wallet of the pool and TMM1, UPNL1 the maintenance margin and unrealised PnL of the pool's
  other positions (``CrossPool``).
* COIN-M (inverse), DERIVED from the documented coin notional, maintenance margin and inverse PnL,
  UNVERIFIED until Phase 5 compares ``positionRisk``: ``LP = |N| x (MMR + side) / ((WB - TMM1 +
  UPNL1 + cum) / CS + side x |N| / EP)``, N in contracts, CS the contract size in USD.
* Maintenance margin = notional in the margin asset x MMR - cum, on the tier that contains the size
  of the position (``maintenance_margin``); the liquidation price is found on the tier that
  contains the size AT that price (Binance: "recompute with another tier if they disagree"), by at
  most ``MAX_TIER_ITERATIONS`` evaluations.
* The loss per unit (RK-42): ``L_u = |P_e - S_x| + c_e P_e + c_x S_x + P_e max(0, adverse funding)
  n_fund``, S_x the stop moved by ``k_s`` x the stop slippage to the loss side; for COIN-M the USD
  loss of one contract at the stop is exactly ``CS x |P_e - S_x| / P_e``, so ``L_u`` per contract is
  CS times the linear loss per unit of price.
* What opening costs (DOC 2026-07-08): initial margin at Binance's assumed price plus the open loss.

The margin model (P4 AMENDMENT 5, multi-venue plan 4.4): ``liquidation_price``, ``cost_to_open``
and ``funding_estimate`` take a ``MarginModel``, which names the row they compute.

* BINANCE_USDM and BINANCE_COINM: the formulas above.
* BYBIT_LINEAR and OKX_SWAP (ESTIMATE until Phase 5 compares the venue's own price, H5-07): the
  liquidation lines of ``venue_liquidation``, ISOLATED only; the funding of one interval is the
  position value at the mark times the rate, as for USD-M; an OKX quantity is a number of
  contracts of ``contract_value`` coin each, so its notional is ``contracts x contract_value x
  price`` (CONTRACT_LINEAR, ``contract_linear_notional``). The plan gives no cost-to-open row for
  either venue, so ``cost_to_open`` refuses them (fail closed: an unknown is never a default).
* KRAKEN_PF (Kraken plan 4.4 and 4.5, task KR1; ESTIMATE until P5 H5-07): linear in the base
  coin with no contract value (``_CONTRACT_TERMS``), a venue row whose liquidation line is
  ``venue_liquidation.isolated_line`` (``C = isolated margin + extra``, ``m = mmr + taker fee``),
  on a USD NOTIONAL tier table only (``_ROW_BASIS``: a table of another basis is CALC_FAILURE);
  no cost-to-open row (refused, as for the other venue rows). Its funding is CONTINUOUS_HOURLY
  (``FUNDING_MODELS``): ``funding_estimate`` counts HOURS at an hourly relative rate, pro rata (no
  funding times, no 8 h payments), the rate clamped into the instrument's
  ``maxRelativeFundingRate`` and ``minRelativeFundingRate`` (``FundingCaps``, never a constant);
  the loss per unit takes the larger adverse of ``relativeFundingRate`` and
  ``relativeFundingRatePrediction`` over ``venue.kraken.funding_risk_h`` hours
  (``hourly_cost_terms``; ``risk.inv.funding_intervals`` is for DISCRETE rows only, P4 AMENDMENT
  10); the isolated funding reserve of R9 is ``hourly_funding_reserve``. The ABSOLUTE
  ``fundingRate`` and ``fundingRatePrediction`` (USD per contract per hour) are never a rate here
  (``HourlyFunding``: a logged cross-check only, plan 4.5). ``venue_position_cap`` applies the
  venue's ``maxPositionSize``, ``maxOpenInterestUsd`` and ``maxOpenInterestShare``
  (``RISK.VENUE_POSITION_CAP``). An unknown is never a default (RK-43); the engine's caller turns a
  refusal into ``RISK.CALC_FAILURE``.
* The funding INTERVAL of a DISCRETE row always comes from the venue's data
  (``funding_times_within``), never from an assumed 8 h.

How numbers are kept (plan section 3 and D-21): every intermediate value is an exact rational
(``fractions.Fraction`` built exactly from the Decimal inputs), so no Decimal context, the global
one least of all, can round anything on the way; a result is turned into a Decimal ONCE, by one
named rounding: a quantity ROUND_DOWN to its step, a stop toward the entry, a liquidation price to
the tick toward the entry (the safe side), an amount of a margin asset to ``MONEY_QUANTUM`` with a
cost, a requirement or a loss rounded up and a value or a gain rounded down. A result that is
exact (a linear notional or PnL) is given exactly. No I/O, no clock, no float.

A side is ``PositionDirection.LONG`` (+1) or ``SHORT`` (-1); a quantity is the size without sign:
the base asset of a linear contract, a number of contracts of an inverse one. ``contract_size`` is
None for a linear (USD-M) contract and the USD value of one contract for an inverse (COIN-M) one,
as ``InstrumentRiskSpec.contract_size`` holds it. Only the three functions that take a margin
model also take ``contract_value`` (the coin of one OKX contract) and count an OKX quantity in
contracts; every other function is linear in the base asset or inverse in contracts, so an OKX
caller gives it the base quantity ``contracts x contract_value``.
"""

import math
from collections.abc import Sequence
from decimal import (
    ROUND_CEILING,
    ROUND_FLOOR,
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    Inexact,
    InvalidOperation,
    Overflow,
)
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Annotated, Final, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator

from trader_domain.contract_family import COIN_VALUE_QUANTUM, ContractVenue
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, PositionDirection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import BracketBasis, BracketSource, BracketTable, BracketTier
from trader_domain.risk_intent import OrderKind
from trader_domain.risk_records import ExactDecimal
from trader_domain.venue_liquidation import (
    TierLine,
    VenueMarginTerms,
    isolated_line,
)
from trader_domain.venues import MarginModel

# ---------------------------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------------------------

MONEY_QUANTUM: Final = COIN_VALUE_QUANTUM
"""An amount of a margin asset is kept to 8 decimals (``baseAssetPrecision`` is 8 on every row of
both hosts, LIVE 2026-10-10): the same cut as ``ContractRecord.coin_value``."""
MAX_TIER_ITERATIONS: Final = 8
"""The most evaluations of the liquidation formula before the estimate is ``CALC_FAILURE`` (plan
task R4)."""
MARKET_PRICE_FACTOR: Final = Decimal("1.0015")
"""Binance's assumed price of a MARKET order is the last price x 1.0015 (DOC "cost required to open
a position", 2026-07-08)."""
PRICE_DIGITS: Final = DECIMAL_MAX_DIGITS
"""A price that is not on a grid (a combined entry) keeps this many significant digits: as many as
the exchange models accept, so it fits every input model."""

_EXACT_DIGITS: Final = 10 * DECIMAL_MAX_DIGITS
"""Engineering bound, no document id: a Decimal result made here is exact; 400 digits hold the
products and the grid counts of numbers of at most ``DECIMAL_MAX_DIGITS`` digits."""
_EXACT: Final = Context(
    prec=_EXACT_DIGITS,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow, Inexact],
)
"""The only Decimal context of this module (plan section 3: never the global one). It traps
``Inexact``: a result that should be exact and is not raises instead of being rounded silently."""
_ZERO: Final = Fraction(0)
_ONE: Final = Fraction(1)
_SIGNS: Final = {PositionDirection.LONG: 1, PositionDirection.SHORT: -1}
_CONTRACT_TERMS: Final = MappingProxyType(
    {
        MarginModel.BINANCE_USDM: (False, False),
        MarginModel.BINANCE_COINM: (True, False),
        MarginModel.BYBIT_LINEAR: (False, False),
        MarginModel.OKX_SWAP: (False, True),
        MarginModel.KRAKEN_PF: (False, False),
    }
)
"""Per margin model: whether it has a ``contract_size`` (the USD of one inverse contract) and
whether it has a ``contract_value`` (the coin of one CONTRACT_LINEAR contract). A model with no row
here (a member appended later) is refused, never computed as another."""
VENUE_ROWS: Final = frozenset(
    {MarginModel.BYBIT_LINEAR, MarginModel.OKX_SWAP, MarginModel.KRAKEN_PF}
)
"""The margin models of the venue rows (multi-venue plan 4.4; Kraken plan 4.4, task KR1): ISOLATED
only, with ``VenueMarginTerms``, their line in ``venue_liquidation``, ESTIMATE until Phase 5
compares the venue's own liquidation price."""
PLACEHOLDER_ROWS: Final[frozenset[MarginModel]] = frozenset()
"""The margin models that have a row here but no formula yet: the liquidation estimate is
CALC_FAILURE, and the cost to open and the funding estimate are refused, never computed as another
row. Empty since Kraken task KR1 gave KRAKEN_PF its line (task KR0 had put it here)."""
_ROW_BASIS: Final = MappingProxyType({MarginModel.KRAKEN_PF: BracketBasis.NOTIONAL})
"""The one tier basis a row's line is written for, where it has one (Kraken plan 4.4: the margin
levels are USD NOTIONAL tiers, ``numNonContractUnits``): a table of another basis is CALC_FAILURE
for that row, never read in another unit."""


class FundingModel(StrEnum):
    """How a venue charges funding (Kraken plan 4.5).

    DISCRETE: payments at the venue's funding times, the interval from its data (Binance, Bybit,
    OKX). CONTINUOUS_HOURLY: a relative rate per hour that accrues pro rata as unrealised PnL and
    settles hourly or when the position changes (KRAKEN_PF; known an hour ahead, capped per
    instrument).
    """

    DISCRETE = "DISCRETE"
    CONTINUOUS_HOURLY = "CONTINUOUS_HOURLY"


FUNDING_MODELS: Final = MappingProxyType(
    {
        MarginModel.BINANCE_USDM: FundingModel.DISCRETE,
        MarginModel.BINANCE_COINM: FundingModel.DISCRETE,
        MarginModel.BYBIT_LINEAR: FundingModel.DISCRETE,
        MarginModel.OKX_SWAP: FundingModel.DISCRETE,
        MarginModel.KRAKEN_PF: FundingModel.CONTINUOUS_HOURLY,
    }
)
"""The funding model of each margin model (a model without a row is refused)."""


# ---------------------------------------------------------------------------------------------
# Checks and the conversions between Decimal and exact rationals
# ---------------------------------------------------------------------------------------------


def _finite(value: object, what: str) -> Decimal:
    if not isinstance(value, Decimal) or not value.is_finite():
        raise ValueError(f"{what} must be a finite Decimal")
    return value


def _positive(value: object, what: str) -> Fraction:
    number = _finite(value, what)
    if number <= 0:
        raise ValueError(f"{what} must be above zero")
    return Fraction(number)


def _not_negative(value: object, what: str) -> Fraction:
    number = _finite(value, what)
    if number < 0:
        raise ValueError(f"{what} must not be negative")
    return Fraction(number)


def _any_sign(value: object, what: str) -> Fraction:
    return Fraction(_finite(value, what))


def _sign(side: object) -> int:
    """+1 for LONG and -1 for SHORT."""
    if not isinstance(side, PositionDirection) or side not in _SIGNS:
        raise ValueError("a side is LONG or SHORT")
    return _SIGNS[side]


def _contract_size(value: object) -> Fraction | None:
    """None for a linear contract, the positive contract size of an inverse one."""
    if value is None:
        return None
    return _positive(value, "the contract size")


def _margin_model(value: object) -> MarginModel:
    """A margin model that has a row in this module."""
    if not isinstance(value, MarginModel) or value not in _CONTRACT_TERMS:
        raise ValueError("a margin model is one of the MarginModel rows of risk_money")
    return value


def _contract(
    model: MarginModel, contract_size: object, contract_value: object
) -> tuple[Fraction | None, Fraction | None]:
    """The contract size and contract value of ``model``: each given exactly when the model has it
    (``_CONTRACT_TERMS``), above zero."""
    sized, valued = _CONTRACT_TERMS[model]
    if (contract_size is not None) != sized:
        raise ValueError(f"{model} {'needs' if sized else 'has no'} contract size")
    if (contract_value is not None) != valued:
        raise ValueError(f"{model} {'needs' if valued else 'has no'} contract value")
    value = None if contract_value is None else _positive(contract_value, "the contract value")
    return _contract_size(contract_size), value


def _venue_terms(model: MarginModel, value: object) -> VenueMarginTerms | None:
    """The ``VenueMarginTerms`` of a venue row, given exactly for those rows."""
    if model in VENUE_ROWS:
        if not isinstance(value, VenueMarginTerms):
            raise ValueError(f"the {model} row needs its VenueMarginTerms")
        return value
    if value is not None:
        raise ValueError(f"the {model} row takes no VenueMarginTerms")
    return None


def _integer(value: object, minimum: int, what: str) -> int:
    """An int (never a bool) of at least ``minimum``."""
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValueError(f"{what} is an integer of at least {minimum}")
    return value


def _leverage(value: object) -> Fraction:
    return Fraction(_integer(value, 1, "the leverage"))


def _exact_decimal(value: Fraction) -> Decimal:
    """The Decimal of a rational whose denominator divides a power of ten (no rounding: a value
    that has no exact decimal raises ``decimal.Inexact``)."""
    return _EXACT.divide(Decimal(value.numerator), Decimal(value.denominator))


def _whole(value: Fraction, rounding: str) -> int:
    """``value`` rounded to an integer: ROUND_FLOOR (down) or ROUND_CEILING (up)."""
    if rounding == ROUND_FLOOR:
        return math.floor(value)
    if rounding == ROUND_CEILING:
        return math.ceil(value)
    raise ValueError("a grid rounding is ROUND_FLOOR or ROUND_CEILING")


def _snap(value: Fraction, quantum: Decimal, rounding: str) -> Decimal:
    """``value`` as a whole number of ``quantum`` (a step, a tick, ``MONEY_QUANTUM``), rounded
    down (ROUND_FLOOR) or up (ROUND_CEILING), exactly."""
    count = _whole(value / Fraction(quantum), rounding)
    return _EXACT.multiply(Decimal(count), quantum)


def _significant(value: Fraction, rounding: str) -> Decimal:
    """``value`` to ``PRICE_DIGITS`` significant digits, rounded once in the named direction."""
    context = Context(prec=PRICE_DIGITS, rounding=rounding)
    return context.divide(Decimal(value.numerator), Decimal(value.denominator))


def _up(value: Fraction) -> Decimal:
    """An amount that costs the account (a margin, a fee, a loss): up to ``MONEY_QUANTUM``."""
    return _snap(value, MONEY_QUANTUM, ROUND_CEILING)


# ---------------------------------------------------------------------------------------------
# Rounding to the exchange grids
# ---------------------------------------------------------------------------------------------


class TickRounding(StrEnum):
    """The direction a price is moved to reach the tick grid."""

    DOWN = "DOWN"
    UP = "UP"


def floor_to_step(value: Decimal, step: Decimal) -> Decimal:
    """The largest whole number of ``step`` that is not above ``value``: a quantity is rounded
    DOWN to its step, never up (plan section 3).

    Raises:
        ValueError: ``value`` is negative or not a finite Decimal; ``step`` is not above zero.
    """
    amount = _not_negative(value, "the value")
    _positive(step, "the step")
    return _snap(amount, step, ROUND_FLOOR)


def price_on_tick(price: Decimal, tick: Decimal, rounding: TickRounding) -> Decimal:
    """``price`` moved DOWN or UP to the nearest whole number of ``tick`` (exact when it is on the
    tick already). A price below one tick moved DOWN gives zero, which no order accepts.

    Raises:
        ValueError: ``price`` or ``tick`` is not a finite Decimal above zero.
    """
    exact = _positive(price, "the price")
    _positive(tick, "the tick")
    return _snap(exact, tick, ROUND_CEILING if rounding is TickRounding.UP else ROUND_FLOOR)


def stop_toward_entry(stop: Decimal, *, side: PositionDirection, tick: Decimal) -> Decimal:
    """The stop of a ``side`` position on the tick, moved toward the entry (plan section 3).

    A long's stop lies below its entry, so it moves UP; a short's lies above, so it moves DOWN: the
    rounded stop never adds distance (and never adds loss) to the one asked for.

    Raises:
        ValueError: ``side`` is FLAT, or as ``price_on_tick``.
    """
    toward = TickRounding.UP if _sign(side) > 0 else TickRounding.DOWN
    return price_on_tick(stop, tick, toward)


def stop_fraction_toward_entry(
    stop: Fraction, *, side: PositionDirection, tick: Decimal
) -> Decimal:
    """Snap an exact rational stop toward entry through the original tick math.

    Wilder ATR references need not have a terminating Decimal. Keep their exact
    rational stop until the existing exchange-tick rounding performs its one cut.
    """
    if type(stop) is not Fraction or stop <= 0:
        raise ValueError("the stop must be an exact positive Fraction")
    _positive(tick, "the tick")
    sign = _sign(side)
    return _snap(stop, tick, ROUND_CEILING if sign > 0 else ROUND_FLOOR)


# ---------------------------------------------------------------------------------------------
# Notional, coin value, PnL and the combined entry
# ---------------------------------------------------------------------------------------------


def linear_notional(price: Decimal, quantity: Decimal) -> Decimal:
    """``price x quantity`` of a linear contract, in its quote asset, exactly.

    Raises:
        ValueError: ``price`` is not above zero or ``quantity`` is negative (or either not finite).
    """
    return _exact_decimal(_positive(price, "the price") * _not_negative(quantity, "the quantity"))


def inverse_notional_usd(contracts: Decimal, contract_size: Decimal) -> Decimal:
    """``contracts x contract_size`` of an inverse contract, in USD, whatever the price.

    Raises:
        ValueError: ``contracts`` is negative or ``contract_size`` is not above zero.
    """
    count = _not_negative(contracts, "the number of contracts")
    return _exact_decimal(count * _positive(contract_size, "the contract size"))


def contract_linear_notional(
    contracts: Decimal, contract_value: Decimal, price: Decimal
) -> Decimal:
    """``contracts x contract_value x price`` of a CONTRACT_LINEAR contract (an OKX swap: each
    contract is ``contract_value`` coin, ``ctVal x ctMult``), in its quote asset, exactly (P4
    AMENDMENT 5).

    Raises:
        ValueError: ``contracts`` is negative; ``contract_value`` or ``price`` is not above zero.
    """
    count = _not_negative(contracts, "the number of contracts")
    coin = count * _positive(contract_value, "the contract value")
    return _exact_decimal(coin * _positive(price, "the price"))


def coin_value(contracts: Decimal, contract_size: Decimal, price: Decimal) -> Decimal:
    """``contracts x contract_size / price`` of an inverse contract in its coin, CUT (not rounded)
    at the 8th decimal as the exchange does (LIVE: 257 contracts of 100 USD at 82714.4 give
    0.31070768).

    Raises:
        ValueError: ``contracts`` is negative, ``contract_size`` or ``price`` is not above zero.
    """
    usd = _not_negative(contracts, "the number of contracts") * _positive(
        contract_size, "the contract size"
    )
    return _snap(usd / _positive(price, "the price"), MONEY_QUANTUM, ROUND_FLOOR)


def linear_pnl(
    side: PositionDirection, quantity: Decimal, entry_price: Decimal, exit_price: Decimal
) -> Decimal:
    """``side x quantity x (exit - entry)`` of a linear contract, in its quote asset, exactly.

    Raises:
        ValueError: ``side`` is FLAT, a price is not above zero or ``quantity`` is negative.
    """
    move = _positive(exit_price, "the exit price") - _positive(entry_price, "the entry price")
    return _exact_decimal(_sign(side) * _not_negative(quantity, "the quantity") * move)


def inverse_pnl(
    side: PositionDirection,
    contracts: Decimal,
    contract_size: Decimal,
    entry_price: Decimal,
    exit_price: Decimal,
) -> Decimal:
    """``side x contracts x contract_size x (1/entry - 1/exit)`` of an inverse contract, in its
    coin, to 8 decimals: a LOSS is rounded away from zero and a gain toward zero (both down), so
    the result is never better than the exact value and differs from it by less than 1E-8.

    Raises:
        ValueError: ``side`` is FLAT, ``contracts`` is negative, a price or the contract size is
            not above zero.
    """
    usd = _not_negative(contracts, "the number of contracts") * _positive(
        contract_size, "the contract size"
    )
    reciprocal_move = _ONE / _positive(entry_price, "the entry price") - _ONE / _positive(
        exit_price, "the exit price"
    )
    return _snap(_sign(side) * usd * reciprocal_move, MONEY_QUANTUM, ROUND_FLOOR)


def combined_entry(
    legs: Sequence[tuple[Decimal, Decimal]],
    *,
    side: PositionDirection,
    contract_size: Decimal | None,
) -> Decimal:
    """The entry price of one position built from ``legs`` (quantity, price), e.g. a position and
    an ADD.

    Linear: the quantity-weighted ARITHMETIC mean ``sum(q p) / sum(q)``. Inverse: the
    contract-weighted HARMONIC mean ``sum(N) / sum(N / p)``, the only mean that keeps the inverse
    PnL additive (LIVE on the captured BTCUSD_PERP book: the arithmetic mean was off by 9.7E-7 BTC
    on 50,000 contracts). The result keeps ``PRICE_DIGITS`` significant digits, rounded against the
    position (up for a long, down for a short), so a PnL or a liquidation estimate built on it is
    never the better for the rounding.

    Raises:
        ValueError: no leg, a quantity or a price that is not above zero, a FLAT side, or a
            contract size that is not above zero.
    """
    if not legs:
        raise ValueError("a combined entry needs at least one leg")
    sign = _sign(side)
    inverse = _contract_size(contract_size) is not None
    sizes = [_positive(quantity, "a leg quantity") for quantity, _ in legs]
    prices = [_positive(price, "a leg price") for _, price in legs]
    if inverse:
        mean = sum(sizes, _ZERO) / sum(
            (size / price for size, price in zip(sizes, prices, strict=True)), _ZERO
        )
    else:
        mean = sum((size * price for size, price in zip(sizes, prices, strict=True)), _ZERO) / sum(
            sizes, _ZERO
        )
    return _significant(mean, ROUND_CEILING if sign > 0 else ROUND_FLOOR)


# ---------------------------------------------------------------------------------------------
# Brackets and maintenance margin
# ---------------------------------------------------------------------------------------------


def _tier_index(table: BracketTable, size: Fraction) -> int | None:
    """The index of the tier with ``floor <= size < cap``, or None at or above the last cap."""
    for index, tier in enumerate(table.tiers):
        if Fraction(tier.floor) <= size < Fraction(tier.cap):
            return index
    return None


def bracket_for(table: BracketTable, size: Decimal) -> BracketTier | None:
    """The tier of ``table`` that contains ``size`` (``floor <= size < cap``), or None when the size
    is at or above the last cap: no position of that size is allowed.

    ``size`` is in the unit of the table's basis: a notional (USD-M: quote; the synthetic COIN-M
    table: USD of contract value) or a base-asset quantity (the real COIN-M brackets).

    Raises:
        ValueError: ``size`` is negative or not a finite Decimal.
    """
    index = _tier_index(table, _not_negative(size, "the size"))
    return None if index is None else table.tiers[index]


def _size_at(
    basis: BracketBasis,
    quantity: Fraction,
    price: Fraction,
    cs: Fraction | None,
    scale: Fraction,
) -> Fraction:
    """The size of a position at ``price`` in the unit of a bracket basis. ``scale`` is the base
    asset of one unit of a linear ``quantity``: 1, or the contract value of a CONTRACT_LINEAR
    contract, whose QUANTITY basis counts contracts (the OKX position tiers)."""
    if basis is BracketBasis.NOTIONAL:
        return quantity * scale * price if cs is None else quantity * cs
    return quantity if cs is None else quantity * cs / price


def _moves_with_price(basis: BracketBasis, *, inverse: bool) -> bool:
    """True when the bracket size changes with the price (a linear notional, a coin quantity)."""
    return (basis is BracketBasis.NOTIONAL) != inverse


def _cum_usable(tier: BracketTier, basis: BracketBasis, *, inverse: bool) -> bool:
    """True when the tier's ``cum`` is in the unit of the margin asset.

    ``cum`` is an amount of the margin asset only when the basis is measured in it: a linear
    notional (quote) or an inverse coin quantity. On the other two pairings (the synthetic COIN-M
    table counts USD, a linear quantity basis counts the base asset) the unit of a non-zero ``cum``
    is not known, so it is never used (fail closed); a zero ``cum`` means the same in every unit.
    """
    return tier.cum == 0 or (basis is BracketBasis.NOTIONAL) != inverse


def _margin_notional(quantity: Fraction, price: Fraction, cs: Fraction | None) -> Fraction:
    """The notional in the margin asset: ``q x p`` (quote) or ``N x CS / p`` (coin)."""
    return quantity * price if cs is None else quantity * cs / price


def maintenance_margin(
    table: BracketTable,
    *,
    quantity: Decimal,
    price: Decimal,
    contract_size: Decimal | None,
) -> Decimal | None:
    """The maintenance margin of a position of ``quantity`` at ``price``, in its margin asset:
    ``notional x MMR - cum`` on the tier that contains the position's size at that price.

    Linear: exact, in the quote asset. Inverse: in the coin, rounded up to ``MONEY_QUANTUM`` (a
    requirement). None when the size lies at or above the last cap, or when the tier's ``cum``
    cannot be used (``_cum_usable``).

    Raises:
        ValueError: ``quantity`` is negative, ``price`` or the contract size is not above zero.
    """
    size = _not_negative(quantity, "the quantity")
    at = _positive(price, "the price")
    cs = _contract_size(contract_size)
    index = _tier_index(table, _size_at(table.basis, size, at, cs, _ONE))
    if index is None:
        return None
    tier = table.tiers[index]
    if not _cum_usable(tier, table.basis, inverse=cs is not None):
        return None
    margin = _margin_notional(size, at, cs) * Fraction(tier.maint_margin_ratio) - Fraction(tier.cum)
    return _exact_decimal(margin) if cs is None else _up(margin)


class _Value(BaseModel):
    """Base of the results: frozen, no unknown field, no default, no float."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class CumGap(_Value):
    """A tier floor where ``cum`` does not continue the tier below it (the maintenance margin jumps
    there). ``expected_cum`` is ``cum_(n-1) + floor_n x (MMR_n - MMR_(n-1))`` (0 for the first)."""

    tier_index: Annotated[StrictInt, Field(ge=0)]
    floor: ExactDecimal
    expected_cum: ExactDecimal
    cum: ExactDecimal


class CumContinuity(_Value):
    """Whether a bracket table's ``cum`` values continue across its floors (a WARNING only).

    ``symbol`` and ``venue`` name the table's instrument (multi-venue task MV1: two listing
    segments list ``BTCUSDT``)."""

    symbol: StrictStr
    venue: ContractVenue
    source: BracketSource
    gaps: tuple[CumGap, ...]

    @property
    def continuous(self) -> bool:
        """True when the maintenance margin is continuous at every floor of the table."""
        return not self.gaps


def cum_continuity_report(table: BracketTable) -> CumContinuity:
    """Check ``cum_n = cum_(n-1) + floor_n x (MMR_n - MMR_(n-1))`` at every floor (DERIVED: the
    condition for a maintenance margin that does not jump at a floor; Binance does not state it).

    A WARNING only (plan task R4, hand-off H5-09: a reloaded table with a gap is reported, not
    refused): nothing here changes an estimate. The first tier is expected to have ``cum`` 0.
    """
    gaps: list[CumGap] = []
    previous: BracketTier | None = None
    for index, tier in enumerate(table.tiers):
        expected = (
            _ZERO
            if previous is None
            else Fraction(previous.cum)
            + Fraction(tier.floor)
            * (Fraction(tier.maint_margin_ratio) - Fraction(previous.maint_margin_ratio))
        )
        if Fraction(tier.cum) != expected:
            gaps.append(
                CumGap(
                    tier_index=index,
                    floor=tier.floor,
                    expected_cum=_exact_decimal(expected),
                    cum=tier.cum,
                )
            )
        previous = tier
    return CumContinuity(
        symbol=table.symbol, venue=table.venue, source=table.source, gaps=tuple(gaps)
    )


# ---------------------------------------------------------------------------------------------
# The liquidation estimate
# ---------------------------------------------------------------------------------------------


class LiquidationStatus(StrEnum):
    """What the estimate found.

    PRICE: the position is liquidated when the mark reaches ``price``.
    NONE: no price on the liquidation side reaches the maintenance margin (a 1x-or-less linear
        long, a 1x-or-less inverse short): the position is never liquidated.
    IMMEDIATE: the margin balance is at or below the maintenance margin at EVERY price (a cross
        pool already under water): the position would be liquidated at once. Never read as NONE.
    CALC_FAILURE: no consistent tier within ``MAX_TIER_ITERATIONS`` evaluations, a size beyond
        the last cap, a ``cum`` of unknown unit, a tier the row's formula cannot use (an OKX tier
        with a maintenance deduction), or a line with no meaning (an OKX long whose maintenance
        rate plus taker fee reaches 1) (``RISK.CALC_FAILURE``).
    """

    PRICE = "PRICE"
    NONE = "NONE"
    IMMEDIATE = "IMMEDIATE"
    CALC_FAILURE = "CALC_FAILURE"


class CrossPool(_Value):
    """What the OTHER positions of a CROSSED pool contribute to a liquidation price: their
    maintenance margin (TMM1) and their unrealised PnL (UPNL1), in the pool's asset, at their
    marks. The wallet itself is the ``wallet`` argument of ``liquidation_price``."""

    other_maintenance: ExactDecimal
    other_upnl: ExactDecimal


class LiquidationEstimate(_Value):
    """The liquidation estimate of one position (plan task R4).

    ``price`` is set exactly for PRICE: on the tick, rounded toward the entry (a long's up, a
    short's down), so it is reached no later than the exact price. ``tier_index`` is the tier the
    answer was found on (None when no tier contains the entry size); ``iterations`` counts the
    evaluations of the formula.
    """

    status: LiquidationStatus
    price: ExactDecimal | None
    tier_index: Annotated[StrictInt, Field(ge=0)] | None
    iterations: Annotated[StrictInt, Field(ge=0, le=MAX_TIER_ITERATIONS)]

    @model_validator(mode="after")
    def _price_of_a_price(self) -> Self:
        if (self.price is not None) != (self.status is LiquidationStatus.PRICE):
            raise ValueError("a price is given exactly for the PRICE status")
        return self


def _tier_line(
    model: MarginModel,
    side: PositionDirection,
    balance: Fraction,
    tier: BracketTier,
    terms: VenueMarginTerms | None,
) -> TierLine | None:
    """The collateral and the rate of ``tier``'s line for ``model``, or None when the row cannot
    use the tier. The two Binance rows: ``(W + cum, MMR)``, ``balance`` being WB - TMM1 + UPNL1;
    the venue rows: ``venue_liquidation.isolated_line`` (``terms`` is given exactly for them)."""
    if terms is None:
        collateral = balance + Fraction(tier.cum)
        return collateral, Fraction(tier.maint_margin_ratio)
    return isolated_line(model, side, balance, tier, terms)


def _root(
    sign: int,
    quantity: Fraction,
    entry: Fraction,
    line: TierLine,
    cs: Fraction | None,
) -> tuple[LiquidationStatus, Fraction]:
    """The liquidation price of one tier's line, exactly, with the same sign of denominator for both
    sides (``line`` is the collateral C and the rate m of ``_tier_line``).

    Linear (``quantity`` in the base asset): ``(|Q| EP - side C) / (|Q| (1 - side m))``; a
    denominator at or below zero has no meaning (only an OKX long whose rate and fee reach 1) and is
    CALC_FAILURE; a numerator at or below zero is NONE for a long (never liquidated) and IMMEDIATE
    for a short (under maintenance at every price). Inverse (``quantity`` in contracts): ``|N| CS (1
    + side m) / (|N| CS / EP + side C)``, the numerator always above zero; a denominator at or below
    zero is IMMEDIATE for a long and NONE for a short (the 1x short). Both are the plan's formulas
    multiplied through by ``-side`` (linear) or ``side x CS`` (inverse).
    """
    collateral, mmr = line
    if cs is None:
        numerator = quantity * entry - sign * collateral
        denominator = quantity * (1 - sign * mmr)
        if denominator <= 0:
            return LiquidationStatus.CALC_FAILURE, _ZERO
        if numerator > 0:
            return LiquidationStatus.PRICE, numerator / denominator
        return (LiquidationStatus.NONE if sign > 0 else LiquidationStatus.IMMEDIATE), _ZERO
    contracts_usd = quantity * cs
    numerator = contracts_usd * (1 + sign * mmr)
    denominator = contracts_usd / entry + sign * collateral
    if denominator > 0:
        return LiquidationStatus.PRICE, numerator / denominator
    return (LiquidationStatus.IMMEDIATE if sign > 0 else LiquidationStatus.NONE), _ZERO


def _failure(iterations: int, tier_index: int | None = None) -> LiquidationEstimate:
    return LiquidationEstimate(
        status=LiquidationStatus.CALC_FAILURE,
        price=None,
        tier_index=tier_index,
        iterations=iterations,
    )


def liquidation_price(  # noqa: PLR0913 - the model, the position, its margin and its price grid
    table: BracketTable,
    *,
    model: MarginModel,
    side: PositionDirection,
    quantity: Decimal,
    entry_price: Decimal,
    wallet: Decimal,
    contract_size: Decimal | None,
    contract_value: Decimal | None,
    tick: Decimal,
    cross: CrossPool | None,
    venue_terms: VenueMarginTerms | None,
) -> LiquidationEstimate:
    """The liquidation estimate of a one-way position on the row of ``model`` (plan task R4, P4
    AMENDMENT 5).

    ``wallet`` is WB: the isolated wallet of an ISOLATED position (``cross`` None), or, on the two
    Binance rows, the wallet of the pool of a CROSSED one (``cross`` gives the pool's other
    positions). For BYBIT_LINEAR and OKX_SWAP (ISOLATED only) it is the position's isolated margin
    at open (EP x Q / L), and ``venue_terms`` gives the taker fee and any margin added since. An
    OKX quantity counts contracts of ``contract_value`` coin; ``contract_size`` is the USD of one
    BINANCE_COINM contract; each is given exactly for its model.

    The tier starts as the one of the entry size; each evaluation takes the tier that contains the
    size AT the price found, until the tier agrees (at most ``MAX_TIER_ITERATIONS`` evaluations,
    else CALC_FAILURE). A size at or above the last cap at the entry is CALC_FAILURE; a size there
    at the price found sends the next evaluation to the last tier (a continuous table's lines
    overshoot the consistent size, so the last tier still finds a root that lies inside the table),
    and only the last tier's own price beyond its cap is CALC_FAILURE. The exchange's
    ``liquidationPrice`` is the authority after a fill (BX-ACC-08); this is the estimate before
    one. A row of ``PLACEHOLDER_ROWS`` (none since Kraken task KR1) is CALC_FAILURE after its
    arguments are checked, whatever its wallet or pool; so is a KRAKEN_PF table whose basis is not
    NOTIONAL (``_ROW_BASIS``). For KRAKEN_PF ``wallet`` is the isolated margin at open, as for the
    other venue rows.

    Raises:
        ValueError: ``model`` has no row here; ``side`` is FLAT; ``quantity``, ``entry_price``,
            ``tick``, the contract size or the contract value is not above zero; ``wallet`` is not
            a finite Decimal; a contract size, a contract value or venue terms that the model does
            not take (or one it needs that is missing); a cross pool on a venue row.
    """
    sign = _sign(side)
    margin_model = _margin_model(model)
    size = _positive(quantity, "the quantity")
    entry = _positive(entry_price, "the entry price")
    balance = _any_sign(wallet, "the wallet")
    _positive(tick, "the tick")
    cs, cv = _contract(margin_model, contract_size, contract_value)
    terms = _venue_terms(margin_model, venue_terms)
    if cross is not None:
        if terms is not None:
            raise ValueError(f"the {margin_model} row is ISOLATED only (multi-venue plan 4.4)")
        balance = balance - Fraction(cross.other_maintenance) + Fraction(cross.other_upnl)
    inverse = cs is not None
    scale = _ONE if cv is None else cv
    # a placeholder row has no line, and a row's line is written for one tier basis: no tier is
    # ever tried, so the estimate is unknown, never another row's (RK-43)
    index = (
        None
        if margin_model in PLACEHOLDER_ROWS
        or _ROW_BASIS.get(margin_model, table.basis) is not table.basis
        else _tier_index(table, _size_at(table.basis, size, entry, cs, scale))
    )
    if index is None:
        return _failure(0)
    for iteration in range(1, MAX_TIER_ITERATIONS + 1):
        tier = table.tiers[index]
        line = (
            _tier_line(margin_model, side, balance, tier, terms)
            if _cum_usable(tier, table.basis, inverse=inverse)
            else None
        )
        # no line (a cum of unknown unit, a tier the row cannot use) or no meaningful root
        status, root = (
            (LiquidationStatus.CALC_FAILURE, _ZERO)
            if line is None
            else _root(sign, size * scale, entry, line, cs)
        )
        if status is LiquidationStatus.CALC_FAILURE:
            return _failure(iteration, index)
        if status is LiquidationStatus.IMMEDIATE:
            return LiquidationEstimate(
                status=status, price=None, tier_index=index, iterations=iteration
            )
        if status is LiquidationStatus.PRICE:
            found = _tier_index(table, _size_at(table.basis, size, root, cs, scale))
        else:
            # No root on this line: the size at the far end of the liquidation side (a price
            # near zero for a linear long, near infinity for an inverse short) is the smallest.
            found = 0 if _moves_with_price(table.basis, inverse=inverse) else index
        if found is None:
            # The size at this tier's root lies beyond the last cap. On a table whose maintenance
            # margin is continuous each tier's line lies under the true one, so the root overshoots
            # the consistent size: the last tier's line still finds it when it lies inside the
            # table (and is the true line there). Only the last tier itself failing is final.
            last = len(table.tiers) - 1
            if index == last:
                return _failure(iteration, index)
            index = last
            continue
        if found == index:
            price = (
                _snap(root, tick, ROUND_CEILING if sign > 0 else ROUND_FLOOR)
                if status is LiquidationStatus.PRICE
                else None
            )
            return LiquidationEstimate(
                status=status, price=price, tier_index=index, iterations=iteration
            )
        index = found
    return _failure(MAX_TIER_ITERATIONS)


# ---------------------------------------------------------------------------------------------
# What a trade costs
# ---------------------------------------------------------------------------------------------


def initial_margin(
    *, quantity: Decimal, price: Decimal, leverage: int, contract_size: Decimal | None
) -> Decimal:
    """The initial margin of ``quantity`` at ``price`` and ``leverage``, in the margin asset:
    ``q x p / L`` (linear) or ``N x CS / (p x L)`` (inverse), rounded up to ``MONEY_QUANTUM``. At
    open this is the isolated wallet of an ISOLATED position.

    Raises:
        ValueError: ``quantity`` is negative, ``price`` or the contract size is not above zero, or
            ``leverage`` is not an integer of at least 1.
    """
    notional = _margin_notional(
        _not_negative(quantity, "the quantity"),
        _positive(price, "the price"),
        _contract_size(contract_size),
    )
    return _up(notional / _leverage(leverage))


def assumed_price(
    kind: OrderKind,
    side: PositionDirection,
    *,
    order_price: Decimal | None,
    last_price: Decimal,
    mark_price: Decimal,
) -> Decimal:
    """Binance's assumed price of an opening order (DOC "cost required to open a position",
    2026-07-08): a MARKET order ``last x 1.0015`` on both sides; a LIMIT long its order price; a
    LIMIT short ``max(last x 1.0015, mark, order price)``.

    Raises:
        ValueError: a MARKET order with a price, a LIMIT order without one, a FLAT side, or a price
            that is not above zero.
    """
    sign = _sign(side)
    last = _positive(last_price, "the last price")
    mark = _positive(mark_price, "the mark price")
    market_guess = last * Fraction(MARKET_PRICE_FACTOR)
    if kind is OrderKind.MARKET:
        if order_price is not None:
            raise ValueError("a MARKET order has no order price")
        return _exact_decimal(market_guess)
    if order_price is None:
        raise ValueError("a LIMIT order has an order price")
    limit = _positive(order_price, "the order price")
    return _exact_decimal(limit if sign > 0 else max(market_guess, mark, limit))


def cost_to_open(  # noqa: PLR0913 - the model, the order, the market and the leverage
    kind: OrderKind,
    side: PositionDirection,
    *,
    model: MarginModel,
    quantity: Decimal,
    order_price: Decimal | None,
    last_price: Decimal,
    mark_price: Decimal,
    leverage: int,
    contract_size: Decimal | None,
) -> Decimal:
    """What opening ``quantity`` takes from the available balance on the row of ``model``: the
    initial margin at the assumed price (``assumed_price``) plus the open loss, in the margin
    asset, rounded up to ``MONEY_QUANTUM`` (DOC 2026-07-08; LIVE reproduction of the FAQ example:
    463.64 + 6.54).

    The open loss is ``q x |min(0, side x (mark - order price))|`` (linear) or ``N x CS x |min(0,
    side x (1/order price - 1/mark))|`` (inverse, DOC 2026-01-20); a MARKET order's order price is
    its assumed price. Inverse initial margin is ``N x CS / (L x p)`` with p the smaller of the
    assumed price and the mark: a smaller price is a larger coin amount, the same side of caution
    as the USD-M rule (the COIN-M document names the entry price only; UNVERIFIED).

    The rows are BINANCE_USDM (``contract_size`` None) and BINANCE_COINM (``contract_size`` the USD
    of one contract). The venue plans give no cost row for BYBIT_LINEAR, OKX_SWAP or KRAKEN_PF
    (``VENUE_ROWS``), so they are refused: an unknown cost is never a default (RK-43); the engine's
    caller turns the refusal into ``RISK.CALC_FAILURE``.

    Raises:
        ValueError: a model with no cost row; a contract size the model does not take, or a missing
            one; otherwise as ``assumed_price`` and ``initial_margin``.
    """
    return _up(
        opening_cost(
            kind,
            side,
            model=model,
            quantity=quantity,
            order_price=order_price,
            last_price=last_price,
            mark_price=mark_price,
            leverage=leverage,
            contract_size=contract_size,
        )
    )


def opening_cost(  # noqa: PLR0913 - the model, the order, the market and the leverage
    kind: OrderKind,
    side: PositionDirection,
    *,
    model: MarginModel,
    quantity: Decimal,
    order_price: Decimal | None,
    last_price: Decimal,
    mark_price: Decimal,
    leverage: int,
    contract_size: Decimal | None,
) -> Fraction:
    """``cost_to_open`` before its one rounding up to ``MONEY_QUANTUM``, exactly (linear in the
    quantity: what one unit of a cap takes, plan task R7).

    Raises:
        ValueError: as ``cost_to_open``.
    """
    sign = _sign(side)
    margin_model = _margin_model(model)
    if margin_model in VENUE_ROWS:
        raise ValueError(f"no cost-to-open row for {margin_model} (the venue plans give none)")
    if margin_model in PLACEHOLDER_ROWS:
        raise ValueError(f"no cost-to-open row for {margin_model} (a placeholder row)")
    size = _not_negative(quantity, "the quantity")
    cs, _ = _contract(margin_model, contract_size, None)
    lever = _leverage(leverage)
    mark = _positive(mark_price, "the mark price")
    assumed = Fraction(
        assumed_price(
            kind, side, order_price=order_price, last_price=last_price, mark_price=mark_price
        )
    )
    filled = assumed if order_price is None else Fraction(order_price)
    if cs is None:
        margin = size * assumed / lever
        open_loss = size * max(_ZERO, -sign * (mark - filled))
    else:
        margin = size * cs / (lever * min(assumed, mark))
        open_loss = size * cs * max(_ZERO, -sign * (_ONE / filled - _ONE / mark))
    return margin + open_loss


def fee_estimate(
    *, quantity: Decimal, price: Decimal, rate: Decimal, contract_size: Decimal | None
) -> Decimal:
    """The fee of a fill in the margin asset: ``q x p x rate`` (linear) or ``N x CS / p x rate``
    (inverse), rounded up to ``MONEY_QUANTUM`` (a rebate, a negative rate, is rounded toward zero).

    Raises:
        ValueError: ``quantity`` is negative, ``price`` or the contract size is not above zero, or
            ``rate`` is not a finite Decimal.
    """
    notional = _margin_notional(
        _not_negative(quantity, "the quantity"),
        _positive(price, "the price"),
        _contract_size(contract_size),
    )
    return _up(notional * _any_sign(rate, "the fee rate"))


def funding_model_of(model: MarginModel) -> FundingModel:
    """The funding model of ``model`` (``FUNDING_MODELS``).

    Raises:
        ValueError: a model with no row here.
    """
    return FUNDING_MODELS[_margin_model(model)]


class FundingCaps(_Value):
    """The instrument's bounds of its hourly relative funding rate (Kraken plan 4.5; kept on the
    instrument by task KR6): ``max_rate`` is ``maxRelativeFundingRate``, "the absolute value of the
    maximum permissible funding rate" (above zero; 0.5% per hour on most perpetuals today, 1-2% on a
    few, LIVE 2026-10-16), and ``min_rate`` is ``minRelativeFundingRate`` where the instrument has
    one (pre-IPO perpetuals), else None: the bound below is then ``-max_rate``. Never a constant of
    this module."""

    max_rate: ExactDecimal
    min_rate: ExactDecimal | None

    @model_validator(mode="after")
    def _bounds(self) -> Self:
        if not 0 < self.max_rate < 1:
            raise ValueError("the maximum relative funding rate lies in (0, 1)")
        if self.min_rate is not None and not -1 < self.min_rate <= self.max_rate:
            raise ValueError("the minimum relative funding rate lies in (-1, max_rate]")
        return self

    @property
    def lower(self) -> Decimal:
        """The lowest permissible rate: ``min_rate``, else ``-max_rate``."""
        return self.max_rate.copy_negate() if self.min_rate is None else self.min_rate


def capped_hourly_rate(rate: Decimal, caps: FundingCaps) -> Decimal:
    """``rate`` (relative, per hour) clamped into ``[caps.lower, caps.max_rate]``, exactly.

    Raises:
        ValueError: ``rate`` is not a finite Decimal, or ``caps`` is not a FundingCaps.
    """
    value = _finite(rate, "the hourly funding rate")
    if not isinstance(caps, FundingCaps):
        raise TypeError("the caps are a FundingCaps")
    return min(max(value, caps.lower), caps.max_rate)


class HourlyFunding(_Value):
    """The funding fields of one CONTINUOUS_HOURLY ticker row (Kraken plan 4.5, REST ``/tickers``
    or the WS ticker).

    ``relative_rate`` is ``relativeFundingRate`` (the rate of the current hour, relative, per hour)
    and ``relative_prediction`` ``relativeFundingRatePrediction`` (the next hour's), None for a
    REST row without it (the rate alone then; a WS frame without the field means 0, which the
    adapter writes). ``absolute_rate`` and ``absolute_prediction`` are ``fundingRate`` and
    ``fundingRatePrediction``: USD per contract per hour, the relative value times the index at
    calculation time (LIVE PF_XBTUSD 1.5668 against 1.91e-05). They are a logged cross-check only
    and NEVER a rate: nothing in this module reads them.
    """

    relative_rate: ExactDecimal
    relative_prediction: ExactDecimal | None
    absolute_rate: ExactDecimal | None
    absolute_prediction: ExactDecimal | None


def adverse_hourly_rate(
    side: PositionDirection, funding: HourlyFunding, caps: FundingCaps
) -> Decimal:
    """``r_h``: the larger ADVERSE of the relative rate and the relative prediction, per hour, each
    clamped by ``caps`` first (Kraken plan 4.4 R9 and 4.5): ``max(0, side x capped rate)`` over the
    two (a long pays a rate above zero, a short one below). Zero when both favour the side.

    Raises:
        ValueError: a FLAT side, or as ``capped_hourly_rate``.
    """
    sign = _sign(side)
    if not isinstance(funding, HourlyFunding):
        raise TypeError("the funding is an HourlyFunding")
    rates = [funding.relative_rate]
    if funding.relative_prediction is not None:
        rates.append(funding.relative_prediction)
    adverse = max(_ZERO, *(sign * Fraction(capped_hourly_rate(rate, caps)) for rate in rates))
    return _exact_decimal(adverse)


def funding_estimate(  # noqa: PLR0913 - the model, the position, the rate, its count and caps
    *,
    model: MarginModel,
    side: PositionDirection,
    quantity: Decimal,
    mark_price: Decimal,
    rate: Decimal,
    intervals: int | Decimal,
    contract_size: Decimal | None,
    contract_value: Decimal | None,
    caps: FundingCaps | None = None,
) -> Decimal:
    """What the position PAYS over ``intervals`` at ``rate`` (above zero: it pays; below zero: it
    receives), in the margin asset, rounded up to ``MONEY_QUANTUM``, on the row of ``model``.

    DISCRETE rows (``FUNDING_MODELS``; ``caps`` None, which a DISCRETE caller may leave out: the
    one keyword with a default, so the P4 callers are unchanged): ``intervals`` funding payments,
    one payment being the position value at the mark times the rate, in the margin asset: ``mark x
    q x rate`` for BINANCE_USDM (DOC 2026-03-06) and BYBIT_LINEAR (ESTIMATE); ``N x CS / mark x
    rate`` in the coin for BINANCE_COINM (DOC); ``n x contract_value x mark x rate`` for OKX_SWAP
    (n contracts, ESTIMATE). ``intervals`` is counted from the venue's own funding times
    (``funding_times_within``), never from an assumed 8 h interval.

    CONTINUOUS_HOURLY (KRAKEN_PF; Kraken plan 4.5): ``rate`` is the relative rate PER HOUR,
    clamped into the instrument's ``caps`` (given exactly for this model), and ``intervals`` is a
    number of HOURS (an int or a finite Decimal, including part of an hour):
    ``mark x q x capped rate x hours``, pro rata, with no funding time or payment count.
    A long pays when the rate is above zero, a short when it is below. A row of
    ``PLACEHOLDER_ROWS`` is refused.

    Raises:
        ValueError: a model with no row or a placeholder row, a FLAT side, ``quantity`` negative,
            ``mark_price``, the contract size or the contract value not above zero (or given to a
            model that does not take it, or missing), ``rate`` not finite, ``intervals`` not an
            integer of zero or more on a DISCRETE row (a nonnegative Decimal is allowed for hours),
            or ``caps`` given to a DISCRETE row or missing for a
            CONTINUOUS_HOURLY one.
    """
    sign = _sign(side)
    margin_model = _margin_model(model)
    if margin_model in PLACEHOLDER_ROWS:
        raise ValueError(f"no funding row for {margin_model} (a placeholder row)")
    cs, cv = _contract(margin_model, contract_size, contract_value)
    hourly = FUNDING_MODELS[margin_model] is FundingModel.CONTINUOUS_HOURLY
    payments = (
        _not_negative(intervals, "the funding hours")
        if hourly and isinstance(intervals, Decimal)
        else Fraction(_integer(intervals, 0, "the number of funding intervals"))
    )
    size = _not_negative(quantity, "the quantity") * (_ONE if cv is None else cv)
    notional = _margin_notional(size, _positive(mark_price, "the mark price"), cs)
    if hourly != (caps is not None):
        raise ValueError(
            f"{margin_model} {'needs' if hourly else 'takes no'} funding caps (Kraken plan 4.5)"
        )
    paid = _any_sign(rate, "the funding rate")
    if caps is not None:
        paid = Fraction(capped_hourly_rate(rate, caps))
    return _up(sign * paid * notional * payments)


def funding_times_within(
    *, next_funding_ms: int, interval_ms: int, start_ms: int, end_ms: int
) -> int:
    """How many funding times fall in the hold ``[start_ms, end_ms]``: the venue's next funding
    time and every ``interval_ms`` after it (P4 AMENDMENT 5: the interval always comes from the
    venue's data, never an assumed 8 h; Binance ``fundingInfo`` hours, Bybit ``fundingInterval``
    minutes, OKX ``nextFundingTime - fundingTime``). A funding time at either end counts: one
    payment more is the cautious side of a cost.

    Raises:
        ValueError: a time or the interval not an integer; the interval not above zero; the next
            funding time before the start (stale: it has passed, or 0 for a contract that pays
            none); the end before the start.
    """
    following = _integer(next_funding_ms, 0, "the next funding time")
    interval = _integer(interval_ms, 1, "the funding interval")
    start = _integer(start_ms, 0, "the start of the hold")
    end = _integer(end_ms, start, "the end of the hold")
    if following < start:
        raise ValueError("the next funding time lies at or after the start of the hold")
    if end < following:
        return 0
    return (end - following) // interval + 1


class CostTerms(_Value):
    """The cost inputs of the loss per unit (RK-42): the entry and exit fee rates (taker unless the
    entry is post-only), the funding rate of one interval (signed, as the exchange sends it), the
    number of intervals ``n_fund`` (``risk.inv.funding_intervals`` on a DISCRETE row, 0 for a
    delivery contract; on a CONTINUOUS_HOURLY row the hours of ``venue.kraken.funding_risk_h``,
    ``hourly_cost_terms``) and the stop-slippage multiplier ``k_s`` (``risk.inv.slippage_k``).
    Unknown is not a value here: the engine refuses the entry before it asks (RK-43)."""

    entry_fee_rate: ExactDecimal
    exit_fee_rate: ExactDecimal
    funding_rate: ExactDecimal
    funding_intervals: Annotated[StrictInt, Field(ge=0)]
    slippage_k: ExactDecimal

    @model_validator(mode="after")
    def _ranges(self) -> Self:
        if not all(-1 < rate < 1 for rate in (self.entry_fee_rate, self.exit_fee_rate)):
            raise ValueError("a fee rate lies in (-1, 1)")
        if not -1 < self.funding_rate < 1:
            raise ValueError("a funding rate lies in (-1, 1)")
        if self.slippage_k < 0:
            raise ValueError("the slippage multiplier is zero or more")
        return self


def loss_per_unit(
    *,
    side: PositionDirection,
    entry_price: Decimal,
    stop_price: Decimal,
    stop_slippage: Decimal,
    costs: CostTerms,
    contract_size: Decimal | None,
) -> Decimal:
    """The planned loss at the stop of ONE unit, costs included (RK-42; plan task R4), in the
    quote currency (USD for an inverse contract).

    ``S_x = stop - side x k_s x stop_slippage`` (the stop moved to the loss side) and, per unit of
    a linear contract, ``L_u = |P_e - S_x| + c_e P_e + c_x S_x + P_e max(0, side x funding rate)
    n_fund``, exact. Per contract of an inverse one: ``CS x |P_e - S_x| / P_e + CS x (c_e + c_x +
    max(0, side x funding rate) n_fund)``, rounded up to ``MONEY_QUANTUM``: the USD loss of one
    contract at the stop is exactly ``CS x |P_e - S_x| / P_e``, and a COIN-M fee or funding
    payment is the rate on the contract's USD face ``CS`` (a coin amount ``CS x rate / price``
    worth ``CS x rate`` at that price), the same exit fee as task R7's book rows.
    A fee rebate (a negative rate) counts as zero: a rebate never makes a size larger.
    ``stop_slippage`` is a price amount.

    Raises:
        ValueError: a FLAT side; a price or the contract size not above zero; a stop that is not on
            the loss side of the entry; a negative slippage; or a slipped stop at or below zero.
    """
    sign = _sign(side)
    entry = _positive(entry_price, "the entry price")
    stop = _positive(stop_price, "the stop price")
    slippage = _not_negative(stop_slippage, "the stop slippage")
    cs = _contract_size(contract_size)
    if sign * (entry - stop) <= 0:
        raise ValueError("the stop lies on the loss side of the entry")
    exit_price = stop - sign * Fraction(costs.slippage_k) * slippage
    if exit_price <= 0:
        raise ValueError("the slipped stop is not a price above zero")
    adverse_funding = max(_ZERO, sign * Fraction(costs.funding_rate))
    entry_fee = max(_ZERO, Fraction(costs.entry_fee_rate))
    exit_fee = max(_ZERO, Fraction(costs.exit_fee_rate))
    carry = entry_fee + adverse_funding * costs.funding_intervals
    if cs is None:
        loss = abs(entry - exit_price) + carry * entry + exit_fee * exit_price
        return _exact_decimal(loss)
    return _up(cs * abs(entry - exit_price) / entry + cs * (carry + exit_fee))


# ---------------------------------------------------------------------------------------------
# The CONTINUOUS_HOURLY rows of R4 and R9, and the venue position caps (Kraken task KR1)
# ---------------------------------------------------------------------------------------------


def funding_intervals_of(model: MarginModel, *, discrete: int, hourly_horizon_h: int) -> int:
    """``n_fund`` of the loss per unit on the row of ``model`` (P4 AMENDMENT 10): ``discrete``
    (``risk.inv.funding_intervals``) on a DISCRETE row, ``hourly_horizon_h`` (the wall-clock horizon
    ``venue.kraken.funding_risk_h``, P4's 3 x 8 h) on a CONTINUOUS_HOURLY row. The planned hold is
    not added on either, as DISCRETE's count ignores it.

    Raises:
        ValueError: a model with no row; a count not an integer of zero or more.
    """
    count = _integer(discrete, 0, "the discrete funding intervals")
    hours = _integer(hourly_horizon_h, 0, "the hourly funding horizon")
    if funding_model_of(model) is FundingModel.CONTINUOUS_HOURLY:
        return hours
    return count


def hourly_cost_terms(
    *,
    side: PositionDirection,
    funding: HourlyFunding,
    caps: FundingCaps,
    entry_fee_rate: Decimal,
    exit_fee_rate: Decimal,
    slippage_k: Decimal,
    horizon_h: int,
) -> CostTerms:
    """The ``CostTerms`` of the loss per unit on a CONTINUOUS_HOURLY row (Kraken plan 4.5; R9
    builds them, ``loss_per_unit``'s code is unchanged): the funding rate is ``side x r_h``
    (``adverse_hourly_rate``: the larger adverse of the relative rate and its prediction, each
    capped), so the term the loss counts is ``r_h`` per hour, and the intervals are ``horizon_h``
    HOURS (``venue.kraken.funding_risk_h``, never ``risk.inv.funding_intervals``).

    Raises:
        ValueError: as ``adverse_hourly_rate``, a negative horizon, or a term ``CostTerms`` refuses.
    """
    adverse = adverse_hourly_rate(side, funding, caps)
    return CostTerms(
        entry_fee_rate=entry_fee_rate,
        exit_fee_rate=exit_fee_rate,
        funding_rate=_exact_decimal(_sign(side) * Fraction(adverse)),
        funding_intervals=_integer(horizon_h, 0, "the hourly funding horizon"),
        slippage_k=slippage_k,
    )


def hourly_funding_reserve(
    *,
    side: PositionDirection,
    funding: HourlyFunding,
    caps: FundingCaps,
    mark_notional: Decimal,
    hours: int,
) -> Decimal:
    """What R9 keeps back for one open CONTINUOUS_HOURLY position, because isolated funding is paid
    from the general wallet (Kraken plan 4.4, DOC S-MARGIN): ``r_h x N_mark x hours``, ``r_h`` the
    adverse rate of ``adverse_hourly_rate`` and ``hours`` ``venue.kraken.funding_reserve_h``,
    rounded up to ``MONEY_QUANTUM``. COMPUTED (LIVE 2026-10-16T03:51:10Z): a PF_XBTUSD long of
    N 49 USD keeps about 0.022 USD (the absolute prediction 1.5668 would keep 1,842 USD).

    Raises:
        ValueError: as ``adverse_hourly_rate``; a negative notional or hour count.
    """
    adverse = Fraction(adverse_hourly_rate(side, funding, caps))
    notional = _not_negative(mark_notional, "the mark notional")
    return _up(adverse * notional * _integer(hours, 0, "the reserve hours"))


class PositionCaps(_Value):
    """The venue's caps on one instrument (Kraken plan 4.4; kept on the instrument by task KR6),
    each None when the instrument has none: ``max_position_size`` (``maxPositionSize``, the most
    contracts one position may hold; one contract is one base unit), ``max_open_interest_usd``
    (``maxOpenInterestUsd``, a hard cap on the market-wide open interest in USD) and
    ``max_open_interest_share`` (``maxOpenInterestShare``, the largest share of the market-wide
    open interest one user may hold on either side), with ``open_interest`` the market-wide open
    interest in base units (the ticker's ``openInterest``), needed exactly when an open-interest cap
    is given."""

    max_position_size: ExactDecimal | None
    max_open_interest_usd: ExactDecimal | None
    max_open_interest_share: ExactDecimal | None
    open_interest: ExactDecimal | None

    @model_validator(mode="after")
    def _ranges(self) -> Self:
        for value in (self.max_position_size, self.max_open_interest_usd):
            if value is not None and value <= 0:
                raise ValueError("a position or open-interest cap lies above zero")
        share = self.max_open_interest_share
        if share is not None and not 0 < share <= 1:
            raise ValueError("an open-interest share lies in (0, 1]")
        if self.open_interest is not None and self.open_interest < 0:
            raise ValueError("the open interest is zero or more")
        capped = self.max_open_interest_usd is not None or share is not None
        if capped and self.open_interest is None:
            raise ValueError("an open-interest cap needs the open interest")
        return self


def venue_position_cap(
    *,
    side: PositionDirection,
    quantity: Decimal,
    held: Decimal,
    price: Decimal,
    caps: PositionCaps,
    step: Decimal,
) -> tuple[Decimal, RiskCode | None]:
    """The largest quantity of ``quantity`` that the venue's caps allow on top of ``held`` (the
    signed position in base units: above zero long), rounded DOWN to ``step``, and
    ``RISK.VENUE_POSITION_CAP`` when that is less than asked (Kraken plan 4.4, P4 AMENDMENT 10 R9).

    The resulting position ``held + side x q`` stays within ``max_position_size`` and within
    ``max_open_interest_share x open_interest`` in size, and ``q`` adds no more than
    ``max_open_interest_usd / price - open_interest`` to the market's open interest (every unit
    counted as new interest: the cautious side). A cap that is None does not bind.

    Raises:
        ValueError: a FLAT side; ``quantity``, ``price`` or ``step`` not above zero; ``held`` not a
            finite Decimal; ``caps`` not a PositionCaps.
    """
    sign = _sign(side)
    wanted = _positive(quantity, "the quantity")
    position = _any_sign(held, "the held position")
    at = _positive(price, "the price")
    _positive(step, "the step")
    if not isinstance(caps, PositionCaps):
        raise TypeError("the caps are a PositionCaps")
    room = wanted
    size_caps = [None if caps.max_position_size is None else Fraction(caps.max_position_size)]
    if caps.max_open_interest_share is not None and caps.open_interest is not None:
        size_caps.append(Fraction(caps.max_open_interest_share) * Fraction(caps.open_interest))
    for cap in size_caps:
        if cap is not None:
            room = min(room, max(_ZERO, cap - sign * position))
    if caps.max_open_interest_usd is not None and caps.open_interest is not None:
        headroom = Fraction(caps.max_open_interest_usd) / at - Fraction(caps.open_interest)
        room = min(room, max(_ZERO, headroom))
    allowed = _snap(room, step, ROUND_FLOOR)
    return allowed, (None if allowed >= quantity else RiskCode.VENUE_POSITION_CAP)
