"""Book metrics and cap headroom (Phase 4 plan, task R7; RISK_PORTFOLIO RK-40, RK-L03..L08,
RK-S4b; P4 AMENDMENT 5 and rule MV-0 of the multi-venue plan).

What is pinned here: the equities (``E_size``, ``E_mark``, ``E_base``), the scope filter, the same-
underlying bucket over the five Binance BTC contracts and the other venues, the COIN-M collateral
delta (a 0.05 BTC wallet is 5,000 USD of delta; a short of 50 contracts brings it to 0), a missing
stop counted at its stress loss, the count rule with reservations and an ADD, a USDC-margined
candidate on a USDT-only account (``RISK.INSUFFICIENT_MARGIN``), the net cap and every other book
cap against a written-out oracle. Limits are the registry defaults (``support.make_limits``); the
prices are round inputs (``book_support``).
"""

import math
from decimal import Decimal
from fractions import Fraction
from typing import Any, Final

import pytest

from tests.unit.risk.book_support import (
    EQUITY,
    LIMITS,
    LONG,
    PRICE,
    PRICE_AGE_NS,
    SHORT,
    STRESS,
    book_inputs,
    coin_spec,
    held,
    isolated_stress,
    make_terms,
    priced,
)
from tests.unit.risk.input_support import (
    NOW_UTC_NS,
    input_fields,
    make_account,
    make_bybit_spec,
    make_coin_m_spec,
    make_mark,
    make_okx_spec,
    make_pool,
    make_reservation,
    make_working_entry,
)
from tests.unit.risk.support import TRADE_ID, make_limits
from trader_domain.contract_family import ContractFamily, ContractVenue, UnderlyingKind
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_book import (
    STABLE_USD_ASSETS,
    BookError,
    BookMetrics,
    CapHeadroom,
    Exposure,
    ExposureKind,
    RiskScope,
    ScopeKind,
    base_equity,
    book_exposures,
    book_metrics,
    candidate_unit,
    cap_candidate,
    cap_headroom,
    coin_prices,
    equity_for_sizing,
    equity_marked,
    pool_available_usd,
    position_count,
    sectors_of,
    tightest,
)
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_inputs import (
    AccountState,
    InstrumentRiskSpec,
    RiskInputs,
    WorkingEntryState,
)
from trader_domain.risk_intent import LiveStage, OrderKind, RiskBook
from trader_domain.venues import InstrumentKey, VenueId

TERMS: Final = make_terms()
BINANCE: Final = RiskScope.of_venue(VenueId.BINANCE)
AGGREGATE: Final = RiskScope.aggregate()
BTC_PRICE: Final = Decimal(100_000)
DELIVERY_MS: Final = 1_798_185_600_000
"""2026-12-25 08:00 UTC, the delivery of the December 2026 quarterlies."""
OTHER_TRADE: Final = "trd_01JB0000000000000000000000"
BTCUSDT: Final = coin_spec("BTC")
ETH: Final = coin_spec("ETH")
SOL: Final = coin_spec("SOL")
XRP: Final = coin_spec("XRP")
BTCUSDC: Final = coin_spec("BTC", symbol="BTCUSDC", quote_asset="USDC", margin_asset="USDC")
BTC_QUARTER: Final = coin_spec(
    "BTC",
    symbol="BTCUSDT_261225",
    family=ContractFamily.QUARTERLY_DELIVERY,
    delivery_ms=DELIVERY_MS,
)
BTC_PERP_COIN: Final = make_coin_m_spec(underlying_sub_types=None)
BTC_QUARTER_COIN: Final = make_coin_m_spec(
    symbol="BTCUSD_261225",
    family=ContractFamily.COIN_M_DELIVERY,
    delivery_ms=DELIVERY_MS,
    underlying_sub_types=None,
)
BYBIT_BTC: Final = make_bybit_spec()
OKX_BTC: Final = make_okx_spec()
BTC_SPECS: Final = (BTCUSDT, BTCUSDC, BTC_QUARTER, BTC_PERP_COIN, BTC_QUARTER_COIN)
BTC_PRICES: Final = {spec.key: BTC_PRICE for spec in (*BTC_SPECS, BYBIT_BTC, OKX_BTC)}


def error_code(raised: pytest.ExceptionInfo[BaseException]) -> RiskCode | None:
    value = raised.value
    return value.code if isinstance(value, BookError) else None


def coin_pool(wallet: str, *, margin: str | None = None, available: str | None = None) -> Any:
    """The BTC pool of the COIN-M segment holding ``wallet`` BTC."""
    return make_pool(
        venue=ContractVenue.COIN_M,
        asset="BTC",
        wallet_balance=Decimal(wallet),
        margin_balance=Decimal(margin or wallet),
        available_balance=Decimal(available or wallet),
    )


def coin_short(contracts: int, **overrides: Any) -> Any:
    """An ISOLATED short of ``contracts`` BTCUSD_PERP contracts entered at 100,000."""
    fields: dict[str, Any] = {
        "direction": SHORT,
        "quantity": Decimal(contracts),
        "entry_price": BTC_PRICE,
        "isolated_wallet": Decimal("0.01"),
        "stop_price": Decimal(105_000),
    }
    fields.update(overrides)
    return held(BTC_PERP_COIN, **fields)


def btc_inputs(*, accounts: tuple[AccountState, ...], specs: tuple[Any, ...] = BTC_SPECS) -> Any:
    return book_inputs(list(specs), accounts=accounts, prices=BTC_PRICES)


def metrics_of(inputs: RiskInputs, scope: RiskScope = BINANCE) -> BookMetrics:
    equity = equity_for_sizing(inputs, scope, TERMS)
    return book_metrics(scope=scope, equity=equity, exposures=book_exposures(inputs, TERMS))


def candidate(
    inputs: RiskInputs, spec: InstrumentRiskSpec, side: PositionDirection = LONG, **overrides: Any
) -> Any:
    fields: dict[str, Any] = {
        "side": side,
        "order_kind": OrderKind.LIMIT,
        "entry_price": PRICE,
        "unit_loss": Decimal(5),
        "margin_type": MarginType.ISOLATED,
        "leverage": 5,
    }
    fields.update(overrides)
    return cap_candidate(inputs, spec, TERMS, **fields)


def cap_of(rows: tuple[CapHeadroom, ...], key: str) -> CapHeadroom:
    (found,) = [row for row in rows if row.key.endswith(key)]
    return found


# ---------------------------------------------------------------------------------------------
# The scope
# ---------------------------------------------------------------------------------------------


def test_a_scope_is_one_venue_or_the_aggregate() -> None:
    assert BINANCE.kind is ScopeKind.VENUE
    assert BINANCE.venues == (VenueId.BINANCE,)
    assert BINANCE.covers(VenueId.BINANCE)
    assert not BINANCE.covers(VenueId.BYBIT)
    assert AGGREGATE.venues == tuple(VenueId)
    assert all(AGGREGATE.covers(venue) for venue in VenueId)
    with pytest.raises(ValueError, match="names one venue"):
        RiskScope(ScopeKind.VENUE, None)
    with pytest.raises(ValueError, match="names one venue"):
        RiskScope(ScopeKind.AGGREGATE, VenueId.OKX)


