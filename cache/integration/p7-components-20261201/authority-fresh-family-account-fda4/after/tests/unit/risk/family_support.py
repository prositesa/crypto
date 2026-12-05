"""Explicit round-price R9 family snapshots, independent of sizing/cap helpers.

Captured input constructors supply schemas only. Prices, wallet balances, zero
fees, flat brackets and complete two-day scenario fixtures are stated here;
tests derive their expected quantities and guard bounds with Fraction.
"""

from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

from tests.unit.risk.engine_support import entry_case, mapped_inputs
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    make_account,
    make_coin_m_spec,
    make_fees,
    make_inputs,
    make_liquidity,
    make_mark,
    make_market,
    make_pool,
    make_spec,
    make_top,
)
from tests.unit.risk.support import make_intent
from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import ContractFamily, UnderlyingKind
from trader_domain.exchange_models import PositionDirection
from trader_domain.guard_wire import GlobalSteps, VenueSteps
from trader_domain.market_models import SessionType
from trader_domain.risk_book import BookTerms, RiskScope
from trader_domain.risk_ceilings import (
    PaperAccount,
    PaperPool,
    PaperPosition,
    PaperSteps,
    PaperVenueAccount,
    paper_guard_snapshot,
)
from trader_domain.risk_evaluate import DerivedInputs, EvaluationPolicy, InstrumentDerived
from trader_domain.risk_inputs import (
    BracketBasis,
    BracketSource,
    BracketTable,
    BracketTier,
    CanarySource,
    FundingSample,
    GuardLeverageBound,
    HeldPosition,
    InstrumentRiskSpec,
    PoolBalance,
    RiskInputs,
    SessionSegment,
)
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_state import RiskState
from trader_domain.risk_stats import (
    AtrEstimate,
    CorrelationMatrix,
    CvarModel,
    ScenarioSet,
    VolEstimate,
    VolQuality,
)
from trader_domain.venues import VenueId

D = Decimal
LONG = PositionDirection.LONG
SHORT = PositionDirection.SHORT
ZERO = D(0)
SMALL_NOTIONAL = D(100)
type FamilyCase = tuple[
    TradeIntent, RiskInputs, RiskLimitSet, RiskState, DerivedInputs, EvaluationPolicy
]


def family_spec(coin: str, family: ContractFamily) -> InstrumentRiskSpec:
    """Synthetic filters: .001 base units on linear, one contract on inverse."""
    inverse = family in {ContractFamily.COIN_M_PERPETUAL, ContractFamily.COIN_M_DELIVERY}
    symbol = f"{coin}USD_PERP" if inverse else f"{coin}USDT"
    if family.is_delivery:
        symbol = f"{coin}{'USD' if inverse else 'USDT'}_270101"
    values = {
        "symbol": symbol,
        "base_asset": coin,
        "family": family,
        "tick": D(".01"),
        "underlying_sub_types": None,
        "underlying_type": UnderlyingKind.COMMODITY if coin == "XAU" else UnderlyingKind.COIN,
        "delivery_ms": NOW_UTC_NS // 1_000_000 + 90 * 86_400_000,
    }
    if inverse:
        return make_coin_m_spec(
            **values, margin_asset=coin, contract_size=D(100 if coin == "BTC" else 10)
        )
    return make_spec(**values)


def flat_table(spec: InstrumentRiskSpec) -> BracketTable:
    return BracketTable(
        symbol=spec.symbol,
        venue=spec.venue,
        source=BracketSource.SYNTHETIC_PAPER,
        basis=BracketBasis.QUANTITY if spec.is_inverse else BracketBasis.NOTIONAL,
        tiers=(
            BracketTier(
                floor=D(0), cap=D("1e12"), maint_margin_ratio=D(".005"), cum=D(0), max_leverage=50
            ),
        ),
        as_of_utc_ns=None,
    )


def family_paper_account(
    pools: tuple[PoolBalance, ...],
    *,
    coin_prices: Mapping[str, Decimal],
    paper_positions: tuple[PaperPosition, ...],
) -> PaperAccount:
    """Declare the family fixture account before guard projection."""
    return PaperAccount(
        book=RiskBook.PAPER,
        as_of_ns=NOW_UTC_NS,
        facts_seq=1,
        venues=(
            PaperVenueAccount(
                venue=VenueId.BINANCE,
                pools=tuple(
                    PaperPool(
                        pool_id=f"{pool.venue.value}:{pool.asset}",
                        wallet_balance=pool.wallet_balance,
                        margin_balance=pool.margin_balance,
                        usd_price=coin_prices.get(pool.asset, D(1)),
                        coin_collateral=pool.asset not in {"USDT", "USDC"},
                    )
                    for pool in pools
                ),
                positions=paper_positions,
                pending_entries=(),
                day_start_equity_usd=D(10_000),
                hwm_nav=D(1),
                nav_units=D(10_000),
                reference_capital_usd=D(10_000),
                fast_realized_pnl_usd=D(0),
                realized_day_pnl_usd=D(0),
                total_hwm_nav=D(1),
            ),
        ),
    )


