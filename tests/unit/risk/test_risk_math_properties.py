"""Property tests of the risk arithmetic (Phase 4 plan, property file 1 of 3).

Part one, task R4 (money and margin):

* P5, COIN-M exactness: the USD value of contracts does not depend on the price; the coin value
  is the exact quotient cut at 1E-8; the PnL of a long and a short of the same move cancel before
  the cut and differ by at most one quantum after it, a loss is rounded away from zero and a gain
  toward it; the contract-weighted HARMONIC combined entry keeps the PnL additive (its linear twin:
  the weighted arithmetic one); at the plan formula's price the margin balance equals the
  maintenance margin exactly, and the engine's price is that price on the tick toward the entry.
  The same holds for the BYBIT_LINEAR and OKX_SWAP rows of P4 AMENDMENT 5 and KRAKEN_PF of
  P4 AMENDMENT 10 (ESTIMATE), each against
  the venue's own formula and its own balance (Bybit: the fee-adjusted extra margin and the
  maintenance deduction; OKX: the closing fee in the rate, tiers in contracts; Kraken: isolated
  margin plus extra margin, closing fee in the rate, no deduction, tiers on base-unit notional).
* P6, bracket coherence: the lookup is total below the last cap and monotone; the maintenance
  margin does not jump at a floor of a table whose ``cum`` follows the recursion; on such tables
  the estimate is the one price where the balance meets the maintenance margin of the tier that
  holds the position there (a brute-force oracle over every tier).
* An inverse long is liquidated nearer its entry than a linear long at the same leverage.

Part two, task R5 (statistics):

* CV-01: the FHS CVaR is the mean of the ``ceil(W (1 - alpha))`` worst losses (ties by the earlier
  day), rounded up once; the Euler components add up to it within one quantum per coin.
* CV-07: ``cvar_used`` is positively homogeneous (scaling the book scales it, up to rounding).
* CV-02: ``max_add_under_cvar`` returns a quantity that fits the budget while one more step does
  not (or the upper bound), against an oracle of the CVaR the plan defines.
* CR-01: the clusters are the connected components of the graph ``rho >= threshold``, whatever
  order the pairs come in.
* ``quantize_ratio`` is the exact float rounded half even to 1E-12; the stress loss of a book is the
  sum of ``min(|N| s, |N| / L) + fees`` (ISOLATED) and ``|N| s + fees`` (CROSSED), each rounded up.

Part three, task R6 (sizing):

* KS-07: the brakes only reduce: the effective risk fraction is ``min(request, Kelly cap, per-trade
  cap)`` times the product of multipliers in [0, 1], cut down to 1E-12, then at most the re-entry
  cap; it is never above any of its caps.
* VT-02/03: the volatility brake is ``clamp(sigma_ref / sigma_now, floor, 1)`` and never rises when
  ``sigma_now`` does; the drawdown brake is the plan's line from 1 to its floor and never rises
  with the drawdown.
* LQ-03/LQ-05: the chosen leverage is the smallest integer that fits the margin budget and the
  stress share when one exists below the caps, and leverage never enlarges the notional.
* KL (M§26, M§44): one more closed loss never raises the Kelly cap of the evidence ladder, the
  plan's LIVE counterexample included.

Part four, multi-venue task MV14c (the aggregate arithmetic across venues, .cache/mv-design/PLAN.md
section 4.4 and task MV14):

* MVP-6, flow neutrality: activating, funding, draining and removing venues moves units, R and E
  by the flow in the venue's and the AGGREGATE NAV ledger alike, never NAV, its high-water mark,
  the drawdown or R - E (the plan's COMPUTED golden of 600, 570 and a 200 USD venue included).
* MVP-7, identity: the AGGREGATE book of a book across venues is the sum of its venue books,
  metric by metric, and E_agg the sum of the fresh venues' E_v (rule MV-0).

Oracles are ``fractions.Fraction`` (``money_support``, ``stats_support``, the book oracle
``strategies.oracle_rows``) and never call the engine.
Tables, positions and scenario sets are built by construction, nothing is filtered; edges are
``@example`` cases.
"""

import math
from decimal import Decimal
from fractions import Fraction
from typing import Final

from hypothesis import example, given
from hypothesis import strategies as st