# ---------------------------------------------------------------------------------------------
# Equity
# ---------------------------------------------------------------------------------------------


def test_equity_for_sizing_takes_the_smaller_of_wallet_and_margin_per_pool() -> None:
    pools = (
        make_pool(wallet_balance=Decimal(10_000), margin_balance=Decimal(9_800)),
        make_pool(asset="USDC", wallet_balance=Decimal(500), margin_balance=Decimal(600)),
    )
    inputs = book_inputs([BTCUSDT], accounts=(make_account(pools=pools),))
    assert equity_for_sizing(inputs, BINANCE, TERMS) == Decimal(10_300)
    assert equity_marked(inputs, BINANCE, TERMS).value == Decimal(10_400)


def test_the_stable_usd_assets_count_one_to_one() -> None:
    assert frozenset({"USDT", "USDC", "USD1", "U"}) == STABLE_USD_ASSETS
    pools = tuple(make_pool(asset=asset) for asset in sorted(STABLE_USD_ASSETS))
    inputs = book_inputs([BTCUSDT], accounts=(make_account(pools=pools),))
    assert equity_for_sizing(inputs, BINANCE, TERMS) == 4 * EQUITY


def test_a_coin_pool_is_valued_at_the_index_of_its_coin() -> None:
    account = make_account(pools=(make_pool(), coin_pool("0.05")))
    inputs = btc_inputs(accounts=(account,))
    assert equity_for_sizing(inputs, BINANCE, TERMS) == Decimal(15_000)


def test_a_coin_pool_without_an_index_is_a_calc_failure() -> None:
    account = make_account(pools=(make_pool(), coin_pool("0.05")))
    inputs = book_inputs([ETH], accounts=(account,))
    with pytest.raises(BookError, match="no index") as raised:
        equity_for_sizing(inputs, BINANCE, TERMS)
    assert error_code(raised) is RiskCode.CALC_FAILURE


def test_a_coin_pool_with_a_stale_index_is_a_calc_failure() -> None:
    account = make_account(pools=(make_pool(), coin_pool("0.05")))
    stale = make_mark(
        mark_price=BTC_PRICE,
        index_price=BTC_PRICE,
        as_of_utc_ns=NOW_UTC_NS - PRICE_AGE_NS - 1,
    )
    fields = input_fields(
        accounts=(account,),
        instruments=(BTC_PERP_COIN,),
        brackets=(),
        markets=(priced(BTC_PERP_COIN, BTC_PRICE).model_copy(update={"mark": stale}),),
    )
    with pytest.raises(BookError, match="stale") as raised:
        equity_for_sizing(RiskInputs(**fields), BINANCE, TERMS)
    assert error_code(raised) is RiskCode.CALC_FAILURE


def test_the_freshest_index_prices_a_coin_and_a_tie_takes_the_lower() -> None:
    late = priced(BTCUSDT, BTC_PRICE)
    early = priced(BTC_PERP_COIN, Decimal(90_000))
    early = early.model_copy(
        update={"mark": early.mark and early.mark.model_copy(update={"as_of_utc_ns": 1})}
    )
    fields = input_fields(instruments=(BTCUSDT, BTC_PERP_COIN), brackets=(), markets=(late, early))
    assert coin_prices(RiskInputs(**fields))["BTC"].index_price == BTC_PRICE
    tie = (priced(BTCUSDT, BTC_PRICE), priced(BTC_PERP_COIN, Decimal(90_000)))
    fields = input_fields(instruments=(BTCUSDT, BTC_PERP_COIN), brackets=(), markets=tie)
    assert coin_prices(RiskInputs(**fields))["BTC"].index_price == Decimal(90_000)


@pytest.mark.parametrize(
    "update",
    [
        {"reconciled": False},
        {"as_of_utc_ns": NOW_UTC_NS - TERMS.max_account_age_ns - 1},
        {"as_of_utc_ns": NOW_UTC_NS + 1},
    ],
    ids=["unreconciled", "too-old", "from-the-future"],
)
def test_a_venue_scope_needs_its_account_fresh(update: dict[str, Any]) -> None:
    inputs = book_inputs([BTCUSDT], accounts=(make_account(**update),))
    with pytest.raises(BookError, match="missing or stale") as raised:
        equity_for_sizing(inputs, BINANCE, TERMS)
    assert error_code(raised) is RiskCode.CALC_FAILURE
    with pytest.raises(BookError, match="missing or stale"):
        equity_marked(inputs, BINANCE, TERMS)


def test_a_venue_scope_without_its_account_is_a_calc_failure() -> None:
    inputs = book_inputs([BTCUSDT])
    with pytest.raises(BookError, match="missing or stale"):
        equity_for_sizing(inputs, RiskScope.of_venue(VenueId.BYBIT), TERMS)


def bybit_account(**overrides: Any) -> AccountState:
    fields: dict[str, Any] = {
        "venue_id": VenueId.BYBIT,
        "pools": (
            make_pool(
                venue=ContractVenue.BYBIT_LINEAR,
                wallet_balance=Decimal(2_000),
                margin_balance=Decimal(2_000),
                available_balance=Decimal(2_000),
            ),
        ),
    }
    fields.update(overrides)
    return make_account(**fields)


def test_the_aggregate_sums_the_fresh_venues_and_a_stale_venue_counts_zero() -> None:
    fresh = book_inputs([BTCUSDT], accounts=(make_account(), bybit_account()))
    assert equity_for_sizing(fresh, AGGREGATE, TERMS) == Decimal(12_000)
    assert equity_marked(fresh, AGGREGATE, TERMS).estimated == ()
    stale = book_inputs([BTCUSDT], accounts=(make_account(), bybit_account(reconciled=False)))
    assert equity_for_sizing(stale, AGGREGATE, TERMS) == EQUITY
    marked = equity_marked(stale, AGGREGATE, TERMS)
    assert marked.value == Decimal(12_000)
    assert marked.estimated == (VenueId.BYBIT,)
    assert equity_for_sizing(stale, BINANCE, TERMS) == EQUITY


def test_e_mark_holds_the_unrealised_pnl_and_the_coin_collateral() -> None:
    account = make_account(pools=(make_pool(margin_balance=Decimal(9_000)), coin_pool("0.05")))
    inputs = btc_inputs(accounts=(account,))
    assert equity_marked(inputs, BINANCE, TERMS).value == Decimal(14_000)


def test_base_equity_caps_a_controlled_live_book_only() -> None:
    reference = Decimal(50_000)
    cap = Fraction(LIMITS.controlled_live_capital_fraction) * Fraction(reference)
    for book in (RiskBook.BACKTEST, RiskBook.SIMULATION, RiskBook.PAPER):
        assert (
            base_equity(EQUITY, book=book, stage=None, limits=LIMITS, reference_capital=None)
            == EQUITY
        )
    full = base_equity(
        EQUITY, book=RiskBook.LIVE, stage=LiveStage.FULL, limits=LIMITS, reference_capital=None
    )
    assert full == EQUITY
    controlled = base_equity(
        EQUITY,
        book=RiskBook.LIVE,
        stage=LiveStage.CONTROLLED,
        limits=LIMITS,
        reference_capital=reference,
    )
    assert Fraction(controlled) == min(Fraction(EQUITY), cap)
    small = base_equity(
        Decimal(1_000),
        book=RiskBook.LIVE,
        stage=LiveStage.CONTROLLED,
        limits=LIMITS,
        reference_capital=reference,
    )
    assert small == Decimal(1_000)
    with pytest.raises(BookError, match="stage"):
        base_equity(EQUITY, book=RiskBook.LIVE, stage=None, limits=LIMITS, reference_capital=None)
    with pytest.raises(BookError, match="reference"):
        base_equity(
            EQUITY,
            book=RiskBook.LIVE,
            stage=LiveStage.CONTROLLED,
            limits=LIMITS,
            reference_capital=None,
        )


