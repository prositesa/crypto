"""Property tests of the risk arithmetic (Phase 4 plan, property file 1 of 3).

Part one, task R4 (money and margin):

* P5, COIN-M exactness: the USD value of contracts does not depend on the price; the coin value
  is the exact quotient cut at 1E-8; the PnL of a long and a short of the same move cancel before
  the cut and differ by at most one quantum after it, a loss is rounded away from zero and a gain
  toward it; the contract-weighted HARMONIC combined entry keeps the PnL additive (its linear twin:
  the weighted arithmetic one); at the plan formula's price the margin balance equals the
  maintenance margin exactly, and the engine's price is that price on the tick toward the entry.
  The same holds for the BYBIT_LINEAR and OKX_SWAP rows of P4 AMENDMENT 5 (ESTIMATE), each against
  the venue's own formula and its own balance (Bybit: the fee-adjusted extra margin and the
  maintenance deduction; OKX: the closing fee in the rate, tiers in contracts).
* P6, bracket coherence: the lookup is total below the last cap and monotone; the maintenance
  margin does not jump at a floor of a table whose ``cum`` follows the recursion; on such tables
  the estimate is the one price where the balance meets the maintenance margin of the tier that
  holds the position there (a brute-force oracle over every tier).
* An inverse long is liquidated nearer its entry than a linear long at the same leverage.

Oracles are ``fractions.Fraction`` (``money_support``) and never call the engine. Tables and
positions are built by construction, nothing is filtered; edges are ``@example`` cases.
"""

from decimal import Decimal
from fractions import Fraction
from typing import Final

from hypothesis import example, given
from hypothesis import strategies as st

from tests.unit.risk.money_support import (
    balance_at,
    bracket_size,
    bybit_plan_root,
    ceil_to,
    consistent_roots,
    floor_to,
    maintenance_at,
    make_table,
    okx_plan_root,
    one_tier,
    oracle_tier_of,
    oracle_tiers,
    plan_root,
    toward_entry,
)
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_inputs import BracketBasis, BracketTable
from trader_domain.risk_money import (
    MONEY_QUANTUM,
    VENUE_ROWS,
    LiquidationStatus,
    bracket_for,
    coin_value,
    combined_entry,
    cum_continuity_report,
    inverse_notional_usd,
    inverse_pnl,
    liquidation_price,
    maintenance_margin,
)
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import MarginModel

LONG: Final = PositionDirection.LONG
SHORT: Final = PositionDirection.SHORT
SIGN: Final = {LONG: 1, SHORT: -1}
USDM: Final = MarginModel.BINANCE_USDM
COINM: Final = MarginModel.BINANCE_COINM


def binance_model(contract_size: object) -> MarginModel:
    """The Binance row of a contract: USD-M without a contract size, COIN-M with one."""
    return USDM if contract_size is None else COINM


QUANTUM: Final = Fraction(MONEY_QUANTUM)
CONTRACT_SIZES: Final = (Decimal(10), Decimal(100))
TICKS: Final = (Decimal("0.1"), Decimal("0.01"), Decimal(1))
MAX_TIERS: Final = 6
"""At most six tiers: the estimate settles within ``MAX_TIER_ITERATIONS`` (8) evaluations, since
on a continuous table each evaluation moves monotonically toward the one consistent tier."""
BP: Final = 10_000


def _price(ticks: int, tick: Decimal) -> Decimal:
    """``ticks`` whole ticks as an exact Decimal."""
    return Decimal(ticks) * tick


def _wallet(notional: Fraction, leverage: int) -> Decimal:
    """The isolated wallet of a new position: its notional over the leverage, rounded up."""
    return Decimal(_text(ceil_to(notional / leverage, QUANTUM)))


SIDES: Final = st.sampled_from([LONG, SHORT])
CONTRACTS: Final = st.integers(min_value=1, max_value=10**6)
PRICE_TICKS: Final = st.integers(min_value=1, max_value=10**8)
"""A price of 0.01 to 1,000,000 on the 0.01 tick."""


