"""Real Sim STOP snapshots retain the metadata its native matching core knows."""

import asyncio
from decimal import Decimal

from tests.unit.execution.e12_support import TRADE_ID, filled_rig
from trader.execution.protection import ProtectionStatus
from trader_domain.clock import NS_PER_MS
from trader_domain.exchange_models import PositionSide, TimeInForce
from trader_domain.recovered_primary import RecoveredAccountProtection


def test_actual_stop_query_store_and_history_keep_known_protection_metadata() -> None:
    rig = filled_rig(serial=910)

    async def scenario() -> None:
        assert await rig.desk.protect(rig.binding, rig.fills) is ProtectionStatus.VERIFIED
        algo = rig.desk.cover(TRADE_ID).algo
        assert algo is not None
        deadline = rig.clock.monotonic_ns() + rig.keys.handoff_ms * NS_PER_MS
        query = await rig.venue.algo_by_client_id(algo.key, algo.client_id, deadline_ns=deadline)
        working = await rig.venue.working_algos(algo.key, deadline_ns=deadline)
        history = await rig.venue.algos_since(algo.key, 0, until_ms=None, deadline_ns=deadline)
        positions = await rig.venue.positions(algo.key, deadline_ns=deadline)
        assert query.snapshot is not None
        assert working.snapshot is not None
        assert history.snapshot is not None
        assert positions.snapshot is not None
        assert len(working.snapshot) == len(history.snapshot) == len(positions.snapshot) == 1
        for snapshot in (query.snapshot, working.snapshot[0], history.snapshot[0]):
            assert snapshot.price_protect is False
            assert snapshot.position_side is PositionSide.BOTH
            assert snapshot.tif is TimeInForce.GTC
            assert snapshot.child_order_id is None
            assert snapshot.empty_child_id_observed is True
            receipt = RecoveredAccountProtection(
                snapshot, "sim-test-boot", rig.clock.monotonic_ns()
            )
            assert receipt.covers(positions.snapshot[0])
        # A triggered child is a real Core observation too; it is never reported
        # as an observed empty child just because the caller asked for a STOP.
        trigger = query.snapshot.trigger_price
        assert trigger is not None
        rig.mark(str(trigger - Decimal(10)))
        fired = await rig.venue.algo_by_client_id(algo.key, algo.client_id, deadline_ns=deadline)
        assert fired.snapshot is not None
        assert fired.snapshot.child_order_id is not None
        assert fired.snapshot.empty_child_id_observed is False

    asyncio.run(scenario())