# ---------------------------------------------------------------------------------------------
# The same-underlying bucket and the scope filter
# ---------------------------------------------------------------------------------------------


def five_btc_contracts() -> AccountState:
    """1,000 USD of each Binance BTC contract: long USDT perpetual, short USDT quarterly, long
    USDC perpetual, long and short COIN-M (10 contracts of 100 USD) on a 0.01 BTC coin pool."""
    small = Decimal("0.01")
    positions = (
        held(BTCUSDT, quantity=small, entry_price=BTC_PRICE, stop_price=None),
        held(BTC_QUARTER, quantity=small, entry_price=BTC_PRICE, stop_price=None, direction=SHORT),
        held(BTCUSDC, quantity=small, entry_price=BTC_PRICE, stop_price=None),
        held(
            BTC_PERP_COIN,
            quantity=Decimal(10),
            entry_price=BTC_PRICE,
            isolated_wallet=small,
            stop_price=None,
        ),
        coin_short(10, symbol=BTC_QUARTER_COIN.symbol, isolated_wallet=small, stop_price=None),
    )
    pools = (make_pool(), make_pool(asset="USDC"), coin_pool("0.01"))
    return make_account(pools=pools, positions=positions)


def test_the_five_binance_btc_contracts_are_one_underlying_bucket() -> None:
    metrics = metrics_of(btc_inputs(accounts=(five_btc_contracts(),)))
    assert set(metrics.underlyings) == {"BTC"}
    btc = metrics.underlyings["BTC"]
    # Every leg counts gross (amendment 2), the 1,000 USD collateral delta (0.01 + 0.01 - 0.01
    # BTC) as well: 5 x 1,000 + 1,000.
    assert btc.gross == Decimal(6_000)
    # The linear legs: +1,000 - 1,000 + 1,000; the COIN-M legs are in the collateral: +1,000.
    assert btc.delta == Decimal(2_000)
    assert metrics.net == Decimal(2_000)
    assert metrics.gross == Decimal(5_000)
    assert metrics.position_count == 5
    # E: the USDT pool, the USDC pool and 0.01 BTC at the 100,000 index.
    assert metrics.equity == Decimal(21_000)


def test_the_venues_join_the_bucket_in_the_aggregate_and_stay_apart_per_venue() -> None:
    bybit = bybit_account(
        positions=(held(BYBIT_BTC, quantity=Decimal("0.01"), entry_price=BTC_PRICE),)
    )
    okx = make_account(
        venue_id=VenueId.OKX,
        pools=(make_pool(venue=ContractVenue.OKX_SWAP),),
        positions=(held(OKX_BTC, quantity=Decimal(1), entry_price=BTC_PRICE),),
    )
    binance = make_account(
        positions=(held(BTCUSDT, quantity=Decimal("0.01"), entry_price=BTC_PRICE),)
    )
    inputs = btc_inputs(accounts=(binance, bybit, okx), specs=(BTCUSDT, BYBIT_BTC, OKX_BTC))
    exposures = book_exposures(inputs, TERMS)
    aggregate = book_metrics(scope=AGGREGATE, equity=Decimal(22_000), exposures=exposures)
    # One OKX contract is 0.01 BTC: 1,000 USD, as the 0.01 BTC on Binance and on Bybit.
    assert aggregate.underlyings["BTC"].gross == Decimal(3_000)
    assert aggregate.position_count == 3
    # the three venues that hold a position here; Kraken (task KR0 of .cache/kr-design/PLAN.md, a
    # member of VenueId with no account in these inputs) holds nothing and is in no bucket
    held_venues = (VenueId.BINANCE, VenueId.BYBIT, VenueId.OKX)
    assert set(VenueId) - set(held_venues) == {VenueId.KRAKEN}
    for venue in VenueId:
        alone = book_metrics(scope=RiskScope.of_venue(venue), equity=EQUITY, exposures=exposures)
        if venue in held_venues:
            assert alone.underlyings["BTC"].gross == Decimal(1_000)
            assert {row.venue for row in alone.exposures} == {venue}
        else:
            assert alone.underlyings == {}
            assert alone.exposures == ()
            assert alone.position_count == 0


# ---------------------------------------------------------------------------------------------
# COIN-M collateral
# ---------------------------------------------------------------------------------------------


def test_a_coin_wallet_is_long_exposure_in_net_underlying_cluster_and_stress() -> None:
    account = make_account(pools=(make_pool(), coin_pool("0.05")))
    metrics = metrics_of(btc_inputs(accounts=(account,)))
    (row,) = metrics.collateral_coins()
    assert row.kind is ExposureKind.COLLATERAL
    assert row.side is LONG
    assert row.symbol is None
    assert row.notional == row.delta == Decimal(5_000)
    assert Fraction(row.risk) == Fraction(5_000) * Fraction(STRESS)
    assert row.stress == row.risk
    assert metrics.net == Decimal(5_000)
    assert metrics.underlyings["BTC"].gross == Decimal(5_000)
    assert metrics.clusters == {"AVAX": row.risk}
    assert metrics.stress == row.risk
    assert metrics.cvar_exposures == {"BTC": Decimal(5_000)}
    # Not a position: no gross, no open risk, no count.
    assert metrics.gross == 0
    assert metrics.open_risk == 0
    assert metrics.position_count == 0


def test_a_short_of_fifty_contracts_brings_the_collateral_delta_to_zero() -> None:
    account = make_account(pools=(make_pool(), coin_pool("0.05")), positions=(coin_short(50),))
    metrics = metrics_of(btc_inputs(accounts=(account,)))
    assert metrics.collateral_coins() == ()
    assert metrics.net == 0
    assert metrics.cvar_exposures == {"BTC": Decimal(0)}
    # The short still counts its own notional and stop risk (no hedge credit).
    assert metrics.underlyings["BTC"].gross == Decimal(5_000)
    assert metrics.gross == Decimal(5_000)
    assert metrics.position_count == 1


def test_a_partial_short_leaves_the_rest_of_the_wallet_as_delta() -> None:
    account = make_account(pools=(make_pool(), coin_pool("0.05")), positions=(coin_short(20),))
    metrics = metrics_of(btc_inputs(accounts=(account,)))
    (row,) = metrics.collateral_coins()
    assert row.delta == Decimal(3_000)
    assert metrics.net == Decimal(3_000)


def test_an_over_short_coin_account_is_short_delta() -> None:
    account = make_account(pools=(make_pool(), coin_pool("0.05")), positions=(coin_short(80),))
    (row,) = metrics_of(btc_inputs(accounts=(account,))).collateral_coins()
    assert row.side is SHORT
    assert row.delta == Decimal(-3_000)


