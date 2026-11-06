"""Existing native restoration with real clocks and production-length public DATA.

The seed is a declared fixture, never account/slot/Guard or exchange authority.
"""

from pathlib import Path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.execution.test_reservations_handoff import clock_config, live_world
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.clock_service import DurableBinanceClockBundle
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger


def test_real_clock_existing_native_restore_preserves_twenty_thousand_audit_rows(
    tmp_path: Path,
) -> None:
    clock = SystemClock()
    world = live_world()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    transport = ScriptedTransport(ManualClock(world.inputs.now_utc_ns))
    read = BinanceReadSettings(
        futures_origin="https://clock.example.invalid", sync_clock_on_connect=False
    )
    try:
        store.open_writer(core_database_settings(tmp_path), wait_for_dead_holder=True)
        owner = store.core_writer
        original = DurableRiskPublication(
            owner,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=clock_config(world),
        )
        before = original.repository.financial_snapshot()

        def seed(writer: WriterConnection) -> int:
            audit = AuditLog(writer, clock)
            with writer.transaction():
                for index in range(20_000):
                    audit.append_pending(
                        "PUBLIC_STARTUP_FIXTURE", {"index": index}, AuditContext("test", "startup")
                    )
            return audit.verify().sequence

        count = owner.call(seed, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        assert count >= 20_000
        restored = DurableBinanceClockBundle(
            settings=read,
            transport=transport,
            clock=clock,
            budgets=default_budgets(read, clock),
            store=store,
        )
        assert restored.financial._store.owner is owner
        assert restored.repository.financial_snapshot() == before
        assert restored.repository.clock_source().capture().snapshot.samples == ()
        assert transport.requests == []
        assert owner.call(lambda writer: AuditLog(writer, clock).verify().sequence) == count
    finally:
        store.close()
