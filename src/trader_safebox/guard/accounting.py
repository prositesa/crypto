"""The GR-1 money terms: W, F_next, A_v, K_p, E_v, D_v, H_v, T, F_used, the gap terms, the
leverage bound and the B3 trim.

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1 "Notation per venue v": E_v, E_v^day,
    R, W linear and inverse, Funding and phi_s, A_v and the coin-pool term K_p; the checks G6,
    G6F, G7, G9, G9g and G10; the backstop B3), section 6.D (KRAKEN: E_kr = min(collateralValue,
    marginEquity), the tier basis and c_KRAKEN = F_V, the venue max) and task SI1 (the public
    names w_linear, w_inverse, f_next, at_risk, leverage_bound, coin_pool_k, gap_terms, b3_trim).
Filled in: task SI1 of the SAFE BOX plan (the pure guard kernel).

Every function takes exact inputs and returns one rounded figure (``money.up`` for a loss, a
reserve or an exposure; ``money.down`` for an equity, a budget or a headroom). Quantities: a
linear leg is its BASE quantity after the contract multiplier; an inverse leg is its number of
contracts n with its USD face CS (so its USD notional is n x CS, with no further conversion).

Pure: no I/O, no clock, no import outside the standard library and this package.
"""

import itertools
import math
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_safebox.guard.money import (
    ONE,
    ZERO,
    GuardInputError,
    Side,
    UsdFactors,
    down,
    exact_decimal,
    nonnegative,
    positive,
    rational,
    unit_share,
    up,
    whole,
)
from trader_safebox.wire import Venue

TWO: Final = Fraction(2)
HARD_LEVERAGE_MAX: Final = 50
"""si 4.5 G7: L <= 50 on every venue (his LEVERAGE ceiling can only lower it)."""


# ---------------------------------------------------------------------------------------------
# W: the per-order risk (GR-1 "Per-order risk W")
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One leg of a position under its one declared stop (an ADD sums its legs).

    ``size`` is the base quantity after the contract multiplier (linear), or the number of
    contracts n (inverse, with ``contract_size`` CS in USD per contract).
    """

    price: Decimal
    size: Decimal
    contract_size: Decimal | None

    def __post_init__(self) -> None:
        positive(self.price, "leg price")
        positive(self.size, "leg size")
        if self.contract_size is not None:
            positive(self.contract_size, "contract_size")


def _w_exact(leg: Leg, stop: Fraction, fee: Fraction, slip: Fraction) -> Fraction:
    price, size = Fraction(leg.price), Fraction(leg.size)
    if leg.contract_size is None:
        return size * (abs(price - stop) + fee * (price + stop) + slip * stop)
    usd = size * Fraction(leg.contract_size)
    return usd * (abs(price - stop) / min(price, stop) + TWO * fee + slip)


def w_linear(*, price: Decimal, stop: Decimal, qty: Decimal, f_v: Decimal, a: Decimal) -> Decimal:
    """W = q (|P - S| + f_v (P + S) + a S), in USD, rounded up."""
    leg = Leg(price=price, size=qty, contract_size=None)
    return up(_w_exact(leg, positive(stop, "stop"), unit_share(f_v, "f_v"), unit_share(a, "a")))


def w_inverse(
    *,
    price: Decimal,
    stop: Decimal,
    contracts: Decimal,
    contract_size: Decimal,
    f_v: Decimal,
    a: Decimal,
) -> Decimal:
    """W = n CS (|P - S| / min(P, S) + 2 f_v + a), in USD (QR-10), rounded up."""
    leg = Leg(price=price, size=contracts, contract_size=contract_size)
    return up(_w_exact(leg, positive(stop, "stop"), unit_share(f_v, "f_v"), unit_share(a, "a")))


def w_exact_legs(legs: tuple[Leg, ...], *, stop: Decimal, f_v: Decimal, a: Decimal) -> Fraction:
    """The exact W of an ADD: the sum of its legs under the position's one declared stop."""
    if not legs:
        raise GuardInputError("W needs at least one leg")
    if len({leg.contract_size is None for leg in legs}) != 1:
        raise GuardInputError("an ADD has one contract kind")
    s, fee, slip = positive(stop, "stop"), unit_share(f_v, "f_v"), unit_share(a, "a")
    return sum((_w_exact(leg, s, fee, slip) for leg in legs), ZERO)


