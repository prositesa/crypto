"""Execution delegation controls; synthetic async owners, actual journal and keyless face.

The async fixture deliberately supplies no financial/native PAPER authority. Its retained
job writes the original DbJournal through the existing synthetic admission. These controls
prove the public Engine's ordering, cancellation and refusal behavior; the real PAPER
receiver must separately prove its own FULL receipt, custody and physical retirement.
"""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e11_support import MemoryJournal, Vacant
from tests.unit.execution.e12_support import SystemSink, filled_rig, system_engine
from tests.unit.execution.test_engine import (
    BOOT,
    DEADLINE,
    TIMING,
    AnsweringWrites,
    Orders,
    Rig,
    engine_rig,
    plan_record,
    scope_of,
)
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.execution.engine import (
    AdmittedEntry,
    ExecEngine,
    ExecEngineError,
    ExecStatus,
    NativeOrderMachinePort,
)
from trader.execution.protection import ProtectionDesk, ProtectionStatus
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_ids import DispatchKey
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderEvidence, OrderRecord, OrderState
from trader_domain.outcomes import OutcomeClass
from trader_domain.risk_codes import RiskCode

if TYPE_CHECKING:
    from trader_domain.venue_ports import VenueWrites


async def reached(event: asyncio.Event) -> None:
    await asyncio.wait_for(event.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)


class Settlement:
    """Logical ownership/O2 observation spy; it makes no financial publication."""

    def __init__(self) -> None:
        self.active: ExecEngine | None = None
        self.never: list[DispatchRecord] = []
        self.fail_o2 = False

    def check_available(self) -> None:
        return None

    def enter_primary(self, engine: ExecEngine) -> None:
        assert self.active is None
        self.active = engine

    def enter_system(self, engine: ExecEngine) -> None:
        self.enter_primary(engine)

    def leave(self, engine: ExecEngine) -> None:
        assert self.active is engine
        self.active = None

    async def never_sent(self, record: DispatchRecord, observed_ns: int) -> OrderState:
        assert observed_ns >= 0
        self.never.append(record)
        if self.fail_o2:
            raise RuntimeError("synthetic O2 refusal")
        return OrderState.REJECTED

    async def observed(self, record: DispatchRecord, evidence: OrderEvidence) -> OrderState:
        assert evidence.client_id == record.client_id
        return OrderState.UNKNOWN


class AsyncMachine:
    """A controlled delegation owner, not a native receipt or admission issuer."""

    def __init__(self, rig: Rig) -> None:
        self.rig = rig
        self.started = asyncio.Event()
        self.publish = asyncio.Event()
        self.claimed = asyncio.Event()
        self.claim = asyncio.Event()
        self.finish_started = asyncio.Event()
        self.finish = asyncio.Event()
        self.physical: list[asyncio.Task[RiskCode | None]] = []
        self.commits: list[tuple[AdmittedEntry, DispatchRecord, int, object]] = []
        self.claims: list[tuple[DispatchRecord, int]] = []
        self.refusal: RiskCode | None = None
        self.recovery: ExecEngine | None = None
        self.finished: list[ExecEngine] = []
        self.ended: list[ExecEngine] = []

    def order(self, key: DispatchKey) -> OrderRecord | None:
        return Orders(self.rig.runtime.journal, OrderState.CREATED).order(key)

    def commit(self, admitted: AdmittedEntry, record: DispatchRecord) -> RiskCode | None:
        raise AssertionError(f"Double commit: {record.key} via {type(admitted).__name__}")

    async def _publish(self, admitted: AdmittedEntry, record: DispatchRecord) -> RiskCode | None:
        await self.publish.wait()
        return self.refusal if self.refusal is not None else admitted.commit(record)

    async def commit_async(
        self, admitted: AdmittedEntry, record: DispatchRecord, *, deadline_ns: int
    ) -> RiskCode | None:
        self.commits.append((admitted, record, deadline_ns, asyncio.current_task()))
        job = asyncio.create_task(self._publish(admitted, record))
        self.physical.append(job)
        self.started.set()
        return await asyncio.shield(job)

    async def claim_sent_async(self, record: DispatchRecord, *, deadline_ns: int) -> bool:
        self.claims.append((record, deadline_ns))
        self.claimed.set()
        await self.claim.wait()
        return self.rig.runtime.journal.claim_sent(record)

    def begin_recovery(self, engine: ExecEngine) -> None:
        assert self.recovery is None
        self.recovery = engine

    def owns_recovery(self, engine: ExecEngine, record: DispatchRecord) -> bool:
        return self.recovery is engine and record.scope == scope_of(self.rig.approved)

    async def finish_recovery_async(self, engine: ExecEngine) -> None:
        assert self.recovery is engine
        self.finish_started.set()
        await self.finish.wait()
        self.finished.append(engine)

    def end_recovery(self, engine: ExecEngine) -> None:
        assert self.recovery is engine
        self.ended.append(engine)
        self.recovery = None