from tests.unit.risk.input_support import make_outcome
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
from tests.unit.risk.stats_support import ceil_quantum, oracle_components, oracle_cvar
from tests.unit.risk.strategies import (
    MV_ACCOUNT_AGE_NS,
    MV_VENUES,
    MvDraw,
    mv_draws,
    mv_world_of,
    oracle_equity,
    oracle_fresh,
    oracle_rows,
)
from tests.unit.risk.support import CREATED_UTC_NS, make_limits, make_method
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_aggregate import (
    VenueLedgers,
    activate_venue,
    aggregate_equity,
    remove_venue,
    venue_flow,
    venue_standings,
)
from trader_domain.risk_book import RiskScope, book_exposures, book_metrics, equity_for_sizing
from trader_domain.risk_inputs import (
    BracketBasis,
    BracketSource,
    BracketTable,
    BracketTier,
    TradeOutcome,
)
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
from trader_domain.risk_sizing import (
    LeverageCase,
    choose_leverage,
    drawdown_multiplier,
    effective_risk_fraction,
    kelly_cap,
    kelly_start,
    kelly_terms,
    vol_multiplier,
)
from trader_domain.risk_state import NavLedger
from trader_domain.risk_stats import (
    RATIO_QUANTUM,
    CorrelationMatrix,
    CvarCandidate,
    CvarModel,
    ScenarioSet,
    StressPosition,
    clusters,
    cvar_used,
    max_add_under_cvar,
    portfolio_cvar,
    quantize_ratio,
    stress_loss,
)
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import MarginModel, VenueId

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
# A 1x long on each venue is never liquidated: the margin is the whole position.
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
@example(
    model=MarginModel.KRAKEN_PF, side=LONG, units=1, entry_ticks=11_805, leverage=125,
    rate_bp=1, fee_bp=60, extra_cents=17, deduction=0, tick=Decimal("0.01"),
)  # fmt: skip
@example(
    model=MarginModel.KRAKEN_PF, side=SHORT, units=13, entry_ticks=500_000, leverage=50,
    rate_bp=40, fee_bp=6, extra_cents=19, deduction=0, tick=Decimal("0.1"),
)  # fmt: skip
@example(
    model=MarginModel.KRAKEN_PF, side=LONG, units=100, entry_ticks=500_000, leverage=1,
    rate_bp=40, fee_bp=5, extra_cents=0, deduction=0, tick=Decimal("0.1"),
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
    # Bybit/Kraken: units / 1,000 coin, tiers on the notional; only Bybit has a deduction.
    quantity = Fraction(units, 100) if okx else Fraction(units, 1_000)
    value = Fraction(1, 100) if okx else None
    base = quantity * value if value is not None else quantity
    cum = Fraction(deduction) if model is MarginModel.BYBIT_LINEAR else Fraction(0)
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
    elif model is MarginModel.KRAKEN_PF:
        # Kraken plan4.4: IM + Extra + side*Q*(P-EP) = Q*P*(MMR+taker fee).
        # Solve that equation directly in Fractions, independently of every production row.
        held = im + extra
        root = (sign * base * entry - held) / (base * (sign - rate - fee))
        due = base * root * (rate + fee)
    else:
        assert model is MarginModel.BYBIT_LINEAR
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


# --- Part two (task R5): CVaR, clusters, quantize_ratio, stress loss ----------------------------

COINS: Final = ("AAA", "BBB", "CCC")
ALPHAS: Final = st.sampled_from([Decimal("0.5"), Decimal("0.8"), Decimal("0.9"), Decimal("0.975")])
DAY_MS: Final = 86_400_000
METHOD: Final = make_method()
NORMAL: Final = Fraction("1.4") * Fraction("2.3378")
"""The plan's normal CVaR factor at alpha 0.975 (2.3378) times the tail multiplier (1.4)."""


@st.composite
def scenario_sets(draw: st.DrawFn, *, max_days: int = 40) -> ScenarioSet:
    """A rectangle of moves in thousandths (-0.990 to 0.990) on 1 to 3 coins."""
    width = draw(st.integers(min_value=1, max_value=len(COINS)))
    days = draw(st.integers(min_value=1, max_value=max_days))
    moves = draw(
        st.lists(
            st.lists(st.integers(-990, 990), min_size=width, max_size=width),
            min_size=days,
            max_size=days,
        )
    )
    sigmas = draw(st.lists(st.integers(1, 200), min_size=width, max_size=width))
    return ScenarioSet(
        coins=COINS[:width],
        days=tuple(day * DAY_MS for day in range(days)),
        moves=tuple(tuple(Decimal(move) / 1000 for move in row) for row in moves),
        sigmas={coin: Decimal(sigma) / 1000 for coin, sigma in zip(COINS, sigmas, strict=False)},
        short_history=(),
    )


def _book(data: st.DataObject, scenarios: ScenarioSet) -> dict[str, Decimal]:
    width = len(scenarios.coins)
    amounts = data.draw(st.lists(st.integers(-(10**6), 10**6), min_size=width, max_size=width))
    return {coin: Decimal(amount) for coin, amount in zip(scenarios.coins, amounts, strict=True)}


def _losses(scenarios: ScenarioSet, book: dict[str, Decimal]) -> list[Fraction]:
    return [
        -sum(
            (Fraction(book[c]) * Fraction(row[i]) for i, c in enumerate(scenarios.coins)),
            Fraction(0),
        )
        for row in scenarios.moves
    ]


@given(data=st.data(), scenarios=scenario_sets(), alpha=ALPHAS)
def test_cv01_the_fhs_cvar_is_the_mean_of_the_ceil_worst_losses(
    data: st.DataObject, scenarios: ScenarioSet, alpha: Decimal
) -> None:
    book = _book(data, scenarios)
    result = portfolio_cvar(scenarios, book, alpha=alpha)
    expected = oracle_cvar(_losses(scenarios, book), scenarios.days, Fraction(alpha))
    assert Fraction(result.cvar) == ceil_quantum(expected, MONEY_QUANTUM)
    assert result.k == math.ceil(len(scenarios.days) * (1 - Fraction(alpha)))
    total = sum((Fraction(value) for value in result.components.values()), Fraction(0))
    assert abs(total - expected) <= len(scenarios.coins) * QUANTUM


def _matrix(coins: tuple[str, ...], rhos: list[int]) -> CorrelationMatrix:
    pairs = [(a, b) for index, a in enumerate(coins) for b in coins[index + 1 :]]
    values = {pair: Decimal(rhos[i]) / 100 for i, pair in enumerate(pairs)}
    return CorrelationMatrix(coins=coins, groups=dict.fromkeys(coins, "G"), values=values)


@given(
    data=st.data(),
    scenarios=scenario_sets(),
    rhos=st.lists(st.integers(0, 100), min_size=3, max_size=3),
    factor=st.integers(2, 50),
)
def test_cv07_cvar_used_scales_with_the_book(
    data: st.DataObject, scenarios: ScenarioSet, rhos: list[int], factor: int
) -> None:
    matrix = _matrix(scenarios.coins, rhos)
    book = _book(data, scenarios)
    base = cvar_used(scenarios, matrix, book, method=METHOD)
    scaled = cvar_used(
        scenarios, matrix, {coin: n * factor for coin, n in book.items()}, method=METHOD
    )
    assert abs(Fraction(scaled.used) - factor * Fraction(base.used)) <= (factor + 2) * QUANTUM


ONE_COIN_EDGE: Final = ScenarioSet(
    coins=("AAA",),
    days=(0, DAY_MS),
    moves=((Decimal("-0.5"),), (Decimal("0.1"),)),
    sigmas={"AAA": Decimal("0.01")},
    short_history=(),
)

EXACT_FIT: Final = ScenarioSet(
    coins=("AAA",),
    days=(0,),
    moves=((Decimal("0.15"),),),
    sigmas={"AAA": Decimal("0.001")},
    short_history=(),
)
"""A short of 60 loses exactly the budget of 9: the feasible end lies on the grid (A-MUT-00)."""


@given(
    scenarios=scenario_sets(),
    unit=st.integers(1, 10**5),
    step_digits=st.integers(0, 3),
    upper=st.integers(0, 10**4),
    budget=st.integers(0, 10**7),
    side=SIDES,
)
@example(scenarios=ONE_COIN_EDGE, unit=100, step_digits=0, upper=1000, budget=0, side=LONG)
@example(scenarios=ONE_COIN_EDGE, unit=100, step_digits=0, upper=1000, budget=10**7, side=SHORT)
@example(scenarios=ONE_COIN_EDGE, unit=7, step_digits=3, upper=9999, budget=1234, side=LONG)
@example(scenarios=EXACT_FIT, unit=1, step_digits=0, upper=61, budget=9, side=SHORT)
def test_cv02_the_cvar_bisection_is_maximal_within_one_step(
    scenarios: ScenarioSet,
    unit: int,
    step_digits: int,
    upper: int,
    budget: int,
    side: PositionDirection,
) -> None:
    coin = scenarios.coins[0]
    model = CvarModel(scenarios, _matrix(scenarios.coins, [0, 0, 0]), METHOD)
    step = Decimal(1).scaleb(-step_digits)
    candidate = CvarCandidate(
        coin=coin, side=side, unit_notional=Decimal(unit), step=step, upper=Decimal(upper)
    )
    quantity = max_add_under_cvar(model, {}, candidate, budget=Decimal(budget))

    def used(amount: Fraction) -> Fraction:
        notional = SIGN[side] * amount * unit
        losses = [-notional * Fraction(row[0]) for row in scenarios.moves]
        fhs = oracle_cvar(losses, scenarios.days, Fraction(METHOD.cvar_alpha))
        normal = NORMAL * abs(notional) * Fraction(scenarios.sigmas[coin])
        return ceil_quantum(max(fhs, normal), MONEY_QUANTUM)

    assert Fraction(quantity) % Fraction(step) == 0
    assert 0 <= quantity <= upper
    assert used(Fraction(quantity)) <= budget
    if quantity + step <= upper:
        assert used(Fraction(quantity + step)) > budget


NAMES: Final = tuple(f"C{index:02d}" for index in range(8))


@given(
    size=st.integers(1, len(NAMES)),
    weights=st.lists(st.integers(0, 100), min_size=28, max_size=28),
    threshold=st.integers(0, 100),
    order=st.permutations(range(28)),
)
def test_cr01_clusters_are_the_components_whatever_the_order(
    size: int, weights: list[int], threshold: int, order: list[int]
) -> None:
    coins = NAMES[:size]
    pairs = [(a, b) for index, a in enumerate(coins) for b in coins[index + 1 :]]
    values = {pair: Decimal(weights[i]) / 100 for i, pair in enumerate(pairs)}
    limit = Decimal(threshold) / 100
    shuffled = {pairs[i]: values[pairs[i]] for i in order if i < len(pairs)}
    groups = dict.fromkeys(coins, "G")
    got = clusters(CorrelationMatrix(coins=coins, groups=groups, values=shuffled), threshold=limit)
    edges = {pair: value >= limit for pair, value in values.items()}
    assert {frozenset(group) for group in got} == oracle_components(edges, coins)
    assert all(list(group) == sorted(group) for group in got)
    assert list(got) == sorted(got)
    assert got == clusters(
        CorrelationMatrix(coins=coins, groups=groups, values=values), threshold=limit
    )


@given(value=st.floats(min_value=-1e6, max_value=1e6, allow_nan=False))
@example(value=2.5e-12)
@example(value=-0.0)
@example(value=5e-13)
def test_quantize_ratio_is_the_exact_float_rounded_half_even(value: float) -> None:
    exact = Fraction(value) / Fraction(RATIO_QUANTUM)
    assert Fraction(quantize_ratio(value)) == round(exact) * Fraction(RATIO_QUANTUM)


@given(
    positions=st.lists(
        st.tuples(
            st.integers(0, 10**8),
            st.integers(0, 1000),
            st.sampled_from([MarginType.ISOLATED, MarginType.CROSSED]),
            st.integers(1, 125),
            st.integers(0, 10**6),
        ),
        max_size=6,
    )
)
def test_the_stress_loss_is_the_sum_of_the_plan_terms_rounded_up(
    positions: list[tuple[int, int, MarginType, int, int]],
) -> None:
    built = [
        StressPosition(
            notional=Decimal(notional) / 100,
            move=Decimal(move) / 1000,
            margin_type=margin,
            leverage=leverage,
            fees=Decimal(fees) / 10**8,
        )
        for notional, move, margin, leverage, fees in positions
    ]
    expected = Fraction(0)
    for notional, move, margin, leverage, fees in positions:
        n, s, f = Fraction(notional, 100), Fraction(move, 1000), Fraction(fees, 10**8)
        loss = min(n * s, n / leverage) if margin is MarginType.ISOLATED else n * s
        expected += ceil_quantum(loss + f, MONEY_QUANTUM)
    assert Fraction(stress_loss(built)) == expected


# --- Part three (task R6): brakes, the effective fraction, the leverage choice, the Kelly cap ----

LIMITS: Final = make_limits()
RATIO: Final = Fraction(RATIO_QUANTUM)
MILLI: Final = st.integers(min_value=0, max_value=1000)
"""A factor or a share in thousandths: 0 to 1."""


def _floor_ratio(value: Fraction) -> Fraction:
    return Fraction(math.floor(value / RATIO)) * RATIO


@given(
    shares=st.tuples(MILLI, MILLI, MILLI),
    factors=st.lists(MILLI, max_size=6),
    reentry=st.none() | MILLI,
)
@example(shares=(1000, 1000, 1000), factors=[1000, 1000], reentry=None)
@example(shares=(7, 1000, 3), factors=[333], reentry=0)
def test_ks07_the_brakes_only_reduce_and_the_fraction_is_the_braked_minimum(
    shares: tuple[int, int, int], factors: list[int], reentry: int | None
) -> None:
    requested, kelly, ceiling = (Fraction(share, 1000) for share in shares)
    result = effective_risk_fraction(
        requested=Decimal(shares[0]) / 1000,
        kelly_cap=Decimal(shares[1]) / 1000,
        per_trade_cap=Decimal(shares[2]) / 1000,
        multipliers=[Decimal(factor) / 1000 for factor in factors],
        reentry_cap=None if reentry is None else Decimal(reentry) / 1000,
    )
    brake = math.prod((Fraction(factor, 1000) for factor in factors), start=Fraction(1))
    expected = _floor_ratio(min(requested, kelly, ceiling) * brake)
    if reentry is not None:
        expected = min(expected, Fraction(reentry, 1000))
    assert Fraction(result.fraction) == expected
    assert Fraction(result.fraction) <= min(requested, kelly, ceiling)
    assert 0 <= Fraction(result.brake) <= 1


@given(
    reference=st.integers(min_value=1, max_value=10**6),
    now=st.integers(min_value=1, max_value=10**6),
    bump=st.integers(min_value=0, max_value=10**6),
    floor=st.integers(min_value=1, max_value=1000),
)
@example(reference=10**6, now=1, bump=0, floor=1000)
@example(reference=1, now=10**6, bump=0, floor=1)
def test_vt02_vt03_the_vol_brake_is_the_clamped_ratio_and_falls_as_sigma_now_rises(
    reference: int, now: int, bump: int, floor: int
) -> None:
    lowest = Fraction(floor, 1000)

    def brake(current: int) -> Decimal:
        return vol_multiplier(
            sigma_ref=Decimal(reference) / 10**6,
            sigma_now=Decimal(current) / 10**6,
            floor=Decimal(floor) / 1000,
        )

    expected = max(_floor_ratio(min(Fraction(reference, now), Fraction(1))), lowest)
    assert Fraction(brake(now)) == expected
    assert lowest <= Fraction(brake(now)) <= 1
    assert brake(now + bump) <= brake(now)


@given(
    depth=st.integers(min_value=0, max_value=1000),
    deeper=st.integers(min_value=0, max_value=1000),
    limit=st.integers(min_value=1, max_value=1000),
)
@example(depth=30, deeper=0, limit=100)
@example(depth=65, deeper=0, limit=100)
@example(depth=40, deeper=0, limit=20)
def test_vt03_the_drawdown_brake_is_the_plan_line_and_never_rises_with_the_drawdown(
    depth: int, deeper: int, limit: int
) -> None:
    start, floor = Fraction(METHOD.brake_drawdown_start), Fraction(METHOD.brake_drawdown_floor)
    end = Fraction(limit, 1000)

    def brake(level: int) -> Decimal:
        return drawdown_multiplier(
            drawdown=Decimal(level) / 1000, limit=Decimal(limit) / 1000, method=METHOD
        )

    drawdown = Fraction(depth, 1000)
    if drawdown <= start:
        expected = Fraction(1)
    elif end <= start or drawdown >= end:
        expected = floor
    else:
        expected = _floor_ratio(1 - (1 - floor) * (drawdown - start) / (end - start))
    assert Fraction(brake(depth)) == expected
    assert floor <= Fraction(brake(depth)) <= 1
    assert brake(depth + deeper) <= brake(depth)


WIDE_TABLE: Final = BracketTable(
    symbol="AAAUSDT",
    venue=ContractVenue.USD_M,
    source=BracketSource.SYNTHETIC_PAPER,
    basis=BracketBasis.NOTIONAL,
    tiers=(
        BracketTier(
            floor=Decimal(0),
            cap=Decimal(10**12),
            maint_margin_ratio=Decimal("0.005"),
            cum=Decimal(0),
            max_leverage=20,
        ),
    ),
    as_of_utc_ns=None,
)
"""One tier to 1E12 at 0.5% and 20x: every leverage up to 20 lies more than 1% from the entry."""


@given(
    side=SIDES,
    steps=st.integers(min_value=1, max_value=10**5),
    price=st.integers(min_value=1, max_value=10**5),
    equity=st.integers(min_value=1, max_value=10**6),
    move=MILLI,
    caps=st.tuples(st.integers(1, 20), st.integers(1, 20)),
    shares=st.tuples(MILLI, MILLI, MILLI),
)
@example(side=LONG, steps=30, price=82_760, equity=10_000, move=300, caps=(5, 5),
         shares=(600, 30, 500))  # fmt: skip
@example(side=SHORT, steps=10**5, price=1, equity=1, move=0, caps=(1, 20),
         shares=(1000, 1000, 0))  # fmt: skip
def test_lq03_lq05_the_leverage_is_the_smallest_feasible_and_never_enlarges_the_notional(
    side: PositionDirection,
    steps: int,
    price: int,
    equity: int,
    move: int,
    caps: tuple[int, int],
    shares: tuple[int, int, int],
) -> None:
    """``shares``: the margin cap, the stress cap and the margin already used, in thousandths."""
    used = shares[2]
    step = Decimal("0.001")
    case = LeverageCase(
        side=side,
        model=USDM,
        table=WIDE_TABLE,
        quantity=step * steps,
        entry_price=Decimal(price),
        step=step,
        tick=Decimal("0.01"),
        contract_size=None,
        contract_value=None,
        venue_terms=None,
        leverage_caps=caps,
        requirement=Decimal("0.01"),
        stress_move=Decimal(move) / 1000,
        margin_type=MarginType.ISOLATED,
        equity=Decimal(equity),
        margin_cap_fraction=Decimal(shares[0]) / 1000,
        margin_used=Decimal(equity) * used / 1000,
        stress_cap_fraction=Decimal(shares[1]) / 1000,
        existing_leverage=None,
    )
    notional = Fraction(steps, 1000) * price
    budget = Fraction(shares[0], 1000) * equity - Fraction(equity * used, 1000)
    room = Fraction(shares[1], 1000) * equity
    s = Fraction(move, 1000)
    top = min(caps)
    feasible = [
        lever
        for lever in range(1, top + 1)
        if budget > 0
        and notional / lever <= budget
        and notional * min(s, Fraction(1, lever)) <= room
    ]
    choice = choose_leverage(case)
    assert Fraction(choice.notional) <= notional
    assert choice.quantity <= case.quantity
    if feasible:
        assert (choice.leverage, choice.quantity, choice.binding) == (
            feasible[0],
            case.quantity,
            None,
        )
    else:
        assert choice.leverage in {None, top}
        assert choice.binding is not None


def _closed(results: list[Fraction]) -> list[TradeOutcome]:
    return [
        make_outcome(
            r_net=Decimal(result.numerator) / Decimal(result.denominator),
            opened_utc_ns=CREATED_UTC_NS + index * NS_PER_S,
            closed_utc_ns=CREATED_UTC_NS + index * NS_PER_S,
        )
        for index, result in enumerate(results)
    ]


@given(
    results=st.lists(st.integers(min_value=-3000, max_value=5000), max_size=90),
    loss=st.integers(min_value=1, max_value=3000),
    highs=st.tuples(st.booleans(), st.booleans()),
)
@example(results=[0] * 50 + [5000] * 5 + [-1000] * 10, loss=1, highs=(True, True))
@example(results=[3000, 3000, 3000, -1000] * 12 + [3000], loss=1000, highs=(True, True))
def test_kl_one_more_loss_never_raises_the_kelly_cap(
    results: list[int], loss: int, highs: tuple[bool, bool]
) -> None:
    terms = kelly_terms(LIMITS, METHOD)
    week = METHOD.kelly_step_up_period_s * NS_PER_S
    record = [Fraction(result, 1000) for result in results]
    start = kelly_start(terms, at_utc_ns=CREATED_UTC_NS, pooled_cap=None)
    before = kelly_cap(
        start, _closed(record), terms=terms, now_utc_ns=CREATED_UTC_NS + week,
        at_closed_equity_high=highs[0], pooled_cap=None,
    )  # fmt: skip
    after = kelly_cap(
        before, _closed([*record, Fraction(-loss, 1000)]), terms=terms,
        now_utc_ns=CREATED_UTC_NS + 3 * week, at_closed_equity_high=highs[1], pooled_cap=None,
    )  # fmt: skip
    assert after.cap <= before.cap <= LIMITS.max_risk_per_trade_fraction


# --- Part four (multi-venue task MV14c): the aggregate arithmetic across venues ----------------

_MV_EVENTS: Final = ("activate", "mark", "deposit", "withdraw", "remove")


def _assert_flow_neutral(before: NavLedger, after: NavLedger, amount: Fraction) -> None:
    """A flow of ``amount`` moved units by amount / NAV, R and E by amount, and nothing else."""
    assert after.nav == before.nav
    assert after.hwm_nav == before.hwm_nav
    assert after.drawdown == before.drawdown
    assert Fraction(after.equity) == Fraction(before.equity) + amount
    assert Fraction(after.reference_capital) == Fraction(before.reference_capital) + amount
    assert (Fraction(after.reference_capital) - Fraction(after.equity)) == (
        Fraction(before.reference_capital) - Fraction(before.equity)
    )
    assert after.units.fraction == before.units.fraction + amount / before.nav.fraction


@given(
    events=st.lists(
        st.tuples(
            st.sampled_from(_MV_EVENTS),
            st.sampled_from(MV_VENUES),
            st.integers(min_value=1, max_value=10**8),
        ),
        max_size=14,
    )
)
@example(
    events=[
        ("activate", VenueId.BINANCE, 60_000),
        ("mark", VenueId.BINANCE, 57_000),
        ("activate", VenueId.BYBIT, 20_000),
    ]
)
@example(
    events=[
        ("activate", VenueId.BINANCE, 60_000),
        ("activate", VenueId.OKX, 10_000),
        ("mark", VenueId.OKX, 5_000),
        ("withdraw", VenueId.OKX, 4_999),
        ("deposit", VenueId.BINANCE, 1),
        ("remove", VenueId.OKX, 1),
        ("remove", VenueId.BINANCE, 1),
    ]
)
def test_mvp6_a_flow_never_moves_nav_drawdown_or_r_minus_e(
    events: list[tuple[str, VenueId, int]],
) -> None:
    """MVP-6, flow neutrality (plan 4.4 NAV ledger per scope): venues are activated, marked,
    funded, drained and removed in any order, each amount in cents (a withdrawal leaves at least
    a cent; the AGGREGATE ledger is marked at the venues' summed equity). Every flow, the
    activation of a venue (its equity enters the AGGREGATE ledger) and its removal (it leaves)
    included, moves the units by F / NAV and R and E by F, in the venue's ledger and the
    AGGREGATE ledger alike, and never NAV, its high-water mark, the drawdown or R - E (the Fraction
    oracle). The plan's COMPUTED golden is the first example: 600 USD falls to 570 (NAV 19/20,
    drawdown 1/20) and a 200 USD venue joins: NAV 19/20, drawdown 1/20."""
    venues: dict[VenueId, NavLedger] = {}
    whole: NavLedger | None = None
    for kind, venue, cents in events:
        amount = Decimal(cents) / 100
        if kind == "activate":
            whole = _mv_activate(venues, whole, venue, amount)
        elif venue in venues and whole is not None:
            whole = _mv_venue_event(venues, whole, kind, venue, amount)
    if whole is not None:
        assert whole.equity == sum((item.equity for item in venues.values()), Decimal(0))


def _mv_activate(
    venues: dict[VenueId, NavLedger], whole: NavLedger | None, venue: VenueId, amount: Decimal
) -> NavLedger | None:
    """``venue`` joins with ``amount`` (once): its ledger starts at NAV 1 and the AGGREGATE
    ledger takes the amount as a flow (the first venue starts it). The AGGREGATE ledger after."""
    if venue in venues:
        return whole
    joined = activate_venue(whole, equity=amount)
    assert joined.venue == NavLedger.start(amount)
    if whole is None:
        assert joined.aggregate == NavLedger.start(amount)
    else:
        _assert_flow_neutral(whole, joined.aggregate, Fraction(amount))
    venues[venue] = joined.venue
    return joined.aggregate


def _mv_venue_event(
    venues: dict[VenueId, NavLedger], whole: NavLedger, kind: str, venue: VenueId, amount: Decimal
) -> NavLedger | None:
    """A mark (the AGGREGATE ledger marked at the summed equity), a removal (the venue leaves with
    its equity) or a deposit or withdrawal (a withdrawal leaves at least a cent) on an active
    venue, checked by the oracle. The AGGREGATE ledger after it (None once the last venue left)."""
    held = venues[venue]
    if kind == "mark":
        venues[venue] = held.mark(amount)
        return whole.mark(sum((item.equity for item in venues.values()), Decimal(0)))
    if kind == "remove":
        rest = remove_venue(whole, venue=held)
        del venues[venue]
        if venues:
            assert rest is not None
            _assert_flow_neutral(whole, rest, -Fraction(held.equity))
        else:
            assert rest is None
        return rest
    flow = amount if kind == "deposit" else -min(amount, held.equity - Decimal("0.01"))
    if flow == 0:
        return whole
    moved = venue_flow(VenueLedgers(held, whole), flow)
    _assert_flow_neutral(held, moved.venue, Fraction(flow))
    _assert_flow_neutral(whole, moved.aggregate, Fraction(flow))
    venues[venue] = moved.venue
    return moved.aggregate


_MV_METRIC_SUMS: Final = (
    "gross",
    "net",
    "long_side",
    "short_side",
    "open_risk",
    "stress",
    "margin",
)


@given(draw=mv_draws(max_rows=5))
def test_mvp7_the_aggregate_book_is_the_sum_of_its_venue_books(draw: MvDraw) -> None:
    """MVP-7, identity (plan 4.4: "aggregate usage = sum of venue usage when all are fresh"): on
    a book across one to three venues, every additive AGGREGATE metric (gross, net and its two
    sides, open risk, stress, margin; each coin's, cluster's and family's) is the sum of the venues'
    metrics, the counted instruments are their union, and each equals the Fraction oracle of the
    raw rows; E_agg is the sum of the fresh venues' E_v (rule MV-0: equal to the oracle's sum of
    min(wallet, margin balance) over the fresh accounts), with every venue fresh or stale as the
    oracle reads its stamp."""
    world = mv_world_of(draw)
    inputs, terms = world.inputs, world.policy.book_terms
    rows = book_exposures(inputs, terms)
    whole = book_metrics(scope=RiskScope.aggregate(), equity=Decimal(1), exposures=rows)
    parts = [
        book_metrics(scope=RiskScope.of_venue(venue), equity=Decimal(1), exposures=rows)
        for venue in world.venues
    ]
    for name in _MV_METRIC_SUMS:
        assert Fraction(getattr(whole, name)) == sum(
            (Fraction(getattr(part, name)) for part in parts), Fraction(0)
        )
    for name in ("underlyings", "clusters", "families"):
        keys = set(getattr(whole, name))
        assert keys == set().union(*(set(getattr(part, name)) for part in parts))
    for coin, use in whole.underlyings.items():
        held = [part.underlyings[coin] for part in parts if coin in part.underlyings]
        assert Fraction(use.gross) == sum((Fraction(item.gross) for item in held), Fraction(0))
        assert Fraction(use.risk) == sum((Fraction(item.risk) for item in held), Fraction(0))
    for cluster, used in whole.clusters.items():
        assert Fraction(used) == sum(
            (Fraction(part.clusters.get(cluster, 0)) for part in parts), Fraction(0)
        )
    assert whole.counted == frozenset().union(*(part.counted for part in parts))
    oracle = oracle_rows(inputs)
    assert Fraction(whole.gross) == sum((row.notional for row in oracle), Fraction(0))
    assert Fraction(whole.net) == sum((row.delta for row in oracle), Fraction(0))
    assert Fraction(whole.open_risk) == sum((row.risk for row in oracle), Fraction(0))
    assert Fraction(whole.stress) == sum((row.stress for row in oracle), Fraction(0))
    assert Fraction(whole.margin) == sum((row.margin for row in oracle), Fraction(0))
    assert whole.counted == {row.key for row in oracle}
    fresh = oracle_fresh(inputs)
    standing = aggregate_equity(venue_standings(inputs, terms, max_state_age_ns=MV_ACCOUNT_AGE_NS))
    assert set(standing.fresh) == fresh
    assert set(standing.stale) == set(world.venues) - fresh
    assert Fraction(standing.value) == oracle_equity(inputs, fresh)
    assert Fraction(standing.value) == sum(
        (Fraction(equity_for_sizing(inputs, RiskScope.of_venue(venue), terms)) for venue in fresh),
        Fraction(0),
    )


# KR12 MVP-8 extends the existing properties; the original functions above stay unchanged.
@given(
    price_tick=st.integers(9000, 11000),
    quantity=st.integers(1, 1000),
    usd=st.integers(0, 1000),
    loss=st.integers(0, 2000),
)
@example(price_tick=9986, quantity=200, usd=3, loss=5)
def test_kr12_components_and_residuals_follow_independent_fraction_bounds(
    price_tick: int, quantity: int, usd: int, loss: int
) -> None:
    from tests.unit.risk.engine_support import entry_case  # noqa: PLC0415 - append-only KR12 extension
    from tests.unit.risk.test_kr12_aggregate import (  # noqa: PLC0415 - append-only KR12 extension
        LIMITS,
        component_pool,
        with_settlement,
    )
    from trader_domain.contract_family import ContractFamily  # noqa: PLC0415 - append-only KR12 extension
    from trader_domain.exchange_models import PositionDirection  # noqa: PLC0415 - append-only KR12 extension
    from trader_domain.risk_aggregate import aggregate_exposures, pool_equity_agg  # noqa: PLC0415 - append-only KR12 extension
    from trader_domain.risk_book import Exposure, ExposureKind  # noqa: PLC0415 - append-only KR12 extension
    from trader_domain.settlement import SettlementQuote  # noqa: PLC0415 - append-only KR12 extension
    from trader_domain.venues import VenueId  # noqa: PLC0415 - append-only KR12 extension

    price = Decimal(price_tick).scaleb(-4)
    pool = component_pool(quantity=str(quantity), price=str(price), usd=str(usd), loss=str(loss))
    quote = SettlementQuote(usdt_usd=price, source="recorded.property.index", as_of_ms=0)
    residual = Fraction(usd - loss)
    factor = (
        min(Fraction(1), 1 / Fraction(price))
        if residual >= 0
        else max(Fraction(1), 1 / Fraction(price))
    )
    expected = Fraction(quantity) * Fraction(".995") + residual * factor
    actual = Fraction(pool_equity_agg(pool, quote, price, 0, LIMITS))
    quantum = Fraction(1, 100_000_000)
    assert actual <= expected < actual + 2 * quantum
    # Stale worst-case conversion can only lower this same original component equity.
    assert pool_equity_agg(pool, None, price, 120_001, LIMITS) <= pool_equity_agg(
        pool, quote, price, 0, LIMITS
    )
    # Native L0 exposure rows carry original USD amounts; every aggregate loss/exposure
    # is at least the spot conversion. No evaluator supplies this Fraction oracle.
    row = Exposure(
        kind=ExposureKind.POSITION,
        venue=VenueId.KRAKEN,
        segment=ContractVenue.KRAKEN_PF,
        symbol="PF_XBTUSD",
        side=PositionDirection.LONG,
        underlying="BTC",
        cluster="BTC",
        family=ContractFamily.CRYPTO_PERPETUAL,
        sectors=(),
        margin_asset="USD",
        notional=Decimal(quantity),
        delta=Decimal(quantity),
        risk=Decimal(1),
        stress=Decimal(1),
        margin=Decimal(1),
    )
    inputs = with_settlement(entry_case()[1], pool, price=str(price))
    converted = aggregate_exposures((row,), inputs, LIMITS)[0]
    for actual_amount, original_amount in (
        (converted.notional, row.notional),
        (converted.delta, row.delta),
        (converted.risk, row.risk),
        (converted.stress, row.stress),
        (converted.margin, row.margin),
    ):
        assert Fraction(actual_amount) >= Fraction(original_amount) / Fraction(price)


@given(price_tick=st.integers(95000, 105000), usd_pool=st.booleans(), unknown=st.booleans())
@example(price_tick=105000, usd_pool=True, unknown=True)
@example(price_tick=99860, usd_pool=False, unknown=False)
def test_kr12_activation_keeps_the_independent_reference_and_trip_nav_laws(
    price_tick: int, usd_pool: bool, unknown: bool
) -> None:
    from tests.unit.risk.test_kr12_aggregate import LIMITS, component_pool  # noqa: PLC0415 - append-only KR12 extension
    from trader_domain.risk_aggregate import activate_settlement_venue  # noqa: PLC0415 - append-only KR12 extension
    from trader_domain.settlement import SettlementQuote  # noqa: PLC0415 - append-only KR12 extension

    price = Decimal(price_tick).scaleb(-5)
    pool = component_pool(
        quantity="0" if usd_pool else "200", price=str(price), usd="100" if usd_pool else "0"
    )
    quote = (
        None
        if unknown
        else SettlementQuote(usdt_usd=price, source="recorded.activation.property", as_of_ms=0)
    )
    original = NavLedger.start(Decimal(600)).mark(Decimal(570))
    joined = activate_settlement_venue(
        original, rows=pool, quote=quote, p_last=price, now_ms=0, limits=LIMITS
    )
    trip_factor = min(Fraction(1), 1 / Fraction(price))
    factor = min(trip_factor, 1 / Fraction("1.02")) if unknown else trip_factor
    reference_raw = Fraction(100) * factor if usd_pool else Fraction(199)
    unit_raw = Fraction(100) * trip_factor if usd_pool else Fraction(199)
    reference = Fraction((reference_raw * 100_000_000).__floor__(), 100_000_000)
    units = Fraction((unit_raw * 100_000_000).__floor__(), 100_000_000)
    venue = Fraction(100) if usd_pool else Fraction(200) * Fraction(price) * Fraction(".995")
    assert Fraction(joined.venue.equity) == venue
    assert joined.venue.nav.fraction == 1
    assert (
        Fraction(joined.aggregate.reference_capital) - Fraction(original.reference_capital)
        == reference
    )
    assert Fraction(joined.aggregate.equity) - Fraction(original.equity) == units
    assert (
        joined.aggregate.units.fraction - original.units.fraction == units / original.nav.fraction
    )
    assert joined.aggregate.nav == original.nav
    assert joined.aggregate.drawdown == original.drawdown
    assert joined.aggregate.hwm_nav == original.hwm_nav
    # Stored trip-ledger R-E moves by reference minus unit flow under UNKNOWN; no false law.
    assert (Fraction(joined.aggregate.reference_capital) - Fraction(joined.aggregate.equity)) - (
        Fraction(original.reference_capital) - Fraction(original.equity)
    ) == reference - units
