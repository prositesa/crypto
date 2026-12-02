"""Oracles and bracket tables of the money tests (Phase 4, task R4).

The oracles are ``fractions.Fraction`` arithmetic written from the published definitions alone and
never call ``trader_domain.risk_money`` (plan section 3): the margin balance and the maintenance
margin of a position at a price, the liquidation price of ONE tier in the plan's own form of the
formula, the tier that holds a size, and a brute-force search for the price where the balance meets
the maintenance margin on the tier that holds the position at that price.

The tables:

* ``FAQ_BTC_TABLE``: the USD-M brackets of the Binance FAQ examples. Tiers 1 to 3 (0.4%, 0.5% cum
  50, 1% cum 1,300) are the FAQ's own (DOC b3c689c1; G7); tier 4 (2.5%, cum 16,300) is the bracket
  of the FAQ's cross example (G3, G5); tier 5 follows by the cum recursion (DERIVED).
* ``FAQ_ETH_TABLE``: tier 6 (10%, cum 135,365 from 2,000,000 to 5,000,000) is the bracket of the
  FAQ's ETH example (G2, G4); the other tiers are ILLUSTRATIVE, chosen so that every ``cum`` follows
  the recursion (DERIVED) and the entry of G4 (5.37 M of notional) lies in tier 7 while its
  liquidation lies in tier 6, which makes the estimate iterate.
* ``WORKED_L4_TABLE``: the ASSUMED illustrative table of the binance-risk worked example L4.
* ``SYNTHETIC_CRYPTO_TABLE``: the plan's synthetic USD-M crypto tiers (section 5) with a read time,
  so that it can stand for a real table in an example.

* ``BYBIT_BTC_TABLE``: the first three BTCUSDT risk limits of Bybit (LIVE capture of 2026-10-16,
  .cache/mv-design/bybit-v5/risk_limit_btcusdt.json): to 300,000 at 0.33%, to 2,000,000 at 0.5%
  with a deduction of 510, to 2,600,000 at 0.56% with 1,710 (each deduction follows the cum
  recursion). The venue's first-tier leverage of 150 is held as 125, the model's cap.
* ``OKX_BTC_TABLE``: the first two BTC-USDT isolated position tiers of OKX (LIVE capture of
  2026-10-16, .cache/mv-design/okx-v5/live/tiers_btc_iso.json), in contracts: 0 to 1,000 at 0.4%
  and 1,000.01 to 5,000 at 0.5%, written as [floor, cap) on the 0.01 lot grid (the second tier's
  leverage of 66.66 is held as 66).

Every table is built with ``make_table``; a single tier ``one_tier`` serves the examples that the
documents state with one maintenance rate. The venue oracles (``bybit_plan_root``,
``okx_plan_root``) are the multi-venue plan's 4.4 text, side by side, as the venues write them.
"""

from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction
from typing import Final

from trader_domain.contract_family import ContractVenue
from trader_domain.risk_inputs import BracketBasis, BracketSource, BracketTable, BracketTier

type TierRow = tuple[str, str, str, str, int]
"""floor, cap, maintenance rate, cum, maximum leverage (decimal texts and an int)."""
type OracleTier = tuple[Fraction, Fraction, Fraction, Fraction]
"""floor, cap, maintenance rate, cum."""

READ_UTC_NS: Final = 1_792_040_598 * 1_000_000_000
"""2026-10-15 05:03:18 UTC: an arbitrary read moment for a table that stands for a real one."""


def make_table(
    rows: Sequence[TierRow],
    *,
    basis: BracketBasis = BracketBasis.NOTIONAL,
    symbol: str = "BTCUSDT",
    venue: ContractVenue = ContractVenue.USD_M,
) -> BracketTable:
    """A bracket table of the given tiers of an instrument (USD-M unless told), as a signed read
    would give it."""
    return BracketTable(
        symbol=symbol,
        venue=venue,
        source=BracketSource.SIGNED_READ,
        basis=basis,
        tiers=tuple(
            BracketTier(
                floor=Decimal(floor),
                cap=Decimal(cap),
                maint_margin_ratio=Decimal(rate),
                cum=Decimal(cum),
                max_leverage=leverage,
            )
            for floor, cap, rate, cum, leverage in rows
        ),
        as_of_utc_ns=READ_UTC_NS,
    )


