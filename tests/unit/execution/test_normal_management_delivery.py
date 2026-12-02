"""Ordinary SYSTEM reducing deliveries over the existing E12 SimExchange rig.

The rig's entry and venue configuration are declared unit DATA. Actual ExecEngine
SYSTEM records, native fills and E2 reconciliation run; this is not native PAPER
Source admission or a phase acceptance claim.
"""

import asyncio
from dataclasses import replace

import pytest

from tests.unit.execution.e12_support import TRADE_ID, filled_rig
from trader.adapters.sim.scripts import FaultKind
from trader.execution.protection import (
    ProtectionError,
    ProtectionStatus,
    book_letter,
    system_envelope,
)
from trader.execution.system import SystemStatus
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import OrderStatus, Side
from trader_domain.exec_ids import ClientIdRole, DispatchKey, DispatchPurpose, client_id
from trader_domain.exec_machine import TradeState
from trader_domain.guard_wire import GateOrigin
from trader_domain.user_events import OrderEvent
from trader_domain.venue_models import OrderRequest, OrderType, RespType, StpMode


@pytest.mark.parametrize("changed", [None, "safety", "trade", "client", "position"])
def test_actual_ordinary_management_fill_uses_original_trade_without_fake_stop_child(  # noqa: PLR0915 -- One actual dispatch/fill and its guarded cleanup oracles.
    changed: str | None,
) -> None:
    rig = filled_rig()

    async def scenario() -> None:
        assert await rig.desk.protect(rig.binding, rig.fills) is ProtectionStatus.VERIFIED
        cover = rig.desk.cover(TRADE_ID)
        assert cover.algo is not None
        original_stop_id = cover.algo.client_id
        assert cover.closing is None
        key = DispatchKey("ti_" + "0" * 25 + "9", DispatchPurpose.MANAGEMENT_CLOSE, 0, 0)
        request = OrderRequest(
            scope=cover.trade.scope,
            key=cover.trade.key,
            dispatch_key=key,
            envelope=system_envelope(cover.binding.envelope),
            client_id=client_id(
                key,
                ClientIdRole.CLS,
                book_letter(cover.trade.scope.book),
                cover.trade.key.segment,
                0,
            ),
            side=Side.SELL,
            stp=StpMode.EXPIRE_MAKER,
            resp_type=RespType.RESULT,
            order_type=OrderType.MARKET,
            quantity=cover.trade.open_quantity,
            price=None,
            tif=None,
            good_till_date_ms=None,
            reduce_only=True,
        )
        before = tuple(rig.executed("submit_order"))
        report = await rig.engine.submit_system(
            request,
            family=cover.trade.family,
            envelope=request.envelope,
            origin=GateOrigin.SYSTEM,
            trade_id=cover.trade.trade_id,
            safety_exit=False,
            deadline_ns=rig.clock.monotonic_ns() + NS_PER_MS,
        )
        assert report.status is SystemStatus.RECORDED
        assert len(rig.executed("submit_order")) == len(before) + 1
        record = rig.sink.journal.records[key]
        assert record.safety_exit is False
        events = [event async for event in rig.venue.events()]
        (event,) = tuple(
            event
            for event in events
            if type(event) is OrderEvent
            and event.client_id == request.client_id
            and event.status is OrderStatus.FILLED
        )
        actual_fills = await rig.venue.fills_since(
            request.key,
            0,
            until_ms=None,
            deadline_ns=rig.clock.monotonic_ns() + NS_PER_MS,
        )
        assert actual_fills.snapshot is not None
        fills = tuple(fill for fill in actual_fills.snapshot if fill.order_id == event.order_id)
        assert fills
        unchanged = cover.trade, cover.algo, cover.status
        if changed == "position":
            cancels = tuple(rig.executed("cancel_algo"))
            rig.faults((FaultKind.CONNECT_FAIL, "positions"))
            with pytest.raises(ProtectionError, match="FLAT_UNCONFIRMED"):
                await rig.desk.on_native_event(TRADE_ID, event, fills, management_dispatch=record)
            assert cover.trade.open_quantity == 0
            assert cover.trade.state is not TradeState.CLOSED
            assert cover.status is ProtectionStatus.UNKNOWN
            assert tuple(rig.executed("cancel_algo")) == cancels
            assert cover.algo is not None
            assert cover.algo.client_id == original_stop_id
            return
        if changed is not None:
            # Negative reader DATA only: never inserted into the actual SYSTEM ledger.
            if changed == "safety":
                record = replace(record, safety_exit=True)
            elif changed == "trade":
                record = replace(record, trade_id="trd_wrong")
            else:
                event = event.model_copy(update={"client_id": cover.trade.entry_client_id})
            with pytest.raises(ProtectionError, match="MANAGEMENT_DELIVERY_CHANGED"):
                await rig.desk.on_native_event(TRADE_ID, event, fills, management_dispatch=record)
            assert (cover.trade, cover.algo, cover.status) == unchanged
            return
        await rig.desk.on_native_event(TRADE_ID, event, fills, management_dispatch=record)
        assert cover.trade.state is TradeState.CLOSED
        assert cover.trade.open_quantity == 0
        assert cover.status is ProtectionStatus.FLAT
        assert cover.closing is None
        assert cover.algo is not None
        assert cover.algo.client_id == original_stop_id
        assert len(rig.executed("submit_order")) == len(before) + 1

    asyncio.run(scenario())
