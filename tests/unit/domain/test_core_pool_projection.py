"""Original native Core pool math without a PAPER policy, LAB job or risk grant.

All initial wallets, one pool seed, flows and prices are declared synthetic
owner facts. Empty reservation ledgers are the actual untouched fixture genesis.
Stable-one prices use an explicit accounting convention, not an FX receipt.
"""

from decimal import Decimal
from fractions import Fraction
from typing import Literal

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.sim import NOW, core, frame, order, profile
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import Side
from trader_domain.paper_financial import (
    CorePoolInputs,
    FinancialError,
    PaperCashFlow,
    PaperPoolGenesis,
    PaperPoolPrice,
    core_pool_projection,
)
from trader_domain.paper_queue import QueuePolicy
from trader_domain.risk_inputs import synthetic_paper_table
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import ReservationLedger
from trader_domain.venue_core import CoreSnapshot, VenueCore
from trader_domain.venue_models import VenueScope
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
ROOT = "1" * 64
POLICY = "2" * 64


def instrument(
    symbol: str,
    *,
    book: RiskBook = RiskBook.SIMULATION,
    asset: str = "USDT",
    segment: ContractVenue = ContractVenue.USD_M,
    family: ContractFamily = ContractFamily.CRYPTO_PERPETUAL,
    world: Literal["BASE", "STRESS"] | None = None,
    latency_ns: int = 0,
) -> VenueProfile:
    original = profile(latency_ns=latency_ns)
    key = InstrumentKey(segment, symbol)
    table = synthetic_paper_table(key, family)
    assert table is not None
    values = original.model_dump(mode="python")
    values.update(
        profile_id="synthetic-explicit-pool-member:" + symbol,
        key=key,
        family=family,
        brackets=table,
        margin_asset=asset,
        commission_asset=asset,
        capabilities=original.capabilities.model_copy(
            update={"scope": VenueScope(book=book, venue_id=key.venue, segment=key.segment)}
        ),
        maker_queue=None if world is None else QueuePolicy(world, D(1), D("0.001")),
    )
    return VenueProfile.model_validate(values, strict=True)


def pair(
    *, book: RiskBook = RiskBook.SIMULATION
) -> tuple[dict[InstrumentKey, VenueCore], dict[InstrumentKey, ManualClock]]:
    btc, btc_clock = core(instrument("BTCUSDT", book=book), collateral="100")
    eth, eth_clock = core(instrument("ETHUSDT", book=book), collateral="100")
    return {btc.profile.key: btc, eth.profile.key: eth}, {
        btc.profile.key: btc_clock,
        eth.profile.key: eth_clock,
    }


def captured(
    engines: dict[InstrumentKey, VenueCore],
    *,
    utc_ns: int = NOW,
    prices: tuple[PaperPoolPrice, ...] | None = None,
    flows: tuple[PaperCashFlow, ...] = (),
    initial_wallets: tuple[tuple[InstrumentKey, Decimal], ...] | None = None,
    ledger: ReservationLedger | None = None,
) -> CorePoolInputs:
    pools = {
        (engine.profile.capabilities.scope.venue_id, key.segment, engine.profile.margin_asset): None
        for key, engine in engines.items()
    }
    return CorePoolInputs(
        utc_ns=utc_ns,
        source="synthetic-original-owned-pool-cut",
        genesis_utc_ns=NOW,
        policy_ref="synthetic-explicit-pool-policy",
        policy_sha256=POLICY,
        pools=tuple(
            PaperPoolGenesis(
                venue=venue,
                segment=segment,
                asset=asset,
                seed_id="synthetic-single-pool-seed:" + asset,
                wallet=D(1000),
                usd_price=D(1),
            )
            for venue, segment, asset in pools
        ),
        initial_wallets=tuple((key, D(100000)) for key in engines)
        if initial_wallets is None
        else initial_wallets,
        prices=tuple(
            PaperPoolPrice(
                venue=venue,
                pool_id=f"{segment.value}:{asset}",
                usd_price=D(1),
                utc_ns=utc_ns,
                source="explicit-original-accounting-unit-convention",
            )
            for venue, segment, asset in pools
        )
        if prices is None
        else prices,
        max_price_age_ns=100,
        flows=flows,
        reservation_ledger=ReservationLedger(
            book=next(iter(engines.values())).profile.capabilities.scope.book
        )
        if ledger is None
        else ledger,
    )