def w_legs(legs: tuple[Leg, ...], *, stop: Decimal, f_v: Decimal, a: Decimal) -> Decimal:
    """W of an ADD (or of one new leg), rounded up once."""
    return up(w_exact_legs(legs, stop=stop, f_v=f_v, a=a))


def leg_notional(leg: Leg, mark: Fraction) -> Fraction:
    """The USD notional of a leg at ``mark``: |q| x mark (linear) or n x CS (inverse)."""
    if leg.contract_size is None:
        return Fraction(leg.size) * mark
    return Fraction(leg.size) * Fraction(leg.contract_size)


# ---------------------------------------------------------------------------------------------
# Funding (GR-1 "Funding": phi_s, the larger adverse rate; F_next, the next single payment)
# ---------------------------------------------------------------------------------------------


def adverse_rate_exact(side: Side, predicted: Decimal, last: Decimal) -> Fraction:
    """phi_s = max(0, side x predicted, side x last): side is applied to EACH rate first."""
    sign = side.sign
    return max(ZERO, sign * rational(predicted, "predicted"), sign * rational(last, "last"))


def f_next(*, side: Side, notional_usd: Decimal, predicted: Decimal, last: Decimal) -> Decimal:
    """F_next = notional x phi_s: the position's NEXT single funding payment, rounded up.

    ``notional_usd`` is |q| x mark (linear) or n x CS (inverse). KRAKEN passes its hourly
    relative_funding_rate (last) and relative_funding_rate_prediction (6.D F_next).
    """
    notional = nonnegative(notional_usd, "notional_usd")
    return up(notional * adverse_rate_exact(side, predicted, last))


# ---------------------------------------------------------------------------------------------
# G7: the leverage bound
# ---------------------------------------------------------------------------------------------


class TierBasis(StrEnum):
    """The unit a venue's maintenance tiers are keyed by (G7: "contract quantity on OKX; USD
    notional, numNonContractUnits, on Kraken")."""

    USD_NOTIONAL = "USD_NOTIONAL"
    CONTRACTS = "CONTRACTS"


TIER_BASIS: Final[Mapping[Venue, TierBasis]] = MappingProxyType(
    {
        Venue.BINANCE: TierBasis.USD_NOTIONAL,
        Venue.BYBIT: TierBasis.USD_NOTIONAL,
        Venue.OKX: TierBasis.CONTRACTS,
        Venue.KRAKEN: TierBasis.USD_NOTIONAL,
    }
)
"""si 4.5 G7 and 6.D: the tier basis of each venue."""

CLOSE_FEE_VENUES: Final = frozenset({Venue.OKX, Venue.KRAKEN})
"""si 4.5 G7: c_v is the taker-fee ceiling on OKX and on KRAKEN (both liquidation formulas include
the close fee), 0 elsewhere."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Tier:
    """One maintenance tier: it holds sizes from ``floor`` (inclusive) to the next tier's floor."""

    floor: Decimal
    maintenance_rate: Decimal
    initial_rate: Decimal | None

    def __post_init__(self) -> None:
        nonnegative(self.floor, "tier floor")
        unit_share(self.maintenance_rate, "maintenance_rate")
        if self.initial_rate is not None:
            positive(self.initial_rate, "initial_rate")


@dataclass(frozen=True, slots=True, kw_only=True)
class TierTable:
    """A venue's tier table as the guard read it, with its sha256 (BRACKET_CHANGED)."""

    basis: TierBasis
    tiers: tuple[Tier, ...]
    sha256: str

    def __post_init__(self) -> None:
        floors = [Fraction(tier.floor) for tier in self.tiers]
        if not floors or floors[0] != 0 or floors != sorted(set(floors)):
            raise GuardInputError("tiers start at 0 and rise strictly")


def tier_size(
    table: TierTable,
    *,
    qty: Fraction,
    price: Fraction,
    contract_size: Fraction | None,
    leverage: int,
) -> Fraction:
    """The size G7 looks the tier up at: the position after the order at Q x P x (1 + 1/L).

    USD notional (inverse: n x CS) on a USD basis, the contract quantity on a contract basis.
    """
    bound = 1 + Fraction(1, whole(leverage, "leverage", 1))
    if table.basis is TierBasis.CONTRACTS:
        return qty * bound
    usd = qty * contract_size if contract_size is not None else qty * price
    return usd * bound