def one_tier(
    rate: str, *, basis: BracketBasis = BracketBasis.NOTIONAL, cap: str = "1000000000"
) -> BracketTable:
    """A table of one tier from zero to ``cap`` at maintenance rate ``rate`` and cum 0."""
    return make_table([("0", cap, rate, "0", 125)], basis=basis)


FAQ_BTC_TABLE: Final = make_table(
    [
        ("0", "50000", "0.004", "0", 125),
        ("50000", "250000", "0.005", "50", 100),
        ("250000", "1000000", "0.01", "1300", 50),
        ("1000000", "10000000", "0.025", "16300", 20),
        ("10000000", "20000000", "0.05", "266300", 10),
    ]
)
FAQ_ETH_TABLE: Final = make_table(
    [
        ("0", "10000", "0.005", "0", 100),
        ("10000", "100000", "0.0065", "15", 75),
        ("100000", "500000", "0.01", "365", 50),
        ("500000", "1000000", "0.02", "5365", 25),
        ("1000000", "2000000", "0.05", "35365", 10),
        ("2000000", "5000000", "0.10", "135365", 5),
        ("5000000", "10000000", "0.125", "260365", 4),
    ],
    symbol="ETHUSDT",
)
WORKED_L4_TABLE: Final = make_table(
    [
        ("0", "50000", "0.004", "0", 125),
        ("50000", "600000", "0.005", "50", 100),
        ("600000", "3000000", "0.0065", "950", 75),
        ("3000000", "12000000", "0.01", "11450", 50),
    ]
)
SYNTHETIC_CRYPTO_TABLE: Final = make_table(
    [
        ("0", "50000", "0.010", "0", 20),
        ("50000", "250000", "0.020", "500", 10),
        ("250000", "1000000", "0.050", "8000", 5),
    ]
)
BYBIT_BTC_TABLE: Final = make_table(
    [
        ("0", "300000", "0.0033", "0", 125),
        ("300000", "2000000", "0.005", "510", 100),
        ("2000000", "2600000", "0.0056", "1710", 90),
    ],
    venue=ContractVenue.BYBIT_LINEAR,
)
OKX_BTC_TABLE: Final = make_table(
    [("0", "1000.01", "0.004", "0", 100), ("1000.01", "5000.01", "0.005", "0", 66)],
    basis=BracketBasis.QUANTITY,
    symbol="BTC-USDT-SWAP",
    venue=ContractVenue.OKX_SWAP,
)


# --- the oracles (Fraction only) ------------------------------------------------------------------


def oracle_tiers(table: BracketTable) -> list[OracleTier]:
    """The tiers of ``table`` as exact rationals."""
    return [
        (
            Fraction(tier.floor),
            Fraction(tier.cap),
            Fraction(tier.maint_margin_ratio),
            Fraction(tier.cum),
        )
        for tier in table.tiers
    ]


def oracle_tier_of(tiers: Sequence[OracleTier], size: Fraction) -> int | None:
    """The index of the tier with floor <= size < cap, None beyond the last cap."""
    for index, (floor, cap, _, _) in enumerate(tiers):
        if floor <= size < cap:
            return index
    return None


def bracket_size(
    basis: BracketBasis, quantity: Fraction, price: Fraction, contract_size: Fraction | None
) -> Fraction:
    """The size a bracket basis measures: a notional (USD-M quote, COIN-M USD of contracts) or a
    base quantity (USD-M base, COIN-M coin)."""
    if basis is BracketBasis.NOTIONAL:
        return quantity * price if contract_size is None else quantity * contract_size
    return quantity if contract_size is None else quantity * contract_size / price


def balance_at(
    wallet: Fraction,
    side: int,
    quantity: Fraction,
    entry: Fraction,
    price: Fraction,
    contract_size: Fraction | None,
) -> Fraction:
    """The margin balance at ``price``: the wallet plus the unrealised PnL (linear ``side q (p -
    EP)``, inverse ``side N CS (1/EP - 1/p)``)."""
    if contract_size is None:
        return wallet + side * quantity * (price - entry)
    return wallet + side * quantity * contract_size * (1 / entry - 1 / price)


def maintenance_at(
    rate: Fraction, cum: Fraction, quantity: Fraction, price: Fraction, cs: Fraction | None
) -> Fraction:
    """The maintenance margin on one tier: notional in the margin asset x rate - cum."""
    notional = quantity * price if cs is None else quantity * cs / price
    return notional * rate - cum