def test_a_coin_m_position_without_its_coin_pool_is_a_calc_failure() -> None:
    account = make_account(positions=(coin_short(50),))
    with pytest.raises(BookError, match="no coin pool") as raised:
        book_exposures(btc_inputs(accounts=(account,)), TERMS)
    assert error_code(raised) is RiskCode.CALC_FAILURE


def test_a_coin_m_candidate_adds_the_delta_it_would_add_to_the_collateral() -> None:
    account = make_account(pools=(make_pool(), coin_pool("0.05")))
    inputs = btc_inputs(accounts=(account,))
    unit = candidate_unit(
        inputs,
        BTC_PERP_COIN,
        TERMS,
        side=SHORT,
        entry_price=Decimal(125_000),
        unit_loss=Decimal(1),
        margin_type=MarginType.ISOLATED,
        leverage=2,
    )
    # One contract of 100 USD at 125,000 is 0.0008 BTC; at the 100,000 index, 80 USD.
    assert unit.notional == Decimal(-100)
    assert unit.delta == Decimal(-80)


# ---------------------------------------------------------------------------------------------
# Risk of a row
# ---------------------------------------------------------------------------------------------


def one_row(position: Any, *, taker: Decimal = Decimal(0), spec: Any = BTCUSDT) -> Exposure:
    pools = (make_pool(), coin_pool("0.01"))
    account = make_account(pools=pools, positions=(position,))
    inputs = book_inputs([spec], accounts=(account,), taker=taker, prices={spec.key: PRICE})
    rows = [row for row in book_exposures(inputs, TERMS) if row.kind is ExposureKind.POSITION]
    (row,) = rows
    return row


def test_a_position_with_its_stop_risks_the_distance_and_the_exit_fee() -> None:
    assert one_row(held(BTCUSDT)).risk == Decimal(25)
    taker = Decimal("0.0005")
    expected = 5 * (Fraction(100) - 95) + Fraction(taker) * 5 * 95
    assert Fraction(one_row(held(BTCUSDT), taker=taker).risk) == expected
    short = held(BTCUSDT, direction=SHORT, stop_price=Decimal(105))
    assert one_row(short).risk == Decimal(25)


@pytest.mark.parametrize(
    "stop", [None, Decimal(101), Decimal(100)], ids=["no-stop", "crossed", "at-the-mark"]
)
def test_a_position_without_a_stop_that_bounds_it_risks_its_stress_move(
    stop: Decimal | None,
) -> None:
    row = one_row(held(BTCUSDT, stop_price=stop))
    assert Fraction(row.risk) == Fraction(500) * Fraction(STRESS)
    assert row.risk > 0


def test_an_inverse_position_risks_its_coin_loss_in_usd() -> None:
    position = held(
        BTC_PERP_COIN,
        quantity=Decimal(10),
        isolated_wallet=Decimal("0.01"),
        stop_price=Decimal(95),
    )
    row = one_row(position, spec=BTC_PERP_COIN)
    # 10 contracts of 100 USD: 1,000 x (100 - 95) / 100 = 50 USD.
    assert row.risk == Decimal(50)
    assert row.notional == Decimal(1_000)
    assert row.delta == 0


def test_the_stress_and_margin_of_a_position_follow_its_margin_type() -> None:
    row = one_row(held(BTCUSDT))
    assert Fraction(row.stress) == isolated_stress(Fraction(500), 2)
    assert row.margin == Decimal(250)
    crossed = one_row(held(BTCUSDT, margin_type=MarginType.CROSSED, isolated_wallet=None))
    assert Fraction(crossed.stress) == Fraction(500) * Fraction(STRESS)
    assert crossed.margin == Decimal(250)


@pytest.mark.parametrize("missing", ["instrument", "fees", "mark"])
def test_a_row_without_its_filters_fees_or_mark_is_a_calc_failure(missing: str) -> None:
    account = make_account(positions=(held(BTCUSDT),))
    fields = input_fields(
        accounts=(account,),
        instruments=() if missing == "instrument" else (BTCUSDT,),
        brackets=(),
        fees=() if missing == "fees" else (book_inputs([BTCUSDT]).fees[0],),
        markets=() if missing == "mark" else (priced(BTCUSDT),),
    )
    with pytest.raises(BookError) as raised:
        book_exposures(RiskInputs(**fields), TERMS)
    assert error_code(raised) is RiskCode.CALC_FAILURE


def test_a_stale_mark_is_a_calc_failure() -> None:
    market = priced(BTCUSDT)
    assert market.mark is not None
    old = market.model_copy(
        update={
            "mark": market.mark.model_copy(update={"as_of_utc_ns": NOW_UTC_NS - PRICE_AGE_NS - 1})
        }
    )
    fields = input_fields(
        accounts=(make_account(positions=(held(BTCUSDT),)),),
        instruments=(BTCUSDT,),
        brackets=(),
        fees=book_inputs([BTCUSDT]).fees,
        markets=(old,),
    )
    with pytest.raises(BookError, match="stale"):
        book_exposures(RiskInputs(**fields), TERMS)


# ---------------------------------------------------------------------------------------------
# The count rule and reservations
# ---------------------------------------------------------------------------------------------


def counted_book(
    *, dispatched: bool = False, state: WorkingEntryState = WorkingEntryState.WORKING
) -> RiskInputs:
    """A BTC position, an ETH working entry, a SOL reservation and a reservation that adds to the
    BTC trade."""
    entry = make_working_entry(
        quantity=Decimal(5),
        price=PRICE,
        stop_price=Decimal(95),
        trade_ref=OTHER_TRADE,
        state=state,
    )
    account = make_account(positions=(held(BTCUSDT, trade_ref=TRADE_ID),), working_entries=(entry,))
    reservations = (
        make_reservation(
            reservation_id="rsv-sol",
            symbol="SOLUSDT",
            trade_ref=None,
            quantity=Decimal(5),
            entry_price=PRICE,
            stop_price=Decimal(95),
            margin=Decimal(100),
        ),
        make_reservation(
            reservation_id="rsv-add",
            symbol="BTCUSDT",
            trade_ref=TRADE_ID,
            quantity=Decimal(5),
            entry_price=PRICE,
            stop_price=Decimal(95),
            margin=Decimal(100),
        ),
        make_reservation(
            reservation_id="rsv-eth",
            symbol="ETHUSDT",
            trade_ref=OTHER_TRADE,
            quantity=Decimal(5),
            entry_price=PRICE,
            stop_price=Decimal(95),
            margin=Decimal(100),
            dispatched=dispatched,
        ),
    )
    return book_inputs([BTCUSDT, ETH, SOL, XRP], accounts=(account,), reservations=reservations)


@pytest.mark.parametrize("state", list(WorkingEntryState))
def test_the_count_rule_counts_positions_entries_and_reservations_once_per_symbol(
    state: WorkingEntryState,
) -> None:
    metrics = metrics_of(counted_book(state=state))
    assert metrics.position_count == 3
    assert position_count(metrics.exposures) == 3
    assert metrics.counted == {
        InstrumentKey(ContractVenue.USD_M, symbol) for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT")
    }


