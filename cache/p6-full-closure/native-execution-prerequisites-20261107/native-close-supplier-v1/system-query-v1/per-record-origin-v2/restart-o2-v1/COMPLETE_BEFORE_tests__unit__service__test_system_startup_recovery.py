"""Original native SYSTEM restart scan with real Clock/Writer and full dispatch history.

The closed keyless faces never authorize an exchange call. The historical rows
are declared DATA written by the original journal, not an account or LIVE proof.
This causal control is prepared against the original Engine/OMS, initially UNRUN.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, replace
from functools import partial
from threading import Event, Timer
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.adapters.binance.test_trade_face import PIN, RegistryData
from tests.unit.execution.e11_support import Vacant
from tests.unit.execution.test_engine import BOUNDS, TIMING, NativePlans, Uncertainty
from tests.unit.execution.test_native_tx1 import publication
from tests.unit.execution.test_reservations_handoff import (
    HandoffRig,
    HandoffSource,
    clock_config,
    live_world,
)
from tests.unit.risk.test_engine_evaluate import RELEASE
from tests.unit.service.test_app import settings_at
from trader.adapters.base.face_context import RegistryBinding, RegistryInput
from trader.adapters.base.sbox_client import SignedVenueClient
from trader.adapters.binance.budget import WeightBudget
from trader.adapters.binance.trade_endpoints import WRITE_TABLE, row_for
from trader.config.keys import EXEC_REPORT_WAIT_MS
from trader.config.rows import ActorRef, ConfigRow
from trader.config.settings import build_settings
from trader.config.vocab import ActorKind
from trader.execution.engine import (
    ExecEngine,
    _system_envelope,
    _system_operation,
    _SystemBinding,
)
from trader.execution.intake import IntentIntake
from trader.execution.rate import RateGovernor, VenueRatePolicy
from trader.execution.system import SystemReport, SystemStatus
from trader.risk.engine import RiskEngine
from trader.store import core_database_settings
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.power.boot import read_boot_id
from trader.sys.service.entry_admission import NativeEntryAdmission
from trader.sys.service.exec_wiring import compose_trade_face
from trader.sys.service.oms_runtime import AsyncOmsRuntime, ExecutionFactory, ExecutionInputs
from trader.sys.service.order_records import NativeOrderRecords
from trader.sys.service.production_ports import StoreDispatchContexts
from trader.sys.service.retained_job import RetainedJob
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.clock import SystemClock
from trader_domain.contract_family import ContractFamily
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.guard_wire import GateOrigin
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_reservations import empty_ledger
from trader_domain.venue_models import CancelRequest, OrderStore, VenueScope
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import ContractVenue, InstrumentKey, VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator
    from pathlib import Path

    from trader.config.settings import Settings
    from trader.store.connection import WriterConnection
    from trader.sys.service.oms_runtime import OmsRuntime
    from trader_domain.exec_journal import DispatchRecord


_HISTORY_ROWS = 20_000
_SETUP_BATCH_ROWS = 128


@contextmanager
def _real_clock_risk(directory: Path) -> Iterator[HandoffRig]:
    """Same concrete owners as native fixtures; no entry/clock approval is invented."""
    clock, world = SystemClock(), live_world()
    store = ExecutionStoreRuntime(clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        store.open_writer(core_database_settings(directory), wait_for_dead_holder=True)
        financial = DurableRiskPublication(
            store.core_writer,
            states=(world.state,),
            ledgers=(empty_ledger(RiskBook.LIVE),),
            clock_config=replace(clock_config(world), clock=clock),
        )
        risk = RiskEngine(
            financial.repository,
            HandoffSource(world, financial.repository),
            release_sha256=RELEASE,
        )
        yield HandoffRig(store, financial, risk, world)
    finally:
        store.close()


@dataclass(frozen=True, slots=True)
class _SystemActors:
    owner: AsyncOmsRuntime
    engine: ExecEngine
    foreign: ExecEngine
    records: NativeOrderRecords


@asynccontextmanager
async def _native_system_actors(
    settings: Settings, risk: HandoffRig
) -> AsyncIterator[_SystemActors]:
    """Original retained constructor and real sealed actors, never injected task state."""
    boot = read_boot_id()
    scopes = tuple(
        VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=segment)
        for segment in (ContractVenue.USD_M, ContractVenue.COIN_M)
    )
    engines: list[ExecEngine] = []
    retained: list[NativeOrderRecords] = []
    intake = IntentIntake(risk.engine)

    def open_inputs(config: Settings, store: ExecutionStoreRuntime) -> ExecutionInputs:
        assert config is settings
        assert store is risk.runtime
        governor = RateGovernor(
            {VenueId.BINANCE: VenueRatePolicy(2400, 0.5, 1200, 0.5)},
            store.clock,
            WeightBudget,
        )
        faces = tuple(
            compose_trade_face(
                scope,
                store.clock,
                gate=SignedVenueClient(store.clock, profile_source=None, live_lock=None),
                registry=RegistryInput(
                    RegistryData(
                        RegistryBinding(row_for(scope.segment, WriteOperation.ORDER_NEW), PIN)
                    ),
                    PIN,
                ),
                contexts=StoreDispatchContexts(store.journal, boot_id=boot, bounds=BOUNDS),
                governor=governor,
            )
            for scope in scopes
        )
        records = NativeOrderRecords(config, store, risk.durable, faces[0], boot_id=boot)
        retained.append(records)
        admission = NativeEntryAdmission(store, risk.engine, publication(risk))

        def build(native: OmsRuntime) -> tuple[ExecEngine, ...]:
            actors = tuple(
                ExecEngine(
                    clock=store.clock,
                    journal=native._journal,
                    writes=face,
                    rows=WRITE_TABLE,
                    admission=admission,
                    plans=NativePlans(risk),
                    uncertainty=Uncertainty(),
                    orders=records,
                    oms=native._oms,
                    outcomes=native._publication,
                    occupancy=Vacant(),
                    intake=intake,
                    timing=TIMING,
                    boot_id=boot,
                    system=native._journal,
                )
                for face in faces
            )
            engines.extend(actors)
            return actors

        return ExecutionInputs(risk.durable, build)

    factory = ExecutionFactory(open_inputs)
    owner = factory.create(settings, risk.runtime)
    try:
        await owner.start()
        factory.bind(owner)
        assert len(engines) == 2
        assert len(retained) == 1
        assert owner._registration_closed
        assert owner._engine_scopes == dict(zip(scopes, engines, strict=True))
        assert owner._users == {}
        native = owner._native
        assert native is not None
        assert native._journal.owner is risk.runtime._core
        assert native._journal.clock is risk.runtime.clock
        for engine in engines:
            assert engine._journal is native._journal
            assert engine._system is native._journal
            assert engine._settlement is owner
            assert engine._orders is engine._machine_port is retained[0]
            assert not engine._submitted
        yield _SystemActors(owner, engines[0], engines[1], retained[0])
    finally:
        await owner.reap()
        assert owner.physical_reaped
        assert owner.disposal_ready
        assert owner._users == {}
        assert not risk.runtime._closed


def _cancel_record(engine: ExecEngine, index: int) -> DispatchRecord:
    scope = engine._writes.scope
    key = DispatchKey("ti_" + format(index, "026X"), DispatchPurpose.CANCEL_ENTRY, 0, 0)
    proposed = CancelRequest(
        scope=scope,
        key=InstrumentKey(
            scope.segment, "BTCUSDT" if scope.segment is ContractVenue.USD_M else "BTCUSD_PERP"
        ),
        dispatch_key=key,
        client_id="entL00" + "0" * 26,
        venue_order_id=None,
        store=OrderStore.ORDER,
    )
    binding = _SystemBinding(
        family=ContractFamily.CRYPTO_PERPETUAL,
        envelope=None,
        origin=GateOrigin.SYSTEM,
        trade_id=None,
        safety_exit=False,
    )
    operation = _system_operation(proposed)
    assert operation is WriteOperation.ORDER_CANCEL
    _system_envelope(proposed, binding.envelope, binding.origin)
    record = engine._system_record(
        operation,
        proposed,
        binding,
        engine._clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000,
    )
    assert record is not None
    assert record.key == key
    assert record.scope == scope
    return record


def test_original_system_resume_keeps_core_loop_live_while_full_writer_is_held(  # noqa: PLR0915 -- One actual original scan, production dispatch fixture, causal hold and unconditional physical cleanup.
    tmp_path: Path,
) -> None:
    settings = _system_settings(tmp_path / "configuration")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with _real_clock_risk(directory) as risk:
        assert type(risk.runtime.clock) is SystemClock

        async def scenario() -> None:  # noqa: PLR0915 -- Keep actual Task/actor/Writer hold and report-state oracles together.
            async with _native_system_actors(settings, risk) as current:
                engine, foreign, owner = current.engine, current.foreign, current.owner
                journal = risk.runtime.journal
                writer_owner = journal.owner
                historical = tuple(_cancel_record(engine, index) for index in range(_HISTORY_ROWS))
                sent = _cancel_record(engine, _HISTORY_ROWS)
                foreign_created = _cancel_record(foreign, _HISTORY_ROWS + 1)
                foreign_sent = _cancel_record(foreign, _HISTORY_ROWS + 2)
                created = _cancel_record(engine, _HISTORY_ROWS + 3)

                def seed_history(
                    writer: WriterConnection, *, records: tuple[DispatchRecord, ...]
                ) -> None:
                    with writer.transaction():
                        for record in records:
                            journal.reserve_pending(writer, record)
                            journal.close_pending(
                                writer,
                                record.key,
                                state="NOT_SENT",
                                outcome_class="NOT_SENT",
                                exchange_id=None,
                            )

                def seed_pending(writer: WriterConnection) -> None:
                    with writer.transaction():
                        for record in (sent, foreign_created, foreign_sent):
                            journal.reserve_pending(writer, record)
                        journal.mark_sent_pending(writer, sent.key)
                        journal.mark_sent_pending(writer, foreign_sent.key)
                    assert writer.query("SELECT COUNT(*) FROM dispatch") == [(_HISTORY_ROWS + 3,)]

                # Preparation DATA keeps every original record/method and the
                # fixed per-call wait. The held recovery subject starts below.
                for offset in range(0, len(historical), _SETUP_BATCH_ROWS):
                    await asyncio.to_thread(
                        writer_owner.call,
                        partial(
                            seed_history, records=historical[offset : offset + _SETUP_BATCH_ROWS]
                        ),
                        wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,
                    )
                await asyncio.to_thread(
                    writer_owner.call, seed_pending, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                )
                financial_before = risk.durable.repository.financial_snapshot()
                baseline = await engine.resume_system()
                assert tuple((report.key, report.status) for report in baseline) == (
                    (sent.key, SystemStatus.UNKNOWN_OUTCOME),
                )
                assert owner._users == {}
                assert not engine._submitted
                assert await asyncio.to_thread(journal.dispatch_state, foreign_created.key) == (
                    "CREATED"
                )
                assert await asyncio.to_thread(journal.dispatch_state, foreign_sent.key) == "SENT"
                # A fresh original CREATED obligation remains for the subject;
                # the unheld valid baseline must not silently settle it first.
                await asyncio.to_thread(journal.reserve, created)
                entered, release, watchdog_fired = Event(), Event(), Event()
                heartbeat = asyncio.Event()

                def hold(writer: WriterConnection) -> None:
                    with risk.durable.repository._publication, writer.transaction():
                        entered.set()
                        if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            raise TimeoutError("held SYSTEM recovery Writer was not released")

                def emergency_release() -> None:
                    watchdog_fired.set()
                    release.set()

                async def tick() -> None:
                    await asyncio.sleep(0.001)
                    heartbeat.set()

                reports: tuple[SystemReport, ...] | None = None
                with ThreadPoolExecutor(max_workers=1) as caller:
                    actual = caller.submit(
                        writer_owner.call, hold, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                    )
                    try:
                        assert await asyncio.to_thread(
                            entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                        )
                        watchdog = Timer(2.0, emergency_release)
                        watchdog.daemon = True
                        pulse = asyncio.create_task(tick())
                        recovery = asyncio.create_task(engine.resume_system())
                        watchdog.start()
                        try:
                            # A real tick yields to the ORIGINAL recovery Task.
                            # On the old path it cannot return until Writer wait
                            # released; assert the cause before any outer timeout.
                            await asyncio.sleep(0.001)
                            assert not watchdog_fired.is_set(), (
                                "Core SYSTEM recovery waited on held Writer"
                            )
                            async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                                await heartbeat.wait()
                            assert not recovery.done()
                            assert recovery in owner._users
                            assert owner._users[recovery][2] is engine
                            assert current.records._runtime is owner
                            assert not release.is_set()
                            assert not actual.done()
                        finally:
                            release.set()
                            watchdog.cancel()
                            watchdog.join()
                            try:
                                await pulse
                            finally:
                                reports = await recovery
                    finally:
                        release.set()
                        await asyncio.to_thread(actual.result)
                assert reports is not None
                assert tuple((report.key, report.status) for report in reports) == (
                    (sent.key, SystemStatus.UNKNOWN_OUTCOME),
                    (created.key, SystemStatus.NOT_SENT),
                )
                assert await asyncio.to_thread(journal.dispatch_state, sent.key) == "SENT"
                assert await asyncio.to_thread(journal.dispatch_state, created.key) == "NOT_SENT"
                assert await asyncio.to_thread(journal.dispatch_state, foreign_created.key) == (
                    "CREATED"
                )
                assert await asyncio.to_thread(journal.dispatch_state, foreign_sent.key) == "SENT"
                assert await asyncio.to_thread(journal.record, sent.key) == sent
                assert await asyncio.to_thread(journal.record, created.key) == created
                assert risk.durable.repository.financial_snapshot() == financial_before
                assert not engine._submitted
                assert not foreign._submitted
                assert owner._users == {}

        asyncio.run(scenario())


def _system_settings(directory: Path, *, wait_ms: int = FUNCTIONAL_JOURNAL_WAIT_MS) -> Settings:
    """Declared functional/timeout DATA through the real registered config loader."""
    base = settings_at(directory)
    return build_settings(
        base.bootstrap,
        (
            ConfigRow(
                key=EXEC_REPORT_WAIT_MS.name,
                key_class=EXEC_REPORT_WAIT_MS.cls,
                type_name="int",
                value_json=str(wait_ms),
                version=1,
                ts_utc_ns=0,
                actor=ActorRef(kind=ActorKind.HUMAN),
                rationale="Declared test report observation wait, not a product deadline change",
            ),
        ),
    )


def test_actual_empty_system_scan_requires_the_registered_user_and_original_worker(
    tmp_path: Path,
) -> None:
    settings = _system_settings(tmp_path / "configuration")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with _real_clock_risk(directory) as risk:

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as current:
                owner, engine = current.owner, current.engine
                calls = engine._system_recovery_calls
                assert engine._system_recovery is owner
                assert calls is not None
                pool = owner._reads._pool
                before = risk.durable.repository.financial_snapshot()
                with pytest.raises(ValueError, match="ACTUAL_SYSTEM_TASK_REQUIRED"):
                    await calls[0](engine)
                assert owner._system_call is None
                assert owner._reads._native is None
                assert await engine.resume_system() == ()
                assert owner._reads._pool is pool is current.records._reader_pool
                assert owner._users == {}
                assert owner._system_call is None
                assert owner._system_origins == {}
                assert owner._system_unobserved == {}
                owner.check_available()
                owner.check_local_idle()
                assert risk.durable.repository.financial_snapshot() == before
                assert not engine._submitted

        asyncio.run(scenario())


def test_class_replaced_system_keys_after_real_enter_cannot_donate_an_empty_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _system_settings(tmp_path / "configuration")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with _real_clock_risk(directory) as risk:

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as current:
                owner, engine = current.owner, current.engine
                original = AsyncOmsRuntime.system_load_keys
                calls = engine._system_recovery_calls
                assert calls is not None
                called: list[bool] = []

                async def fake_empty(
                    _owner: AsyncOmsRuntime, _engine: ExecEngine
                ) -> tuple[DispatchKey, ...]:
                    called.append(True)
                    return ()

                owner.enter_system(engine)  # The ORIGINAL real user entry already completed.
                try:
                    with monkeypatch.context() as changed:
                        changed.setattr(AsyncOmsRuntime, "system_load_keys", fake_empty)
                        assert getattr(calls[0], "__func__", None) is original
                        # Execute the same original inner recovery loop after
                        # entry; no second enter can conceal this late swap.
                        with pytest.raises(ValueError, match="ORIGINAL_SYSTEM_OPERATION_CHANGED"):
                            await engine._resume_system()
                        assert called == []
                        assert owner._reads._native is None
                        assert owner._system_call is None
                finally:
                    owner.leave(engine)
                assert owner._users == {}
                assert await engine.resume_system() == ()

        asyncio.run(scenario())


def test_actual_system_record_origin_rejects_copied_or_foreign_mutation_data(
    tmp_path: Path,
) -> None:
    settings = _system_settings(tmp_path / "configuration")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with _real_clock_risk(directory) as risk:

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as current:
                owner, engine, foreign = current.owner, current.engine, current.foreign
                native = owner._native
                assert native is not None
                journal = native._journal
                own = _cancel_record(engine, 101)
                other = _cancel_record(foreign, 102)
                absent = _cancel_record(engine, 103)
                await asyncio.to_thread(journal.reserve, own)
                await asyncio.to_thread(journal.reserve, other)
                before = risk.durable.repository.financial_snapshot()
                owner.enter_system(engine)
                try:
                    # A genuine completed missing RECORD is typed None, not a
                    # missing observation or an invented successful mutation.
                    assert await owner.system_record(engine, absent.key) is None
                    actual = await owner.system_record(engine, own.key)
                    assert actual == own
                    assert actual is not None
                    with pytest.raises(ValueError, match="ORIGINAL_SYSTEM_RECORD_REQUIRED"):
                        await owner.system_never_sent(engine, replace(actual))
                    with pytest.raises(ValueError, match="ACTUAL_SYSTEM_TASK_REQUIRED"):
                        await owner.system_never_sent(foreign, actual)
                    actual_foreign = await owner.system_record(engine, other.key)
                    assert actual_foreign == other
                    assert actual_foreign is not None
                    assert current.records.owns_recovery(engine, actual_foreign) is False
                    with pytest.raises(ValueError, match="ORIGINAL_SYSTEM_RECORD_REQUIRED"):
                        await owner.system_dispatch_state(engine, actual_foreign)
                    with pytest.raises(ValueError, match="ORIGINAL_SYSTEM_RECORD_REQUIRED"):
                        await owner.system_never_sent(engine, actual_foreign)
                finally:
                    owner.leave(engine)
                assert await asyncio.to_thread(journal.dispatch_state, own.key) == "CREATED"
                assert await asyncio.to_thread(journal.dispatch_state, other.key) == "CREATED"
                assert risk.durable.repository.financial_snapshot() == before
                assert owner._system_origins == {}
                assert not engine._submitted
                assert not foreign._submitted

        asyncio.run(scenario())


def test_missing_completion_observation_never_reports_physical_never_sent_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lose only observer DATA after real O2; the real journal still proves its outcome."""
    settings = _system_settings(tmp_path / "configuration")
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with _real_clock_risk(directory) as risk:

        async def scenario() -> None:
            async with _native_system_actors(settings, risk) as current:
                owner, engine = current.owner, current.engine
                native = owner._native
                assert native is not None
                journal = native._journal
                proposed = _cancel_record(engine, 104)
                await asyncio.to_thread(journal.reserve, proposed)
                before = risk.durable.repository.financial_snapshot()
                original_collect = RetainedJob.collect
                owner.enter_system(engine)
                try:
                    actual = await owner.system_record(engine, proposed.key)
                    assert actual is not None

                    async def lose_observation(
                        job: RetainedJob[object], *, deadline_ns: int
                    ) -> object | None:
                        result = await original_collect(job, deadline_ns=deadline_ns)
                        return None if job is owner._reads else result

                    with monkeypatch.context() as changed:
                        changed.setattr(RetainedJob, "collect", lose_observation)
                        with pytest.raises(
                            RuntimeError, match="SYSTEM_PHYSICAL_COMPLETION_REQUIRED"
                        ):
                            await owner.system_never_sent(engine, actual)
                    owed = owner._system_unobserved[engine]
                    assert owed.operation.name == "NEVER_SENT"
                    assert owed.result is not None
                    assert owed.result.call is owed
                    assert owed.result.value is None
                    assert owner._system_call is None
                finally:
                    owner.leave(engine)
                assert await asyncio.to_thread(journal.dispatch_state, proposed.key) == "NOT_SENT"
                assert owner._reads.uncollected is False
                assert owner._reads.last_error is None
                assert engine in owner._system_unobserved
                with pytest.raises(RuntimeError, match="ASYNC_OMS_SETTLEMENT_HELD"):
                    owner.check_available()
                with pytest.raises(RuntimeError, match="ASYNC_OMS_SETTLEMENT_HELD"):
                    owner.check_local_idle()
                assert risk.durable.repository.financial_snapshot() == before
                assert not engine._submitted

        asyncio.run(scenario())


