"""Real native PRIMARY composition; declared synthetic market/profile/clock DATA.

The actual client has no admission/profile by default and sends zero bytes. This
is no SafeBox Guard, installed factory, native boot UID, or LIVE authority proof.
Original Risk/Store/entry/Engine/retained-worker methods perform every transition.
"""

from __future__ import annotations

import asyncio
import copy
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from functools import partial
from threading import Event
from typing import TYPE_CHECKING, cast

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_trade_face import PIN, RegistryData
from tests.unit.execution.e11_support import Vacant
from tests.unit.execution.test_engine import (
    BOUNDS,
    DEADLINE,
    START_MONO,
    TIMING,
    NativePlans,
    Uncertainty,
)
from tests.unit.execution.test_native_tx1 import dispatch_data, publication
from tests.unit.execution.test_reservations_handoff import (
    HandoffRig,
    HandoffSource,
    clock_config,
)
from tests.unit.risk.test_engine_evaluate import RELEASE
from tests.unit.service.test_app import settings_at
from tests.unit.store.test_order_machine import native_machine_risk
from trader.adapters.base.face_context import RegistryBinding, RegistryInput
from trader.adapters.base.sbox_client import SignedVenueClient
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for
from trader.adapters.binance.trade_face import BinanceTradeFace
from trader.execution.engine import ExecEngine, ExecEngineError, ExecStatus, stored_horizon_ns
from trader.execution.intake import IntentIntake, OccupiedInstruments
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.risk.engine import RiskEngine
from trader.store import core_database_settings
from trader.store.journal_db import key_text
from trader.store.repos import order_machine as machine_module
from trader.store.repos.base import load_row
from trader.store.repos.models import OrderMachineRow
from trader.store.repos.order_machine import _Primary, decode_order
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.power.boot import read_boot_id
from trader.sys.service import order_records as records_module
from trader.sys.service.entry_admission import NativeAdmittedEntry, NativeEntryAdmission
from trader.sys.service.exec_wiring import compose_trade_face
from trader.sys.service.oms_runtime import AsyncOmsRuntime, ExecutionFactory, ExecutionInputs
from trader.sys.service.order_records import NativeOrderRecords
from trader.sys.service.production_ports import StoreDispatchContexts
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_ports import AuditWriteError
from trader_domain.risk_reservations import ReservationPhase, empty_ledger
from trader_domain.venue_models import VenueScope
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import ContractVenue, VenueId, venue_of

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable
    from pathlib import Path

    from trader.config.settings import Settings
    from trader.execution.engine import PlanInputs
    from trader.risk.prepared import PreparedEntry
    from trader.store.connection import WriterConnection
    from trader.sys.service.oms_runtime import OmsRuntime
    from trader_domain.clock import Clock
    from trader_domain.exec_journal import DispatchRecord


@dataclass(frozen=True)
class RecordsRig:
    risk: HandoffRig
    owner: AsyncOmsRuntime
    engine: ExecEngine
    records: NativeOrderRecords

    @property
    def key(self) -> DispatchKey:
        return DispatchKey(self.risk.world.intents[0].intent_id, DispatchPurpose.PRIMARY, 0, 0)


@asynccontextmanager
async def compose_records(  # noqa: PLR0913 -- Preserve legacy fixture inputs and actual shared-intake/scoped-builder controls.
    config: Settings,
    risk: HandoffRig,
    *,
    boot_id: str | None = None,
    gate_factory: Callable[[Clock], SignedVenueClient] | None = None,
    evaluate: bool = True,
    plans: PlanInputs | None = None,
    intake: IntentIntake | None = None,
    additional_scopes: tuple[VenueScope, ...] = (),
) -> AsyncIterator[RecordsRig]:
    actual_boot = read_boot_id() if boot_id is None else boot_id
    intent = risk.world.intents[0]
    intake = IntentIntake(risk.engine) if intake is None else intake
    assert intake._risk_gate is risk.engine
    if evaluate:
        answer = await intake.evaluate(intent, OccupiedInstruments({}))
        assert answer.answer is not None
        assert answer.answer.approval is not None
    engines: list[ExecEngine] = []
    records: list[NativeOrderRecords] = []

    def open_inputs(settings: Settings, store: ExecutionStoreRuntime) -> ExecutionInputs:
        assert settings is config
        assert store is risk.runtime
        scope = VenueScope(book=intent.book, venue_id=venue_of(intent.venue), segment=intent.venue)
        row = row_for(scope.segment, WriteOperation.ORDER_NEW)
        client = (
            SignedVenueClient(store.clock, profile_source=None, live_lock=None)
            if gate_factory is None
            else gate_factory(store.clock)
        )
        face = compose_trade_face(
            scope,
            store.clock,
            gate=client,
            registry=RegistryInput(RegistryData(RegistryBinding(row, PIN)), PIN),
            contexts=StoreDispatchContexts(store.journal, boot_id=actual_boot, bounds=BOUNDS),
            governor=RateGovernor(
                {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)}, store.clock, WeightBudget
            ),
        )
        source = NativeOrderRecords(settings, store, risk.durable, face, boot_id=actual_boot)
        records.append(source)
        admission = NativeEntryAdmission(store, risk.engine, publication(risk))

        def build(native: OmsRuntime) -> ExecEngine | tuple[ExecEngine, ...]:
            engine = ExecEngine(
                clock=store.clock,
                journal=native._journal,
                writes=face,
                rows=WRITE_TABLE,
                admission=admission,
                plans=NativePlans(risk) if plans is None else plans,
                uncertainty=Uncertainty(),
                orders=source,
                oms=native._oms,
                outcomes=native._publication,
                occupancy=Vacant(),
                intake=intake,
                timing=TIMING,
                boot_id=actual_boot,
            )
            engines.append(engine)
            if not additional_scopes:
                return engine
            for scope in additional_scopes:
                actual = RecordsRig(risk, owner, engine, source)
                engines.append(additional_native_engine(actual, scope))
            return tuple(engines)

        return ExecutionInputs(risk.durable, build)

    factory = ExecutionFactory(open_inputs)
    owner = factory.create(config, risk.runtime)
    try:
        await owner.start()
        factory.bind(owner)
        assert len(records) == 1
        assert len(engines) == 1 + len(additional_scopes)
        yield RecordsRig(risk, owner, engines[0], records[0])
    finally:
        await owner.reap()
        assert owner.physical_reaped
        assert owner.disposal_ready
        assert not risk.runtime._closed