def test_reservations_count_against_every_cap_like_positions() -> None:
    metrics = metrics_of(counted_book())
    # Position, entry and three reservations: 5 rows of 25 USD each.
    assert metrics.open_risk == Decimal(125)
    assert metrics.gross == Decimal(2_500)
    assert metrics.instruments[InstrumentKey(ContractVenue.USD_M, "BTCUSDT")].notional == Decimal(
        1_000
    )
    # Margin: the position's 250, the entry's 500 (leverage 1, not known), 3 x 100 reserved.
    assert metrics.margin == Decimal(1_050)


def test_a_dispatched_reservation_and_its_working_order_count_once() -> None:
    metrics = metrics_of(counted_book(dispatched=True))
    assert metrics.open_risk == Decimal(100)
    kinds = [row.kind for row in metrics.exposures if row.symbol == "ETHUSDT"]
    assert kinds == [ExposureKind.RESERVATION]


def test_the_count_cap_allows_an_add_and_refuses_a_seventh_symbol() -> None:
    coins = ("BTC", "ETH", "SOL", "AVAX", "XRP")
    specs = [coin_spec(coin) for coin in coins]
    gold = coin_spec("XAU")
    reservation = make_reservation(
        reservation_id="rsv-xau",
        symbol="XAUUSDT",
        trade_ref=None,
        quantity=Decimal(5),
        entry_price=PRICE,
        stop_price=Decimal(95),
        margin=Decimal(100),
    )
    inputs = book_inputs(
        [*specs, gold, coin_spec("DOGE")],
        positions=[held(spec, stop_price=Decimal("99.9")) for spec in specs],
        reservations=(reservation,),
    )
    terms = make_terms(
        stress_moves={(c, s): STRESS for c in (*coins, "XAU", "DOGE") for s in (LONG, SHORT)},
        clusters=(("AVAX", "BTC", "DOGE", "ETH", "SOL", "XRP"), ("XAU",)),
    )
    equity = equity_for_sizing(inputs, BINANCE, terms)
    metrics = book_metrics(scope=BINANCE, equity=equity, exposures=book_exposures(inputs, terms))
    # The scenario pins a cap of six (five positions and one reservation fill it); the registry
    # default is ten (RISK-LIMITS-USER-20261127), so the cap is an explicit override here.
    limits = make_limits({"risk.limits.max_open_positions": 6})
    assert metrics.position_count == limits.max_open_positions == 6
    for spec, expected in ((specs[0], None), (gold, None), (coin_spec("DOGE"), Decimal(0))):
        rows = cap_headroom(
            metrics,
            cap_candidate(
                inputs,
                spec,
                terms,
                side=LONG,
                order_kind=OrderKind.LIMIT,
                entry_price=PRICE,
                unit_loss=Decimal("0.1"),
                margin_type=MarginType.ISOLATED,
                leverage=5,
            ),
            limits,
            base_equity=equity,
        )
        count = cap_of(rows, "max_open_positions")
        assert count.code is RiskCode.LIMIT_OPEN_POSITIONS
        assert count.max_quantity == expected


# ---------------------------------------------------------------------------------------------
# Margin pools
# ---------------------------------------------------------------------------------------------


def test_a_usdc_candidate_on_a_usdt_only_account_has_insufficient_margin() -> None:
    inputs = book_inputs([BTCUSDT, BTCUSDC])
    assert pool_available_usd(inputs, BTCUSDC, TERMS) is None
    metrics = metrics_of(inputs)
    rows = cap_headroom(metrics, candidate(inputs, BTCUSDC), LIMITS, base_equity=metrics.equity)
    pool = cap_of(rows, "available_balance")
    assert pool.code is RiskCode.INSUFFICIENT_MARGIN
    assert pool.max_quantity == 0
    binding = tightest(rows)
    assert binding is not None
    assert binding.code is RiskCode.INSUFFICIENT_MARGIN


def test_a_usdc_pool_margins_a_usdc_candidate_with_its_entry_fee() -> None:
    pools = (make_pool(), make_pool(asset="USDC", available_balance=Decimal(1_000)))
    inputs = book_inputs(
        [BTCUSDT, BTCUSDC], accounts=(make_account(pools=pools),), taker=Decimal("0.0005")
    )
    assert pool_available_usd(inputs, BTCUSDC, TERMS) == Decimal(1_000)
    metrics = metrics_of(inputs)
    rows = cap_headroom(metrics, candidate(inputs, BTCUSDC), LIMITS, base_equity=metrics.equity)
    pool = cap_of(rows, "available_balance")
    # One unit at leverage 1 (the leverage is chosen after the caps): the cost to open 100 (a LIMIT
    # long assumes its order price, no open loss) plus 0.0005 x 100 fee = 100.05 USD;
    # 1,000 / 100.05 = 9.995...
    assert pool.unit_use == Decimal("100.05")
    assert pool.max_quantity == Decimal("9.995")


def test_the_pool_of_a_stale_account_is_a_calc_failure() -> None:
    inputs = book_inputs([BTCUSDT], accounts=(make_account(reconciled=False),))
    with pytest.raises(BookError, match="missing or stale"):
        pool_available_usd(inputs, BTCUSDT, TERMS)


# ---------------------------------------------------------------------------------------------
# Net, gross and the other caps
# ---------------------------------------------------------------------------------------------


def long_and_short() -> RiskInputs:
    positions = (
        held(BTCUSDT, quantity=Decimal(10)),
        held(ETH, quantity=Decimal(4), direction=SHORT, stop_price=Decimal(105)),
    )
    return book_inputs([BTCUSDT, ETH, SOL], positions=positions)


def test_net_is_signed_and_gross_is_absolute() -> None:
    metrics = metrics_of(long_and_short())
    assert metrics.gross == Decimal(1_400)
    assert metrics.net == Decimal(600)
    assert metrics.long_side == Decimal(1_000)
    assert metrics.short_side == Decimal(400)
    assert metrics.fraction(metrics.net) == Decimal("0.06")


def test_the_net_cap_gives_more_room_against_the_net_than_with_it() -> None:
    inputs = long_and_short()
    metrics = metrics_of(inputs)
    limit = Fraction(LIMITS.max_net_exposure_fraction) * Fraction(EQUITY)
    for side, room in ((LONG, limit - 600), (SHORT, limit + 600)):
        rows = cap_headroom(metrics, candidate(inputs, SOL, side), LIMITS, base_equity=EQUITY)
        net = cap_of(rows, "max_net_exposure_fraction")
        assert net.code is RiskCode.LIMIT_ACCOUNT_EXPOSURE
        assert Fraction(net.max_quantity or 0) == room / 100
        assert net.used == Decimal(600)


