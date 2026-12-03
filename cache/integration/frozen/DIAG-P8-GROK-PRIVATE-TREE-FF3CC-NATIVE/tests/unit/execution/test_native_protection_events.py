"""Original E2 machine delivery ordering over actual SimExchange stop executions."""

import asyncio
from decimal import Decimal

import pytest

from tests.unit.execution.e12_support import TRADE_ID, E12Rig, filled_rig
from trader.adapters.sim.scripts import FaultKind
from trader.execution.protection import ProtectionError, ProtectionStatus
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import AlgoStatus, OrderStatus
from trader_domain.exec_machine import TradeState
from trader_domain.user_events import AlgoEvent, OrderEvent
from trader_domain.venue_models import VenueFill


async def _stop_child(rig: E12Rig) -> tuple[OrderEvent, tuple[VenueFill, ...]]:
    assert await rig.desk.protect(rig.binding, rig.fills) is ProtectionStatus.VERIFIED
    algo = rig.desk.cover(TRADE_ID).algo
    assert algo is not None
    assert algo.child_order_id is None
    rig.mark("81500.00")
    parent = await rig.venue.algo_by_client_id(
        algo.key, algo.client_id, deadline_ns=rig.clock.monotonic_ns() + NS_PER_MS
    )
    assert parent.snapshot is not None
    assert parent.snapshot.child_order_id is not None
    events = [event async for event in rig.venue.events()]
    matching = tuple(
        event
        for event in events
        if type(event) is OrderEvent
        and event.order_id == parent.snapshot.child_order_id
        and event.status is OrderStatus.FILLED
    )
    assert len(matching) == 1
    event = matching[0]
    result = await rig.venue.fills_since(
        algo.key,
        0,
        until_ms=None,
        deadline_ns=rig.clock.monotonic_ns() + NS_PER_MS,
    )
    assert result.snapshot is not None
    fills = tuple(fill for fill in result.snapshot if fill.order_id == event.order_id)
    assert fills
    assert sum((fill.quantity for fill in fills), Decimal(0)) == event.cumulative_quantity
    # Reading the real parent never updates the desk. The child arrives first.
    assert rig.desk.cover(TRADE_ID).algo is algo
    assert algo.child_order_id is None
    return event, fills


def test_child_before_parent_applies_actual_reduction_before_reconciliation() -> None:
    """Dropping the fill step leaves nonzero ledger exposure despite the flat venue."""
    rig = filled_rig()

    async def run() -> None:
        event, fills = await _stop_child(rig)
        writes = tuple(rig.executed("submit_order"))
        await rig.desk.on_native_event(TRADE_ID, event, fills)
        cover = rig.desk.cover(TRADE_ID)
        assert cover.algo is not None
        assert cover.algo.child_order_id == event.order_id
        assert cover.trade.open_quantity == 0
        assert cover.trade.reduced_quantity == rig.binding.trade.filled_quantity
        assert cover.status is ProtectionStatus.FLAT
        assert cover.trade.state is TradeState.CLOSED
        assert tuple(rig.executed("submit_order")) == writes

    asyncio.run(run())


def test_repeated_actual_child_does_not_reduce_twice_or_resend() -> None:
    rig = filled_rig()

    async def run() -> None:
        event, fills = await _stop_child(rig)
        await rig.desk.on_native_event(TRADE_ID, event, fills)
        first = rig.desk.cover(TRADE_ID).trade
        assert first.state is TradeState.CLOSED
        writes = tuple(rig.executed("submit_order"))
        await rig.desk.on_native_event(TRADE_ID, event, fills)
        assert rig.desk.cover(TRADE_ID).trade == first
        assert rig.desk.cover(TRADE_ID).trade.state is TradeState.CLOSED
        assert tuple(rig.executed("submit_order")) == writes

    asyncio.run(run())


@pytest.mark.parametrize("changed", ["child", "fill", "missing_fills"])
def test_other_child_or_incomplete_fill_window_cannot_change_cover(changed: str) -> None:
    rig = filled_rig()

    async def run() -> None:
        event, fills = await _stop_child(rig)
        cover = rig.desk.cover(TRADE_ID)
        before = cover.trade, cover.algo, cover.status
        writes = tuple(rig.executed("submit_order"))
        if changed == "child":
            event = event.model_copy(update={"order_id": "different-native-child"})
        elif changed == "fill":
            fills = (fills[0].model_copy(update={"order_id": "different-native-child"}), *fills[1:])
        else:
            fills = ()
        with pytest.raises(ProtectionError, match="PROTECTION_NATIVE_"):
            await rig.desk.on_native_event(TRADE_ID, event, fills)
        assert (cover.trade, cover.algo, cover.status) == before
        assert tuple(rig.executed("submit_order")) == writes

    asyncio.run(run())


