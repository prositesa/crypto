"""Actual Sim port transitions and native observations, not an OMS mirror."""

import asyncio
from decimal import Decimal

import pytest

from tests.unit.sim import NOW, order, simulation
from trader_domain.exchange_models import MarginType
from trader_domain.outcomes import OutcomeClass
from trader_domain.user_events import AccountEvent, OrderEvent
from trader_domain.venue_models import (
    CancelRequest,
    ConfigKind,
    OrderStatus,
    OrderStore,
    SettingRequest,
)
from trader_domain.venue_ports import DispatchToken, VenueEvents, VenueReads, VenueWrites

D = Decimal
DEADLINE = 10**15


def test_native_reads_writes_events_protocol_assignment() -> None:
    exchange, _ = simulation()
    reads: VenueReads = exchange
    writes: VenueWrites = exchange
    events: VenueEvents = exchange
    assert reads.scope == writes.scope == events.scope


def test_all_read_ports_return_scoped_native_snapshots() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        req = order(p)
        placed = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert placed.outcome.outcome_class is OutcomeClass.ACCEPTED
        assert placed.snapshot is not None
        assert placed.snapshot.executed_quantity == 1
        found = await exchange.order_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
        assert found.snapshot == placed.snapshot
        assert (
            await exchange.algo_by_client_id(p.key, req.client_id, deadline_ns=DEADLINE)
        ).snapshot is None
        assert (await exchange.working_orders(None, deadline_ns=DEADLINE)).snapshot == ()
        assert (await exchange.working_algos(None, deadline_ns=DEADLINE)).snapshot == ()
        positions = (await exchange.positions(p.key, deadline_ns=DEADLINE)).snapshot
        assert positions is not None
        assert positions[0].signed_quantity == 1
        balances = (await exchange.balances(deadline_ns=DEADLINE)).snapshot
        assert balances is not None
        assert balances[0].asset == "USDT"
        fills = (await exchange.fills_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE)).snapshot
        assert fills is not None
        assert len(fills) == 1
        assert fills[0].price == 101
        assert (
            len(
                (
                    await exchange.orders_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE)
                ).snapshot
                or ()
            )
            == 1
        )
        assert (
            await exchange.algos_since(p.key, 0, until_ms=None, deadline_ns=DEADLINE)
        ).snapshot == ()
        assert (
            await exchange.liquidations_since(None, 0, until_ms=None, deadline_ns=DEADLINE)
        ).snapshot == ()
        assert (
            await exchange.income_window(0, NOW // 1_000_000, deadline_ns=DEADLINE)
        ).snapshot == ()
        for answer, kind in [
            (await exchange.symbol_config(p.key, deadline_ns=DEADLINE), ConfigKind.SYMBOL_CONFIG),
            (await exchange.account_config(deadline_ns=DEADLINE), ConfigKind.ACCOUNT_CONFIG),
            (await exchange.position_mode(deadline_ns=DEADLINE), ConfigKind.POSITION_MODE),
            (await exchange.asset_mode(deadline_ns=DEADLINE), ConfigKind.ASSET_MODE),
            (await exchange.trading_status(None, deadline_ns=DEADLINE), ConfigKind.TRADING_STATUS),
            (await exchange.commission(p.key, deadline_ns=DEADLINE), ConfigKind.COMMISSION),
        ]:
            assert answer.snapshot is not None
            assert answer.snapshot.scope == p.capabilities.scope
            assert answer.snapshot.kind is kind
        assert (await exchange.brackets(p.key, deadline_ns=DEADLINE)).snapshot == p.brackets
        events = [event async for event in exchange.events()]
        trades = [
            event
            for event in events
            if isinstance(event, OrderEvent) and event.execution_type == "TRADE"
        ]
        assert len(trades) == 1
        assert trades[0].last_quantity == 1
        assert trades[0].last_price == 101
        assert any(
            isinstance(event, AccountEvent) and event.reason_raw == "ORDER" for event in events
        )

    asyncio.run(scenario())


def test_duplicate_cid_and_mismatched_token_cannot_reexecute() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        req = order(p)
        token = DispatchToken(req.dispatch_key)
        await exchange.submit_order(token, req, deadline_ns=DEADLINE)
        refused = await exchange.submit_order(token, req, deadline_ns=DEADLINE)
        assert refused.outcome.outcome_class is OutcomeClass.REJECTED
        assert refused.snapshot is None
        assert len(exchange.cores[p.key].fills) == 1
        other = order(p, serial=2)
        with pytest.raises(ValueError, match="token"):
            await exchange.submit_order(token, other, deadline_ns=DEADLINE)
        assert len(exchange.cores[p.key].fills) == 1

    asyncio.run(scenario())


def test_cancel_and_expired_deadline_have_no_unintended_fill() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        from trader_domain.exchange_models import TimeInForce

        req = order(p, price="98", tif=TimeInForce.GTC)
        placed = await exchange.submit_order(
            DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE
        )
        assert placed.snapshot is not None
        assert placed.snapshot.status is OrderStatus.NEW
        cancel = CancelRequest(
            scope=req.scope,
            key=req.key,
            dispatch_key=req.dispatch_key,
            client_id=req.client_id,
            venue_order_id=None,
            store=OrderStore.ORDER,
        )
        canceled = await exchange.cancel_order(
            DispatchToken(cancel.dispatch_key), cancel, deadline_ns=DEADLINE
        )
        assert canceled.snapshot is not None
        assert canceled.snapshot.status is OrderStatus.CANCELED
        expired = await exchange.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=0)
        assert expired.outcome.outcome_class is OutcomeClass.NOT_SENT
        assert not exchange.cores[p.key].fills

    asyncio.run(scenario())


def test_explicit_setting_and_funding_native_event() -> None:
    async def scenario() -> None:
        exchange, p = simulation()
        req = order(p)
        setting = SettingRequest(
            scope=req.scope,
            key=req.key,
            dispatch_key=req.dispatch_key,
            leverage=5,
            margin_type=None,
        )
        changed = await exchange.set_leverage(
            DispatchToken(setting.dispatch_key), setting, deadline_ns=DEADLINE
        )
        assert changed.snapshot is not None
        assert changed.snapshot.leverage == 5
        margin = SettingRequest(
            scope=req.scope,
            key=req.key,
            dispatch_key=req.dispatch_key,
            leverage=None,
            margin_type=MarginType.ISOLATED,
        )
        assert (
            await exchange.set_margin_type(
                DispatchToken(margin.dispatch_key), margin, deadline_ns=DEADLINE
            )
        ).outcome.data_trustworthy
        await exchange.submit_order(DispatchToken(req.dispatch_key), req, deadline_ns=DEADLINE)
        income = exchange.funding(p.key, "explicit-funding", D("0.001"), utc_ns=NOW)
        assert income.amount == D("-0.1")
        events = [event async for event in exchange.events()]
        funding = [
            event
            for event in events
            if isinstance(event, AccountEvent) and event.reason_raw == "FUNDING_FEE"
        ]
        assert len(funding) == 1
        assert funding[0].funding_symbol == p.key.symbol
        assert funding[0].balances is not None
        assert funding[0].balances[0].balance_change == D("-0.1")

    asyncio.run(scenario())