def assert_retired(machine: AsyncMachine, settlement: Settlement) -> None:
    """Observe changed owner metadata outside the caller's pre-await narrowing."""
    assert machine.recovery is None
    assert settlement.active is None


@contextmanager
def bound_rig(
    tmp_path: Path,
) -> Iterator[tuple[Rig, ExecEngine, AsyncMachine, Settlement, AnsweringWrites]]:
    with engine_rig(tmp_path) as current:
        machine = AsyncMachine(current)
        settlement = Settlement()
        writes = AnsweringWrites(scope_of(current.approved), OutcomeClass.INDETERMINATE)
        engine = ExecEngine(
            clock=current.clock,
            journal=current.runtime.journal,
            writes=cast("VenueWrites", writes),
            rows=WRITE_TABLE,
            admission=current.admission,
            plans=current.plans,
            uncertainty=current.uncertainty,
            orders=machine,
            oms=current.publisher,
            outcomes=current.publisher,
            occupancy=Vacant(),
            intake=current.intake,
            timing=TIMING,
            boot_id=BOOT,
            settlement=settlement,
        )
        engine.bind_order_machine(machine)
        yield current, engine, machine, settlement, writes


def test_tx1_and_tx2_are_awaited_on_final_record_before_one_real_handoff(tmp_path: Path) -> None:
    with bound_rig(tmp_path) as (current, engine, machine, settlement, writes):

        async def run() -> None:
            task = asyncio.create_task(engine.submit(current.intent, deadline_ns=DEADLINE))
            await reached(machine.started)
            assert current.stored() is None
            assert writes.calls == []
            assert settlement.active is engine
            assert not task.done()
            admitted, final, deadline, caller = machine.commits[0]
            assert admitted.approval is current.approved
            assert caller is task
            assert deadline == DEADLINE
            machine.publish.set()
            await reached(machine.claimed)
            assert writes.calls == []
            assert not task.done()
            assert current.runtime.journal.dispatch_state(final.key) == "CREATED"
            # The original dispatcher reconstructs validated DATA before TX2.
            # This clone keeps every field; actual Task/owner identity is separate.
            assert machine.claims[0][0] == final
            assert machine.claims[0][0] is not final
            machine.claim.set()
            report = await task
            assert report.status is ExecStatus.UNKNOWN_OUTCOME
            assert len(writes.calls) == len(machine.physical) == len(machine.claims) == 1
            assert current.runtime.journal.dispatch_state(final.key) == "SENT"
            assert settlement.active is None

        asyncio.run(run())


def test_async_tx1_refusal_keeps_its_reason_and_never_claims_or_sends(tmp_path: Path) -> None:
    with bound_rig(tmp_path) as (current, engine, machine, settlement, writes):
        machine.refusal = RiskCode.CALC_FAILURE
        machine.publish.set()
        report = asyncio.run(engine.submit(current.intent, deadline_ns=DEADLINE))
        assert (report.status, report.code) == (ExecStatus.REFUSED, RiskCode.CALC_FAILURE)
        assert current.stored() is None
        assert machine.claims == []
        assert writes.calls == []
        assert settlement.never == []
        assert settlement.active is None


def test_clock_drift_during_native_claim_keeps_sent_without_handoff_or_o2(tmp_path: Path) -> None:
    with bound_rig(tmp_path) as (current, engine, machine, settlement, writes):

        async def run() -> None:
            machine.publish.set()
            task = asyncio.create_task(engine.submit(current.intent, deadline_ns=DEADLINE))
            await reached(machine.claimed)
            record = machine.commits[0][1]
            assert current.runtime.journal.dispatch_state(record.key) == "CREATED"
            current.uncertainty.value = 501 * NS_PER_MS
            machine.claim.set()
            report = await task
            assert report.status is ExecStatus.UNKNOWN_OUTCOME
            assert current.runtime.journal.dispatch_state(record.key) == "SENT"
            assert writes.calls == []
            assert settlement.never == []
            assert len(machine.claims) == 1

        asyncio.run(run())


def test_cancelled_observer_never_sends_after_the_retained_job_commits_late(tmp_path: Path) -> None:
    with bound_rig(tmp_path) as (current, engine, machine, settlement, writes):

        async def run() -> None:
            task = asyncio.create_task(engine.submit(current.intent, deadline_ns=DEADLINE))
            await reached(machine.started)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert settlement.active is None
            assert current.stored() is None
            (job,) = machine.physical
            assert not job.done()
            machine.publish.set()
            assert await job is None
            assert current.stored() is not None
            assert writes.calls == []
            assert machine.claims == []
            assert settlement.never == []

        asyncio.run(run())