# --- P5: COIN-M exactness ------------------------------------------------------------------------


@given(
    contracts=CONTRACTS,
    contract_size=st.sampled_from(CONTRACT_SIZES),
    entry_ticks=PRICE_TICKS,
    exit_ticks=PRICE_TICKS,
)
@example(contracts=257, contract_size=Decimal(100), entry_ticks=8_271_440, exit_ticks=8_271_440)
@example(contracts=100, contract_size=Decimal(100), entry_ticks=5_000_000, exit_ticks=4_550_000)
@example(contracts=1, contract_size=Decimal(10), entry_ticks=1, exit_ticks=10**8)
def test_p5_coin_m_value_and_pnl_are_the_exact_quotients_cut_toward_the_account(
    contracts: int, contract_size: Decimal, entry_ticks: int, exit_ticks: int
) -> None:
    count = Decimal(contracts)
    entry = _price(entry_ticks, Decimal("0.01"))
    exit_price = _price(exit_ticks, Decimal("0.01"))
    usd = Fraction(contracts) * Fraction(contract_size)
    assert Fraction(inverse_notional_usd(count, contract_size)) == usd
    assert Fraction(coin_value(count, contract_size, entry)) == floor_to(
        usd / Fraction(entry), QUANTUM
    )
    exact = usd * (1 / Fraction(entry) - 1 / Fraction(exit_price))
    gain_long = inverse_pnl(LONG, count, contract_size, entry, exit_price)
    gain_short = inverse_pnl(SHORT, count, contract_size, entry, exit_price)
    assert Fraction(gain_long) == floor_to(exact, QUANTUM)
    assert Fraction(gain_short) == floor_to(-exact, QUANTUM)
    for result, value in ((gain_long, exact), (gain_short, -exact)):
        # never better than exact, never a quantum worse; a loss stays a loss
        assert Fraction(result) <= value < Fraction(result) + QUANTUM
        if value < 0:
            assert result < 0
    assert Fraction(gain_long + gain_short) in {Fraction(0), -QUANTUM}
    if entry == exit_price:
        assert gain_long == gain_short == 0


LEGS: Final = st.lists(
    st.tuples(
        st.integers(min_value=1, max_value=50_000), st.integers(min_value=1, max_value=10**8)
    ),
    min_size=1,
    max_size=5,
)


@given(legs=LEGS, side=SIDES, exit_ticks=PRICE_TICKS, contract_size=st.sampled_from(CONTRACT_SIZES))
@example(
    legs=[(10, 5_000_000), (10, 4_500_000)],
    side=LONG,
    exit_ticks=4_800_000,
    contract_size=Decimal(100),
)
@example(legs=[(1, 1), (50_000, 10**8)], side=SHORT, exit_ticks=1, contract_size=Decimal(10))
def test_p5_the_harmonic_entry_keeps_the_inverse_pnl_additive_and_its_linear_twin_too(
    legs: list[tuple[int, int]], side: PositionDirection, exit_ticks: int, contract_size: Decimal
) -> None:
    sign = SIGN[side]
    tick = Decimal("0.01")
    pairs = [(Decimal(size), _price(ticks, tick)) for size, ticks in legs]
    exit_price = Fraction(_price(exit_ticks, tick))
    total = sum(Fraction(size) for size, _ in pairs)
    cs = Fraction(contract_size)
    tolerance = Fraction(1, 10**25)

    inverse_entry = Fraction(combined_entry(pairs, side=side, contract_size=contract_size))
    harmonic = total / sum(Fraction(size) / Fraction(price) for size, price in pairs)
    legs_inverse = sum(
        sign * Fraction(size) * cs * (1 / Fraction(price) - 1 / exit_price) for size, price in pairs
    )
    combined_inverse = sign * total * cs * (1 / inverse_entry - 1 / exit_price)
    assert abs(combined_inverse - legs_inverse) < tolerance
    # rounded against the position: a long's entry up, a short's down
    assert sign * (inverse_entry - harmonic) >= 0

    linear_entry = Fraction(combined_entry(pairs, side=side, contract_size=None))
    arithmetic = sum(Fraction(size) * Fraction(price) for size, price in pairs) / total
    legs_linear = sum(
        sign * Fraction(size) * (exit_price - Fraction(price)) for size, price in pairs
    )
    assert abs(sign * total * (exit_price - linear_entry) - legs_linear) < tolerance
    assert sign * (linear_entry - arithmetic) >= 0


