"""Small public synthetic construction data shared by E10 controls and OP3.

These factories create inputs only. Oracles use literal quantities/Fraction,
never VenueCore financial helpers. No unit test module is imported by OP3.
"""

from decimal import Decimal

from trader.adapters.sim.exchange import SimExchange
from trader.adapters.sim.scripts import Fault, FaultScript
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader_domain.clock import ManualClock
from trader_domain.contract_family import ContractFamily, ContractVenue, quantity_unit_of
from trader_domain.exchange_models import Side, TimeInForce
from trader_domain.exec_ids import BookLetter, ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.risk_inputs import synthetic_paper_table
from trader_domain.risk_intent import OrderKind, RiskBook
from trader_domain.venue_core import LiquidityLevel, MarketFrame, VenueCore
from trader_domain.venue_models import (
    AckSemantics,
    CapabilityStatus,
    ConditionalStore,
    MarginModeScope,
    OrderRequest,
    RespType,
    StpMode,
    VenueCapabilities,
    VenueScope,
)
from trader_domain.venue_profile import VenueProfile
from trader_domain.venues import InstrumentKey, VenueId

D = Decimal
NOW = 1_800_000_000_000_000_000


def profile(*, inverse: bool = False, latency_ns: int = 0, fee: str = "0.0005") -> VenueProfile:
    segment = ContractVenue.COIN_M if inverse else ContractVenue.USD_M
    key = InstrumentKey(segment, "BTCUSD_PERP" if inverse else "BTCUSDT")
    family = ContractFamily.COIN_M_PERPETUAL if inverse else ContractFamily.CRYPTO_PERPETUAL
    scope = VenueScope(book=RiskBook.SIMULATION, venue_id=VenueId.BINANCE, segment=segment)
    caps = VenueCapabilities(
        scope=scope,
        algo_query_by_id=True,
        algo_push=True,
        gtd=True,
        close_position_stop=CapabilityStatus.VERIFIED,
        algo_params_verified=True,
        preplaced_stop="UNPROVEN",
        dead_man=False,
        amend=True,
        margin_mode_scope=MarginModeScope.PER_SYMBOL,
        ack_semantics=AckSemantics.SYNC_STATE,
        attached_stop=False,
        conditional_store=ConditionalStore.SEPARATE_ALGO,
        qty_unit=quantity_unit_of(segment),
        price_band=True,
        post_only_tif=TimeInForce.GTX,
    )
    table = synthetic_paper_table(key, family)
    assert table is not None
    return VenueProfile(
        profile_id="E10-PUBLIC-SYNTHETIC-V1",
        key=key,
        family=family,
        qty_unit=quantity_unit_of(segment),
        contract_value=D(100) if inverse else D(1),
        margin_asset="BTC" if inverse else "USDT",
        commission_asset="BTC" if inverse else "USDT",
        quantity_step=D(1) if inverse else D("0.001"),
        minimum_quantity=D(1) if inverse else D("0.001"),
        maximum_quantity=D(1000),
        price_tick=D("0.01"),
        minimum_notional=D(0),
        percent_price_down=D("0.9"),
        percent_price_up=D("1.1"),
        market_take_bound=D("0.05"),
        trigger_protect=D("0.05"),
        maker_fee=D("0.0002"),
        taker_fee=D(fee),
        liquidation_fee=D("0.0125"),
        fee_source="P5-8-PUBLIC-SYNTHETIC",
        funding_source="EXPLICIT-SCRIPT",
        liquidation_model="SYNTHETIC_PAPER_ISOLATED",
        brackets=table,
        capabilities=caps,
        latency_ns=latency_ns,
    )


def order(
    p: VenueProfile,
    *,
    serial: int = 1,
    quantity: str = "1",
    side: Side = Side.BUY,
    price: str | None = None,
    tif: TimeInForce | None = None,
    reduce_only: bool = False,
) -> OrderRequest:
    dispatch = DispatchKey("ti_" + "0" * 25 + str(serial), DispatchPurpose.PRIMARY, 0, 0)
    identity = client_id(dispatch, ClientIdRole.ENT, BookLetter.SIMULATION, p.key.segment, 0)
    return OrderRequest(
        scope=p.capabilities.scope,
        key=p.key,
        dispatch_key=dispatch,
        envelope=None,
        client_id=identity,
        side=side,
        stp=StpMode.NONE,
        resp_type=RespType.RESULT,
        order_type=OrderKind.MARKET if price is None else OrderKind.LIMIT,
        quantity=D(quantity),
        price=None if price is None else D(price),
        tif=tif,
        good_till_date_ms=NOW // 1_000_000 + 1 if tif is TimeInForce.GTD else None,
        reduce_only=reduce_only,
    )


def frame(
    *,
    sequence: int = 1,
    now: int = NOW,
    mark: str = "100",
    bids: tuple[tuple[str, str], ...] = (("99", "100"),),
    asks: tuple[tuple[str, str], ...] = (("101", "100"),),
    contract: str = "100",
) -> MarketFrame:
    return MarketFrame(
        sequence,
        now,
        D(mark),
        D(contract),
        tuple(LiquidityLevel(D(price), D(quantity)) for price, quantity in bids),
        tuple(LiquidityLevel(D(price), D(quantity)) for price, quantity in asks),
    )


def core(
    p: VenueProfile | None = None, *, collateral: str = "10000"
) -> tuple[VenueCore, ManualClock]:
    clock = ManualClock(NOW)
    engine = VenueCore(
        profile() if p is None else p,
        clock,
        wallet=D("100000"),
        isolated_collateral=D(collateral),
        leverage=10,
    )
    return engine, clock


def simulation(
    *,
    faults: tuple[Fault, ...] = (),
    supplied_profile: VenueProfile | None = None,
    closed_client_id_reusable: bool = False,
) -> tuple[SimExchange, VenueProfile]:
    p = profile() if supplied_profile is None else supplied_profile
    settings = SimSettings(
        scope=p.capabilities.scope,
        profiles=(p,),
        capital=(
            SimCapital(key=p.key, wallet=D(100000), isolated_collateral=D(10000), leverage=10),
        ),
        dual_side_position=False,
        multi_assets_margin=False,
        closed_client_id_reusable=closed_client_id_reusable,
    )
    exchange = SimExchange(settings, ManualClock(NOW), FaultScript(faults))
    exchange.observe(p.key, frame())
    return exchange, p
