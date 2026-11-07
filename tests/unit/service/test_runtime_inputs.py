"""Existing native restoration with real clocks and production-length public DATA.

The seed is a declared fixture, never account/slot/Guard or exchange authority.
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.binance_read.scripted import ScriptedTransport
from tests.unit.ctl.market_source_support import native_world
from tests.unit.execution import test_plan as plan_data
from tests.unit.execution.test_reservations_handoff import clock_config, handoff_rig, live_world
from tests.unit.marketdata.hubkit import LoggingTransport, VirtualWaiter
from tests.unit.service.test_app import settings_at
from trader.adapters.binance import BinanceReadSettings
from trader.adapters.binance.adapter import default_budgets
from trader.admin.ctl.market_source import build_binance_market_source
from trader.execution.intake import OccupiedInstruments
from trader.marketdata.session import MarketHub
from trader.risk.engine import RiskEngine
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.service.entry_admission import NativeEntryAdmission
from trader.sys.service.execution_bootstrap import restore_durable_binance_clock_bundle
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader.sys.service.runtime_inputs import (
    RuntimeInputs,
    RuntimeInputsUnavailableError,
    _origin_json,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock, SystemClock
from trader_domain.exec_plan import PlanFacts
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_verdict import ApprovedOrderIntent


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
        restored = restore_durable_binance_clock_bundle(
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
        assert (
            owner.call(
                lambda writer: AuditLog(writer, clock).verify().sequence,
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            == count
        )
    finally:
        store.close()


def test_actual_intake_refuses_unstarted_registry_before_any_financial_mutation(
    tmp_path: Path,
) -> None:
    native_path = tmp_path / "native"
    native_path.mkdir(mode=0o700)
    with handoff_rig(native_path) as current:
        model = native_world(bind=False)
        clock = current.runtime.clock
        assert type(clock) is ManualClock
        transport = ScriptedTransport(clock)
        bundle = restore_durable_binance_clock_bundle(
            settings=model.bundle._settings,
            transport=transport,
            clock=clock,
            budgets=default_budgets(model.bundle._settings, clock),
            store=current.runtime,
        )
        source = build_binance_market_source(bundle)
        parts = replace(
            model.parts,
            clock=clock,
            transport=LoggingTransport(clock, []),
            rest=bundle.metered_rest,
            clock_service=bundle.service,
            source_writer=source.writer,
            waiter=VirtualWaiter(clock),
        )
        hub = MarketHub(parts, model.config)
        source.bind(hub)
        inputs = RuntimeInputs(
            settings_at(tmp_path / "configuration"), current.runtime, bundle, source, hub
        )
        assert type(inputs.risk) is RiskEngine
        assert inputs.intake._risk_gate is inputs.risk
        assert type(inputs._admission) is NativeEntryAdmission
        assert inputs._admission._engine is inputs.risk
        assert inputs.intake._entry_fence is inputs._admission.entry_fence
        assert inputs.non_flat() is None
        assert inputs.last_protect_verified_ns() is None
        before = bundle.repository.financial_snapshot()
        intent = current.world.intents[0]
        with pytest.raises(
            RuntimeInputsUnavailableError, match="NATIVE_CURRENT_ENTRY_STARTUP_UNAVAILABLE"
        ):
            asyncio.run(inputs.intake.evaluate(intent, OccupiedInstruments({})))
        assert inputs.intake.latest(intent) is None
        assert bundle.repository.financial_snapshot() == before

        assert transport.requests == []
        inputs.revoke()
        with pytest.raises(
            RuntimeInputsUnavailableError, match="NATIVE_CURRENT_ENTRY_STARTUP_UNAVAILABLE"
        ):
            inputs.require_entry(intent)
        assert bundle.repository.financial_snapshot() == before

        async def retire() -> None:
            assert not bool(inputs.reconciliation_retired)
            await inputs.quiesce()
            assert bool(inputs.reconciliation_retired)
            await inputs.quiesce()
            assert bool(inputs.reconciliation_retired)

        asyncio.run(retire())
        assert bundle.repository.financial_snapshot() == before


def test_plan_origin_codec_preserves_original_reference_and_sealed_approval_data() -> None:
    # This is serialization DATA, not a native callback/Engine/TX1 receipt.
    approved = plan_data.approval()
    original = replace(plan_data.facts(approved), reference_price=Decimal("41234.125"))
    raw = _origin_json(PlanFacts, original).encode("ascii")
    restored = TypeAdapter(PlanFacts).validate_json(raw, strict=True)
    assert restored == original
    assert restored.reference_price == Decimal("41234.125")
    assert restored.reference_price != original.mark_price
    assert raw == canonical_bytes(loads_strict(raw))
    clone = ApprovedOrderIntent.model_validate_json(approved.model_dump_json())
    assert clone is not approved
    clone.verify()
    assert _origin_json(ApprovedOrderIntent, clone) == _origin_json(ApprovedOrderIntent, approved)