def snapshot(rig: RecordsRig) -> OrderMachineRow:
    row = rig.risk.runtime.core_writer.call(
        lambda writer: load_row(
            writer, OrderMachineRow, (key_text(rig.key),), rig.risk.runtime.clock
        )
    )
    assert row is not None
    return row


async def commit_created(rig: RecordsRig) -> DispatchRecord:
    admission = rig.engine._admission
    assert type(admission) is NativeEntryAdmission
    async with admission.admit(rig.risk.world.intents[0]) as admitted:
        assert admitted.approval is not None
        original = dispatch_data(admitted._prepared)
        record = replace(
            original,
            tx2_boot_id=rig.engine._boot_id,
            horizon_local_ns=stored_horizon_ns(DEADLINE, TIMING, BOUNDS),
        )
        assert rig.records.commit(admitted, record) is None
        return record


@pytest.mark.parametrize("claimed", [False, True])
def test_actual_engine_consumes_native_snapshot_and_closed_client_never_mints_signing(
    tmp_path: Path, *, claimed: bool
) -> None:
    config = settings_at(tmp_path / "settings-DATA")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = cast("ManualClock", risk.runtime.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)

        async def run() -> None:
            async with compose_records(config, risk) as rig:
                deadline = DEADLINE if claimed else START_MONO
                report = await rig.engine.submit(risk.world.intents[0], deadline_ns=deadline)
                row = await asyncio.to_thread(snapshot, rig)
                current = decode_order(row.current_json)
                assert report.order_state is OrderState.REJECTED
                assert report.status is (ExecStatus.RECORDED if claimed else ExecStatus.NOT_SENT)
                assert current.state is OrderState.REJECTED
                assert row.stage == "SETTLED"
                assert current.fills_cursor is None
                assert current.pre_dispatch_position is None
                assert row.signed_ts_ms is None
                assert current.sent_exchange_ms is None
                assert (row.claim_mono_ns is not None) is claimed
                assert (current.sent_mono_ns is not None) is claimed
                assert risk.runtime.journal.dispatch_state(rig.key) == (
                    "OUTCOME" if claimed else "NOT_SENT"
                )
                state = risk.durable.repository.read(RiskBook.LIVE)
                assert state is not None
                assert state.ledger.items[0].phase is ReservationPhase.RELEASED
                assert state.ledger.items[0].retained_units == 0
                # The producer refuses a synchronous main-loop read, including
                # a copied owner; neither can turn caller DATA into a native read.
                with pytest.raises(ValueError, match="ORDER_RECORDS_ACTUAL_A_WORKER_REQUIRED"):
                    rig.records.order(rig.key)
                copied = copy.copy(rig.records)
                with pytest.raises(ValueError, match="ORDER_RECORDS_NATIVE_BINDING_CHANGED"):
                    copied.order(rig.key)
                with pytest.raises(ExecEngineError, match="EXEC_RESUME_AFTER_SUBMIT"):
                    await rig.engine.resume()
                assert await asyncio.to_thread(snapshot, rig) == row

        asyncio.run(run())