@given(
    side=SIDES,
    inverse=st.booleans(),
    size=st.integers(min_value=1, max_value=10**6),
    entry_ticks=st.integers(min_value=100, max_value=10**7),
    leverage=st.integers(min_value=1, max_value=125),
    rate_bp=st.integers(min_value=1, max_value=2_500),
    tick=st.sampled_from(TICKS),
)
# the 1x inverse short: the denominator is exactly zero, there is no price
@example(
    side=SHORT, inverse=True, size=100, entry_ticks=500_000, leverage=1, rate_bp=40, tick=Decimal(1)
)
# the 1x linear long: the numerator is exactly zero, there is no price
@example(
    side=LONG, inverse=False, size=2, entry_ticks=500_000, leverage=1, rate_bp=40, tick=Decimal(1)
)
@example(
    side=SHORT,
    inverse=False,
    size=10**6,
    entry_ticks=10**7,
    leverage=125,
    rate_bp=2_500,
    tick=Decimal(1),
)
def test_p5_at_the_formula_price_the_balance_is_the_maintenance_margin(
    side: PositionDirection,
    inverse: bool,
    size: int,
    entry_ticks: int,
    leverage: int,
    rate_bp: int,
    tick: Decimal,
) -> None:
    sign = SIGN[side]
    rate = Fraction(rate_bp, BP)
    basis = BracketBasis.QUANTITY if inverse else BracketBasis.NOTIONAL
    table = make_table([("0", "1E+30", _text(rate), "0", 125)], basis=basis)
    cs = Decimal(100) if inverse else None
    quantity = Decimal(size) if inverse else Decimal(_text(Fraction(size, 1_000)))
    entry = _price(entry_ticks, Decimal("0.1"))
    notional = (
        Fraction(quantity) * Fraction(entry)
        if cs is None
        else Fraction(quantity) * Fraction(cs) / Fraction(entry)
    )
    wallet = _wallet(notional, leverage)
    estimate = liquidation_price(
        table,
        model=binance_model(cs),
        side=side,
        quantity=quantity,
        entry_price=entry,
        wallet=wallet,
        contract_size=cs,
        contract_value=None,
        tick=tick,
        cross=None,
        venue_terms=None,
    )
    contract_size = None if cs is None else Fraction(cs)
    root = plan_root(
        Fraction(wallet),
        Fraction(0),
        sign,
        Fraction(quantity),
        Fraction(entry),
        rate,
        contract_size,
    )
    if root is None or root <= 0:
        # an isolated wallet is never under water: no price means never liquidated
        assert (estimate.status, estimate.price) == (LiquidationStatus.NONE, None)
        return
    balance = balance_at(
        Fraction(wallet), sign, Fraction(quantity), Fraction(entry), root, contract_size
    )
    assert balance == maintenance_at(rate, Fraction(0), Fraction(quantity), root, contract_size)
    assert estimate.status is LiquidationStatus.PRICE
    assert estimate.price is not None
    assert Fraction(estimate.price) == toward_entry(root, Fraction(tick), sign)
    # within one tick, on the side of the entry
    assert 0 <= sign * (Fraction(estimate.price) - root) < Fraction(tick)