def test_failed_parent_query_preserves_working_child_for_same_delivery_retry() -> None:
    rig = filled_rig(latency_ns=NS_PER_MS)

    async def run() -> None:
        assert await rig.desk.protect(rig.binding, rig.fills) is ProtectionStatus.VERIFIED
        rig.advance_ms(1)
        rig.mark("81500.00")
        cover = rig.desk.cover(TRADE_ID)
        assert cover.algo is not None
        events = [event async for event in rig.venue.events()]
        (parent,) = (
            event
            for event in events
            if isinstance(event, AlgoEvent)
            and event.client_algo_id == cover.algo.client_id
            and event.status.value == "TRIGGERED"
        )
        (order,) = (
            row
            for row in rig.venue.cores[parent.key].orders.values()
            if row.order_id == parent.child_order_id
        )
        assert order.status.value == "NEW"
        (child,) = (
            event
            for event in events
            if isinstance(event, OrderEvent)
            and event.order_id == order.order_id
            and event.status.value == "NEW"
        )
        writes = tuple(rig.executed("submit_order")), tuple(rig.executed("submit_algo"))
        # Deliver NEW first so its QUERY observes the parent after the retained STREAM.
        # The original child is still working when both deliveries are processed.
        rig.venue.advance_to(rig.clock.now_utc_ns() + NS_PER_MS // 2)
        assert rig.clock.now_utc_ns() < order.ready_ns
        await rig.desk.on_native_event(TRADE_ID, child, (), working_child=order.request)
        assert cover.algo is not None
        assert cover.algo.last_observed_mono_ns is not None
        assert parent.stamp.received_mono_ns < cover.algo.last_observed_mono_ns
        assert cover.status.value == "PENDING"
        before = cover.trade, cover.algo, cover.status, cover.last_algo_progress_mono_ns
        rig.faults((FaultKind.CONNECT_FAIL, "algo_by_client_id"))
        with pytest.raises(ProtectionError, match="PROTECTION_NATIVE_WORKING_CHILD_REQUIRED"):
            await rig.desk.on_native_event(TRADE_ID, parent, (), working_child=order.request)
        assert (cover.trade, cover.algo, cover.status, cover.last_algo_progress_mono_ns) == before
        await rig.desk.on_native_event(TRADE_ID, parent, (), working_child=order.request)
        assert cover.trade.open_quantity == rig.binding.trade.filled_quantity
        assert cover.trade.closing_client_id == order.request.client_id
        assert cover.last_algo_progress_mono_ns == parent.stamp.received_mono_ns
        assert cover.status.value == "PENDING"
        assert (tuple(rig.executed("submit_order")), tuple(rig.executed("submit_algo"))) == writes

    asyncio.run(run())


def test_failed_actual_flat_read_keeps_the_reductions_but_never_closes() -> None:
    rig = filled_rig()

    async def run() -> None:
        event, fills = await _stop_child(rig)
        writes = tuple(rig.executed("submit_order"))
        rig.faults((FaultKind.CONNECT_FAIL, "positions"))
        with pytest.raises(ProtectionError, match="PROTECTION_NATIVE_FLAT_UNCONFIRMED"):
            await rig.desk.on_native_event(TRADE_ID, event, fills)
        cover = rig.desk.cover(TRADE_ID)
        assert cover.trade.open_quantity == 0
        assert cover.trade.reduced_quantity == rig.binding.trade.filled_quantity
        assert cover.trade.state is TradeState.UNKNOWN
        assert cover.status is ProtectionStatus.UNKNOWN
        assert tuple(rig.executed("submit_order")) == writes

    asyncio.run(run())


async def _actual_parent_delivery(rig: E12Rig) -> tuple[AlgoEvent, tuple[VenueFill, ...]]:
    assert await rig.desk.protect(rig.binding, rig.fills) is ProtectionStatus.VERIFIED
    algo = rig.desk.cover(TRADE_ID).algo
    assert algo is not None
    rig.advance_ms(1)
    rig.mark("81500.00")
    events = [event async for event in rig.venue.events()]
    parents = tuple(
        event
        for event in events
        if type(event) is AlgoEvent
        and event.client_algo_id == algo.client_id
        # SimExchange publishes the native parent trigger; actual child fills below
        # establish completion independently of the parent's activation status.
        and event.status is AlgoStatus.TRIGGERED
    )
    assert len(parents) == 1
    event = parents[0]
    assert event.child_order_id is not None
    result = await rig.venue.fills_since(
        algo.key, 0, until_ms=None, deadline_ns=rig.clock.monotonic_ns() + NS_PER_MS
    )
    assert result.snapshot is not None
    fills = tuple(fill for fill in result.snapshot if fill.order_id == event.child_order_id)
    assert fills
    assert event.stamp.received_mono_ns == rig.clock.monotonic_ns()
    return event, fills


def test_actual_algo_progress_retains_receiver_stamp_and_duplicate_is_held() -> None:
    rig = filled_rig()

    async def run() -> None:
        event, fills = await _actual_parent_delivery(rig)
        cover = rig.desk.cover(TRADE_ID)
        previous = cover.last_algo_progress_mono_ns
        assert previous is not None
        assert previous < event.stamp.received_mono_ns
        writes = tuple(rig.executed("submit_order"))
        await rig.desk.on_native_event(TRADE_ID, event, fills)
        assert cover.last_algo_progress_mono_ns == event.stamp.received_mono_ns
        assert cover.trade.state is TradeState.CLOSED
        assert cover.status is ProtectionStatus.FLAT
        first = cover.trade
        rig.advance_ms(1)
        await rig.desk.on_native_event(TRADE_ID, event, fills)
        assert cover.last_algo_progress_mono_ns == event.stamp.received_mono_ns
        assert cover.trade == first
        assert tuple(rig.executed("submit_order")) == writes

    asyncio.run(run())


@pytest.mark.parametrize("changed", ["owner", "fill"])
def test_refused_actual_algo_delivery_does_not_record_progress(changed: str) -> None:
    rig = filled_rig()

    async def run() -> None:
        event, fills = await _actual_parent_delivery(rig)
        cover = rig.desk.cover(TRADE_ID)
        before = cover.trade, cover.algo, cover.status, cover.last_algo_progress_mono_ns
        if changed == "owner":
            event = event.model_copy(update={"client_algo_id": "another-algo"})
        else:
            fills = (fills[0].model_copy(update={"order_id": "another-order"}), *fills[1:])
        with pytest.raises(ProtectionError, match="PROTECTION_NATIVE_"):
            await rig.desk.on_native_event(TRADE_ID, event, fills)
        assert (cover.trade, cover.algo, cover.status, cover.last_algo_progress_mono_ns) == before

    asyncio.run(run())