@pytest.mark.parametrize("fault", ["deadline", "clock"])
def test_postpublication_cutoff_or_k3_change_never_sends_and_uses_o2(
    tmp_path: Path, fault: str
) -> None:
    with bound_rig(tmp_path) as (current, engine, machine, settlement, writes):

        async def run() -> None:
            task = asyncio.create_task(engine.submit(current.intent, deadline_ns=DEADLINE))
            await reached(machine.started)
            if fault == "deadline":
                current.clock.advance_ns(DEADLINE - current.clock.monotonic_ns())
            else:
                current.uncertainty.value = 501 * NS_PER_MS
            machine.publish.set()
            report = await task
            assert report.status is ExecStatus.NOT_SENT
            assert len(settlement.never) == 1
            assert settlement.never[0] is machine.commits[0][1]
            assert machine.claims == []
            assert writes.calls == []
            assert settlement.active is None

        asyncio.run(run())


def test_scoped_recovery_awaits_original_owner_cleanup_before_leaving(tmp_path: Path) -> None:
    with bound_rig(tmp_path) as (_, engine, machine, settlement, writes):

        async def run() -> None:
            task = asyncio.create_task(engine.resume())
            await reached(machine.finish_started)
            assert machine.recovery is engine
            assert settlement.active is engine
            assert machine.ended == []
            assert not task.done()
            machine.finish.set()
            assert await task == ()
            assert machine.finished == machine.ended == [engine]
            assert_retired(machine, settlement)
            assert writes.calls == []

        asyncio.run(run())


def test_failed_original_o2_scan_never_runs_schedule_end_but_releases_logical_borrow(
    tmp_path: Path,
) -> None:
    with bound_rig(tmp_path) as (current, engine, machine, settlement, writes):
        current.runtime.journal.reserve(plan_record())
        settlement.fail_o2 = True
        with pytest.raises(RuntimeError, match="synthetic O2 refusal"):
            asyncio.run(engine.resume())
        assert machine.finished == []
        assert not machine.finish_started.is_set()
        assert machine.ended == [engine]
        assert settlement.active is None
        assert writes.calls == []


def test_partial_async_machine_is_refused_without_using_legacy_commit(tmp_path: Path) -> None:
    with engine_rig(tmp_path) as current:

        class Partial:
            async def commit_async(
                self, admitted: AdmittedEntry, record: DispatchRecord, *, deadline_ns: int
            ) -> RiskCode | None:
                raise AssertionError(
                    f"Incomplete owner: {type(admitted).__name__} {record.key} {deadline_ns}"
                )

        partial = Partial()
        engine = current.engine(orders=cast("NativeOrderMachinePort", partial))
        with pytest.raises(ExecEngineError, match="EXEC_COMPLETE_ASYNC_NATIVE_MACHINE_REQUIRED"):
            engine.bind_order_machine(cast("NativeOrderMachinePort", partial))


class AsyncSystem(SystemSink):
    """Async spy over the ORIGINAL SystemSink/MemoryJournal CAS, with no financial authority."""

    def controls(self) -> None:
        self.started = asyncio.Event()
        self.publish = asyncio.Event()
        self.claimed = asyncio.Event()
        self.claim = asyncio.Event()
        self.cleaning = asyncio.Event()
        self.clean = asyncio.Event()
        self.physical: list[asyncio.Task[None]] = []
        self.records: list[DispatchRecord] = []

    def reserve(self, record: DispatchRecord) -> None:
        raise AssertionError(f"Sync SYSTEM reserve: {record.key}")

    def never_sent(self, key: DispatchKey) -> None:
        raise AssertionError(f"Sync SYSTEM O2: {key}")

    async def _publish(self, record: DispatchRecord) -> None:
        await self.publish.wait()
        SystemSink.reserve(self, record)

    async def reserve_async(self, record: DispatchRecord, *, deadline_ns: int) -> None:
        assert deadline_ns > 0
        self.records.append(record)
        job = asyncio.create_task(self._publish(record))
        self.physical.append(job)
        self.started.set()
        await asyncio.shield(job)

    async def claim_sent_async(self, record: DispatchRecord, *, deadline_ns: int) -> bool:
        assert deadline_ns > 0
        self.claimed.set()
        await self.claim.wait()
        return self.journal.claim_sent(record)

    async def never_sent_async(self, key: DispatchKey) -> None:
        self.cleaning.set()
        await self.clean.wait()
        SystemSink.never_sent(self, key)