@given(
    model=st.sampled_from(sorted(VENUE_ROWS)),
    side=SIDES,
    units=st.integers(min_value=1, max_value=10**6),
    entry_ticks=st.integers(min_value=100, max_value=10**7),
    leverage=st.integers(min_value=1, max_value=125),
    rate_bp=st.integers(min_value=1, max_value=2_500),
    fee_bp=st.integers(min_value=0, max_value=100),
    extra_cents=st.integers(min_value=0, max_value=10**6),
    deduction=st.integers(min_value=0, max_value=1_000),
    tick=st.sampled_from(TICKS),
)
# a 1x long on either venue is never liquidated: the margin is the whole position
@example(
    model=MarginModel.OKX_SWAP, side=LONG, units=100, entry_ticks=500_000, leverage=1,
    rate_bp=40, fee_bp=5, extra_cents=0, deduction=0, tick=Decimal("0.1"),
)  # fmt: skip
@example(
    model=MarginModel.BYBIT_LINEAR, side=LONG, units=100, entry_ticks=500_000, leverage=1,
    rate_bp=33, fee_bp=6, extra_cents=0, deduction=0, tick=Decimal("0.1"),
)  # fmt: skip
@example(
    model=MarginModel.BYBIT_LINEAR, side=SHORT, units=10**6, entry_ticks=10**7, leverage=125,
    rate_bp=2_500, fee_bp=100, extra_cents=10**6, deduction=1_000, tick=Decimal(1),
)  # fmt: skip
def test_p5_the_venue_rows_meet_their_own_maintenance_at_the_formula_price(  # noqa: PLR0913
    *,
    model: MarginModel,
    side: PositionDirection,
    units: int,
    entry_ticks: int,
    leverage: int,
    rate_bp: int,
    fee_bp: int,
    extra_cents: int,
    deduction: int,
    tick: Decimal,
) -> None:
    sign = SIGN[side]
    rate, fee = Fraction(rate_bp, BP), Fraction(fee_bp, BP)
    extra = Fraction(extra_cents, 100)
    okx = model is MarginModel.OKX_SWAP
    # OKX: units / 100 contracts (lot 0.01) of 0.01 coin, tiers in contracts, no deduction;
    # Bybit: units / 1,000 coin (step 0.001), tiers on the notional, with a deduction
    quantity = Fraction(units, 100) if okx else Fraction(units, 1_000)
    value = Fraction(1, 100) if okx else None
    base = quantity * value if value is not None else quantity
    cum = Fraction(0) if okx else Fraction(deduction)
    table = make_table(
        [("0", "1E+30", _text(rate), _text(cum), 125)],
        basis=BracketBasis.QUANTITY if okx else BracketBasis.NOTIONAL,
    )
    entry = Fraction(_price(entry_ticks, Decimal("0.1")))
    margin = _wallet(base * entry, leverage)
    estimate = liquidation_price(
        table,
        model=model,
        side=side,
        quantity=Decimal(_text(quantity)),
        entry_price=Decimal(_text(entry)),
        wallet=margin,
        contract_size=None,
        contract_value=None if value is None else Decimal(_text(value)),
        tick=tick,
        cross=None,
        venue_terms=VenueMarginTerms(
            taker_fee_rate=Decimal(_text(fee)), extra_margin=Decimal(_text(extra))
        ),
    )
    im = Fraction(margin)
    if okx:
        assert value is not None
        root = okx_plan_root(sign, quantity, value, entry, im + extra, fee, rate)
        assert root is not None  # mmr + f stays below 1 here
        due = base * root * (rate + fee)  # maintenance plus the closing fee
        held = im + extra
    else:
        root = bybit_plan_root(
            sign, base, entry, initial_margin=im, extra=extra, fee=fee, rate=rate, deduction=cum
        )
        due = base * root * rate - cum
        held = im + extra / (1 - sign * fee)
    if root <= 0:
        # an isolated margin is never under water: no price means never liquidated (a long)
        assert sign > 0
        assert (estimate.status, estimate.price) == (LiquidationStatus.NONE, None)
        return
    assert held + sign * base * (root - entry) == due
    assert estimate.status is LiquidationStatus.PRICE
    assert estimate.price is not None
    assert Fraction(estimate.price) == toward_entry(root, Fraction(tick), sign)


