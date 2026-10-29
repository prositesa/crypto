"""Scratch probes (never committed): each passes on PR20 head and should fail on one survivor."""

import asyncio
from decimal import Decimal

import pytest
from pydantic import ValidationError

from tests.unit.sim import NOW, core, frame, order, profile, simulation
from trader.adapters.sim.scripts import FaultScript
from trader.adapters.sim.settings import SimCapital, SimSettings
from trader_domain.clock import ManualClock
from trader_domain.exchange_models import OrderStatus, Side, TimeInForce
from trader_domain.exec_ids import BookLetter, ClientIdRole, client_id
from trader_domain.risk_intent import RiskBook
from trader_domain.user_events import OrderEvent
from trader_domain.venue_core import VenueCore
from trader_domain.venue_models import (
    AlgoRequest,
    AlgoStatus,
    AlgoType,
    OrderStore,
    RespType,
    SettingRequest,
    StpMode,
    VenueScope,
    WorkingType,
)
from trader_domain.venue_ports import DispatchToken
from trader_domain.venue_profile import VenueProfile

D = Decimal
DEADLINE = 10**15


def _algo(p: VenueProfile, *, serial: int, side: Side, **kw: object) -> AlgoRequest:
    base = order(p, serial=serial, side=side)
    fields: dict[str, object] = {
        "scope": base.scope,
        "key": p.key,
        "dispatch_key": base.dispatch_key,
        "envelope": None,
        "client_id": base.client_id,
        "side": side,
        "stp": StpMode.NONE,
        "resp_type": RespType.RESULT,
        "algo_type": AlgoType.STOP_MARKET,
        "quantity": None,
        "trigger_price": D(98),
        "limit_price": None,
        "tif": None,
        "good_till_date_ms": None,
        "working_type": WorkingType.MARK_PRICE,
        "reduce_only": False,
        "close_position": True,
        "price_protect": False,
        "callback_rate": None,
        "activation_price": None,
    }
    fields.update(kw)
    return AlgoRequest(**fields)  # type: ignore[arg-type]


def _scoped(book: RiskBook) -> VenueProfile:
    p = profile()
    scope = VenueScope(book=book, venue_id=p.capabilities.scope.venue_id, segment=p.key.segment)
    return p.model_copy(update={"capabilities": p.capabilities.model_copy(update={"scope": scope})})


def test_probe_v10_triggered_stop_child_is_reduce_only() -> None:
    engine, clock = core()
    engine.observe(frame())
    engine.accept(order(engine.profile))
    assert engine.quantity == 1
    stop = _algo(engine.profile, serial=2, side=Side.SELL, close_position=False, quantity=D(2),
                 reduce_only=True)
    placed = engine.conditional(stop)
    clock.advance_ns(1)
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), mark="95", contract="95",
                         bids=(("94", "10"),), asks=(("96", "10"),)))
    assert engine.algos[placed.algo_id].status is AlgoStatus.TRIGGERED
    assert engine.quantity == 0  # never flips short


def test_probe_v11_stop_triggers_when_mark_equals_trigger() -> None:
    engine, clock = core()
    engine.observe(frame())
    engine.accept(order(engine.profile))
    placed = engine.conditional(_algo(engine.profile, serial=2, side=Side.SELL))
    clock.advance_ns(1)
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), mark="98", contract="98",
                         bids=(("97", "10"),), asks=(("99", "10"),)))
    assert engine.algos[placed.algo_id].status is AlgoStatus.TRIGGERED


def test_probe_v12_trailing_sell_tracks_highest_mark() -> None:
    engine, clock = core()
    engine.observe(frame())
    engine.accept(order(engine.profile))
    trail = _algo(engine.profile, serial=2, side=Side.SELL, algo_type=AlgoType.TRAILING_STOP_MARKET,
                  trigger_price=None, close_position=False, quantity=D(1), reduce_only=True,
                  callback_rate=D(1))
    placed = engine.conditional(trail)
    for seq, mark in ((2, "105"), (3, "103.9")):
        clock.advance_ns(1)
        engine.observe(frame(sequence=seq, now=clock.now_utc_ns(), mark=mark, contract=mark,
                             bids=(("99", "10"),), asks=(("101", "10"),)))
    # 103.9 <= 105 x (1 - 1%) = 103.95: the callback from the high has been hit.
    assert engine.algos[placed.algo_id].status is AlgoStatus.TRIGGERED