def tier_at(table: TierTable, size: Fraction) -> Tier:
    """The tier that contains ``size`` (the highest floor at or below it)."""
    chosen = table.tiers[0]
    for tier in table.tiers:
        if Fraction(tier.floor) <= size:
            chosen = tier
    return chosen


def maintenance_eff(*, mmr: Decimal, c_v: Decimal, m_min: Decimal) -> Decimal:
    """m_eff = max(m_min, MMR_t + c_v) (G7); exact."""
    value = max(unit_share(m_min, "m_min"), unit_share(mmr, "mmr") + unit_share(c_v, "c_v"))
    return up(value)


def leverage_bound(d: Decimal, m_eff: Decimal, *, buffer_mult: int, cap: int) -> int:
    """L_max = min(cap, floor((1 - (B + 1) d) / ((B + 1) d + m_eff))); 0 when (B + 1) d >= 1.

    The one line of G7 for every venue, linear and inverse, long and short: (1 - k)/(k + m) with
    k = (B + 1) d is the exact bound of an isolated INVERSE LONG, the strictest of the four cases.
    """
    k = (whole(buffer_mult, "buffer_mult", 1) + 1) * nonnegative(d, "d")
    if k >= 1:
        return 0
    return min(whole(cap, "cap", 1), math.floor((1 - k) / (k + positive(m_eff, "m_eff"))))


def kraken_venue_max(*, initial_rate: Decimal, extreme_multiplier: Decimal) -> int:
    """KRAKEN's venue max floor(1 / (IM_t x extremeVolatilityInitialMarginMultiplier)) (6.D)."""
    product = positive(initial_rate, "initial_rate") * positive(extreme_multiplier, "multiplier")
    return math.floor(1 / product)


@dataclass(frozen=True, slots=True, kw_only=True)
class LeverageBound:
    """What guard.leverage_bound returns (4.4 verb row; 6.D): L_max, m_eff and the tier sha."""

    l_max: int
    m_eff: Decimal
    tier_sha256: str
    within_buffer: bool


def stop_distance(entry: Fraction, stop: Fraction) -> Fraction:
    """d = |P - S| / P (an ADD uses its averaged entry under the one declared stop)."""
    return abs(entry - stop) / entry


def guard_leverage_bound(  # noqa: PLR0913 - the G7 inputs of the verb, each named by the plan
    *,
    venue: Venue,
    entry: Decimal,
    stop: Decimal,
    position_qty: Decimal,
    contract_size: Decimal | None,
    leverage: int,
    table: TierTable,
    f_v: Decimal,
    m_min: Decimal,
    buffer_mult: int,
    cap: int,
) -> LeverageBound:
    """G7 at leverage ``leverage``: the tier at Q x P x (1 + 1/L), m_eff and L_max.

    ``position_qty`` is the position AFTER the order (base quantity, or contracts for inverse).
    ``within_buffer`` is False when (B + 1) d >= 1 (G7 refuses).
    """
    if table.basis is not TIER_BASIS[venue]:
        raise GuardInputError("the tier table is not on the venue's tier basis")
    return _guard_leverage_bound_exact(
        venue=venue,
        entry=positive(entry, "entry"),
        stop=positive(stop, "stop"),
        position_qty=positive(position_qty, "position_qty"),
        contract_size=None if contract_size is None else positive(contract_size, "contract_size"),
        leverage=leverage,
        table=table,
        f_v=f_v,
        m_min=m_min,
        buffer_mult=buffer_mult,
        cap=cap,
    )


