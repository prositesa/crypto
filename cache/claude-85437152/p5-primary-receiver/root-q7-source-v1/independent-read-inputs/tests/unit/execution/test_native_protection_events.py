"""Original E2 machine delivery ordering over actual SimExchange stop executions."""

import asyncio
from decimal import Decimal

import pytest

from tests.unit.execution.e12_support import TRADE_ID, E12Rig, filled_rig
from trader.execution.protection import ProtectionError, ProtectionStatus
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import OrderStatus
from trader_domain.user_events import OrderEvent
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
        assert tuple(rig.executed("submit_order")) == writes

    asyncio.run(run())


def test_repeated_actual_child_does_not_reduce_twice_or_resend() -> None:
    rig = filled_rig()

    async def run() -> None:
        event, fills = await _stop_child(rig)
        await rig.desk.on_native_event(TRADE_ID, event, fills)
        first = rig.desk.cover(TRADE_ID).trade
        writes = tuple(rig.executed("submit_order"))
        await rig.desk.on_native_event(TRADE_ID, event, fills)
        assert rig.desk.cover(TRADE_ID).trade == first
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