def test_probe_v13_price_protect_blocks_trigger_on_mark_contract_divergence() -> None:
    engine, clock = core()
    engine.observe(frame())
    engine.accept(order(engine.profile))
    placed = engine.conditional(_algo(engine.profile, serial=2, side=Side.SELL, price_protect=True))
    clock.advance_ns(1)
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), mark="95", contract="101",
                         bids=(("94", "10"),), asks=(("96", "10"),)))
    assert engine.algos[placed.algo_id].status is AlgoStatus.NEW
    assert engine.quantity == 1


def test_probe_v15_cancel_and_liquidation_leave_filled_orders_filled() -> None:
    engine, clock = core(profile(fee="0"), collateral="11")
    engine.observe(frame())
    entry = engine.accept(order(engine.profile))
    assert engine.cancel(entry.order_id).status is OrderStatus.FILLED
    clock.advance_ns(1)
    engine.observe(frame(sequence=2, now=clock.now_utc_ns(), mark="90", contract="90",
                         bids=(("89", "9"),), asks=(("91", "9"),)))
    assert engine.fills[-1].liquidation
    assert engine.orders[entry.order_id].status is OrderStatus.FILLED


def test_probe_v19_bracket_max_leverage_refuses_large_increase() -> None:
    p = profile(fee="0")
    engine = VenueCore(p, ManualClock(NOW), wallet=D(100000), isolated_collateral=D(40000),
                       leverage=10)
    engine.observe(frame(mark="1000", contract="1000", bids=(("999", "1000"),),
                         asks=(("1001", "1000"),)))
    # 300 x 1001 = 300,300 notional: synthetic tier 250k-1M allows 5x, account is at 10x.
    refused = engine.accept(order(p, quantity="300"))
    assert refused.rejection_code == -2019
    assert engine.quantity == 0


def test_probe_v21_flip_resets_entry_to_fill_price() -> None:
    engine, _ = core(profile(fee="0"))
    engine.observe(frame())
    engine.accept(order(engine.profile))
    engine.accept(order(engine.profile, serial=2, quantity="3", side=Side.SELL))
    assert engine.quantity == -2
    assert engine.entry_price == 99


def test_probe_v22_adl_injection_refused_on_paper_book() -> None:
    p = _scoped(RiskBook.PAPER)
    engine = VenueCore(p, ManualClock(NOW), wallet=D(100000), isolated_collateral=D(10000),
                       leverage=10)
    engine.observe(frame())
    base = order(p.model_copy(update={"capabilities": profile().capabilities}))
    identity = client_id(base.dispatch_key, ClientIdRole.ENT, BookLetter.PAPER, p.key.segment, 0)
    engine.accept(base.model_copy(update={"scope": p.capabilities.scope, "client_id": identity}))
    with pytest.raises(ValueError, match="ADL"):
        engine.delever(D(1), D(99), D(0))
    assert engine.quantity == 1


def test_probe_v23_core_refuses_live_book() -> None:
    p = _scoped(RiskBook.LIVE)
    with pytest.raises(ValueError, match="LIVE"):
        VenueCore(p, ManualClock(NOW), wallet=D(100000), isolated_collateral=D(10000), leverage=10)


def test_probe_x05_unrelated_capture_emits_no_duplicate_order_event() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        req = order(p, price="98", tif=TimeInForce.GTC)
        await exchange.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
        first = [event async for event in exchange.events()]
        assert first
        exchange.advance_to(NOW + 1)
        again = [event async for event in exchange.events() if isinstance(event, OrderEvent)]
        assert again == []

    asyncio.run(scenario())


def test_probe_x08_leverage_change_refused_with_open_position() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        req = order(p)
        await exchange.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
        setting = SettingRequest(scope=req.scope, key=req.key, dispatch_key=req.dispatch_key,
                                 leverage=5, margin_type=None)
        answer = await exchange.set_leverage(DispatchToken(setting.dispatch_key), setting,
                                             deadline_ns=DEADLINE)
        assert answer.snapshot is None
        assert exchange.cores[p.key].leverage == 10

    asyncio.run(scenario())


def test_probe_x12_sim_settings_refuse_paper_book() -> None:
    p = _scoped(RiskBook.PAPER)
    with pytest.raises(ValidationError, match="virtual books"):
        SimSettings(
            scope=p.capabilities.scope,
            profiles=(p,),
            capital=(SimCapital(key=p.key, wallet=D(100000), isolated_collateral=D(10000),
                                leverage=10),),
            dual_side_position=False,
            multi_assets_margin=False,
        )
    assert FaultScript(()).remaining == ()
    assert OrderStore.ORDER is not OrderStore.ALGO