def _guard_leverage_bound_exact(  # noqa: PLR0913 - exact internal inputs of the same G7 line
    *,
    venue: Venue,
    entry: Fraction,
    stop: Fraction,
    position_qty: Fraction,
    contract_size: Fraction | None,
    leverage: int,
    table: TierTable,
    f_v: Decimal,
    m_min: Decimal,
    buffer_mult: int,
    cap: int,
) -> LeverageBound:
    """G7 on already validated exact terms, including an ADD's rational average entry.

    The public Decimal-only wrapper above validates external inputs. The gate supplies
    Fractions derived from its validated legs and stop; never rounded prices or quantities.
    """
    if table.basis is not TIER_BASIS[venue]:
        raise GuardInputError("the tier table is not on the venue's tier basis")
    if min(entry, stop, position_qty) <= 0 or (contract_size is not None and contract_size <= 0):
        raise GuardInputError("the exact G7 prices and quantity must be positive")
    size = tier_size(
        table,
        qty=position_qty,
        price=entry,
        contract_size=contract_size,
        leverage=leverage,
    )
    c_v = f_v if venue in CLOSE_FEE_VENUES else Decimal(0)
    m_eff = maintenance_eff(mmr=tier_at(table, size).maintenance_rate, c_v=c_v, m_min=m_min)
    d = up(stop_distance(entry, stop))
    l_max = leverage_bound(d, m_eff, buffer_mult=buffer_mult, cap=cap)
    within = (buffer_mult + 1) * Fraction(d) < 1
    return LeverageBound(l_max=l_max, m_eff=m_eff, tier_sha256=table.sha256, within_buffer=within)


# ---------------------------------------------------------------------------------------------
# E_v, A_v and the coin pool (GR-1 Notation; QR-11, QR2-02, QR2-15)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class PoolBalance:
    """One margin pool in USD (coin pools at the guard's index; USD pools before conv)."""

    pool_id: str
    wallet_usd: Decimal
    margin_balance_usd: Decimal


def venue_equity(pools: tuple[PoolBalance, ...]) -> Decimal:
    """E_v = the sum over pools of min(wallet, margin balance): losses count, open profit not."""
    total = sum(
        (
            min(rational(pool.wallet_usd, "wallet"), rational(pool.margin_balance_usd, "margin"))
            for pool in pools
        ),
        ZERO,
    )
    return down(total)


@dataclass(frozen=True, slots=True, kw_only=True)
class KrakenFlex:
    """sbox's own GET /derivatives/api/v3/accounts flex record (6.D). Only collateralValue and
    marginEquity enter E_kr; the rest is display and never enters a guard figure."""

    collateral_value: Decimal
    margin_equity: Decimal
    portfolio_value: Decimal
    balance_value: Decimal
    total_unrealized: Decimal
    unrealized_funding: Decimal


def kraken_equity(flex: KrakenFlex) -> Decimal:
    """E_kr = min(collateralValue, marginEquity) in USD (QR2-02; 6.D)."""
    return down(
        min(rational(flex.collateral_value, "collateral"), rational(flex.margin_equity, "margin"))
    )