def test_every_book_cap_against_its_oracle() -> None:
    inputs = long_and_short()
    metrics = metrics_of(inputs)
    rows = cap_headroom(metrics, candidate(inputs, BTCUSDT), LIMITS, base_equity=EQUITY)
    e = Fraction(EQUITY)
    unit_stress = isolated_stress(Fraction(100), 5)
    stress_used = isolated_stress(Fraction(1_000), 2) + isolated_stress(Fraction(400), 2)
    expected = {
        # The whole trade of an ADD on BTCUSDT: 1,000 USD held.
        "max_position_notional_fraction": (
            Fraction(LIMITS.max_position_notional_fraction) * e - 1_000
        )
        / 100,
        "max_underlying_notional_fraction": (
            Fraction(LIMITS.max_underlying_notional_fraction) * e - 1_000
        )
        / 100,
        "crypto_perpetual.max_risk_fraction": (
            Fraction(LIMITS.family_limits(ContractFamily.CRYPTO_PERPETUAL).max_risk_fraction) * e
            - 70
        )
        / 5,
        "max_gross_exposure_fraction": (Fraction(LIMITS.max_gross_exposure_fraction) * e - 1_400)
        / 100,
        "max_net_exposure_fraction": (Fraction(LIMITS.max_net_exposure_fraction) * e - 600) / 100,
        "max_open_risk_fraction": (Fraction(LIMITS.max_open_risk_fraction) * e - 70) / 5,
        "max_cluster_risk_fraction": (Fraction(LIMITS.max_cluster_risk_fraction) * e - 70) / 5,
        "max_position_stress_fraction": (
            Fraction(LIMITS.max_position_stress_fraction) * e - isolated_stress(Fraction(1_000), 2)
        )
        / unit_stress,
        # The total stress cap takes one unit at its leverage-free bound |N| x s.
        "max_stress_loss_fraction": (Fraction(LIMITS.max_stress_loss_fraction) * e - stress_used)
        / (100 * Fraction(STRESS)),
        # Each position posts 250 USD (its isolated wallet).
        "max_margin_fraction": (Fraction(LIMITS.max_margin_fraction) * e - 500) / 20,
        # The pool takes one unit's cost to open at leverage 1.
        "available_balance": Fraction(EQUITY) / 100,
    }
    assert len(rows) == len(expected) + 1
    for key, room in expected.items():
        row = cap_of(rows, key)
        step = Fraction(BTCUSDT.step)
        assert Fraction(row.max_quantity or 0) == max(room // step, 0) * step, key
    assert cap_of(rows, "max_open_positions").max_quantity is None
    assert [row.code for row in rows] == [
        RiskCode.LIMIT_POSITION_NOTIONAL,
        RiskCode.LIMIT_UNDERLYING,
        RiskCode.LIMIT_FAMILY,
        RiskCode.LIMIT_ACCOUNT_EXPOSURE,
        RiskCode.LIMIT_ACCOUNT_EXPOSURE,
        RiskCode.LIMIT_OPEN_RISK,
        RiskCode.LIMIT_CORRELATION,
        RiskCode.LIMIT_STRESS_LOSS,
        RiskCode.LIMIT_STRESS_LOSS,
        RiskCode.LIMIT_MARGIN_BUDGET,
        RiskCode.INSUFFICIENT_MARGIN,
        RiskCode.LIMIT_OPEN_POSITIONS,
    ]


def test_the_position_notional_cap_is_on_the_base_equity() -> None:
    inputs = long_and_short()
    metrics = metrics_of(inputs)
    rows = cap_headroom(metrics, candidate(inputs, BTCUSDT), LIMITS, base_equity=Decimal(5_000))
    room = Fraction(LIMITS.max_position_notional_fraction) * 5_000 - 1_000
    assert Fraction(cap_of(rows, "max_position_notional_fraction").max_quantity or 0) == room / 100


def test_a_crossed_candidate_has_its_full_stress_move() -> None:
    inputs = long_and_short()
    unit = candidate_unit(
        inputs,
        SOL,
        TERMS,
        side=LONG,
        entry_price=PRICE,
        unit_loss=Decimal(5),
        margin_type=MarginType.CROSSED,
        leverage=5,
    )
    assert Fraction(unit.stress) == Fraction(100) * Fraction(STRESS)
    assert unit.margin == Decimal(20)
    with pytest.raises(BookError, match="ISOLATED or CROSSED"):
        candidate_unit(
            inputs,
            SOL,
            TERMS,
            side=LONG,
            entry_price=PRICE,
            unit_loss=Decimal(5),
            margin_type=MarginType.UNKNOWN,
            leverage=5,
        )
    with pytest.raises(BookError, match="leverage"):
        candidate_unit(
            inputs,
            SOL,
            TERMS,
            side=LONG,
            entry_price=PRICE,
            unit_loss=Decimal(5),
            margin_type=MarginType.CROSSED,
            leverage=0,
        )


def test_a_market_order_uses_the_market_lot_step() -> None:
    spec = coin_spec("SOL", market_step=Decimal("0.01"))
    inputs = book_inputs([spec])
    assert candidate(inputs, spec, order_kind=OrderKind.MARKET).step == Decimal("0.01")
    assert candidate(inputs, spec).step == spec.step


def test_a_candidate_outside_the_scope_or_of_an_unknown_family_is_refused() -> None:
    inputs = long_and_short()
    metrics = metrics_of(inputs)
    bybit = book_inputs(
        [BYBIT_BTC], accounts=(make_account(), bybit_account()), prices={BYBIT_BTC.key: PRICE}
    )
    with pytest.raises(BookError, match="outside the scope"):
        cap_headroom(metrics, candidate(bybit, BYBIT_BTC), LIMITS, base_equity=EQUITY)
    unknown = coin_spec("SOL", family=ContractFamily.UNKNOWN)
    with pytest.raises(BookError, match="known family"):
        cap_headroom(
            metrics, candidate(book_inputs([unknown]), unknown), LIMITS, base_equity=EQUITY
        )
    with pytest.raises(BookError, match="base equity"):
        cap_headroom(metrics, candidate(inputs, SOL), LIMITS, base_equity=Decimal(0))


# ---------------------------------------------------------------------------------------------
# The metrics themselves
# ---------------------------------------------------------------------------------------------


def test_the_metrics_do_not_depend_on_the_order_of_the_inputs() -> None:
    inputs = counted_book()
    shuffled_account = inputs.accounts[0].model_copy(
        update={"positions": tuple(reversed(inputs.accounts[0].positions))}
    )
    reservations = [*inputs.reservations[1:], inputs.reservations[0]]
    other = inputs.model_copy(
        update={
            "accounts": (shuffled_account,),
            "reservations": tuple(reservations),
            "markets": tuple(reversed(inputs.markets)),
        }
    )
    assert metrics_of(other) == metrics_of(inputs)
    assert book_exposures(other, TERMS) == book_exposures(inputs, TERMS)


def test_book_metrics_need_a_positive_equity_and_refuse_a_candidate_row() -> None:
    inputs = long_and_short()
    rows = book_exposures(inputs, TERMS)
    with pytest.raises(BookError, match="equity"):
        book_metrics(scope=BINANCE, equity=Decimal(0), exposures=rows)
    unit = candidate(inputs, SOL).unit
    with pytest.raises(BookError, match="candidate"):
        book_metrics(scope=BINANCE, equity=EQUITY, exposures=(*rows, unit))


def test_a_row_is_refused_when_its_parts_disagree() -> None:
    row = book_exposures(long_and_short(), TERMS)[0]
    fields = {name: getattr(row, name) for name in row.__dataclass_fields__}
    for update, message in (
        ({"notional": row.notional.copy_negate()}, "sign of the side"),
        ({"risk": Decimal(-1)}, "must not be negative"),
        ({"kind": ExposureKind.COLLATERAL}, "only a COLLATERAL row"),
        ({"segment": ContractVenue.BYBIT_LINEAR}, "belongs to its venue"),
        ({"underlying": "btc"}, "coin keys"),
    ):
        with pytest.raises(BookError, match=message):
            Exposure(**{**fields, **update})


def test_the_terms_refuse_a_negative_move_and_a_coin_in_two_clusters() -> None:
    with pytest.raises(BookError, match="must not be negative"):
        make_terms(stress_moves={("BTC", LONG): Decimal(-1)})
    with pytest.raises(BookError, match="one cluster"):
        make_terms(clusters=(("BTC", "ETH"), ("BTC",)))


def test_sectors_come_from_the_sub_types_and_for_tradfi_from_the_underlying_type() -> None:
    assert sectors_of(coin_spec("BTC", underlying_sub_types=("PoW", "Crypto"))) == ("PoW",)
    assert sectors_of(coin_spec("BTC", underlying_sub_types=("Crypto",))) == ()
    assert sectors_of(coin_spec("BTC", underlying_sub_types=None)) == ()
    tradfi = coin_spec(
        "XAU",
        family=ContractFamily.TRADIFI_PERPETUAL,
        underlying_type=UnderlyingKind.COMMODITY,
        underlying_sub_types=("Metal",),
    )
    assert sectors_of(tradfi) == ("COMMODITY",)


def test_a_fraction_is_rounded_up() -> None:
    metrics = metrics_of(long_and_short())
    assert metrics.fraction(Decimal(1) / Decimal(3)) == Decimal("0.000033333334")


# ---------------------------------------------------------------------------------------------
# Review A-mutation and A-math of 2026-10-18: roundings, matched rows, fees, leverage-free caps
# ---------------------------------------------------------------------------------------------

OFF_GRID_MARK: Final = Decimal("30000.033333")
"""A mark whose notional of 0.333 units has nine decimals (off the 1E-8 grid)."""


def ceil8(value: Fraction) -> Fraction:
    return Fraction(math.ceil(value * 10**8), 10**8)


def floor8(value: Fraction) -> Fraction:
    return Fraction(math.floor(value * 10**8), 10**8)


def row_at(position: Any, *, price: Decimal, taker: Decimal = Decimal(0)) -> Exposure:
    inputs = book_inputs(
        [BTCUSDT],
        accounts=(make_account(positions=(position,)),),
        taker=taker,
        prices={BTCUSDT.key: price},
    )
    (row,) = book_exposures(inputs, TERMS)
    return row


def test_amounts_round_away_from_zero_and_a_short_notional_toward_minus_infinity() -> None:
    taker = Fraction("0.00037")
    quantity, mark = Fraction("0.333"), Fraction(OFF_GRID_MARK)
    size = quantity * mark
    assert (size * 10**8).denominator != 1  # off the grid
    for side, stop in ((LONG, Decimal("29999.99")), (SHORT, Decimal("30000.1"))):
        sign = 1 if side is LONG else -1
        row = row_at(
            held(
                BTCUSDT,
                direction=side,
                quantity=Decimal("0.333"),
                stop_price=stop,
                margin_type=MarginType.CROSSED,
                isolated_wallet=None,
                leverage=7,
            ),
            price=OFF_GRID_MARK,
            taker=Decimal("0.00037"),
        )
        level = Fraction(stop)
        risk = quantity * sign * (mark - level) + taker * quantity * level
        assert (risk * 10**8).denominator != 1
        assert Fraction(row.risk) == ceil8(risk)
        assert Fraction(row.stress) == ceil8(ceil8(size) * Fraction(STRESS) + ceil8(taker * size))
        assert Fraction(row.margin) == ceil8(size / 7)
        # a signed amount rounds away from zero: a short's notional toward minus infinity
        assert Fraction(row.notional) == sign * ceil8(size)
        assert Fraction(row.delta) == sign * ceil8(size)


def test_an_equity_and_an_available_balance_round_down() -> None:
    price = Decimal("30000.01")
    pool = coin_pool("0.12345678")
    inputs = book_inputs(
        [BTC_PERP_COIN], accounts=(make_account(pools=(pool,)),), prices={BTC_PERP_COIN.key: price}
    )
    value = Fraction("0.12345678") * Fraction(price)
    assert (value * 10**8).denominator != 1
    assert Fraction(equity_for_sizing(inputs, BINANCE, TERMS)) == floor8(value)
    assert Fraction(equity_marked(inputs, BINANCE, TERMS).value) == floor8(value)
    assert Fraction(pool_available_usd(inputs, BTC_PERP_COIN, TERMS) or 0) == floor8(value)


def test_a_taker_rebate_never_lowers_risk_or_stress() -> None:
    rebate = one_row(held(BTCUSDT), taker=Decimal("-0.0001"))
    plain = one_row(held(BTCUSDT))
    assert (rebate.risk, rebate.stress) == (plain.risk, plain.stress)
    crossed = held(BTCUSDT, margin_type=MarginType.CROSSED, isolated_wallet=None)
    assert one_row(crossed, taker=Decimal("-0.0001")).stress == one_row(crossed).stress
    inputs = book_inputs([SOL], taker=Decimal("-0.0001"))
    unit = candidate(inputs, SOL, margin_type=MarginType.CROSSED)
    plain_unit = candidate(book_inputs([SOL]), SOL, margin_type=MarginType.CROSSED)
    assert unit.unit.stress == plain_unit.unit.stress
    assert unit.unit_stress_bound == Decimal(100) * STRESS


@pytest.mark.parametrize(("entry_qty", "reserved_qty"), [(2, 1), (1, 2)])
def test_a_matched_entry_and_reservation_count_the_larger_quantity(
    entry_qty: int, reserved_qty: int
) -> None:
    entry = make_working_entry(
        quantity=Decimal(entry_qty), price=PRICE, stop_price=Decimal(95), trade_ref=OTHER_TRADE
    )
    reservation = make_reservation(
        reservation_id="rsv-eth",
        symbol="ETHUSDT",
        trade_ref=OTHER_TRADE,
        quantity=Decimal(reserved_qty),
        entry_price=PRICE,
        stop_price=Decimal(95),
        margin=Decimal(100),
        dispatched=True,
    )
    inputs = book_inputs(
        [ETH], accounts=(make_account(working_entries=(entry,)),), reservations=(reservation,)
    )
    metrics = metrics_of(inputs)
    assert metrics.gross == Decimal(200)
    assert metrics.open_risk == Decimal(10)
    assert len([row for row in metrics.exposures if row.symbol == "ETHUSDT"]) == 1


def test_a_crossed_candidate_pays_its_exit_fee_in_the_stress_loss() -> None:
    taker = Decimal("0.0005")
    inputs = book_inputs([SOL], taker=taker)
    for margin_type in (MarginType.CROSSED, MarginType.ISOLATED):
        unit = candidate_unit(
            inputs,
            SOL,
            TERMS,
            side=LONG,
            entry_price=PRICE,
            unit_loss=Decimal(5),
            margin_type=margin_type,
            leverage=5,
        )
        share = Fraction(STRESS) if margin_type is MarginType.CROSSED else Fraction(1, 5)
        expected = 100 * min(Fraction(STRESS), share) + Fraction(taker) * 100
        assert Fraction(unit.stress) == ceil8(expected)


def test_the_net_cap_mirrors_against_a_short_net() -> None:
    positions = (
        held(BTCUSDT, quantity=Decimal(4)),
        held(ETH, quantity=Decimal(10), direction=SHORT, stop_price=Decimal(105)),
    )
    inputs = book_inputs([BTCUSDT, ETH, SOL], positions=positions)
    metrics = metrics_of(inputs)
    assert metrics.net == Decimal(-600)
    limit = Fraction(LIMITS.max_net_exposure_fraction) * Fraction(EQUITY)
    for side, room in ((LONG, limit + 600), (SHORT, limit - 600)):
        rows = cap_headroom(metrics, candidate(inputs, SOL, side), LIMITS, base_equity=EQUITY)
        net = cap_of(rows, "max_net_exposure_fraction")
        assert Fraction(net.max_quantity or 0) == room / 100


def test_the_first_cap_in_order_binds_on_a_tie() -> None:
    first = CapHeadroom(
        RiskCode.LIMIT_POSITION_NOTIONAL, "a", Decimal(0), Decimal(1), Decimal(1), Decimal(5)
    )
    second = CapHeadroom(
        RiskCode.LIMIT_STRESS_LOSS, "b", Decimal(0), Decimal(1), Decimal(1), Decimal(5)
    )
    looser = CapHeadroom(
        RiskCode.LIMIT_OPEN_RISK, "c", Decimal(0), Decimal(1), Decimal(1), Decimal(6)
    )
    assert tightest([looser, first, second]) is first
    assert tightest([looser, second, first]) is second


def test_an_account_exactly_at_its_age_limit_is_fresh() -> None:
    account = make_account(as_of_utc_ns=NOW_UTC_NS - TERMS.max_account_age_ns)
    inputs = book_inputs([BTCUSDT], accounts=(account,))
    assert equity_for_sizing(inputs, BINANCE, TERMS) == EQUITY


def test_the_total_stress_and_pool_rows_do_not_depend_on_the_candidate_leverage() -> None:
    inputs = long_and_short()
    metrics = metrics_of(inputs)
    by_leverage = {
        lever: cap_headroom(
            metrics, candidate(inputs, SOL, leverage=lever), LIMITS, base_equity=EQUITY
        )
        for lever in (1, 5, 20)
    }
    for key, unit_use in (
        ("max_stress_loss_fraction", Decimal(100) * STRESS),
        ("available_balance", Decimal(100)),
    ):
        rows = [cap_of(by_leverage[lever], key) for lever in (1, 5, 20)]
        assert {row.unit_use for row in rows} == {unit_use}
        assert len({row.max_quantity for row in rows}) == 1
    # the position stress and the margin budget stay at the candidate's leverage: task R6's
    # choose_leverage judges both again at the leverage it picks
    keys = ("max_position_stress_fraction", "max_margin_fraction")
    for key in keys:
        assert len({cap_of(by_leverage[lever], key).unit_use for lever in (1, 20)}) == 2


def test_the_total_stress_cap_holds_whatever_leverage_is_chosen_after_it() -> None:
    # review A-math F6, repro A: four positions of stress 1,020 against a cap of 0.12 x 10,000
    specs = [coin_spec(coin) for coin in ("ETH", "SOL", "XRP", "AVAX", "BTC")]
    positions = [
        held(specs[0], quantity=Decimal(10), stop_price=Decimal(99), isolated_wallet=Decimal(500)),
        held(specs[1], quantity=Decimal(10), stop_price=Decimal(99), isolated_wallet=Decimal(500)),
        held(specs[2], quantity=Decimal(10), stop_price=Decimal(99), isolated_wallet=Decimal(500)),
        held(specs[3], quantity=Decimal(4), stop_price=Decimal(99), isolated_wallet=Decimal(200)),
    ]
    inputs = book_inputs(specs, positions=positions)
    metrics = metrics_of(inputs)
    rows = cap_headroom(metrics, candidate(inputs, specs[4]), LIMITS, base_equity=EQUITY)
    allowed = Fraction(cap_of(rows, "max_stress_loss_fraction").max_quantity or 0)
    cap = Fraction(LIMITS.max_stress_loss_fraction) * Fraction(EQUITY)
    unit = 100 * Fraction(STRESS)
    # at leverage 1 (the lowest D-04 can choose) the isolated loss is the whole |N| x s
    assert Fraction(metrics.stress) + allowed * unit <= cap
    assert Fraction(metrics.stress) + (allowed + Fraction(BTCUSDT.step)) * unit > cap


def test_the_pool_row_holds_whatever_leverage_is_chosen_after_it() -> None:
    # review A-math F6, repro B: a pool of 1,000 USD sized at leverage 5 allowed 49.875 units,
    # whose margin at leverage 1 would be 4,987.5
    pools = (make_pool(available_balance=Decimal(1_000)),)
    inputs = book_inputs([BTCUSDT], accounts=(make_account(pools=pools),), taker=Decimal("0.0005"))
    metrics = metrics_of(inputs)
    rows = cap_headroom(metrics, candidate(inputs, BTCUSDT), LIMITS, base_equity=metrics.equity)
    allowed = Fraction(cap_of(rows, "available_balance").max_quantity or 0)
    assert allowed * (100 + Fraction("0.05")) <= 1_000


def test_the_pool_cost_is_the_cost_to_open_at_the_assumed_price() -> None:
    taker = Fraction("0.0005")
    inputs = book_inputs([SOL], taker=Decimal("0.0005"))
    assumed = Fraction("100.15")  # last x 1.0015
    # MARKET: the margin at the assumed price, the open loss 100.15 - mark 100 and the fee
    market = candidate(inputs, SOL, order_kind=OrderKind.MARKET)
    assert Fraction(market.unit_pool_cost) == assumed + (assumed - 100) + taker * assumed
    # a LIMIT short at 99: assumed max(100.15, mark 100, 99) = 100.15, open loss 100 - 99 = 1
    short = candidate(inputs, SOL, SHORT, entry_price=Decimal(99))
    assert Fraction(short.unit_pool_cost) == assumed + 1 + taker * assumed
    # COIN-M: 100 USD / 100,000 = 0.001 BTC at leverage 1, valued at the index
    coin_inputs = btc_inputs(accounts=(make_account(pools=(make_pool(), coin_pool("0.05"))),))
    coin = candidate(coin_inputs, BTC_PERP_COIN, entry_price=BTC_PRICE)
    assert coin.unit_pool_cost == Decimal(100)
    # a venue row without a cost row: the notional at the entry price
    bybit = btc_inputs(accounts=(bybit_account(),), specs=(BYBIT_BTC,))
    assert candidate(bybit, BYBIT_BTC, entry_price=BTC_PRICE).unit_pool_cost == BTC_PRICE


def test_a_binance_candidate_without_a_fresh_last_price_is_a_calc_failure() -> None:
    market = priced(SOL)
    for update in (
        {"last_price": None, "last_price_as_of_utc_ns": None},
        {"last_price_as_of_utc_ns": NOW_UTC_NS - PRICE_AGE_NS - 1},
    ):
        fields = input_fields(
            instruments=(SOL,),
            brackets=(),
            fees=book_inputs([SOL]).fees,
            markets=(market.model_copy(update=update),),
        )
        with pytest.raises(BookError, match="last price") as raised:
            candidate(RiskInputs(**fields), SOL)
        assert error_code(raised) is RiskCode.CALC_FAILURE