def family_case(  # noqa: PLR0913 - explicit instrument, accounting and funding fixture inputs
    spec: InstrumentRiskSpec,
    *,
    price: Decimal,
    direction: PositionDirection = LONG,
    notional: Decimal = SMALL_NOTIONAL,
    extra_specs: tuple[InstrumentRiskSpec, ...] = (),
    prices: Mapping[str, Decimal] | None = None,
    pools: tuple[PoolBalance, ...] | None = None,
    positions: tuple[HeldPosition, ...] = (),
    limits: RiskLimitSet | None = None,
    predicted_rate: Decimal = ZERO,
    last_rate: Decimal = ZERO,
) -> FamilyCase:
    """An explicit manual request on a fresh 10,000 USD virtual account."""
    _, _, default_limits, _, _, original_policy = entry_case()
    limits = limits or default_limits
    specs = (spec, *extra_specs)
    coin_prices = {spec.base_asset: price, **(prices or {})}
    if pools is None:
        pools = (make_pool(),)
        if spec.is_inverse:
            pools = (
                make_pool(
                    wallet_balance=D(9000), margin_balance=D(9000), available_balance=D(9000)
                ),
                make_pool(
                    venue=spec.venue,
                    asset=spec.margin_asset,
                    wallet_balance=D(1000) / price,
                    margin_balance=D(1000) / price,
                    available_balance=D(1000) / price,
                ),
            )
    equity = sum(
        (
            Fraction(pool.wallet_balance) * Fraction(coin_prices.get(pool.asset, D(1)))
            for pool in pools
        ),
        Fraction(0),
    )
    assert equity == 10_000
    sign = 1 if direction is LONG else -1
    stop = price * (D(".99") if sign > 0 else D("1.01"))
    intent = make_intent(
        origin="MANUAL",
        authority_ref=None,
        authority_kind=None,
        authority_valid_until_utc_ns=None,
        authority_scope=None,
        venue=spec.venue,
        symbol=spec.symbol,
        reference_symbol=f"{spec.base_asset}USDT",
        action="ENTER_LONG" if direction is LONG else "ENTER_SHORT",
        entry_price=format(price, "f"),
        sizing={"basis": "NOTIONAL_FRACTION", "value": format(notional / D(10_000), "f")},
        protection={
            "stop": {"trigger_price": format(stop, "f"), "working_type": "MARK_PRICE"},
            "take_profits": [],
            "trailing": None,
        },
        invalidation_price=None,
    )
    # Synthetic open sessions are positive controls; captured-schedule tests replace them.
    markets = tuple(
        make_market(
            item.symbol,
            item.venue,
            mark=make_mark(
                mark_price=coin_prices[item.base_asset],
                index_price=coin_prices[item.base_asset],
                funding_rate=None if item.family.is_delivery else predicted_rate,
                next_funding_ms=0
                if item.family.is_delivery
                else NOW_UTC_NS // 1_000_000 + 3_600_000,
            ),
            last_price=coin_prices[item.base_asset],
            liquidity=make_liquidity(
                item.symbol,
                top=make_top(
                    best_bid=coin_prices[item.base_asset],
                    best_ask=coin_prices[item.base_asset] + item.tick,
                ),
            ),
            sessions=(
                SessionSegment(
                    group=item.session_group,
                    session_type=SessionType.REGULAR,
                    start_ms=NOW_UTC_NS // 1_000_000 - 86_400_000,
                    end_ms=NOW_UTC_NS // 1_000_000 + 86_400_000,
                ),
            )
            if item.family is ContractFamily.TRADIFI_PERPETUAL
            else None,
            sessions_as_of_utc_ns=NOW_UTC_NS
            if item.family is ContractFamily.TRADIFI_PERPETUAL
            else None,
        )
        for item in specs
    )
    fees = tuple(
        make_fees(item.symbol, item.venue).model_copy(
            update={"maker_rate": D(0), "taker_rate": D(0)}
        )
        for item in specs
    )
    tables = tuple(flat_table(item) for item in specs)
    account = make_account(pools=pools, positions=positions)
    inputs = make_inputs(
        accounts=(account,), instruments=specs, markets=markets, fees=fees, brackets=tables
    )
    inputs = mapped_inputs(inputs)
    coins = tuple(sorted(coin_prices))
    moves = {(coin, side): D(".3") for coin in coins for side in (LONG, SHORT)}
    terms = BookTerms(
        max_account_age_ns=10_000_000_000,
        max_price_age_ns=10_000_000_000,
        stress_moves=moves,
        clusters=tuple((coin,) for coin in coins),
    )
    scenarios = ScenarioSet(
        coins=coins,
        days=(1, 2),
        moves=(tuple(D("-.01") for _ in coins), tuple(D(".01") for _ in coins)),
        sigmas=dict.fromkeys(coins, D(".005")),
        short_history=(),
    )
    matrix = CorrelationMatrix(
        coins=coins,
        groups=dict.fromkeys(coins, "CRYPTO"),
        values={(a, b): D(0) for i, a in enumerate(coins) for b in coins[i + 1 :]},
    )
    derived = DerivedInputs(
        instruments=tuple(
            InstrumentDerived(
                key=item.key,
                volatility=VolEstimate(
                    coin=item.base_asset,
                    quality=VolQuality.OK,
                    sigma_now=D(".005"),
                    sigma_ref=D(".005"),
                    sigma_1h=D(".005"),
                    sigma_1d=D(".005"),
                    sigma_floor=D(".005"),
                    floored=False,
                    readings=720,
                ),
                atr=AtrEstimate(
                    quality=VolQuality.OK, atr=coin_prices[item.base_asset] / D(1000), bars=20
                ),
            )
            for item in specs
        ),
        cvar_model=CvarModel(scenarios=scenarios, matrix=matrix, method=original_policy.method),
        scenario_set_hash=scenarios.scenario_set_hash,
        stress_moves=moves,
    )
    assert original_policy.ceiling is not None
    ceiling = replace(
        original_policy.ceiling,
        allowed_families=limits.allowed_families,
        max_slippage_bps={family: D(20) for family in limits.allowed_families},
    )
    paper_positions = tuple(
        PaperPosition(
            symbol=p.symbol,
            pool_id=f"{p.venue.value}:{p.margin_asset}",
            side=p.direction,
            notional_usd=p.quantity
            * next(
                item.contract_size or coin_prices[item.base_asset]
                for item in specs
                if item.key == p.key
            ),
            x_pos_usd=D(-63),
            isolated_margin_usd=(p.isolated_wallet or D(0)) * coin_prices.get(p.margin_asset, D(1)),
            s_star=p.stop_price or p.entry_price,
            whole_cover=p.stop_price is not None,
            leverage=p.leverage,
            predicted_rate=D(0),
            last_rate=D(0),
            inverse=next(item.is_inverse for item in specs if item.key == p.key),
            liquidation_price=p.liquidation_price,
        )
        for p in positions
    )
    snapshot, origin = paper_guard_snapshot(
        family_paper_account(pools, coin_prices=coin_prices, paper_positions=paper_positions),
        ceiling,
        PaperSteps(
            venues={
                VenueId.BINANCE: VenueSteps(
                    risk_per_trade=D(".005"), daily_loss=D(".1"), drawdown=D(".15"), last_up_ns=None
                )
            },
            fast=GlobalSteps(fast=D(".02"), last_up_ns=None),
        ),
        None,
        canary_source=CanarySource.UNAVAILABLE,
        canary_other_venues=None,
    )
    policy = replace(
        original_policy,
        book_terms=terms,
        ceiling=ceiling,
        guard=snapshot,
        guard_origin=origin,
        funding=tuple(
            FundingSample(
                symbol=item.symbol,
                venue=item.venue,
                predicted_rate=predicted_rate,
                last_rate=last_rate,
                as_of_utc_ns=NOW_UTC_NS,
            )
            for item in specs
            if not item.family.is_delivery
        ),
        guard_leverage=GuardLeverageBound(
            symbol=spec.symbol,
            venue=spec.venue,
            m_eff=D(".005"),
            max_leverage=50,
            bracket_sha256=canonical_sha256(tables[0].model_dump()),
            as_of_utc_ns=NOW_UTC_NS,
        ),
        open_move=D(0) if spec.family is ContractFamily.TRADIFI_PERPETUAL else None,
    )
    current = RiskState.start(
        book=RiskBook.PAPER,
        scope=RiskScope.of_venue(VenueId.BINANCE),
        equity=D(10_000),
        durable=False,
        now_ns=NOW_UTC_NS,
    )
    return intent, inputs, limits, current, derived, policy