def kraken_pool(flex: KrakenFlex) -> PoolBalance:
    """KRAKEN's one USD flex pool: wallet := collateralValue, margin balance := marginEquity."""
    return PoolBalance(
        pool_id="KRAKEN.FLEX",
        wallet_usd=flex.collateral_value,
        margin_balance_usd=flex.margin_equity,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class PoolTerms:
    """A pool's terms for A_v: its unrealised PnL U_p at the mark and its coin term K_p."""

    pool_id: str
    unrealized_usd: Decimal
    k_usd: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldRisk:
    """An open position's terms for A_v: X_pos (cover.x_pos) and its F_next."""

    pool_id: str
    x_pos_usd: Decimal
    f_next_usd: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class PendingRisk:
    """A PENDING entry's terms for A_v: its W and its F_next."""

    w_usd: Decimal
    f_next_usd: Decimal


def _at_risk_exact(
    pools: tuple[PoolTerms, ...],
    held: tuple[HeldRisk, ...],
    pending: tuple[PendingRisk, ...],
    *,
    funding: bool,
) -> Fraction:
    losses = {pool.pool_id: ZERO for pool in pools}
    if len(losses) != len(pools):
        raise GuardInputError("a pool repeats")
    total = ZERO
    for item in held:
        if item.pool_id not in losses:
            raise GuardInputError("a position names an unknown pool")
        losses[item.pool_id] += max(ZERO, -rational(item.x_pos_usd, "x_pos"))
        if funding:
            total += nonnegative(item.f_next_usd, "f_next")
    for pool in pools:
        unrealized = rational(pool.unrealized_usd, "unrealized")
        total += max(ZERO, losses[pool.pool_id] + min(ZERO, unrealized))
        total += nonnegative(pool.k_usd, "k")
    for entry in pending:
        total += nonnegative(entry.w_usd, "pending W")
        if funding:
            total += nonnegative(entry.f_next_usd, "pending f_next")
    return total


def at_risk(
    *, pools: tuple[PoolTerms, ...], held: tuple[HeldRisk, ...], pending: tuple[PendingRisk, ...]
) -> Decimal:
    """A_v, the closed form (QR-11): per pool max(0, sum max(0, -X_pos) + min(0, U_p)), plus each
    pool's K_p, plus the F_next of every open position, plus every PENDING entry at W + F_next.

    Unrealised profit never offsets another position's stop loss, because E_v excludes it.
    """
    return up(_at_risk_exact(pools, held, pending, funding=True))


def at_risk_price(
    *, pools: tuple[PoolTerms, ...], held: tuple[HeldRisk, ...], pending: tuple[PendingRisk, ...]
) -> Decimal:
    """A_v,price: A_v without its funding terms (B3)."""
    return up(_at_risk_exact(pools, held, pending, funding=False))


@dataclass(frozen=True, slots=True, kw_only=True)
class CoinPool:
    """A coin-collateral pool (Binance COIN-M, effective only if Q24 = USD): its coin wallet
    balance C_p from sbox's own read and the guard's index I_p."""

    collateral_coin: Decimal
    index_usd: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class InverseLong:
    """An inverse long of a coin pool for S_low: an open one (its S*_pos; with its liquidation
    price when it has no whole cover) or a PENDING one (its declared S)."""

    stop: Decimal
    pending: bool
    whole_cover: bool
    liquidation_price: Decimal | None


def coin_pool_low(longs: tuple[InverseLong, ...]) -> Decimal | None:
    """S_low,p: the lowest S*_pos of the open inverse longs, declared S of the pending ones and
    liquidation price of every open long without whole cover; None while the pool has no long."""
    prices: list[Decimal] = []
    for item in longs:
        positive(item.stop, "inverse long stop")
        prices.append(item.stop)
        if not item.pending and not item.whole_cover:
            if item.liquidation_price is None:
                raise GuardInputError("an uncovered inverse long needs its liquidation price")
            positive(item.liquidation_price, "liquidation_price")
            prices.append(item.liquidation_price)
    return None if not prices else min(prices)


def coin_pool_k(
    *, collateral_coin: Decimal, index_usd: Decimal, low: Decimal | None, a: Decimal
) -> Decimal:
    """K_p = C_p x max(0, I_p - S_low,p) x (1 + a); 0 while the pool has no long (QR2-15).

    A pool term: counted once per pool, kept after the fill. Shorts take no collateral credit.
    """
    if low is None:
        return Decimal(0)
    c = nonnegative(collateral_coin, "collateral_coin")
    drop = max(ZERO, positive(index_usd, "index") - positive(low, "low"))
    return up(c * drop * (1 + unit_share(a, "a")))


# ---------------------------------------------------------------------------------------------
# The budgets: D_v, H_v, T (G9) and the fast budget F_used (G10)
# ---------------------------------------------------------------------------------------------


def daily_headroom(*, step: Decimal, day_start: Decimal, realized_net: Decimal) -> Decimal:
    """The venue's day limit minus net loss from its closed trades, rounded down.

    The caller supplies the closed result after those trades' fees and funding. Marked
    equity, deposits and costs belonging to positions still open are never daily PnL.
    """
    e_day = nonnegative(day_start, "day_start")
    loss = max(ZERO, -rational(realized_net, "realized_net"))
    return down(unit_share(step, "daily step") * e_day - loss)


def venue_total_headroom(*, equity: Decimal, high_equity: Decimal, total_loss: Decimal) -> Decimal:
    """One venue's equity above its independent flow-adjusted total-loss floor."""
    floor = (1 - unit_share(total_loss, "total_loss")) * positive(high_equity, "total high")
    return down(rational(equity, "equity") - floor)


def drawdown_headroom(
    *, equity: Decimal, step: Decimal, hwm_nav: Decimal, units: Decimal
) -> Decimal:
    """H_v = E_v - (1 - DD_step_v) x HWM_g,v x U_g,v (the guard's own E_v-basis ledger)."""
    floor = (
        (1 - unit_share(step, "drawdown step"))
        * positive(hwm_nav, "hwm")
        * positive(units, "units")
    )
    return down(rational(equity, "equity") - floor)


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueTotal:
    """One venue's terms of the total check: E_v and A_v in USD with the venue's conv factors,
    and R_v in the aggregate unit (R_kr_agg is booked in it at each FLOW row, 6.D)."""

    equity_usd: Decimal
    at_risk_usd: Decimal
    reference_usd: Decimal
    factors: UsdFactors


def total_headroom(*, venues: tuple[VenueTotal, ...], total_loss: Decimal) -> Decimal:
    """T = sum E_v - (1 - TOTAL_LOSS) R, with E_v through conv (equity factor), rounded down."""
    equity = sum((rational(v.equity_usd, "equity") * v.factors.equity for v in venues), ZERO)
    reference = sum((rational(v.reference_usd, "reference") for v in venues), ZERO)
    return down(equity - (1 - unit_share(total_loss, "total_loss")) * reference)


def total_at_risk(venues: tuple[VenueTotal, ...]) -> Decimal:
    """sum A_v over the venues, each through conv (loss factor), rounded up."""
    return up(sum((nonnegative(v.at_risk_usd, "at_risk") * v.factors.loss for v in venues), ZERO))


@dataclass(frozen=True, slots=True, kw_only=True)
class ArmingDay:
    """Today's closed result of the ARMING-origin positions of one venue, by component."""

    realized_pnl_usd: Decimal
    fees_usd: Decimal
    funding_usd: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class FastHeld:
    """An open position for G10: its X_pos and whether ARMING opened it."""

    x_pos_usd: Decimal
    arming: bool


def fast_used(*, day: ArmingDay, held: tuple[FastHeld, ...]) -> Decimal:
    """F_used,v = max(0, -(net realised PnL today, after fees and funding, of ARMING-origin
    positions)) + sum max(0, -X_pos) over those still open (G10), rounded up."""
    net = (
        rational(day.realized_pnl_usd, "realized")
        - nonnegative(day.fees_usd, "fees")
        + rational(day.funding_usd, "funding")
    )
    open_loss = sum(
        (max(ZERO, -rational(item.x_pos_usd, "x_pos")) for item in held if item.arming), ZERO
    )
    return up(max(ZERO, -net) + open_loss)


# ---------------------------------------------------------------------------------------------
# G9g: the gap terms (PC2-07, QR2-14)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class GapHeld:
    """An open position's gap term, from sbox's own position reads (G9g)."""

    isolated_margin_usd: Decimal
    liquidation_fee_usd: Decimal
    entry_fee_usd: Decimal
    funding_reserve_usd: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class GapPending:
    """A pending entry's gap term: q x P / L_g + 2 f_v x q x P (G9g)."""

    notional_usd: Decimal
    leverage: int
    f_v: Decimal


def gap_terms(*, held: tuple[GapHeld, ...], pending: tuple[GapPending, ...]) -> Decimal:
    """The sum of G9g gap terms (isolated margin + liquidation fee + entry fee paid + the Kraken
    funding reserve, and q P / L_g + 2 f_v q P per pending entry), rounded up."""
    total = sum(
        (
            nonnegative(item.isolated_margin_usd, "isolated_margin")
            + nonnegative(item.liquidation_fee_usd, "liquidation_fee")
            + nonnegative(item.entry_fee_usd, "entry_fee")
            + nonnegative(item.funding_reserve_usd, "funding_reserve")
            for item in held
        ),
        ZERO,
    )
    for entry in pending:
        notional = nonnegative(entry.notional_usd, "notional")
        leverage = whole(entry.leverage, "leverage", 1)
        total += notional / leverage + TWO * unit_share(entry.f_v, "f_v") * notional
    return up(total)


# ---------------------------------------------------------------------------------------------
# B3: the smallest trim that restores the fit (QR2-07)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class TrimCandidate:
    """A position paying at T_f, as B3 sees it. ``x_pos_usd``, ``unrealized_usd`` and
    ``f_next_usd`` are for the whole quantity ``qty`` and scale with the quantity kept.
    ``unit_cost_usd`` is the USD notional of one quantity unit at the mark (mark, or CS)."""

    key: str
    pool_id: str
    qty: Decimal
    step: Decimal
    min_qty: Decimal
    unit_cost_usd: Decimal
    x_pos_usd: Decimal
    unrealized_usd: Decimal
    f_next_usd: Decimal


@dataclass(frozen=True, slots=True, kw_only=True)
class Trim:
    """One B3 action: reduce ``key`` by ``qty`` (``whole`` when it closes the position)."""

    key: str
    qty: Decimal
    whole: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class TrimResult:
    """The B3 actions in order, and whether the fit holds after them."""

    trims: tuple[Trim, ...]
    fits: bool


@dataclass(frozen=True, slots=True)
class _Book:
    """B3's working state: the kept fraction of every candidate and the cost booked so far."""

    kept: Mapping[str, Fraction]
    cost: Fraction


@dataclass(frozen=True, slots=True)
class _Fit:
    """The fixed terms of B3's fit: min(D_v, H_v) (or the total room), the pools, the open
    positions that do not pay at T_f, and the trim's fee and slippage rates."""

    candidates: tuple[TrimCandidate, ...]
    pools: tuple[PoolTerms, ...]
    other_held: tuple[HeldRisk, ...]
    budget: Fraction
    fee: Fraction
    slip: Fraction


def _pool_parts(fit: _Fit, book: _Book) -> tuple[dict[str, Fraction], dict[str, Fraction]]:
    """Per pool: the stop losses sum max(0, -X_pos) and the unrealised PnL U_p at ``book``."""
    losses = {pool.pool_id: ZERO for pool in fit.pools}
    unrealized = {pool.pool_id: rational(pool.unrealized_usd, "u") for pool in fit.pools}
    for held in fit.other_held:
        losses[held.pool_id] += max(ZERO, -rational(held.x_pos_usd, "x_pos"))
    for item in fit.candidates:
        kept = book.kept[item.key]
        losses[item.pool_id] += max(ZERO, -rational(item.x_pos_usd, "x_pos")) * kept
        unrealized[item.pool_id] -= rational(item.unrealized_usd, "u") * (1 - kept)
    return losses, unrealized


def _excess(fit: _Fit, book: _Book) -> Fraction:
    """A_v,price + sum F_next + the trims' cost - budget at ``book`` (> 0: the fit fails)."""
    losses, unrealized = _pool_parts(fit, book)
    funding = sum((nonnegative(held.f_next_usd, "f_next") for held in fit.other_held), ZERO)
    funding += sum(
        (nonnegative(item.f_next_usd, "f_next") * book.kept[item.key] for item in fit.candidates),
        ZERO,
    )
    price = sum(
        (max(ZERO, losses[p.pool_id] + min(ZERO, unrealized[p.pool_id])) for p in fit.pools),
        ZERO,
    )
    price += sum((nonnegative(p.k_usd, "k") for p in fit.pools), ZERO)
    return price + funding + book.cost - fit.budget


def _trim_cost(fit: _Fit, item: TrimCandidate, cut: Fraction) -> Fraction:
    """The trim's own taker fee and a x mark x dq, plus the loss it realises into E_v."""
    qty = positive(item.qty, "qty")
    notional = positive(item.unit_cost_usd, "unit_cost") * cut
    realized = max(ZERO, -rational(item.unrealized_usd, "u")) * cut / qty
    return (fit.fee + fit.slip) * notional + realized


def _after(fit: _Fit, book: _Book, item: TrimCandidate, cut: Fraction) -> _Book:
    qty = positive(item.qty, "qty")
    kept = dict(book.kept)
    kept[item.key] = book.kept[item.key] - cut / qty
    return _Book(kept=MappingProxyType(kept), cost=book.cost + _trim_cost(fit, item, cut))


def _breakpoints(fit: _Fit, book: _Book, item: TrimCandidate) -> set[Fraction]:
    """Every cut in (0, kept quantity) at which the excess may change slope.

    In the cut c, the pool's losses and unrealised PnL are linear (L0 + Ls c, U0 + Us c); the
    pool term max(0, L + min(0, U)) bends where U = 0, where L + U = 0 and where L = 0.
    """
    qty = positive(item.qty, "qty")
    held = book.kept[item.key] * qty
    losses, unrealized = _pool_parts(fit, book)
    l0, u0 = losses[item.pool_id], unrealized[item.pool_id]
    ls = -max(ZERO, -rational(item.x_pos_usd, "x_pos")) / qty
    us = -rational(item.unrealized_usd, "u") / qty
    points: set[Fraction] = set()
    for constant, slope in ((u0, us), (l0 + u0, ls + us), (l0, ls)):
        if slope != 0:
            root = -constant / slope
            if 0 < root < held:
                points.add(root)
    return points


def _feasible(
    start: Fraction, end: Fraction, low: Fraction, high: Fraction
) -> tuple[Fraction, Fraction] | None:
    """The part of [start, end] where a linear function from ``low`` to ``high`` is <= 0."""
    if low <= 0 and high <= 0:
        return start, end
    if low > 0 and high > 0:
        return None
    root = start + (end - start) * low / (low - high)
    return (root, end) if low > 0 else (start, root)


def _smallest_cut(fit: _Fit, book: _Book, item: TrimCandidate) -> Fraction | None:
    """The smallest allowed cut that restores the fit, or None.

    Allowed cuts are multiples of the step that are at least the venue minimum, and the whole
    quantity held. The excess is linear between break points, so each piece is solved exactly.
    """
    held = book.kept[item.key] * positive(item.qty, "qty")
    step, least = positive(item.step, "step"), nonnegative(item.min_qty, "min_qty")
    first = math.ceil(max(step, least) / step)
    cuts = sorted({ZERO, held} | _breakpoints(fit, book, item))
    found: list[Fraction] = []
    for start, end in itertools.pairwise(cuts):
        low = _excess(fit, _after(fit, book, item, start))
        high = _excess(fit, _after(fit, book, item, end))
        interval = _feasible(start, end, low, high)
        if interval is None:
            continue
        begin, finish = interval
        count = max(first, math.ceil(begin / step))
        if count * step <= min(finish, held):
            found.append(count * step)
        if begin <= held <= finish:
            found.append(held)
    return min(found) if found else None


def b3_trim(
    *,
    candidates: tuple[TrimCandidate, ...],
    pools: tuple[PoolTerms, ...],
    other_held: tuple[HeldRisk, ...],
    budget: Decimal,
    f_v: Decimal,
    a: Decimal,
) -> TrimResult:
    """B3 FUNDING_GUARD (QR2-07): while A_v,price + sum F_next of the positions paying at T_f
    exceeds ``budget`` (min(D_v, H_v) at the B3 steps, or the total room), trim the paying
    positions, largest F_next first, each by the smallest allowed quantity that restores the fit,
    with the trim's own taker fee and a x mark x dq (and any loss it realises) deducted in the
    fit; close a position whole only when no trim of it restores the fit, then go on.
    """
    if len({item.key for item in candidates}) != len(candidates):
        raise GuardInputError("a trim candidate repeats")
    if {item.pool_id for item in candidates} - {pool.pool_id for pool in pools}:
        raise GuardInputError("a trim candidate names an unknown pool")
    fit = _Fit(
        candidates=candidates,
        pools=pools,
        other_held=other_held,
        budget=rational(budget, "budget"),
        fee=unit_share(f_v, "f_v"),
        slip=unit_share(a, "a"),
    )
    book = _Book(kept=MappingProxyType(dict.fromkeys((c.key for c in candidates), ONE)), cost=ZERO)
    order = sorted(candidates, key=lambda c: (-rational(c.f_next_usd, "f_next"), c.key))
    trims: list[Trim] = []
    for item in order:
        if _excess(fit, book) <= 0:
            break
        cut = _smallest_cut(fit, book, item)
        held = positive(item.qty, "qty")
        restores = cut is not None
        chosen = held if cut is None else cut
        book = _after(fit, book, item, chosen)
        trims.append(Trim(key=item.key, qty=exact_decimal(chosen), whole=chosen == held))
        if restores:
            break
    return TrimResult(trims=tuple(trims), fits=_excess(fit, book) <= 0)