# --- P6: bracket coherence -----------------------------------------------------------------------


@st.composite
def continuous_tables(draw: st.DrawFn, basis: BracketBasis, unit: Decimal) -> BracketTable:
    """A table whose cum follows the recursion, built tier by tier: floors from widths of
    ``unit``, maintenance rates that never fall, leverage caps that never rise."""
    count = draw(st.integers(min_value=1, max_value=MAX_TIERS))
    widths = draw(st.lists(st.integers(100, 1_000), min_size=count, max_size=count))
    first_bp = draw(st.integers(min_value=10, max_value=500))
    steps_bp = draw(st.lists(st.integers(0, 300), min_size=count - 1, max_size=count - 1))
    rows: list[tuple[str, str, str, str, int]] = []
    floor = Fraction(0)
    cum = Fraction(0)
    rate_bp = first_bp
    leverage = 125
    for index, width in enumerate(widths):
        if index:
            new_bp = rate_bp + steps_bp[index - 1]
            cum += floor * Fraction(new_bp - rate_bp, BP)
            rate_bp = new_bp
            leverage = max(1, leverage // 2)
        cap = floor + width * Fraction(unit)
        rows.append((_text(floor), _text(cap), _text(Fraction(rate_bp, BP)), _text(cum), leverage))
        floor = cap
    return make_table(rows, basis=basis)


def _text(value: Fraction) -> str:
    """The plain decimal text of a rational with a power-of-ten denominator."""
    digits = 0
    while (value * 10**digits).denominator != 1:
        digits += 1
    return str(Decimal((value * 10**digits).numerator) / Decimal(10**digits))


@given(
    table=continuous_tables(BracketBasis.NOTIONAL, Decimal(10)),
    shares=st.lists(st.integers(min_value=0, max_value=1_100), min_size=2, max_size=6),
)
def test_p6_the_lookup_is_total_and_monotone_and_the_margin_does_not_jump_at_a_floor(
    table: BracketTable, shares: list[int]
) -> None:
    tiers = oracle_tiers(table)
    top = tiers[-1][1]
    sizes = sorted(top * Fraction(share, 1_000) for share in shares)
    found: list[int | None] = []
    for size in sizes:
        tier = bracket_for(table, Decimal(size.numerator) / Decimal(size.denominator))
        index = oracle_tier_of(tiers, size)
        found.append(index)
        if size >= top:
            assert tier is None
        else:
            assert index is not None
            assert tier == table.tiers[index]
    below_top = [index for index in found if index is not None]
    assert below_top == sorted(below_top)
    rates = [tiers[index][2] for index in below_top]
    assert rates == sorted(rates)
    assert cum_continuity_report(table).continuous
    for index in range(1, len(tiers)):
        floor = tiers[index][0]
        _, _, rate, cum = tiers[index - 1]
        at_floor = maintenance_margin(
            table,
            quantity=Decimal(floor.numerator) / Decimal(floor.denominator),
            price=Decimal(1),
            contract_size=None,
        )
        assert at_floor is not None
        assert Fraction(at_floor) == floor * rate - cum


@given(
    data=st.data(),
    inverse=st.booleans(),
    side=SIDES,
    entry_ticks=st.integers(min_value=1_000, max_value=10**6),
    share=st.integers(min_value=1, max_value=999),
    leverage=st.integers(min_value=1, max_value=20),
)
def test_p6_the_estimate_is_the_one_consistent_root_of_a_multi_tier_table(
    data: st.DataObject,
    inverse: bool,
    side: PositionDirection,
    entry_ticks: int,
    share: int,
    leverage: int,
) -> None:
    sign = SIGN[side]
    entry = _price(entry_ticks, Decimal("0.1"))
    if inverse:
        table = data.draw(continuous_tables(BracketBasis.QUANTITY, Decimal("0.001")))
        cs: Decimal | None = Decimal(100)
        top = oracle_tiers(table)[-1][1]
        # contracts whose coin size is about ``share`` per mille of the table, at least one
        contracts = max(1, int(top * share / 1_000 * Fraction(entry) / 100))
        quantity = Decimal(contracts)
        notional = Fraction(quantity) * 100 / Fraction(entry)
    else:
        table = data.draw(continuous_tables(BracketBasis.NOTIONAL, Decimal(10)))
        cs = None
        top = oracle_tiers(table)[-1][1]
        thousandths = floor_to(top * share / 1_000 / Fraction(entry), Fraction(1, 1_000))
        quantity = Decimal(_text(max(Fraction(1, 1_000), thousandths)))
        notional = Fraction(quantity) * Fraction(entry)
    wallet = _wallet(notional, leverage)
    estimate = liquidation_price(
        table,
        model=binance_model(cs),
        side=side,
        quantity=quantity,
        entry_price=entry,
        wallet=wallet,
        contract_size=cs,
        contract_value=None,
        tick=Decimal("0.1"),
        cross=None,
        venue_terms=None,
    )
    contract_size = None if cs is None else Fraction(cs)
    entry_size = bracket_size(table.basis, Fraction(quantity), Fraction(entry), contract_size)
    if oracle_tier_of(oracle_tiers(table), entry_size) is None:
        assert (estimate.status, estimate.iterations) == (LiquidationStatus.CALC_FAILURE, 0)
        return
    roots = consistent_roots(
        table, Fraction(wallet), sign, Fraction(quantity), Fraction(entry), contract_size
    )
    assert len(roots) <= 1  # a continuous table has one price at most
    assert estimate.status is not LiquidationStatus.IMMEDIATE  # an isolated wallet is never under
    if not roots:
        assert estimate.status is not LiquidationStatus.PRICE
        return
    tier_index, root = roots[0]
    assert (estimate.status, estimate.tier_index) == (LiquidationStatus.PRICE, tier_index)
    assert estimate.price is not None
    assert Fraction(estimate.price) == toward_entry(root, Fraction(1, 10), sign)


# --- the liquidation ordering ---------------------------------------------------------------------


@given(
    leverage=st.integers(min_value=1, max_value=125),
    rate_tenths=st.integers(min_value=1, max_value=9),
    entry_ticks=st.integers(min_value=10_000, max_value=10**7),
)
@example(leverage=1, rate_tenths=4, entry_ticks=500_000)
@example(leverage=125, rate_tenths=9, entry_ticks=10_000)
def test_an_inverse_long_is_liquidated_nearer_its_entry_than_a_linear_long(
    leverage: int, rate_tenths: int, entry_ticks: int
) -> None:
    # the same maintenance rate, below the initial rate 1/L by construction (a share of it)
    rate = Fraction(rate_tenths, 10 * leverage)
    rate_text = _text(ceil_to(rate, Fraction(1, 10**8)))
    entry = _price(entry_ticks, Decimal("0.01"))
    linear = liquidation_price(
        one_tier(rate_text),
        model=USDM,
        side=LONG,
        quantity=Decimal(1),
        entry_price=entry,
        wallet=_wallet(Fraction(entry), leverage),
        contract_size=None,
        contract_value=None,
        tick=Decimal("0.01"),
        cross=None,
        venue_terms=None,
    )
    inverse = liquidation_price(
        one_tier(rate_text, basis=BracketBasis.QUANTITY),
        model=COINM,
        side=LONG,
        quantity=Decimal(1_000),
        entry_price=entry,
        wallet=_wallet(Fraction(100_000) / Fraction(entry), leverage),
        contract_size=Decimal(100),
        contract_value=None,
        tick=Decimal("0.01"),
        cross=None,
        venue_terms=None,
    )
    assert inverse.status is LiquidationStatus.PRICE
    assert inverse.price is not None
    if linear.status is LiquidationStatus.NONE:
        assert leverage == 1  # only a fully backed linear long is never liquidated
        return
    assert linear.price is not None
    assert inverse.price >= linear.price