def test_two_native_members_share_one_seed_and_original_fees_funding_and_cash_flow() -> None:
    engines, clocks = pair()
    btc, eth = tuple(engines.values())
    btc.observe(frame())
    eth.observe(frame(mark="200", contract="200", bids=(("199", "100"),), asks=(("201", "100"),)))
    btc.accept(order(btc.profile))
    eth.accept(order(eth.profile, quantity="2"))
    income = btc.funding("synthetic-native-one-pool-funding", D("0.001"), utc_ns=NOW)
    btc.accept(order(btc.profile, serial=2, side=Side.SELL, reduce_only=True))
    eth.accept(order(eth.profile, serial=2, quantity="2", side=Side.SELL, reduce_only=True))
    assert income.amount == D("-0.1")
    assert btc.quantity == eth.quantity == 0
    flow = PaperCashFlow(
        flow_id="synthetic-original-declared-capital-flow",
        venue=VenueId.BINANCE,
        pool_id="USD_M:USDT",
        amount=D(25),
        usd_price=D(1),
        utc_ns=NOW,
        source="synthetic-virtual-capital-flow",
    )
    inputs = captured(engines, flows=(flow,))
    result = core_pool_projection(engines, inputs, root=ROOT)
    (pool,) = result.pools
    assert pool.seed_terms.fraction() == 1000
    assert pool.external_flows_terms.fraction() == 25
    # BTC101->99 at1 and ETH201->199 at2: loss6; fees0.1+0.4; funding0.1.
    assert pool.realized_pnl_terms.fraction() == -6
    assert pool.commissions_terms.fraction() == Fraction(1, 2)
    assert pool.funding_terms.fraction() == Fraction(-1, 10)
    assert pool.wallet_terms.fraction() == Fraction(5092, 5)
    assert pool.available_cash_terms.fraction() == Fraction(5092, 5)
    assert pool.posted_margin_terms.fraction() == 0
    assert pool.pending_margin_terms.fraction() == 0
    assert result.book is RiskBook.SIMULATION
    assert result.policy_ref == "synthetic-explicit-pool-policy"
    assert result.policy_sha256 == POLICY
    assert result.root_sha256 == ROOT
    adapter = TypeAdapter(CoreSnapshot)
    restored = {}
    for key, engine in engines.items():
        wire = adapter.dump_json(engine.export_state())
        state = adapter.validate_json(wire, strict=True)
        assert adapter.dump_json(state) == wire
        restored[key] = VenueCore.restore_snapshot(
            state,
            clocks[key],
            initial_wallet=D(100000),
            initial_collateral=D(100),
            initial_leverage=10,
        )
    assert core_pool_projection(restored, inputs, root=ROOT) == result


def test_native_pending_margin_is_debited_once_without_an_invented_reservation() -> None:
    engine, _ = core(instrument("BTCUSDT", latency_ns=100), collateral="100")
    engine.observe(frame())
    pending = engine.accept(order(engine.profile))
    assert not pending.fills
    assert engine.quantity == 0
    result = core_pool_projection(
        {engine.profile.key: engine}, captured({engine.profile.key: engine}), root=ROOT
    )
    (pool,) = result.pools
    assert pool.wallet_terms.fraction() == 1000
    assert pool.pending_margin_terms.fraction() == Fraction(21, 2)
    assert pool.undispatched_reservation_margin_terms.fraction() == 0
    assert pool.available_cash_terms.fraction() == Fraction(1979, 2)


def test_declared_original_roster_keeps_cash_graph_identical_when_mapping_order_changes() -> None:
    engines, _ = pair()
    inputs = captured(engines)
    original = core_pool_projection(engines, inputs, root=ROOT)
    reversed_mapping = dict(reversed(tuple(engines.items())))
    assert core_pool_projection(reversed_mapping, inputs, root=ROOT) == original
    assert original.pools[0].wallet_terms.fraction() == 1000
    assert all(engine.profile.maker_queue is None for engine in engines.values())