@pytest.mark.parametrize("claimed", [False, True])
def test_data_boot_simulation_reopened_owner_resumes_only_created_and_never_resends_sent(  # noqa: PLR0915 -- One complete historical-DATA and actual reopened-owner witness.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, claimed: bool
) -> None:
    """TEST_DATA_BOOT_SIMULATION, never an actual reboot or Clock-epoch proof.

    Only manufacturing historical DATA substitutes the fixed boot observer.
    The actual observer is restored before new constructor/startup executes.
    No UID/peer/Clock/prod API is replaced and no effect is retried.
    """
    config = settings_at(tmp_path / "settings-DATA")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = cast("ManualClock", risk.runtime.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)

        async def run() -> None:
            kernel_boot = read_boot_id()
            native_boot_observer = machine_module.read_boot_id
            historical_boot = "11111111-1111-1111-1111-111111111111"
            assert historical_boot != kernel_boot
            with monkeypatch.context() as data_history:
                data_history.setattr(records_module, "read_boot_id", lambda: historical_boot)
                data_history.setattr(machine_module, "read_boot_id", lambda: historical_boot)
                async with compose_records(config, risk, boot_id=historical_boot) as first:
                    record = await commit_created(first)
                    if claimed:
                        assert risk.runtime.journal.claim_sent(record)
                    original = await asyncio.to_thread(snapshot, first)
            assert vars(records_module)["read_boot_id"] is read_boot_id
            assert machine_module.read_boot_id is native_boot_observer
            assert read_boot_id() == kernel_boot
            prior_financial = risk.durable.repository.financial_snapshot()
            risk.runtime.close()
            later = ExecutionStoreRuntime(
                ManualClock(risk.world.inputs.now_utc_ns),
                journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
            try:
                later.open_writer(
                    core_database_settings(directory, busy_timeout_ms=500),
                    wait_for_dead_holder=True,
                )
                financial = DurableRiskPublication(
                    later.core_writer,
                    states=(risk.world.state,),
                    ledgers=(empty_ledger(RiskBook.LIVE),),
                    clock_config=replace(clock_config(risk.world), clock=later.clock),
                )
                source = HandoffSource(risk.world, financial.repository)
                restored_risk = RiskEngine(financial.repository, source, release_sha256=RELEASE)
                restored = HandoffRig(later, financial, restored_risk, risk.world)
                assert financial.repository.financial_snapshot() == prior_financial
                async with compose_records(config, restored, evaluate=False) as second:
                    reports = await second.engine.resume()
                    assert len(reports) == 1
                    after = await asyncio.to_thread(snapshot, second)
                    assert after.boot_id == original.boot_id
                    assert after.baseline_json == original.baseline_json
                    assert after.original_horizon_mono_ns == original.original_horizon_mono_ns
                    if claimed:
                        assert reports[0].status is ExecStatus.UNKNOWN_OUTCOME
                        assert after == original
                        assert later.journal.dispatch_state(second.key) == "SENT"
                        assert financial.repository.financial_snapshot() == prior_financial
                    else:
                        assert reports[0].status is ExecStatus.NOT_SENT
                        assert reports[0].order_state is OrderState.REJECTED
                        assert decode_order(after.current_json).state is OrderState.REJECTED
                        assert after.claim_mono_ns is None
                        assert after.signed_ts_ms is None
                        assert later.journal.dispatch_state(second.key) == "NOT_SENT"
                    assert second.records._recovery_task is None
                    assert second.records._machine._recovery_token is None
                    assert not source.calls
            finally:
                later.close()

        asyncio.run(run())


def test_actual_owned_startup_read_keeps_loop_live_excludes_primary_and_survives_cancel(  # noqa: PLR0915 -- Keep the actual callback, cancellation and physical-reap oracles together.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = settings_at(tmp_path / "settings-DATA")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    entered, release = Event(), Event()
    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = cast("ManualClock", risk.runtime.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)

        async def run() -> None:
            async with compose_records(config, risk) as rig:
                await commit_created(rig)
                original = rig.records._machine._read_owned

                def hold_after_actual_read(token: object, key: DispatchKey) -> object:
                    returned = original(token, key)
                    entered.set()
                    assert release.wait(3)
                    return returned

                with monkeypatch.context() as fault:
                    fault.setattr(rig.records._machine, "_read_owned", hold_after_actual_read)
                    task = asyncio.create_task(rig.engine.resume())
                    closing: asyncio.Task[None] | None = None
                    try:
                        assert await asyncio.to_thread(entered.wait, 3)
                        assert not task.done()
                        before = await asyncio.to_thread(snapshot, rig)
                        for _ in range(5):
                            await asyncio.sleep(0)
                        assert not task.done()
                        with pytest.raises(RuntimeError, match="ASYNC_OMS_EXCLUSIVE_STARTUP_HELD"):
                            await rig.engine.submit(risk.world.intents[0], deadline_ns=DEADLINE)
                        task.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await task
                        retained_task = rig.records._recovery_task
                        retained_token = rig.records._machine._recovery_token
                        assert retained_task is task
                        assert retained_token is not None
                        closing = asyncio.create_task(rig.owner.reap())
                        await asyncio.sleep(0)
                        assert not closing.done()
                        before_reap = rig.owner.physical_reaped
                        assert not before_reap
                        assert not risk.runtime._closed
                        assert await asyncio.to_thread(snapshot, rig) == before
                        release.set()
                        await closing
                        assert rig.owner.physical_reaped
                        assert rig.records._recovery_task is None
                        assert rig.records._machine._recovery_token is None
                        assert await asyncio.to_thread(snapshot, rig) == before
                    finally:
                        release.set()
                        await asyncio.gather(task, return_exceptions=True)
                        if closing is not None:
                            await closing

        asyncio.run(run())


def test_actual_constructor_rejects_foreign_boot_without_publishing_a_primary_binding(
    tmp_path: Path,
) -> None:
    config = settings_at(tmp_path / "settings-DATA")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        before = risk.durable.repository.financial_snapshot()

        async def run() -> None:
            foreign = "11111111-1111-1111-1111-111111111111"
            assert foreign != read_boot_id()
            with pytest.raises(ValueError, match="ORDER_RECORDS_NATIVE_KERNEL_BOOT_REQUIRED"):
                async with compose_records(config, risk, boot_id=foreign, evaluate=False):
                    raise AssertionError("foreign constructor must not yield a composition")
            assert risk.durable._store._machine is None
            assert risk.runtime.journal.load_keys() == ()
            assert risk.durable.repository.financial_snapshot() == before

        asyncio.run(run())


def test_actual_owned_task_cannot_borrow_primary_claim_owner_for_system_record(
    tmp_path: Path,
) -> None:
    from trader_domain.exec_journal import JournalConflictError  # noqa: PLC0415

    config = settings_at(tmp_path / "settings-DATA")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = risk.runtime.clock
        assert type(clock) is ManualClock
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)

        async def run() -> None:
            async with compose_records(config, risk) as rig:
                record = await commit_created(rig)
                foreign = replace(record, key=replace(record.key, purpose=DispatchPurpose.CLEANUP))
                before = await asyncio.to_thread(snapshot, rig)
                financial = risk.durable.repository.financial_snapshot()
                rig.owner.enter_primary(rig.engine)
                try:
                    with pytest.raises(ValueError, match="ASYNC_OMS_ACTUAL_CLAIM_SCOPE_REQUIRED"):
                        await rig.records.claim_sent_async(foreign, deadline_ns=DEADLINE)
                    journal = rig.records._native
                    assert journal is not None
                    with pytest.raises(
                        JournalConflictError, match="DB_ACTUAL_RETAINED_CLAIM_REQUIRED"
                    ):
                        await asyncio.to_thread(
                            journal._journal._claim_sent_owned, rig.records._token, foreign
                        )
                    assert not rig.owner._claims.uncollected
                    assert rig.records._data._reply is None
                    assert rig.records._data._active is None
                    assert await asyncio.to_thread(snapshot, rig) == before
                    assert before.stage == "CREATED"
                    assert risk.durable.repository.financial_snapshot() == financial
                    assert risk.runtime.journal.dispatch_state(foreign.key) is None
                finally:
                    rig.owner.leave(rig.engine)

        asyncio.run(run())


@pytest.mark.parametrize("rollback", [False, True])
def test_plan_origin_metadata_commits_or_rolls_back_with_actual_native_tx1(  # noqa: PLR0915 -- One actual transaction and unconditional owner retirement witness.
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, rollback: bool
) -> None:
    """Private DATA staging/storage witness; not NativeMarketPlans or factory acceptance."""
    config = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = risk.runtime.clock
        assert type(clock) is ManualClock
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)

        async def run() -> None:  # noqa: PLR0915 -- Preserve the complete native admission/commit/rollback lifetime.
            from trader_domain.guard_wire import GateOrigin  # noqa: PLC0415 -- New storage-only witness.
            from trader_domain.risk_verdict import ApprovedOrderIntent  # noqa: PLC0415

            async with compose_records(config, risk) as current:
                intent = risk.world.intents[0]
                approval = await current.engine._preconditions(intent)
                assert type(approval) is ApprovedOrderIntent
                stored = await current.engine._stored(
                    GateOrigin(intent.origin.value),
                    approval,
                    current.key,
                    DEADLINE,
                    partial(current.engine._entry_request, approval, DEADLINE),
                )
                assert not isinstance(stored, RiskCode)
                planned = await current.engine._plans.inputs(
                    approval, current.key, deadline_ns=DEADLINE
                )
                assert planned is not None
                spec, facts = planned

                def encoded(value: object) -> str:
                    return canonical_bytes(
                        loads_strict(TypeAdapter(type(value)).dump_json(value, warnings="error"))
                    ).decode("ascii")

                origin = canonical_bytes(
                    {
                        "format": "trader.native-plan-origin.v1",
                        "approval_json": encoded(approval),
                        "spec_json": encoded(spec),
                        "facts_json": encoded(facts),
                        "request_json": encoded(stored.request),
                        "record_json": canonical_bytes(stored.record.body()).decode("ascii"),
                    }
                )
                source = current.records
                machine = source._machine
                assert stored.record.client_id is not None
                assert stored.record.quantity is not None
                seed = OrderRecord(
                    scope=stored.record.scope,
                    key=stored.record.instrument,
                    family=stored.record.family,
                    client_id=stored.record.client_id,
                    quantity=stored.record.quantity,
                    settle_window_ns=source._settle_ms * 1_000_000,
                    fills_cursor=None,
                    pre_dispatch_position=None,
                    state=OrderState.CREATED,
                )
                before = risk.durable.repository.financial_snapshot()
                failure = RuntimeError("DECLARED_AFTER_NATIVE_ORIGIN_APPEND")
                written: list[bytes] = []
                original_create = machine.create_pending

                def fail_after_actual_append(
                    writer: WriterConnection,
                    command: _Primary,
                    financial_head: str,
                ) -> None:
                    # DATA fault seam delegates the actual native writer/transaction first.
                    original_create(writer, command, financial_head)
                    actual = machine._plan_origin_pending(writer, current.key)
                    assert actual is not None
                    written.append(actual.encode("ascii"))
                    raise failure

                async with current.engine._admission.admit(intent) as admitted:
                    assert type(admitted) is NativeAdmittedEntry
                    staged = machine._stage_plan_origin(
                        source._token, admitted._prepared, stored.record, seed, origin
                    )
                    try:
                        if rollback:
                            with monkeypatch.context() as changed:
                                changed.setattr(machine, "create_pending", fail_after_actual_append)
                                with pytest.raises(AuditWriteError) as caught:
                                    source.commit(admitted, stored.record)
                                assert caught.value.__cause__ is failure
                        else:
                            assert source.commit(admitted, stored.record) is None
                    finally:
                        machine._retire_plan_origin(staged)
                retained = await asyncio.to_thread(machine._plan_origin_owned, current.key)
                if rollback:
                    assert written == [origin]
                    assert retained is None
                    assert risk.durable.repository.financial_snapshot() == before
                    assert await asyncio.to_thread(risk.runtime.journal.record, current.key) is None
                else:
                    assert retained == origin
                    assert risk.durable.repository.financial_snapshot() != before
                    assert (await asyncio.to_thread(snapshot, current)).stage == "CREATED"
                assert machine._plan_origin is None
                assert machine._primary is None

        asyncio.run(run())