@pytest.mark.parametrize("interruption", ["cancel", "timeout"])
def test_unobserved_actual_system_mutation_retains_original_resources_until_physical_reap(  # noqa: PLR0915 -- Keep actual callback/observer/Writer/borrowed-owner retirement in one control.
    tmp_path: Path, interruption: str
) -> None:
    # 500 ms is THIS timeout subject; the cancel/functional arm uses unified30s.
    settings = _system_settings(
        tmp_path / "configuration",
        wait_ms=500 if interruption == "timeout" else FUNCTIONAL_JOURNAL_WAIT_MS,
    )
    directory = tmp_path / "native"
    directory.mkdir(mode=0o700)
    with _real_clock_risk(directory) as risk:

        async def scenario() -> None:  # noqa: PLR0915 -- The entire real physical mutation lifetime stays visible together.
            async with _native_system_actors(settings, risk) as current:
                owner, engine = current.owner, current.engine
                native = owner._native
                assert native is not None
                journal, writer_owner = native._journal, native._writer
                proposed = _cancel_record(engine, 105)
                await asyncio.to_thread(journal.reserve, proposed)
                before = risk.durable.repository.financial_snapshot()
                record_ready, mutate = asyncio.Event(), asyncio.Event()
                entered, release = Event(), Event()
                acknowledgements: list[None] = []

                async def mutation() -> None:
                    owner.enter_system(engine)
                    try:
                        actual = await owner.system_record(engine, proposed.key)
                        assert actual is not None
                        record_ready.set()
                        await mutate.wait()
                        await owner.system_never_sent(engine, actual)
                        acknowledgements.append(None)
                    finally:
                        owner.leave(engine)

                operation = asyncio.create_task(mutation())
                async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                    await record_ready.wait()

                def hold(writer: WriterConnection) -> None:
                    with risk.durable.repository._publication, writer.transaction():
                        entered.set()
                        if not release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            raise TimeoutError("native SYSTEM mutation hold was not released")

                cleanup: asyncio.Task[None] | None = None
                with ThreadPoolExecutor(max_workers=1) as holder:
                    actual_hold = holder.submit(
                        writer_owner.call, hold, wait_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS
                    )
                    try:
                        assert await asyncio.to_thread(
                            entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000
                        )
                        mutate.set()
                        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                            while (  # noqa: ASYNC110 -- Bounded real tick observes the original worker, without replacing/instrumenting its callback.
                                owner._system_call is None or owner._system_call.thread_id is None
                            ):
                                await asyncio.sleep(0.001)
                        call = owner._system_call
                        assert call is not None
                        assert call.operation.name == "NEVER_SENT"
                        assert owner._reads.pending
                        assert call.result is None
                        if interruption == "cancel":
                            operation.cancel()
                            with pytest.raises(asyncio.CancelledError):
                                await operation
                        else:
                            with pytest.raises(TimeoutError):
                                await operation
                        assert acknowledgements == []
                        assert owner._system_call is call
                        assert owner._system_unobserved[engine] is call
                        assert owner._reads.uncollected
                        assert not risk.runtime._closed
                        cleanup = asyncio.create_task(owner.reap())
                        await asyncio.sleep(0.001)
                        assert not cleanup.done()
                        reaped_before_release = owner.physical_reaped
                        assert reaped_before_release is False
                        assert not risk.runtime._closed
                    finally:
                        release.set()
                        await asyncio.to_thread(actual_hold.result)
                        if not operation.done():
                            operation.cancel()
                            with pytest.raises(asyncio.CancelledError):
                                await operation
                        if cleanup is not None:
                            await asyncio.shield(cleanup)
                assert owner.physical_reaped
                assert owner.disposal_ready
                # Another actual task retired this mutable field during reap.
                assert current.owner._system_call is None
                completed = owner._system_unobserved[engine].result
                assert completed is not None
                assert completed.call is call
                assert completed.value is None
                assert owner._system_unobserved[engine] is call
                assert await asyncio.to_thread(journal.dispatch_state, proposed.key) == "NOT_SENT"
                assert risk.durable.repository.financial_snapshot() == before
                assert not engine._submitted
                assert acknowledgements == []

        asyncio.run(scenario())