def test_backtest_uses_its_actual_book_without_a_paper_policy_or_counterfactual_default() -> None:
    engines, _ = pair(book=RiskBook.BACKTEST)
    result = core_pool_projection(engines, captured(engines), root=ROOT)
    assert result.book is RiskBook.BACKTEST
    assert result.pools[0].wallet_terms.fraction() == 1000
    assert all(engine.profile.external_match is None for engine in engines.values())


def test_simulation_and_backtest_cannot_share_one_pool_projection() -> None:
    btc, _ = core(instrument("BTCUSDT"))
    eth, _ = core(instrument("ETHUSDT", book=RiskBook.BACKTEST))
    engines = {btc.profile.key: btc, eth.profile.key: eth}
    with pytest.raises(FinancialError, match="CORE_POOL_SYNTHETIC_KEY_SCOPE_REQUIRED"):
        core_pool_projection(engines, captured(engines), root=ROOT)


def test_paper_core_does_not_enter_the_neutral_synthetic_facade() -> None:
    engine, _ = core(instrument("BTCUSDT", book=RiskBook.PAPER))
    engines = {engine.profile.key: engine}
    with pytest.raises(FinancialError, match="CORE_POOL_SYNTHETIC_KEY_SCOPE_REQUIRED"):
        core_pool_projection(engines, captured(engines), root=ROOT)


def test_actual_base_and_stress_core_labels_cannot_be_combined() -> None:
    btc, _ = core(instrument("BTCUSDT", world="BASE"))
    eth, _ = core(instrument("ETHUSDT", world="STRESS"))
    engines = {btc.profile.key: btc, eth.profile.key: eth}
    with pytest.raises(FinancialError, match="CORE_POOL_COUNTERFACTUAL_WORLD_CHANGED"):
        core_pool_projection(engines, captured(engines), root=ROOT)


@pytest.mark.parametrize("missing", [False, True])
def test_missing_or_undeclared_actual_core_member_is_not_replaced_by_zero(missing: bool) -> None:
    engines, _ = pair()
    inputs = captured(engines)
    first = next(iter(engines))
    if missing:
        actual = {first: engines[first]}
    else:
        actual = engines
        inputs = captured(engines, initial_wallets=((first, D(100000)),))
    with pytest.raises(FinancialError, match="CORE_POOL_EXACT_OWNED_ROSTER_REQUIRED"):
        core_pool_projection(actual, inputs, root=ROOT)


@pytest.mark.parametrize("age_ns", [100, 101])
def test_original_quote_time_uses_the_explicit_freshness_bound(age_ns: int) -> None:
    engines, _ = pair()
    quote = PaperPoolPrice(
        venue=VenueId.BINANCE,
        pool_id="USD_M:USDT",
        usd_price=D(1),
        utc_ns=NOW - age_ns,
        source="explicit-original-accounting-unit-convention",
    )
    if age_ns == 100:
        inputs = captured(engines, prices=(quote,))
        assert (
            core_pool_projection(engines, inputs, root=ROOT).pools[0].wallet_terms.fraction()
            == 1000
        )
        assert inputs.prices[0].utc_ns == 1_799_999_999_999_999_900
    else:
        with pytest.raises(ValidationError, match="CORE_POOL_PRICE_TIME_CHANGED"):
            captured(engines, prices=(quote,))


def test_each_actual_pool_needs_its_own_current_conversion_instead_of_a_guessed_fx() -> None:
    btc, _ = core(instrument("BTCUSDT"))
    eth, _ = core(instrument("ETHUSDC", asset="USDC"))
    engines = {btc.profile.key: btc, eth.profile.key: eth}
    quote = PaperPoolPrice(
        venue=VenueId.BINANCE,
        pool_id="USD_M:USDT",
        usd_price=D(1),
        utc_ns=NOW,
        source="explicit-original-accounting-unit-convention",
    )
    with pytest.raises(ValidationError, match="CORE_POOL_EXACT_CURRENT_POOL_PRICES_REQUIRED"):
        captured(engines, prices=(quote,))


def test_original_reservation_book_must_match_the_actual_core_book() -> None:
    engines, _ = pair()
    inputs = captured(engines, ledger=ReservationLedger(book=RiskBook.BACKTEST))
    with pytest.raises(FinancialError, match="CORE_POOL_RESERVATION_BOOK_REFUSED"):
        core_pool_projection(engines, inputs, root=ROOT)