def test_actual_native_market_plan_origin_reaches_same_tx1_and_keeps_original_reference(  # noqa: PLR0915 -- Keep actual producer, native TX1 and complete owner retirement in one witness.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Real restored producers/Store with public scripted market and Guard DATA.

    This is no Root registry, native SafeBox Guard, LIVE permission or default
    RuntimeInputs readiness proof. The original Risk/Engine/admission/TX1 run.
    """
    from tests.unit.marketdata.support import mark_event, receipt_at, tick, top_event  # noqa: PLC0415
    from tests.unit.risk.fakes import StaticGuard, StaticLeverage  # noqa: PLC0415
    from tests.unit.risk.test_collector import _terms  # noqa: PLC0415
    from tests.unit.service.test_binance_capabilities import _native_parts, _publish_data  # noqa: PLC0415
    from tests.unit.service.test_runtime_inputs import _predispatch_projection_data  # noqa: PLC0415
    from trader.marketdata.state import SourceClass  # noqa: PLC0415
    from trader.risk.inputs import GuardSources, OwnedInstruments, read_guard  # noqa: PLC0415
    from trader.store.repos.native import intent_copy  # noqa: PLC0415
    from trader.sys.service.runtime_inputs import NativeMarketPlans  # noqa: PLC0415
    from trader.sys.service.sbox_channel import NativeImageRegistry  # noqa: PLC0415
    from trader_domain.exec_journal import DispatchRecord  # noqa: PLC0415
    from trader_domain.exec_plan import PlanFacts  # noqa: PLC0415
    from trader_domain.guard_wire import GuardFacts  # noqa: PLC0415
    from trader_domain.risk_intent import parse_intent_json  # noqa: PLC0415
    from trader_domain.risk_records import plain_object  # noqa: PLC0415
    from trader_domain.risk_verdict import ApprovedOrderIntent  # noqa: PLC0415
    from trader_domain.venue_models import VenuePosition  # noqa: PLC0415
    from trader_domain.venues import InstrumentKey  # noqa: PLC0415

    _publish_data(monkeypatch)  # DATA file seam, explicitly not Root source custody.
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(
        directory, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
    ) as baseline:
        # Choose the original legal LIMIT/IOC input before evaluation/approval.
        # Actual Binance capability evidence does not establish GTD support.
        intent_data = plain_object(intent_copy(baseline.world.intents[0]))
        assert isinstance(intent_data, dict)
        intent_data["time_in_force"] = "IOC"
        initial = baseline.world.intents[0]
        original_market = next(
            row
            for row in baseline.world.inputs.markets
            if row.key == InstrumentKey(initial.venue, initial.symbol)
        )
        original_top = original_market.liquidity.top
        assert original_top is not None
        # The initial IOC must reach its own original captured ask. No market,
        # approval, limit or clock input is changed after Risk evaluates it.
        intent_data["entry_price"] = str(original_top.best_ask)
        original = replace(
            baseline,
            world=replace(
                baseline.world,
                intents=(parse_intent_json(canonical_bytes(intent_data)),),
            ),
        )
        clock = original.runtime.clock
        assert type(clock) is ManualClock
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)

        async def run() -> None:  # noqa: PLR0915 -- Keep complete native producer preflight and original cleanup together.
            async with _native_parts(tmp_path / "market", original, prepare_risk=True) as (
                capabilities,
                _clock,
            ):
                bundle, source, hub = (
                    capabilities._bundle,
                    capabilities._source,
                    capabilities._hub,
                )
                financial = bundle.financial
                assert type(financial) is DurableRiskPublication
                # Risk and planning consume the SAME genuinely published native
                # spec before evaluation. Historical fixture timestamps are not
                # rewritten, nor are captured filters altered to make approval.
                key = InstrumentKey(
                    original.world.intents[0].venue, original.world.intents[0].symbol
                )
                captured = source.reader.capture_risk_listing(key.segment)
                assert captured is not None
                native_spec = OwnedInstruments(bundle.repository.market_source()).instrument(key)
                assert native_spec is not None
                assert native_spec == captured.listing.spec(key.symbol)
                historical_spec = original.world.inputs.instrument(key)
                assert historical_spec is not None
                assert native_spec.model_dump(
                    exclude={"as_of_utc_ns"}
                ) == historical_spec.model_dump(exclude={"as_of_utc_ns"})
                consumed_world = replace(
                    original.world,
                    inputs=original.world.inputs.model_copy(
                        update={
                            "instruments": tuple(
                                native_spec if item.key == key else item
                                for item in original.world.inputs.instruments
                            )
                        }
                    ),
                )
                actual = HandoffRig(
                    original.runtime,
                    financial,
                    RiskEngine(
                        bundle.repository,
                        HandoffSource(consumed_world, bundle.repository),
                        release_sha256=RELEASE,
                    ),
                    consumed_world,
                )
                intent = actual.world.intents[0]
                market = next(
                    row
                    for row in actual.world.inputs.markets
                    if row.key == InstrumentKey(intent.venue, intent.symbol)
                )
                assert market.mark is not None
                assert market.liquidity.top is not None
                original_reference = market.mark.mark_price
                event_ms = clock.now_utc_ns() // 1_000_000
                hub._store.apply_book_top(
                    top_event(
                        symbol=intent.symbol,
                        event_ms=event_ms,
                        bid=str(market.liquidity.top.best_bid),
                        ask=str(market.liquidity.top.best_ask),
                    ),
                    receipt_at(clock),
                    source_class=SourceClass.REALTIME,
                    connection="fstream/public",
                )
                hub._store.apply_mark(
                    mark_event(
                        tick(symbol=intent.symbol, event_ms=event_ms, mark=original_reference)
                    ),
                    receipt_at(clock),
                    connection="fstream/market",
                )
                policy = actual.world.policy_of(intent)
                assert policy.ceiling is not None
                assert type(policy.guard) is GuardFacts
                assert policy.guard_leverage is not None
                guard_data = StaticGuard(view=policy.ceiling, snapshot=policy.guard)
                registry_source = capabilities._registry.source
                assert type(registry_source) is NativeImageRegistry
                settings = registry_source._settings
                actual_intake = IntentIntake(actual.engine)
                async with _predispatch_projection_data(
                    monkeypatch, settings, actual.runtime, financial, key
                ) as (projection, read_calls):
                    plans = NativeMarketPlans(
                        settings,
                        bundle,
                        source,
                        hub,
                        scope=capabilities._scope,
                        intake=actual_intake,
                        capabilities=capabilities,
                        guards=GuardSources(
                            live_ceilings=guard_data,
                            live_facts=guard_data,
                            live_leverage=StaticLeverage(
                                {policy.guard_leverage.key: policy.guard_leverage}
                            ),
                        ),
                        terms=_terms(policy),
                        projection=projection,
                    )
                    async with compose_records(
                        settings, actual, plans=plans, intake=actual_intake
                    ) as current:
                        assert current.engine._plans is plans
                        assert current.records._financial is bundle.financial
                        held = actual_intake.latest(intent)
                        assert held is not None
                        assert held.answer is not None
                        approved = held.answer.approval
                        assert approved is not None
                        assert plans._held_result(approved) is held
                        assert plans._instruments.instrument(key) == native_spec
                        assert actual.world.inputs.instrument(key) is native_spec
                        view = hub.view.symbol(intent.symbol)
                        assert view is not None
                        assert view.mark is not None
                        assert view.top is not None
                        assert view.record.venue is intent.venue
                        now = plans._corrected.now_utc_ns()
                        assert now is not None
                        assert now < approved.valid_until_utc_ns
                        assert clock.monotonic_ns() < DEADLINE
                        assert view.mark_received_mono_ns is not None
                        assert view.top_received_mono_ns is not None
                        assert (
                            0
                            <= clock.monotonic_ns() - view.mark_received_mono_ns
                            <= (hub._policy.max_age_mark_ms * 1_000_000)
                        )
                        top_age = (
                            hub._policy.max_age_book_top_throttled_ms
                            if view.top_throttled
                            else hub._policy.max_age_book_top_ms
                        )
                        assert (
                            0
                            <= clock.monotonic_ns() - view.top_received_mono_ns
                            <= top_age * 1_000_000
                        )
                        capabilities._check_graph()
                        selection = read_guard(
                            approved.book,
                            live_ceilings=plans._guards.live_ceilings,
                            live_facts=plans._guards.live_facts,
                            live_leverage=plans._guards.live_leverage,
                            virtual_guard=None,
                        ).select(now_utc_ns=now, max_age_ns=plans._terms.max_guard_age_ns)
                        assert selection.guard is not None
                        assert selection.entry_cap_bps(approved.family) is not None
                        assert plans._held_result(approved) is held
                        original_stage = current.records._machine._stage_plan_origin

                        def stage(
                            token: object,
                            prepared: PreparedEntry,
                            record: DispatchRecord,
                            order: OrderRecord,
                            origin: bytes,
                            *,
                            retained_read_context: object | None = None,
                        ) -> machine_module._PlanOrigin:
                            # Complete genuine native frame, changing ONLY the
                            # registered opaque reference. A DTO/shell is no issuer.
                            with pytest.raises(
                                machine_module.OrderMachineError,
                                match="NATIVE_READ_CONTEXT_REQUIRED",
                            ):
                                original_stage(
                                    token,
                                    prepared,
                                    record,
                                    order,
                                    origin,
                                    retained_read_context=object(),
                                )
                            assert current.records._machine._plan_origin is None
                            return original_stage(
                                token,
                                prepared,
                                record,
                                order,
                                origin,
                                retained_read_context=retained_read_context,
                            )

                        monkeypatch.setattr(current.records._machine, "_stage_plan_origin", stage)
                        report = await current.engine.submit(intent, deadline_ns=DEADLINE)
                        assert report.intent_id == intent.intent_id
                        encoded = await asyncio.to_thread(
                            current.records._machine._plan_origin_owned, current.key
                        )
                        # Enum-only refusal context; never dump financial/authority values.
                        latest = actual_intake.latest(intent)
                        verdict = (
                            None
                            if latest is None or latest.answer is None
                            else latest.answer.verdict
                        )
                        assert encoded is not None, (
                            report.status.value,
                            None if report.code is None else report.code.value,
                            None if verdict is None else verdict.decision.value,
                            ()
                            if verdict is None
                            else tuple(code.value for code in verdict.reason_codes),
                        )
                        payload = loads_strict(encoded)
                        assert isinstance(payload, dict)
                        assert payload["format"] == "trader.native-plan-origin.v2"
                        facts = TypeAdapter(PlanFacts).validate_json(
                            payload["facts_json"], strict=True
                        )
                        approved = ApprovedOrderIntent.model_validate_json(payload["approval_json"])
                        approved.verify()
                        assert facts.reference_price == original_reference
                        assert facts.dispatch_key == current.key
                        assert approved.intent_id == intent.intent_id
                        assert facts.capabilities.scope == capabilities._scope
                        read_context = loads_strict(payload["read_context_json"].encode("ascii"))
                        assert isinstance(read_context, dict)
                        assert set(payload) == {
                            "format",
                            "approval_json",
                            "spec_json",
                            "facts_json",
                            "request_json",
                            "record_json",
                            "read_context_json",
                        }
                        assert set(read_context) == {
                            "format",
                            "dispatch_key",
                            "request_sha256",
                            "boot_id",
                            "position_json",
                            "fills_cursor",
                            "fills_until_ms",
                            "pre_fill_ids",
                            "position_received_mono_ns",
                            "fills_received_mono_ns",
                            "position_result_sha256",
                            "fills_result_sha256",
                        }
                        assert read_context["dispatch_key"] == key_text(current.key)
                        assert read_context["fills_cursor"] == read_calls[-1][1]["startTime"]
                        assert read_context["fills_until_ms"] == int(read_calls[-1][1]["endTime"])
                        assert read_context["pre_fill_ids"] == []
                        persisted = await asyncio.to_thread(
                            current.records._machine.read, current.key
                        )
                        assert persisted.fills_cursor == read_context["fills_cursor"]
                        assert persisted.pre_dispatch_position == TypeAdapter(
                            VenuePosition
                        ).validate_json(read_context["position_json"], strict=True)
                        assert current.records._machine._plan_origin is None
                        assert not plans._dispatch_reads
                        # Exact legacy six-field codec stays readable; it does not
                        # retrofill any historical None baseline or grant custody.
                        legacy = {
                            key: value
                            for key, value in payload.items()
                            if key != "read_context_json"
                        }
                        legacy["format"] = "trader.native-plan-origin.v1"
                        record = DispatchRecord.from_body(
                            loads_strict(payload["record_json"].encode("ascii"))
                        )
                        encoded_legacy = canonical_bytes(legacy)
                        assert (
                            machine_module._validated_plan_origin(
                                encoded_legacy, record, approved
                            ).encode("ascii")
                            == encoded_legacy
                        )
                        legacy_document = loads_strict(encoded_legacy)
                        assert isinstance(legacy_document, dict)
                        assert legacy_document["format"] == "trader.native-plan-origin.v1"
                        task = asyncio.current_task()
                        assert task not in plans._planned
                        assert task not in plans._origins
                        clock.advance_ns(1)
                        hub._store.apply_mark(
                            mark_event(
                                tick(
                                    symbol=intent.symbol,
                                    event_ms=event_ms + 1,
                                    mark=original_reference + 1,
                                )
                            ),
                            receipt_at(clock),
                            connection="fstream/market",
                        )
                        assert (
                            await asyncio.to_thread(
                                current.records._machine._plan_origin_owned, current.key
                            )
                            == encoded
                        )

        asyncio.run(run())


def additional_native_engine(current: RecordsRig, scope: VenueScope) -> ExecEngine:
    """Actual keyless native face; test market/risk remains explicitly fixture DATA."""
    runtime, original = current.owner, current.engine
    store = current.risk.runtime
    row = row_for(scope.segment, WriteOperation.ORDER_NEW)
    face = compose_trade_face(
        scope,
        store.clock,
        gate=SignedVenueClient(store.clock, profile_source=None, live_lock=None),
        registry=RegistryInput(RegistryData(RegistryBinding(row, PIN)), PIN),
        contexts=StoreDispatchContexts(
            store.journal, boot_id=original._boot_id, bounds=original._bounds
        ),
        governor=RateGovernor(
            {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)},
            store.clock,
            WeightBudget,
        ),
    )
    native = runtime.native_composition()
    return ExecEngine(
        clock=store.clock,
        journal=native._journal,
        writes=face,
        rows=WRITE_TABLE,
        admission=original._admission,
        plans=NativePlans(current.risk),
        uncertainty=Uncertainty(),
        orders=current.records,
        oms=native._oms,
        outcomes=native._publication,
        occupancy=Vacant(),
        intake=original._intake,
        timing=TIMING,
        boot_id=original._boot_id,
    )


def test_two_actual_native_engines_share_one_machine_but_recovery_is_scope_owned(  # noqa: PLR0915 -- Keep actual shared ownership, scope refusal and complete retirement in one witness.
    tmp_path: Path,
) -> None:
    """Actual native registration/recovery; no market approval or keyed send claim."""
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = cast("ManualClock", risk.runtime.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)

        async def scenario() -> None:  # noqa: PLR0915 -- One complete actual actor/TX1/recovery/cleanup lifetime.
            scope = VenueScope(
                book=risk.world.intents[0].book,
                venue_id=VenueId.BINANCE,
                segment=ContractVenue.COIN_M,
            )
            async with compose_records(settings, risk, additional_scopes=(scope,)) as current:
                # The direct native TX1 fixture uses the exact registered task
                # lifetime that the original Engine wraps around its operation.
                current.owner.enter_primary(current.engine)
                try:
                    record = await commit_created(current)
                finally:
                    current.owner.leave(current.engine)
                assert record.scope != scope
                other = current.owner._engine_scopes[scope]
                machine, token = current.records._machine, current.records._token
                assert current.owner._registration_closed
                assert other._orders is current.records
                assert other._machine_port is current.records
                assert current.records._machine is machine
                assert current.records._token is token
                first = current.records._actors[current.engine]
                second = current.records._actors[other]
                assert first.data is not second.data
                assert first.data._signed_slot is second.data._signed_slot
                assert first.data._signed_token is second.data._signed_token
                financial = risk.durable.repository.financial_snapshot()
                assert await other.resume() == ()
                stored = await asyncio.to_thread(snapshot, current)
                assert stored.stage == "CREATED"
                assert risk.durable.repository.financial_snapshot() == financial
                current.owner.enter_system(other)
                try:
                    assert current.owner.task_engine() is other
                    current.owner.enter_system(other)
                    try:
                        with pytest.raises(RuntimeError, match="ASYNC_OMS_NESTED_ACTOR_CHANGED"):
                            current.owner.enter_system(current.engine)
                    finally:
                        current.owner.leave(other)
                    assert current.owner.task_engine() is other
                finally:
                    current.owner.leave(other)
                with pytest.raises(RuntimeError, match="ASYNC_OMS_OWNED_ACTOR_REQUIRED"):
                    current.owner.task_engine()
                from tests.unit.execution.test_order_table import native as native_evidence  # noqa: PLC0415
                from trader_domain.exchange_models import OrderStatus  # noqa: PLC0415
                from trader_domain.exec_machine import EvidenceSource  # noqa: PLC0415

                order = await asyncio.to_thread(current.records._machine.read, record.key)
                evidence = native_evidence(
                    order, OrderStatus.NEW, source=EvidenceSource.QUERY, exchange_ms=1000
                )
                with pytest.raises(RuntimeError, match="ASYNC_OMS_OWNED_ACTOR_REQUIRED"):
                    await current.owner.acknowledge(record.key, order, evidence)
                assert not current.owner._acks.uncollected
                assert risk.durable.repository.financial_snapshot() == financial
                assert current.owner._users == {}

        asyncio.run(scenario())


@pytest.mark.parametrize("new_scope", [False, True])
def test_duplicate_native_scope_refuses_without_replacing_original_actor(
    tmp_path: Path,
    *,
    new_scope: bool,
) -> None:
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = cast("ManualClock", risk.runtime.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)

        async def scenario() -> None:
            async with compose_records(settings, risk) as current:
                actor = current.records._actors[current.engine]
                scope = (
                    actor.scope.model_copy(update={"segment": ContractVenue.COIN_M})
                    if new_scope
                    else actor.scope
                )
                duplicate = additional_native_engine(current, scope)
                with pytest.raises(ValueError, match="ASYNC_OMS_NATIVE_ENGINE_REGISTRATION_CLOSED"):
                    current.owner.bind_engine(duplicate)
                assert current.records._actors == {current.engine: actor}
                assert duplicate._settlement is None
                assert duplicate._machine_port is None
                assert current.owner.task_engine() is current.engine
                current.records.check_engine(current.engine)

        asyncio.run(scenario())


def test_finite_native_builder_refuses_duplicate_scope_before_publication(
    tmp_path: Path,
) -> None:
    settings = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        clock = cast("ManualClock", risk.runtime.clock)
        clock.advance_ns(START_MONO)
        clock.step_utc_ns(-START_MONO)
        scope = VenueScope(
            book=risk.world.intents[0].book,
            venue_id=VenueId.BINANCE,
            segment=risk.world.intents[0].venue,
        )
        before = risk.durable.repository.financial_snapshot()

        async def scenario() -> None:
            with pytest.raises(ValueError, match="ASYNC_OMS_UNIQUE_NATIVE_SCOPE_REQUIRED"):
                async with compose_records(
                    settings, risk, evaluate=False, additional_scopes=(scope,)
                ):
                    raise AssertionError("duplicate actor must never be published")
            assert not risk.runtime._closed
            assert risk.durable.repository.financial_snapshot() == before

        asyncio.run(scenario())


def _unbound_native_records_face(risk: HandoffRig) -> object:
    """Original native face over declared registry/profile DATA; zero send capability."""
    scope = VenueScope(
        book=risk.world.intents[0].book,
        venue_id=VenueId.BINANCE,
        segment=risk.world.intents[0].venue,
    )
    row = row_for(scope.segment, WriteOperation.ORDER_NEW)
    return compose_trade_face(
        scope,
        risk.runtime.clock,
        gate=SignedVenueClient(risk.runtime.clock, profile_source=None, live_lock=None),
        registry=RegistryInput(RegistryData(RegistryBinding(row, PIN)), PIN),
        contexts=StoreDispatchContexts(risk.runtime.journal, boot_id=read_boot_id(), bounds=BOUNDS),
        governor=RateGovernor(
            {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)},
            risk.runtime.clock,
            WeightBudget,
        ),
    )


def test_native_orders_constructor_retains_held_writer_without_500ms_probe(tmp_path: Path) -> None:
    """Actual constructor/FULL owner wait, not a Core-loop or paired-loan permission."""
    from concurrent.futures import ThreadPoolExecutor  # noqa: PLC0415

    config = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    # This ONE runtime adapter is the intentional 500 ms timeout subject.
    # All other new functional fixtures retain the patient shared default.
    with native_machine_risk(directory, requested_leverage=1, journal_timeout_ms=500) as risk:
        face = _unbound_native_records_face(risk)
        assert type(face) is BinanceTradeFace
        owner = risk.runtime.intents.owner
        assert risk.runtime.journal_timeout_ms == 500
        entered, release, constructing = Event(), Event(), Event()
        financial = risk.durable.repository.financial_snapshot()

        def hold(writer: WriterConnection) -> None:
            assert writer is owner._writer
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

        def construct() -> NativeOrderRecords:
            constructing.set()
            return NativeOrderRecords(
                config, risk.runtime, risk.durable, face, boot_id=read_boot_id()
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            blocked = pool.submit(owner.call, hold)
            assert entered.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            pending = pool.submit(construct)
            try:
                assert constructing.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                # The historical public probe would finish with its own 500 ms
                # TimeoutError. This observer times out while the SAME real
                # constructor remains physically retained, then releases it.
                with pytest.raises(TimeoutError):
                    pending.result(timeout=0.75)
                assert not pending.done()
            finally:
                release.set()
            assert blocked.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000) is None
            records = pending.result(timeout=FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
        assert records._writer is owner
        assert records._clock is risk.runtime.clock
        assert records._machine.owner is owner
        assert records._contexts._owner is owner
        assert risk.durable._store._machine is records._machine
        assert risk.durable.repository.financial_snapshot() == financial
        with pytest.raises(ValueError, match="ORDER_RECORDS_NATIVE_RUNTIME_NOT_BOUND"):
            records._check()


def test_native_orders_constructor_refuses_writer_callback_before_public_runtime_lock(
    tmp_path: Path,
) -> None:
    """The constructor runs outside the paired loan, never takes runtime locks in Writer."""
    config = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        face = _unbound_native_records_face(risk)
        assert type(face) is BinanceTradeFace
        owner = risk.runtime.intents.owner
        before = risk.durable.repository.financial_snapshot()
        with pytest.raises(ValueError, match="ORDER_RECORDS_NATIVE_STARTUP_WORKER_REQUIRED"):
            owner.call(
                lambda _writer: NativeOrderRecords(
                    config, risk.runtime, risk.durable, face, boot_id=read_boot_id()
                ),
                wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
            )
        assert risk.durable._store._machine is None
        assert risk.durable.repository.financial_snapshot() == before


def test_native_orders_constructor_refuses_foreign_same_clock_public_store_owner(
    tmp_path: Path,
) -> None:
    """Only the actual Store owner changes; the real Clock and financial producer remain."""
    config = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        face = _unbound_native_records_face(risk)
        assert type(face) is BinanceTradeFace
        foreign = ExecutionStoreRuntime(
            risk.runtime.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
        )
        try:
            foreign_home = tmp_path / "foreign"
            foreign_home.mkdir(mode=0o700)
            foreign.open_writer(
                core_database_settings(foreign_home, busy_timeout_ms=500),
                wait_for_dead_holder=True,
            )
            assert foreign.clock is risk.runtime.clock
            assert foreign.intents.owner is not risk.runtime.intents.owner
            before = risk.durable.repository.financial_snapshot()
            with pytest.raises(ValueError, match="ORDER_RECORDS_ACTUAL_NATIVE_INPUTS_REQUIRED"):
                NativeOrderRecords(config, foreign, risk.durable, face, boot_id=read_boot_id())
            assert risk.durable._store._machine is None
            assert risk.durable.repository.financial_snapshot() == before
        finally:
            foreign.close()


def test_native_orders_constructor_refuses_closed_public_store(tmp_path: Path) -> None:
    from trader.store.writer_thread import WriterClosedError  # noqa: PLC0415

    config = settings_at(tmp_path / "settings")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with native_machine_risk(directory, requested_leverage=1) as risk:
        face = _unbound_native_records_face(risk)
        assert type(face) is BinanceTradeFace
        owner = risk.runtime.intents.owner
        risk.runtime.close()
        assert owner.closed
        with pytest.raises(WriterClosedError, match="EXECUTION_STORE_NOT_OPEN"):
            NativeOrderRecords(config, risk.runtime, risk.durable, face, boot_id=read_boot_id())
