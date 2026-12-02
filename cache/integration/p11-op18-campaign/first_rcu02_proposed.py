# WITHDRAWN: RC-U02 requires per-case quiescence, not restart of the ephemeral Tool job. DO NOT APPLY.
"""Proposed first OP18 prerequisite: one actual SIM fill and same-DB readback.

Not executed. Expected current first failure is the missing durable OMS replay.
No full RC-U, manager, kill, native or campaign1000 acceptance is claimed.
No TP is requested; original entry/fill/stop and first-fill clocks stay unchanged.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e11_support import TIMING, Uncertainty
from tests.unit.execution.e12_support import KEYS
from tests.unit.service.test_tool_simulation import Plans, simulation_case
from tests.unit.sim import profile
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.execution.protection import ProtectionStatus
from trader.store import core_database_settings
from trader.store.journal_db import DbJournal
from trader.store.writer_thread import WriterThread
from trader.sys.service.tool_simulation import ConfiguredSimulationJob
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderState

if TYPE_CHECKING:
    from pathlib import Path


def test_first_op18_sim_reopen_keeps_actual_filled_primary_order(tmp_path: Path) -> None:
    async def scenario() -> None:
        async with simulation_case(tmp_path, first_cross=True) as (first, intent, source):
            clock, exchange = first.clock, first.exchange
            original_deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            result = await first.submit(intent, deadline_ns=original_deadline)
            assert result.report.order_state is OrderState.FILLED
            assert result.verdict is not None
            key = DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)
            before_order = first.order(key)
            before_record = first.journal.record(key)
            before_fate = first.journal.dispatch_state(key)
            assert before_order is not None
            assert before_record is not None
            trade_id = "trd_" + intent.intent_id.removeprefix("ti_")
            cover = first.protection.cover(trade_id)
            assert cover.status is ProtectionStatus.VERIFIED
            assert cover.trade.open_quantity > 0
            assert cover.fills
            first_fill = cover.fills[0]
            original_stop = cover.trade.stop.trigger_price
            frozen_initial_r = abs(first_fill.price - original_stop)
            assert frozen_initial_r > 0
            original_first_fill = cover.trade.first_fill_mono_ns
            original_protection_deadline = cover.deadline_mono_ns
            settings = core_database_settings(
                tmp_path / "job", busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
            )
            identity = (settings.path.stat().st_dev, settings.path.stat().st_ino)

            # Close the actual existing owner before opening its successor.
            # The real model and, deliberately, actual Risk memory survive:
            # even that stronger retained context cannot manufacture OMS replay.
            await first.close()
            assert first.retired
            assert first.journal.owner.closed
            read_deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
            positions = await exchange.positions(profile().key, deadline_ns=read_deadline)
            assert positions.snapshot is not None
            assert any(position.quantity != 0 for position in positions.snapshot)

            writer = WriterThread(settings, clock)
            restored: ConfiguredSimulationJob | None = None
            try:
                restored = ConfiguredSimulationJob(
                    exchange=exchange,
                    risk=first.risk,
                    repository=first.repository,
                    journal=DbJournal(writer, timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
                    plans=Plans(exchange, first.repository, intent, source.world.inputs.instruments[0]),
                    uncertainty=Uncertainty(),
                    rows=WRITE_TABLE,
                    timing=TIMING,
                    physical_clock=clock,
                    settle_window_ns=KEYS.settle_window_ms * NS_PER_MS,
                    boot_id="configured-simulation",
                    protection_keys=KEYS,
                )
                assert (settings.path.stat().st_dev, settings.path.stat().st_ino) == identity
                assert restored.journal.record(key) == before_record
                assert restored.journal.dispatch_state(key) == before_fate
                assert cover.trade.first_fill_mono_ns == original_first_fill
                assert cover.deadline_mono_ns == original_protection_deadline
                assert abs(first_fill.price - original_stop) == frozen_initial_r
                # Current first expected RED: constructor initializes _orders={},
                # while order() reads only that dict. A dispatch row is not OMS truth.
                assert restored.order(key) == before_order
            finally:
                if restored is None:
                    await asyncio.to_thread(writer.close)
                else:
                    await restored.close()

    asyncio.run(scenario())