def test_real_protection_path_awaits_system_tx1_then_tx2_before_one_stop() -> None:
    current = filled_rig(serial=1734)
    assert isinstance(current.sim.sink, MemoryJournal)
    sink = AsyncSystem(current.sim.sink)
    sink.controls()
    engine = system_engine(current.sim, sink)
    desk = ProtectionDesk(
        clock=current.clock, writer=engine, reads=current.venue, keys=current.keys
    )

    async def run() -> None:
        task = asyncio.create_task(desk.protect(current.binding, current.fills))
        await reached(sink.started)
        assert current.calls("submit_algo") == []
        assert not task.done()
        sink.publish.set()
        await reached(sink.claimed)
        assert current.calls("submit_algo") == []
        assert not task.done()
        assert sink.journal.dispatch_state(sink.records[0].key) == "CREATED"
        sink.claim.set()
        assert await task is ProtectionStatus.VERIFIED
        assert len(current.calls("submit_algo")) == len(sink.physical) == 1
        assert sink.journal.dispatch_state(sink.records[0].key) == "SENT"

    asyncio.run(run())


def test_cancelled_system_observer_late_created_row_is_only_retired_by_async_o2() -> None:
    current = filled_rig(serial=1735)
    assert isinstance(current.sim.sink, MemoryJournal)
    sink = AsyncSystem(current.sim.sink)
    sink.controls()
    engine = system_engine(current.sim, sink)
    desk = ProtectionDesk(
        clock=current.clock, writer=engine, reads=current.venue, keys=current.keys
    )

    async def run() -> None:
        task = asyncio.create_task(desk.protect(current.binding, current.fills))
        await reached(sink.started)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        sink.publish.set()
        await sink.physical[0]
        assert current.calls("submit_algo") == []
        record = sink.records[0]
        assert sink.journal.dispatch_state(record.key) == "CREATED"
        restarted = system_engine(current.sim, sink)
        recovery = asyncio.create_task(restarted.resume_system())
        await reached(sink.cleaning)
        assert not recovery.done()
        assert sink.never == []
        sink.clean.set()
        reports = await recovery
        assert len(reports) == 1
        assert reports[0].key == record.key
        assert sink.never == [record.key]
        assert sink.journal.dispatch_state(record.key) == "NOT_SENT"
        assert current.calls("submit_algo") == []

    asyncio.run(run())


def test_partial_async_system_owner_is_refused_at_construction() -> None:
    current = filled_rig(serial=1736)
    assert isinstance(current.sim.sink, MemoryJournal)

    class Partial(SystemSink):
        async def reserve_async(self, record: DispatchRecord, *, deadline_ns: int) -> None:
            raise AssertionError(f"Incomplete SYSTEM owner: {record.key} {deadline_ns}")

    with pytest.raises(ExecEngineError, match="EXEC_COMPLETE_ASYNC_SYSTEM_LEDGER_REQUIRED"):
        system_engine(current.sim, Partial(current.sim.sink))


@pytest.mark.parametrize("boundary", ["reserve", "claim"])
def test_system_clock_drift_after_owned_wait_preserves_created_or_sent_truth(boundary: str) -> None:
    current = filled_rig(serial=1737)
    assert isinstance(current.sim.sink, MemoryJournal)
    sink = AsyncSystem(current.sim.sink)
    sink.controls()
    engine = system_engine(current.sim, sink)
    desk = ProtectionDesk(
        clock=current.clock, writer=engine, reads=current.venue, keys=current.keys
    )

    async def run() -> None:
        task = asyncio.create_task(desk.protect(current.binding, current.fills))
        sink.clean.set()
        if boundary == "claim":
            sink.publish.set()
            await reached(sink.claimed)
        else:
            await reached(sink.started)
        current.sim.uncertainty.value = 501 * NS_PER_MS
        sink.publish.set()
        sink.claim.set()
        result = await task
        assert result is not ProtectionStatus.VERIFIED
        assert current.calls("submit_algo") == []
        assert len(sink.records) == len(sink.physical) == 1
        (record,) = sink.records
        if boundary == "reserve":
            assert sink.journal.dispatch_state(record.key) == "NOT_SENT"
            assert sink.never == [record.key]
            assert not sink.claimed.is_set()
        else:
            assert sink.journal.dispatch_state(record.key) == "SENT"
            assert sink.never == []

    asyncio.run(run())


def test_financial_wire_literals_are_independently_pinned() -> None:
    """Keep financial fixture and verdict oracles independent of subject constants."""
    riskcode_calc_failure: str = RiskCode.CALC_FAILURE
    assert riskcode_calc_failure == "RISK.CALC_FAILURE"
