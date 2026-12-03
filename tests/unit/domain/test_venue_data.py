"""Original Risk/E2 requests reach Core as DATA without losing their source authority."""

from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.unit.domain.market_support import book_top
from tests.unit.execution.test_plan import facts
from tests.unit.risk.engine_support import entry_case, on_book
from tests.unit.sim import core, frame, order, profile
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.exchange_models import AlgoStatus, OrderStatus
from trader_domain.exec_plan import DispatchPlan, plan_dispatch
from trader_domain.risk_evaluate import decide
from trader_domain.risk_intent import RiskBook, TimeInForce, TradeIntent
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venue_core import LiquidityLevel, MarketFrame, VenueCore
from trader_domain.venue_data import core_request_data
from trader_domain.venue_models import VenueCapabilities
from trader_domain.venue_profile import VenueProfile

if TYPE_CHECKING:
    from trader_domain.venue_models import AlgoRequest, OrderRequest


def native_dispatch(book: RiskBook) -> tuple[DispatchPlan, VenueCore, ManualClock]:
    """Declare the IOC input at the captured ask before Risk creates its authority."""
    intent, inputs, limits, state, derived, policy = on_book(entry_case(), book)
    market = inputs.market(intent.instrument_key)
    assert market is not None
    assert market.mark is not None
    assert market.last_price is not None
    assert market.liquidity is not None
    top = market.liquidity.top
    assert top is not None
    captured = book_top()
    assert (top.best_bid, top.best_ask) == (captured.bid, captured.ask)
    intent = TradeIntent.model_validate(
        {
            **intent.model_dump(mode="json"),
            "time_in_force": TimeInForce.IOC,
            "entry_price": str(top.best_ask),
        }
    )
    answer = decide(intent, inputs, limits, state, derived, policy)
    approved = answer.approval
    assert approved is not None
    execution = replace(
        facts(approved),
        now_utc_ns=inputs.now_utc_ns,
        mark_price=market.mark.mark_price,
        best_opposite=top.best_ask,
        liquidation_price=answer.verdict.liq_price_estimate,
        liquidation_status=LiquidationStatus.NONE
        if answer.verdict.liq_price_estimate is None
        else LiquidationStatus.PRICE,
    )
    spec, fees = inputs.instruments[0], inputs.fees[0]
    execution = replace(
        execution,
        capabilities=VenueCapabilities.model_validate(
            {**dict(execution.capabilities), "qty_unit": spec.quantity_unit}, strict=True
        ),
    )
    dispatch = plan_dispatch(approved, spec, execution)
    assert isinstance(dispatch, DispatchPlan)
    original = profile()
    selected = VenueProfile.model_validate(
        {
            **original.model_dump(),
            "key": spec.key,
            "family": spec.family,
            "capabilities": execution.capabilities,
            "quantity_step": spec.step,
            "price_tick": spec.tick,
            "maker_fee": fees.maker_rate,
            "taker_fee": fees.taker_rate,
        },
        strict=True,
    )
    wallet = inputs.accounts[0].pools[0].wallet_balance
    assert isinstance(wallet, Decimal)
    clock = ManualClock(inputs.now_utc_ns)
    engine = VenueCore(
        selected,
        clock,
        wallet=wallet,
        isolated_collateral=Decimal(100),
        leverage=approved.target_leverage,
    )
    engine.observe(
        MarketFrame(
            1,
            inputs.now_utc_ns,
            market.mark.mark_price,
            market.last_price,
            (LiquidityLevel(top.best_bid, captured.bid_qty),),
            (LiquidityLevel(top.best_ask, captured.ask_qty),),
        )
    )
    return dispatch, engine, clock


@pytest.mark.parametrize("book", [RiskBook.BACKTEST, RiskBook.SIMULATION])
def test_original_approved_entry_and_stop_survive_core_snapshot_recovery(book: RiskBook) -> None:
    dispatch, engine, clock = native_dispatch(book)
    request, stop = dispatch.request, dispatch.protection.stop
    assert request.envelope is not None
    assert stop.envelope is not None
    order_wire = request.model_dump_json(warnings="error")
    algo_wire = stop.model_dump_json(warnings="error")
    initial_wallet, initial_collateral, initial_leverage = (
        engine.wallet,
        engine.collateral,
        engine.leverage,
    )
    projected_order: OrderRequest = core_request_data(request)
    accepted = engine.accept(projected_order)
    assert accepted.status is OrderStatus.FILLED
    assert accepted.executed_quantity == request.quantity
    projected_algo: AlgoRequest = core_request_data(stop)
    protected = engine.conditional(projected_algo)
    assert protected.status is AlgoStatus.NEW
    trigger = stop.trigger_price
    assert trigger is not None
    tick = engine.profile.price_tick
    clock.advance_ns(NS_PER_MS)
    engine.observe(
        MarketFrame(
            2,
            clock.now_utc_ns(),
            trigger - tick,
            trigger - tick,
            (LiquidityLevel(trigger - 2 * tick, Decimal(1)),),
            (LiquidityLevel(trigger, Decimal(1)),),
        )
    )
    assert engine.algos[protected.algo_id].status is AlgoStatus.TRIGGERED
    assert engine.quantity == 0
    snapshot = engine.export_state().detached()
    restored = VenueCore.restore_snapshot(
        snapshot,
        ManualClock(clock.now_utc_ns()),
        initial_wallet=initial_wallet,
        initial_collateral=initial_collateral,
        initial_leverage=initial_leverage,
    )
    assert restored.export_state() == snapshot
    assert all(row.request.envelope is None for row in snapshot.orders)
    assert all(row.request.envelope is None for row in snapshot.algos)
    assert request.model_dump_json(warnings="error") == order_wire
    assert stop.model_dump_json(warnings="error") == algo_wire
    assert request.envelope is not None
    assert stop.envelope is not None


def test_original_legacy_request_without_envelope_still_reaches_core() -> None:
    engine, _ = core()
    original = order(engine.profile)
    original_wire = original.model_dump_json(warnings="error")
    engine.observe(frame())
    accepted = engine.accept(core_request_data(original))
    assert accepted.status is OrderStatus.FILLED
    assert engine.export_state().orders == (accepted,)
    assert original.model_dump_json(warnings="error") == original_wire
    assert original.envelope is None