def plan_root(
    wallet: Fraction,
    cum: Fraction,
    side: int,
    quantity: Fraction,
    entry: Fraction,
    rate: Fraction,
    contract_size: Fraction | None,
) -> Fraction | None:
    """The liquidation price of one tier written as the plan writes it (task R4); None when the
    denominator is zero. ``wallet`` is WB - TMM1 + UPNL1.

    USD-M: ``(W + cum - side |Q| EP) / (|Q| MMR - side |Q|)``. COIN-M: ``|N| (MMR + side) / ((W +
    cum) / CS + side |N| / EP)``.
    """
    if contract_size is None:
        denominator = quantity * rate - side * quantity
        if denominator == 0:
            return None
        return (wallet + cum - side * quantity * entry) / denominator
    denominator = (wallet + cum) / contract_size + side * quantity / entry
    if denominator == 0:
        return None
    return quantity * (rate + side) / denominator


def consistent_roots(
    table: BracketTable,
    wallet: Fraction,
    side: int,
    quantity: Fraction,
    entry: Fraction,
    contract_size: Fraction | None,
) -> list[tuple[int, Fraction]]:
    """Every (tier, price) where the plan's root of that tier is positive and the tier holds the
    position's size AT that price (brute force over all tiers)."""
    tiers = oracle_tiers(table)
    found: list[tuple[int, Fraction]] = []
    for index, (_, _, rate, cum) in enumerate(tiers):
        root = plan_root(wallet, cum, side, quantity, entry, rate, contract_size)
        if root is None or root <= 0:
            continue
        size = bracket_size(table.basis, quantity, root, contract_size)
        if oracle_tier_of(tiers, size) == index:
            found.append((index, root))
    return found


def bybit_plan_root(  # noqa: PLR0913 - the formula's own terms
    side: int,
    quantity: Fraction,
    entry: Fraction,
    *,
    initial_margin: Fraction,
    extra: Fraction,
    fee: Fraction,
    rate: Fraction,
    deduction: Fraction,
) -> Fraction:
    """Bybit's isolated liquidation price of one tier, as the multi-venue plan 4.4 writes it:
    ``Long LP = [EP Q - EP Q / L - Extra / (1 - f) - MMded] / [Q - Q MMR]``, ``Short LP = [EP Q + EP
    Q / L + Extra / (1 + f) + MMded] / [Q + Q MMR]`` (``initial_margin`` is EP Q / L)."""
    if side > 0:
        return (entry * quantity - initial_margin - extra / (1 - fee) - deduction) / (
            quantity - quantity * rate
        )
    return (entry * quantity + initial_margin + extra / (1 + fee) + deduction) / (
        quantity + quantity * rate
    )


def okx_plan_root(
    side: int,
    contracts: Fraction,
    contract_value: Fraction,
    average: Fraction,
    margin: Fraction,
    fee: Fraction,
    rate: Fraction,
) -> Fraction | None:
    """OKX's isolated liquidation price, as the multi-venue plan 4.4 writes it: ``Long = (margin -
    ctVal n avgPx) / (ctVal n (mmr + f - 1))``, ``Short = (margin + ctVal n avgPx) / (ctVal n (mmr +
    f + 1))``; None when the denominator is zero."""
    position = contract_value * contracts
    if side > 0:
        numerator, denominator = margin - position * average, position * (rate + fee - 1)
    else:
        numerator, denominator = margin + position * average, position * (rate + fee + 1)
    return None if denominator == 0 else numerator / denominator


def toward_entry(price: Fraction, tick: Fraction, side: int) -> Fraction:
    """``price`` on the tick, moved toward the entry: up for a long, down for a short."""
    steps = price / tick
    whole = (
        -(-steps.numerator // steps.denominator)
        if side > 0
        else steps.numerator // (steps.denominator)
    )
    return whole * tick


def floor_to(value: Fraction, quantum: Fraction) -> Fraction:
    """The largest multiple of ``quantum`` not above ``value``."""
    steps = value / quantum
    return (steps.numerator // steps.denominator) * quantum


def ceil_to(value: Fraction, quantum: Fraction) -> Fraction:
    """The smallest multiple of ``quantum`` not below ``value``."""
    steps = value / quantum
    return -(-steps.numerator // steps.denominator) * quantum