def test_a_newer_caller_cut_is_allowed_but_future_native_money_cannot_be_backdated() -> None:
    engine, clock = core(instrument("BTCUSDT"))
    engines = {engine.profile.key: engine}
    engine.observe(frame())
    old = captured(engines)
    clock.advance_ns(1)
    assert (
        core_pool_projection(engines, captured(engines, utc_ns=NOW + 1), root=ROOT)
        .pools[0]
        .wallet_terms.fraction()
        == 1000
    )
    engine.observe(frame(sequence=2, now=NOW + 1))
    with pytest.raises(FinancialError, match="CORE_POOL_HISTORY_OUTSIDE_INPUT_CUT"):
        core_pool_projection(engines, old, root=ROOT)


def test_original_kraken_linear_usd_settlement_is_not_rejected_as_a_currency_taxonomy() -> None:
    native = instrument("PF_XBTUSD", asset="USD", segment=ContractVenue.KRAKEN_PF)
    engine, _ = core(native, collateral="100")
    engines = {engine.profile.key: engine}
    inputs = captured(engines)
    result = core_pool_projection(engines, inputs, root=ROOT)
    (pool,) = result.pools
    assert result.book is RiskBook.SIMULATION
    assert pool.venue is VenueId.KRAKEN
    assert pool.asset == "USD"
    assert pool.pool_id == "KRAKEN_PF:USD"
    assert pool.usd_price == 1
    assert pool.wallet_terms.fraction() == 1000
    assert pool.wallet_terms.unit == "USD"
    assert inputs.prices[0].source == "explicit-original-accounting-unit-convention"


def test_original_dated_delivery_core_stays_outside_the_crypto_perpetual_facade() -> None:
    native = instrument("BTCUSDT_250926", family=ContractFamily.QUARTERLY_DELIVERY)
    engine, _ = core(native, collateral="100")
    engines = {engine.profile.key: engine}
    with pytest.raises(FinancialError, match="CORE_POOL_LINEAR_PERPETUAL_REQUIRED"):
        core_pool_projection(engines, captured(engines), root=ROOT)


def test_native_inverse_core_is_not_extended_by_the_neutral_facade() -> None:
    engine, _ = core(profile(inverse=True), collateral="100")
    key = engine.profile.key
    inputs = CorePoolInputs(
        utc_ns=NOW,
        source="synthetic-original-inverse-scope-control",
        genesis_utc_ns=NOW,
        policy_ref="synthetic-explicit-inverse-pool-policy",
        policy_sha256=POLICY,
        pools=(
            PaperPoolGenesis(
                venue=VenueId.BINANCE,
                segment=ContractVenue.COIN_M,
                asset="BTC",
                seed_id="synthetic-original-btc-seed",
                wallet=D(1),
                usd_price=D(60000),
            ),
        ),
        initial_wallets=((key, D(100000)),),
        prices=(
            PaperPoolPrice(
                venue=VenueId.BINANCE,
                pool_id="COIN_M:BTC",
                usd_price=D(60000),
                utc_ns=NOW,
                source="synthetic-explicit-btc-usd-price",
            ),
        ),
        max_price_age_ns=100,
        flows=(),
        reservation_ledger=ReservationLedger(book=RiskBook.SIMULATION),
    )
    with pytest.raises(FinancialError, match="CORE_POOL_LINEAR_PERPETUAL_REQUIRED"):
        core_pool_projection({key: engine}, inputs, root=ROOT)


def test_original_held_marks_contribute_literal_unrealized_pnl_once() -> None:
    engines, _ = pair()
    btc, eth = tuple(engines.values())
    btc.observe(frame())
    eth.observe(frame(mark="200", contract="200", bids=(("199", "100"),), asks=(("201", "100"),)))
    btc.accept(order(btc.profile))
    eth.accept(order(eth.profile, quantity="2"))
    (pool,) = core_pool_projection(engines, captured(engines), root=ROOT).pools
    # Entry101 at1/entry201 at2, original marks100/200: UPnL=-3, fees=.2515.
    assert pool.unrealized_pnl_terms.fraction() == -3
    assert pool.wallet_terms.fraction() == Fraction(1999497, 2000)
    assert pool.margin_terms.fraction() == Fraction(1993497, 2000)
