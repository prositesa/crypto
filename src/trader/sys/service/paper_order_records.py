"""Concrete PAPER actor custody and the physically installed journal projection.

Original PRIMARY admission or the distinct native setting stage creates its
own TX1. Metadata accesses never query SQLite or invent an unavailable journal.
"""

from __future__ import annotations

# ruff: noqa: SLF001 -- Concrete same-paper original owner/actor composition.
import asyncio
import weakref
from dataclasses import dataclass, field, replace
from types import FunctionType
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

from trader.config.keys import EXEC_REPORT_WAIT_MS
from trader.execution.dispatch import AcceptanceBounds, send_window
from trader.risk.commit_admission import same_financial_root
from trader.risk.memory_store import InvalidCommit
from trader.risk.native_paper import (
    _JOURNAL_ISSUER_CHECK,
    _JOURNAL_ISSUER_CLASS,
    _NATIVE_PAPER_JOURNAL_CLASS,
    _NATIVE_PAPER_JOURNAL_ORIGINALS,
    _NATIVE_PAPER_READ_ORIGINALS,
    NativePaperSystemPhase,
    PaperPrimaryEffectDebt,
    _complete_native_paper_journal_issuer,
    _issue_native_paper_journal,
    _journal_issuer_definition,
    _journal_repository_definition,
    native_paper_journal_input_type,
    native_paper_system_input_type,
)
from trader.risk.paper_prepared import (
    _PUBLISHER_CHECK,
    _PUBLISHER_SURFACE,
    _runtime_capture,
    _runtime_storage,
    _surface,
)
from trader.sys.service.paper_entry import (
    _ADMITTED_SURFACE,
    NativePaperAdmittedEntry,
    NativePaperEntryAdmission,
)
from trader.sys.service.paper_entry import (
    _owner as _admission_owner,
)
from trader.sys.service.paper_entry_publication import (
    _OWNERS as _PUBLICATIONS,
)
from trader.sys.service.paper_entry_publication import (
    _PUBLICATION_SURFACE,
    _publication_owner_type,
)
from trader.sys.service.paper_plans import _ENGINE, _PLAN_OWNED, _original
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    LocalAction,
    LocalEvidence,
    OrderEvidence,
    OrderRecord,
    OrderState,
)
from trader_domain.risk_intent import RiskBook, TradeIntent
from trader_domain.risk_reservations import schedule_view

if TYPE_CHECKING:
    from trader.execution.engine import AdmittedEntry, ExecEngine
    from trader.risk.native_paper import (
        NativePaperMachineSnapshot,
        NativePaperPublisher,
        NativePaperRiskRepository,
        _NativePaperJournalInput,
        _NativePaperSystemInput,
    )
    from trader.risk.paper_prepared import _RuntimeMetadata
    from trader.sys.service.paper_plans import NativePaperPlans, NativePaperSettingInputs
    from trader.sys.service.paper_runtime import NativePaperRuntime
    from trader_domain.clock import Clock
    from trader_domain.risk_codes import RiskCode
    from trader_domain.venue_models import VenueScope


@dataclass(slots=True)
class _ActorState:
    engine: weakref.ReferenceType[ExecEngine] | None = None
    clock: object | None = None
    plans: object | None = None
    boot_id: str | None = None
    bounds: AcceptanceBounds | None = None
    scope: VenueScope | None = None
    system: _SystemLedger | None = None
    tasks: weakref.WeakKeyDictionary[asyncio.Task[object], _ActorTask] = field(
        default_factory=weakref.WeakKeyDictionary
    )
    settings: weakref.WeakKeyDictionary[asyncio.Task[object], _SystemStage] = field(
        default_factory=weakref.WeakKeyDictionary
    )
    system_recovery: weakref.WeakKeyDictionary[asyncio.Task[object], _ActorTask] = field(
        default_factory=weakref.WeakKeyDictionary
    )
    recovery_captures: dict[_NativePaperSystemInput, tuple[object, ...]] = field(
        default_factory=dict
    )
    finished_recovery: weakref.WeakSet[_NativePaperSystemInput] = field(
        default_factory=weakref.WeakSet
    )


@dataclass(frozen=True, slots=True)
class _ActorTask:
    engine: weakref.ReferenceType[ExecEngine]
    task: weakref.ReferenceType[asyncio.Task[object]]
    recovery: bool
    entries: tuple[tuple[DispatchKey, bytes], ...] = ()
    system: bool = False


@dataclass(slots=True, weakref_slot=True, eq=False)
class _SystemStage:
    actor: weakref.ReferenceType[NativePaperOrderRecords]
    engine: weakref.ReferenceType[ExecEngine]
    task: weakref.ReferenceType[asyncio.Task[object]]
    inputs: NativePaperSettingInputs
    deadline_ns: int
    parent: object | None = None
    captures: dict[_NativePaperSystemInput, tuple[object, ...]] = field(default_factory=dict)
    finished: weakref.WeakSet[_NativePaperSystemInput] = field(default_factory=weakref.WeakSet)
    outcome: object | None = None
    outcome_json: str | None = None
    revoked: bool = False


@dataclass(frozen=True, slots=True)
class _ActorOwner:
    admission: NativePaperEntryAdmission
    repository: NativePaperRiskRepository
    runtime: NativePaperRuntime
    metadata: _RuntimeMetadata
    storage: dict[str, object]
    pins: tuple[tuple[str, object], ...]
    clock: Clock
    publisher: NativePaperPublisher
    state: _ActorState


_ATTEMPTED: weakref.WeakSet[NativePaperOrderRecords] = weakref.WeakSet()
_OWNERS: weakref.WeakKeyDictionary[NativePaperOrderRecords, _ActorOwner] = (
    weakref.WeakKeyDictionary()
)
_ADMITTED_COMMIT = NativePaperAdmittedEntry.commit_async


class NativePaperOrderRecords:
    """Original same-paper admission/machine association, never a LIVE alias."""

    def __init__(self, runtime: NativePaperRuntime, admission: NativePaperEntryAdmission) -> None:
        _ACTOR_SURFACE.check()
        if (
            NativePaperOrderRecords is not _ACTOR_SURFACE.cls
            or type(self) is not NativePaperOrderRecords
        ):
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_CLASS_REQUIRED")
        if self in _ATTEMPTED:
            raise InvalidCommit("PAPER_RECORDS_CONSTRUCTION_ALREADY_ATTEMPTED")
        _ATTEMPTED.add(self)
        admitted = _admission_owner(admission)
        if admitted.runtime is not runtime:
            raise InvalidCommit("PAPER_RECORDS_SAME_RUNTIME_REQUIRED")
        observed_runtime, metadata, storage, clock, _wait, pins, publisher, _config = (
            _runtime_capture(admitted.repository)
        )
        if observed_runtime is not runtime:
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_RUNTIME_SOURCE_REQUIRED")
        owner_type, state_type = _holder_types()
        _OWNERS[self] = owner_type(
            admission,
            admitted.repository,
            runtime,
            metadata,
            storage,
            pins,
            clock,
            publisher,
            state_type(),
        )

    def bind_engine(self, engine: ExecEngine) -> None:
        owner = _owned(self)
        _original(engine, _ENGINE)
        admitted = _admission_owner(owner.admission)
        _PUBLICATION_SURFACE.check()
        publication = _PUBLICATIONS.get(admitted.publication)
        kind = _publication_owner_type()
        if type(publication) is not kind:
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_PUBLICATION_REQUIRED")
        planned = _PLAN_OWNED(publication.plans)
        _runtime, _metadata, _storage, clock, _wait, _pins, _publisher, _config = _runtime_capture(
            owner.repository
        )
        actor: object = self
        if (
            owner.state.engine is not None
            or not all(
                value is actor
                for value in (
                    engine._journal,
                    engine._orders,
                    engine._settlement,
                    engine._machine_port,
                )
            )
            or engine._admission is not owner.admission
            or engine._plans is not publication.plans
            or engine._clock is not clock
            or planned.repository is not owner.repository
        ):
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_ENGINE_BINDING_REQUIRED")
        owner.state.clock, owner.state.plans, owner.state.scope = (
            clock,
            publication.plans,
            planned.scope,
        )
        owner.state.boot_id, owner.state.bounds = engine._boot_id, replace(engine.bounds)
        owner.state.engine = weakref.ref(engine)

    def check_available(self) -> None:
        owner = _owned(self)
        _engine(self, owner)

    def enter_primary(self, engine: ExecEngine) -> None:
        owner = _cleanup_owned(self)
        if _engine(self, owner) is not engine:
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_ENGINE_REQUIRED")
        _enter_task(owner, engine, recovery=False)

    async def begin_settings(
        self, intent: TradeIntent, *, deadline_ns: int
    ) -> NativePaperSettingInputs:
        """Read the actual latest P4/H5 on this Task; no supplied approval or target."""
        owner = _owned(self)
        engine = _engine(self, owner)
        task = asyncio.current_task()
        if task is None or task in owner.state.tasks or task in owner.state.settings:
            raise InvalidCommit("PAPER_SYSTEM_FRESH_SETTINGS_TASK_REQUIRED")
        methods = _setting_plan_methods(owner)
        read = methods["setting_inputs"]
        inputs = cast(
            "NativePaperSettingInputs",
            await read(owner.state.plans, intent, deadline_ns=deadline_ns),
        )
        _owned(self)
        _setting_plan_methods(owner)
        if asyncio.current_task() is not task or _engine(self, owner) is not engine:
            raise InvalidCommit("PAPER_SYSTEM_SETTINGS_READER_CHANGED")
        machine = _snapshot(self)
        states = dict(machine.dispatch_states)
        for key, body in machine.dispatches:
            if key.purpose is DispatchPurpose.SETTING_LEVERAGE and states.get(key) in {
                "CREATED",
                "SENT",
            }:
                previous = DispatchRecord.from_body(loads_strict(body.encode("ascii")))
                if previous.instrument == inputs.spec.key:
                    raise InvalidCommit("PAPER_SYSTEM_PREVIOUS_SETTING_UNCONFIRMED")
        _SYSTEM_STAGE_SURFACE.check()
        stage = _SystemStage(
            weakref.ref(self), weakref.ref(engine), weakref.ref(task), inputs, inputs.deadline_ns
        )
        from trader.sys.service.paper_plans import _setting_parent_capture  # noqa: PLC0415 -- Existing defining completion was authenticated above.

        stage.parent = _setting_parent_capture(cast("NativePaperPlans", owner.state.plans), inputs)
        _SYSTEM_STAGES[stage] = (
            stage.actor,
            stage.engine,
            stage.task,
            inputs,
            inputs.deadline_ns,
            weakref.ref(stage.parent),
        )
        owner.state.settings[task] = stage
        _system_stage(self, owner, task)
        return inputs

    def end_settings(self) -> None:
        owner = _retiring_owned(self)
        task = asyncio.current_task()
        if task is None:
            raise InvalidCommit("PAPER_SYSTEM_SETTINGS_TASK_REQUIRED")
        stage = owner.state.settings.get(task)
        if type(stage) is not _SystemStage:
            raise InvalidCommit("PAPER_SYSTEM_SETTINGS_STAGE_REQUIRED")
        if stage.captures or task in owner.state.tasks:
            # Withdraw permission without discarding the original physical loan
            # or masking its caller's cancellation/exception during finally.
            stage.revoked = True
            return
        del owner.state.settings[task]

    def enter_system(self, engine: ExecEngine) -> None:
        owner = _owned(self)
        port = owner.state.system
        if (
            _engine(self, owner) is not engine
            or port is None
            or cast("object", engine._system) is not port
        ):
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_ENGINE_LEDGER_REQUIRED")
        _system_ledger_owner(port)
        task = asyncio.current_task()
        if task is None:
            raise InvalidCommit("PAPER_SYSTEM_SETTINGS_TASK_REQUIRED")
        if task not in owner.state.settings:
            if engine._submitted or task in owner.state.tasks:
                raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_FRESH_RECOVERY_REQUIRED")
            _enter_task(owner, engine, recovery=True)
            lease = replace(owner.state.tasks[task], system=True)
            owner.state.tasks[task] = lease
            owner.state.system_recovery[task] = lease
            _system_recovery_task(self, owner, task)
            return
        _system_stage(self, owner, task)
        _enter_task(owner, engine, recovery=False)
        owner.state.tasks[task] = replace(owner.state.tasks[task], system=True)

    def system_ledger(self) -> _SystemLedger:
        """The original actor-owned SYSTEM port; it is never the PRIMARY ledger."""
        owner = _owned(self)
        _SYSTEM_LEDGER_SURFACE.check()
        if owner.state.system is None:
            port = _SystemLedger(weakref.ref(self))
            _SYSTEM_PORTS[port] = weakref.ref(self)
            owner.state.system = port
        _system_ledger_owner(owner.state.system)
        return owner.state.system

    def reserve(self, record: DispatchRecord) -> None:
        del record
        _owned(self)
        raise InvalidCommit("PAPER_SYSTEM_ASYNC_TX1_REQUIRED")

    async def reserve_async(self, record: DispatchRecord, *, deadline_ns: int) -> None:
        owner = _owned(self)
        engine = _engine(self, owner)
        task, lease = _task(self, owner, engine)
        if task in owner.state.system_recovery:
            raise InvalidCommit("PAPER_SYSTEM_RECOVERY_CANNOT_RESERVE")
        if not lease.system or self.record(record.key) is not None:
            raise InvalidCommit("PAPER_SYSTEM_FRESH_NO_ORDER_TX1_REQUIRED")
        capture = _system_request(self, record, NativePaperSystemPhase.TX1, deadline_ns)
        async with owner.repository.admission(RiskBook.PAPER):
            if not await owner.repository.commit_system_async(capture):
                raise InvalidCommit("PAPER_SYSTEM_ACTUAL_TX1_FULL_REQUIRED")
            _owned(self)
            current_task, current_lease = _task(self, owner, engine)
            if (
                current_task is not task
                or current_lease is not lease
                or self.record(record.key) != record
                or self.dispatch_state(record.key) != "CREATED"
                or self.order(record.key) is not None
            ):
                raise InvalidCommit("PAPER_SYSTEM_TX1_MACHINE_REQUIRED")
            owner.state.tasks[task] = replace(
                lease, entries=(*lease.entries, (record.key, canonical_bytes(record.body())))
            )

    async def never_sent_async(self, key: DispatchKey) -> None:
        owner = _cleanup_owned(self)
        task = asyncio.current_task()
        if task is not None and task in owner.state.system_recovery:
            await _recover_system_created(self, owner, task, key)
            return
        record = self.record(key)
        if record is None:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_O2_RECORD_REQUIRED")
        if self.dispatch_state(key) == "NOT_SENT":
            return
        capture = _system_request(self, record, NativePaperSystemPhase.O2, None)
        async with owner.repository.admission(RiskBook.PAPER):
            if (
                not await owner.repository.commit_system_async(capture)
                or self.dispatch_state(key) != "NOT_SENT"
            ):
                raise InvalidCommit("PAPER_SYSTEM_ACTUAL_O2_FULL_REQUIRED")

    async def record_setting_outcome(self, proof: object) -> None:
        """Publish only the original Source's actual setting FULL/readback/audit."""
        owner = _owned(self)
        engine = _engine(self, owner)
        task = asyncio.current_task()
        if task is None or task in owner.state.tasks:
            raise InvalidCommit("PAPER_SYSTEM_OUTCOME_COORDINATOR_TASK_REQUIRED")
        stage = _system_stage(self, owner, task)
        source, method = _setting_source_method(owner, "setting_outcome_details")
        record, payload = method(source, proof)
        if type(record) is not DispatchRecord or type(payload) is not str:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_OUTCOME_DETAILS_REQUIRED")
        stage.outcome, stage.outcome_json = proof, payload
        self.enter_system(engine)
        try:
            capture = _system_request(self, record, NativePaperSystemPhase.SETTING_OUTCOME, None)
            async with owner.repository.admission(RiskBook.PAPER):
                await owner.repository.commit_system_async(capture)
                if self.dispatch_state(record.key) != "OUTCOME":
                    raise InvalidCommit("PAPER_SYSTEM_ACTUAL_OUTCOME_FULL_REQUIRED")
        finally:
            self.leave(engine)

    def leave(self, engine: ExecEngine) -> None:
        owner = _retiring_owned(self)
        task, _lease = _task(self, owner, engine)
        # Physical journal work retains its own original Task/work independently.
        # Leaving submission cannot discard or acknowledge that retained job.
        del owner.state.tasks[task]
        owner.state.system_recovery.pop(task, None)

    def begin_recovery(self, engine: ExecEngine) -> None:
        owner = _cleanup_owned(self)
        task, lease = _task(self, owner, engine)
        if engine._submitted or lease.recovery:
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_RECOVERY_ENGINE_REQUIRED")
        # Original ExecEngine.resume already entered its PRIMARY Task. Recovery
        # refines that exact existing lease; it never registers a second caller.
        owner.state.tasks[task] = _ActorTask(
            lease.engine, lease.task, recovery=True, entries=lease.entries
        )

    def end_recovery(self, engine: ExecEngine) -> None:
        owner = _retiring_owned(self)
        task, lease = _task(self, owner, engine)
        if not lease.recovery:
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_RECOVERY_TASK_REQUIRED")
        owner.state.tasks[task] = _ActorTask(
            lease.engine, lease.task, recovery=False, entries=lease.entries
        )

    def owns_recovery(self, engine: ExecEngine, record: DispatchRecord) -> bool:
        owner = _cleanup_owned(self)
        _current_task, lease = _task(self, owner, engine)
        if not lease.recovery or type(record) is not DispatchRecord:
            raise InvalidCommit("PAPER_RECORDS_EXACT_RECOVERY_RECORD_REQUIRED")
        return record.scope == owner.state.scope

    def load_keys(self) -> tuple[DispatchKey, ...]:
        _journal_issuer_definition()
        if type(_NATIVE_PAPER_JOURNAL_ISSUER) is not _JOURNAL_ISSUER_CLASS or (
            _JOURNAL_ISSUER_CHECK is not vars(_JOURNAL_ISSUER_CLASS).get("check")
        ):
            raise InvalidCommit("PAPER_JOURNAL_CANONICAL_SNAPSHOT_ISSUER_REQUIRED")
        _JOURNAL_ISSUER_CHECK(_NATIVE_PAPER_JOURNAL_ISSUER)
        return tuple(key for key, _body in _snapshot(self).dispatches)

    def record(self, key: DispatchKey) -> DispatchRecord | None:
        _journal_issuer_definition()
        if type(_NATIVE_PAPER_JOURNAL_ISSUER) is not _JOURNAL_ISSUER_CLASS or (
            _JOURNAL_ISSUER_CHECK is not vars(_JOURNAL_ISSUER_CLASS).get("check")
        ):
            raise InvalidCommit("PAPER_JOURNAL_CANONICAL_SNAPSHOT_ISSUER_REQUIRED")
        _JOURNAL_ISSUER_CHECK(_NATIVE_PAPER_JOURNAL_ISSUER)
        if type(key) is not DispatchKey:
            raise InvalidCommit("PAPER_RECORDS_EXACT_KEY_REQUIRED")
        for original, body in _snapshot(self).dispatches:
            if original == key:
                return DispatchRecord.from_body(loads_strict(body.encode("ascii")))
        return None

    def order(self, key: DispatchKey) -> OrderRecord | None:
        _journal_issuer_definition()
        if type(_NATIVE_PAPER_JOURNAL_ISSUER) is not _JOURNAL_ISSUER_CLASS or (
            _JOURNAL_ISSUER_CHECK is not vars(_JOURNAL_ISSUER_CLASS).get("check")
        ):
            raise InvalidCommit("PAPER_JOURNAL_CANONICAL_SNAPSHOT_ISSUER_REQUIRED")
        _JOURNAL_ISSUER_CHECK(_NATIVE_PAPER_JOURNAL_ISSUER)
        if type(key) is not DispatchKey:
            raise InvalidCommit("PAPER_RECORDS_EXACT_KEY_REQUIRED")
        for original, body in _snapshot(self).orders:
            if original == key:
                return TypeAdapter(OrderRecord).validate_json(body, strict=True)
        return None

    def dispatch_state(self, key: DispatchKey) -> str | None:
        _journal_issuer_definition()
        if type(_NATIVE_PAPER_JOURNAL_ISSUER) is not _JOURNAL_ISSUER_CLASS or (
            _JOURNAL_ISSUER_CHECK is not vars(_JOURNAL_ISSUER_CLASS).get("check")
        ):
            raise InvalidCommit("PAPER_JOURNAL_CANONICAL_SNAPSHOT_ISSUER_REQUIRED")
        _JOURNAL_ISSUER_CHECK(_NATIVE_PAPER_JOURNAL_ISSUER)
        if type(key) is not DispatchKey:
            raise InvalidCommit("PAPER_RECORDS_EXACT_KEY_REQUIRED")
        return dict(_snapshot(self).dispatch_states).get(key)

    def claim_sent(self, record: DispatchRecord) -> bool:
        del record
        _owned(self)
        raise InvalidCommit("PAPER_RECORDS_ASYNC_TX2_REQUIRED")

    async def claim_sent_async(self, record: DispatchRecord, *, deadline_ns: int) -> bool:
        owner = _owned(self)
        engine = _engine(self, owner)
        _task(self, owner, engine)
        if type(record) is not DispatchRecord or self.record(record.key) != record:
            raise InvalidCommit("PAPER_RECORDS_CANONICAL_TX1_BODY_REQUIRED")
        _current_task, lease = _task(self, owner, engine)
        if _current_task in owner.state.system_recovery:
            raise InvalidCommit("PAPER_SYSTEM_RECOVERY_CANNOT_CLAIM")
        if lease.system:
            state = self.dispatch_state(record.key)
            if state in ("SENT", "NOT_SENT", "OUTCOME"):
                return False
            capture = _system_request(self, record, NativePaperSystemPhase.TX2, deadline_ns)
            async with owner.repository.admission(RiskBook.PAPER):
                return await owner.repository.commit_system_async(capture)
        state = self.dispatch_state(record.key)
        if state in ("SENT", "NOT_SENT"):
            return False
        if state != "CREATED":
            raise InvalidCommit("PAPER_RECORDS_ACTUAL_CREATED_TX1_REQUIRED")
        # Capture original root, Task, evidence and registered normal/send minimum
        # BEFORE the first admission await. A later lock acquisition cannot renew it.
        loan = _issue_native_paper_journal(self, record, LocalAction.TX2_COMMITTED, deadline_ns)
        async with owner.repository.admission(RiskBook.PAPER):
            _owned(self)
            _task(self, owner, engine)
            result = await owner.repository.commit_journal_async(loan)
            _owned(self)
            _task(self, owner, engine)
            if not result or self.dispatch_state(record.key) != "SENT":
                raise InvalidCommit("PAPER_RECORDS_ACTUAL_TX2_FULL_REQUIRED")
            return True

    async def never_sent(self, record: DispatchRecord, observed_ns: int) -> OrderState:
        owner = _cleanup_owned(self)
        engine = _engine(self, owner)
        _task_value, lease = _task(self, owner, engine)
        if type(observed_ns) is not int or observed_ns < 0:
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_O2_OBSERVATION_REQUIRED")
        if type(record) is not DispatchRecord or self.record(record.key) != record:
            raise InvalidCommit("PAPER_RECORDS_CANONICAL_O2_BODY_REQUIRED")
        order = self.order(record.key)
        if (
            self.dispatch_state(record.key) == "NOT_SENT"
            and order is not None
            and order.state is OrderState.REJECTED
        ):
            return OrderState.REJECTED
        action = LocalAction.RESTART_NO_TX2 if lease.recovery else LocalAction.NOT_SENT
        # This once-captured cleanup budget is the original registered report wait,
        # independent of an expired send window; it is never supplied by observed_ns.
        loan = _issue_native_paper_journal(self, record, action, None)
        async with owner.repository.admission(RiskBook.PAPER):
            _cleanup_owned(self)
            _task(self, owner, engine)
            result = await owner.repository.commit_journal_async(loan)
            _cleanup_owned(self)
            _task(self, owner, engine)
            final = self.order(record.key)
            if (
                not result
                or final is None
                or final.state is not OrderState.REJECTED
                or self.dispatch_state(record.key) != "NOT_SENT"
            ):
                raise InvalidCommit("PAPER_RECORDS_ACTUAL_O2_FULL_REQUIRED")
            return final.state

    async def pending_primary_effects(
        self, *, deadline_ns: int
    ) -> tuple[PaperPrimaryEffectDebt, ...]:
        """Durable original effects remain debt; this read never marks them consumed."""
        owner = _owned(self)
        source, original = _setting_source_method(owner, "primary_effect_debts")
        result = await original(source, self, deadline_ns=deadline_ns)
        _owned(self)
        return cast("tuple[PaperPrimaryEffectDebt, ...]", result)

    async def observed(self, record: DispatchRecord, evidence: OrderEvidence) -> OrderState | None:
        owner = _owned(self)
        _task(self, owner, _engine(self, owner))
        if (
            type(record) is not DispatchRecord
            or type(evidence) is not OrderEvidence
            or self.record(record.key) != record
            or self.dispatch_state(record.key) != "SENT"
        ):
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_SENT_OBSERVATION_REQUIRED")
        # The retained Source publishes original receptions before physical
        # retirement. This is only its authenticated completed-state read.
        source, original = _setting_source_method(owner, "primary_observed_state")
        return cast("OrderState | None", original(source, self, record, evidence))

    async def finish_recovery_async(self, engine: ExecEngine) -> None:
        owner = _cleanup_owned(self)
        _task_value, lease = _task(self, owner, engine)
        if not lease.recovery or engine._twap is not None:
            raise InvalidCommit("PAPER_RECORDS_SCOPED_NATIVE_SCHEDULE_OWNER_REQUIRED")
        book = owner.repository.read(RiskBook.PAPER)
        scope = owner.state.scope
        if book is None or scope is None:
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_RECOVERY_BOOK_REQUIRED")
        for item in book.ledger.items:
            if item.spec.original.key.segment is scope.segment:
                schedule = schedule_view(item)
                if schedule is not None and not schedule.ended:
                    raise InvalidCommit("PAPER_RECORDS_SCOPED_NATIVE_SCHEDULE_OWNER_REQUIRED")
        # No open owned schedule exists: the original scoped O2 scan completed.
        # This does not manufacture END, retry SENT or release unknown debt.

    def commit(self, admitted: object, record: DispatchRecord) -> RiskCode | None:
        del admitted, record
        _owned(self)
        raise InvalidCommit("PAPER_RECORDS_ORIGINAL_ASYNC_COMMIT_REQUIRED")

    async def commit_async(
        self, admitted: AdmittedEntry, record: DispatchRecord, *, deadline_ns: int
    ) -> RiskCode | None:
        owner = _owned(self)
        engine = _engine(self, owner)
        task, lease = _task(self, owner, engine)
        before = _snapshot(self)
        if type(record) is not DispatchRecord or record.key in dict(before.dispatches):
            raise InvalidCommit("PAPER_RECORDS_FRESH_ORIGINAL_TX1_REQUIRED")
        _ADMITTED_SURFACE.check()
        if type(admitted) is not NativePaperAdmittedEntry:
            raise InvalidCommit("PAPER_RECORDS_ORIGINAL_ADMISSION_REQUIRED")
        result = await _ADMITTED_COMMIT(admitted, engine, record, deadline_ns=deadline_ns)
        _owned(self)
        current_task, current_lease = _task(self, owner, engine)
        if (
            current_task is not task
            or current_lease is not lease
            or _snapshot(self).publication_id == before.publication_id
            or result is not None
            or type(record) is not DispatchRecord
            or self.record(record.key) != record
            or self.dispatch_state(record.key) != "CREATED"
            or self.order(record.key) is None
        ):
            raise InvalidCommit("PAPER_RECORDS_ACTUAL_TX1_MACHINE_REQUIRED")
        owner.state.tasks[task] = replace(
            lease,
            entries=(*lease.entries, (record.key, canonical_bytes(record.body()))),
        )
        return None


@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _SystemLedger:
    actor: weakref.ReferenceType[NativePaperOrderRecords]

    def __getattribute__(self, name: str) -> object:
        # Original Engine uses a structural async ledger port. Authenticate its
        # defining slots/Code before any callback binding, including after await.
        _SYSTEM_LEDGER_SURFACE.check()
        return object.__getattribute__(self, name)

    def reserve(self, record: DispatchRecord) -> None:
        _system_ledger_owner(self)
        del record
        raise InvalidCommit("PAPER_SYSTEM_ASYNC_TX1_REQUIRED")

    def never_sent(self, key: DispatchKey) -> None:
        _system_ledger_owner(self)
        del key
        raise InvalidCommit("PAPER_SYSTEM_ASYNC_O2_REQUIRED")

    async def reserve_async(self, record: DispatchRecord, *, deadline_ns: int) -> None:
        actor = _system_ledger_owner(self)
        await _SYSTEM_RESERVE(actor, record, deadline_ns=deadline_ns)

    async def claim_sent_async(self, record: DispatchRecord, *, deadline_ns: int) -> bool:
        actor = _system_ledger_owner(self)
        return await _SYSTEM_CLAIM(actor, record, deadline_ns=deadline_ns)

    async def never_sent_async(self, key: DispatchKey) -> None:
        actor = _system_ledger_owner(self)
        await _SYSTEM_O2(actor, key)


def _system_ledger_owner(port: _SystemLedger) -> NativePaperOrderRecords:
    _SYSTEM_LEDGER_SURFACE.check()
    if type(port) is not _SystemLedger or _SystemLedger is not _SYSTEM_LEDGER_SURFACE.cls:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_LEDGER_REQUIRED")
    issued = _SYSTEM_PORTS.get(port)
    if issued is None:
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_LEDGER")
    _journal_issuer_definition()
    if type(_NATIVE_PAPER_JOURNAL_ISSUER) is not _JOURNAL_ISSUER_CLASS:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_ACTOR_ISSUER_REQUIRED")
    _JOURNAL_ISSUER_CHECK(_NATIVE_PAPER_JOURNAL_ISSUER)
    actor = _SYSTEM_LEDGER_ACTOR.__get__(port, _SystemLedger)()
    if (
        type(actor) is not NativePaperOrderRecords
        or issued() is not actor
        or _owned(actor).state.system is not port
    ):
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_LEDGER")
    return actor


def _holder_types() -> tuple[type[_ActorOwner], type[_ActorState]]:
    _OWNER_SURFACE.check()
    _STATE_SURFACE.check()
    if _ActorOwner is not _OWNER_SURFACE.cls or _ActorState is not _STATE_SURFACE.cls:
        raise InvalidCommit("PAPER_RECORDS_ORIGINAL_HOLDERS_REQUIRED")
    return _ActorOwner, _ActorState


def _owned(actor: NativePaperOrderRecords) -> _ActorOwner:
    _ACTOR_SURFACE.check()
    if (
        NativePaperOrderRecords is not _ACTOR_SURFACE.cls
        or type(actor) is not NativePaperOrderRecords
    ):
        raise InvalidCommit("PAPER_RECORDS_UNISSUED_ACTOR")
    _original(actor, _ACTOR_SURFACE)
    owner_type, state_type = _holder_types()
    owner = _OWNERS.get(actor)
    if type(owner) is not owner_type or type(owner.state) is not state_type:
        raise InvalidCommit("PAPER_RECORDS_UNISSUED_OWNER")
    _repository_originals(owner.repository)
    admitted = _admission_owner(owner.admission)
    if admitted.repository is not owner.repository:
        raise InvalidCommit("PAPER_RECORDS_ORIGINAL_REPOSITORY_CHANGED")
    return owner


def _retiring_owned(actor: NativePaperOrderRecords) -> _ActorOwner:
    # Cleanup authenticates original completed ownership, never executable
    # availability. Observer withdrawal must not mask its original exception.
    _ACTOR_SURFACE.check()
    if (
        NativePaperOrderRecords is not _ACTOR_SURFACE.cls
        or type(actor) is not NativePaperOrderRecords
    ):
        raise InvalidCommit("PAPER_RECORDS_UNISSUED_RETIREMENT_ACTOR")
    _original(actor, _ACTOR_SURFACE)
    owner_type, state_type = _holder_types()
    owner = _OWNERS.get(actor)
    if type(owner) is not owner_type or type(owner.state) is not state_type:
        raise InvalidCommit("PAPER_RECORDS_UNISSUED_RETIREMENT_OWNER")
    return owner


def _cleanup_owned(actor: NativePaperOrderRecords) -> _ActorOwner:
    owner = _retiring_owned(actor)
    _repository_originals(owner.repository)
    storage = _runtime_storage(owner.metadata, owner.runtime)
    if (
        storage is not owner.storage
        or any(storage.get(name) is not value for name, value in owner.pins)
        or owner.metadata.started(owner.runtime) is not owner.repository
        or owner.metadata.store(owner.runtime) is not storage.get("_store")
        or owner.repository._store._clock is not owner.clock
    ):
        raise InvalidCommit("PAPER_RECORDS_ORIGINAL_CLEANUP_RUNTIME_CHANGED")
    _PUBLISHER_SURFACE.check()
    _PUBLISHER_CHECK(owner.publisher, owner.repository)
    return owner


def native_query_boot(records: NativePaperOrderRecords) -> str:
    """Original registered engine boot; DATA equality cannot bind an engine."""
    owner = _cleanup_owned(records)
    engine = _engine(records, owner)
    return engine._boot_id


def _engine(actor: object, owner: _ActorOwner) -> ExecEngine:
    engine = None if owner.state.engine is None else owner.state.engine()
    if engine is None:
        raise InvalidCommit("PAPER_RECORDS_BOUND_ENGINE_REQUIRED")
    _original(engine, _ENGINE)
    if (
        not all(
            value is actor
            for value in (engine._journal, engine._orders, engine._settlement, engine._machine_port)
        )
        or engine._admission is not owner.admission
        or engine._clock is not owner.state.clock
        or engine._plans is not owner.state.plans
        or engine._boot_id != owner.state.boot_id
        or type(engine._bounds) is not AcceptanceBounds
        or engine.bounds != owner.state.bounds
    ):
        raise InvalidCommit("PAPER_RECORDS_ENGINE_BINDING_CHANGED")
    return engine


def _enter_task(owner: _ActorOwner, engine: ExecEngine, *, recovery: bool) -> None:
    _TASK_SURFACE.check()
    if _ActorTask is not _TASK_SURFACE.cls:
        raise InvalidCommit("PAPER_RECORDS_ORIGINAL_TASK_CLASS_REQUIRED")
    task = asyncio.current_task()
    if task is None or task in owner.state.tasks:
        raise InvalidCommit("PAPER_RECORDS_FRESH_ORIGINAL_TASK_REQUIRED")
    owner.state.tasks[task] = _ActorTask(weakref.ref(engine), weakref.ref(task), recovery)


def _task(
    actor: NativePaperOrderRecords, owner: _ActorOwner, engine: ExecEngine
) -> tuple[asyncio.Task[object], _ActorTask]:
    _TASK_SURFACE.check()
    if _ActorTask is not _TASK_SURFACE.cls:
        raise InvalidCommit("PAPER_RECORDS_ORIGINAL_TASK_CLASS_REQUIRED")
    task = asyncio.current_task()
    if task is None or _engine(actor, owner) is not engine:
        raise InvalidCommit("PAPER_RECORDS_ORIGINAL_TASK_REQUIRED")
    lease = owner.state.tasks.get(task)
    if type(lease) is not _ActorTask or lease.task() is not task or lease.engine() is not engine:
        raise InvalidCommit("PAPER_RECORDS_UNISSUED_OR_FOREIGN_TASK")
    return task, lease


def _snapshot(actor: NativePaperOrderRecords) -> NativePaperMachineSnapshot:
    owner = _cleanup_owned(actor)
    return owner.repository.machine_snapshot()


_ACTOR_SURFACE = _surface(NativePaperOrderRecords, ("__hash__", "__eq__"))
_OWNER_SURFACE = _surface(_ActorOwner, ("__hash__", "__eq__"))
_STATE_SURFACE = _surface(_ActorState, ("__hash__", "__eq__"))

_TASK_SURFACE = _surface(_ActorTask, ("__hash__", "__eq__"))


def _corrected_sample(repository: NativePaperRiskRepository) -> int | None:
    # Defining references precede constructor/field/method lookup, including the
    # first import of this consumer. They supply no publication authority.
    from trader.risk import inputs  # noqa: PLC0415 -- Original Risk module completes before actor use.

    kind = inputs._NATIVE_REPOSITORY_CLOCK_CLASS
    if inputs.RepositoryClock is not kind or tuple(kind.__mro__) != tuple(
        base for base, _layout in inputs._NATIVE_REPOSITORY_CLOCK_LAYOUT
    ):
        raise InvalidCommit("PAPER_RECORDS_ORIGINAL_CORRECTED_CLOCK_REQUIRED")
    for base, layout in inputs._NATIVE_REPOSITORY_CLOCK_LAYOUT:
        actual = vars(base)
        expected = dict(layout)
        if any(actual.get(name) is not value for name, value in expected.items()) or any(
            name not in expected for name in actual
        ):
            raise InvalidCommit("PAPER_RECORDS_CORRECTED_CLOCK_LAYOUT_CHANGED")
    methods = inputs._NATIVE_REPOSITORY_CLOCK_METHODS
    if tuple(name for name, _fn, _code, _globals in methods) != ("__init__", "now_utc_ns"):
        raise InvalidCommit("PAPER_RECORDS_CORRECTED_CLOCK_METHODS_REQUIRED")
    for name, operation, code, globals_ in methods:
        if (
            vars(kind).get(name) is not operation
            or operation.__code__ is not code
            or operation.__globals__ is not globals_
        ):
            raise InvalidCommit("PAPER_RECORDS_CORRECTED_CLOCK_OPERATION_CHANGED")
    corrected = kind(repository)
    return kind.now_utc_ns(corrected)


def _journal_request(  # noqa: C901, PLR0912 -- One original pre-await actor/record/Clock capture, no authority from caller DATA.
    actor: NativePaperOrderRecords,
    record: DispatchRecord,
    action: LocalAction,
    deadline_ns: int | None,
) -> _NativePaperJournalInput:
    if type(action) is not LocalAction or type(record) is not DispatchRecord:
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_RECORD_ACTION_REQUIRED")
    owner = _owned(actor) if action is LocalAction.TX2_COMMITTED else _cleanup_owned(actor)
    engine = _engine(actor, owner)
    task, lease = _task(actor, owner, engine)
    before = owner.repository._capture_root()
    machine = _snapshot(actor)
    if record.scope != owner.state.scope or actor.record(record.key) != record:
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_AUDITED_RECORD_REQUIRED")
    order = actor.order(record.key)
    if order is None or order.state is not OrderState.CREATED:
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_CREATED_ORDER_REQUIRED")
    metadata, storage, clock = owner.metadata, owner.storage, owner.clock
    report_wait = metadata.get(storage.get("_settings"), EXEC_REPORT_WAIT_MS)
    now = clock.monotonic_ns()
    if (
        type(report_wait) is not int
        or report_wait <= 0
        or storage.get("_report_wait") != report_wait
        or type(now) is not int
        or now < 0
    ):
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_REPORT_WAIT_AND_CLOCK_REQUIRED")
    normal_deadline = now + report_wait * 1_000_000
    if action is LocalAction.TX2_COMMITTED:
        if (
            lease.recovery
            or record.tx2_boot_id != engine._boot_id
            or type(deadline_ns) is not int
            or deadline_ns <= now
        ):
            raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_SEND_HORIZON_REQUIRED")
        if dict(lease.entries).get(record.key) != canonical_bytes(record.body()):
            raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_TASK_TX1_RECEIPT_REQUIRED")
        last_handoff, _last_sign = send_window(record, engine.bounds)
        if deadline_ns > last_handoff:
            raise InvalidCommit("PAPER_JOURNAL_SEND_HORIZON_CANNOT_EXTEND")
        corrected = _corrected_sample(owner.repository)
        if corrected is None or type(corrected) is not int or corrected < 0:
            raise InvalidCommit("PAPER_JOURNAL_OWNED_CORRECTED_TIME_UNAVAILABLE")
        evidence = LocalEvidence(action, now, corrected // 1_000_000, record.horizon_local_ns)
        observation_deadline = min(normal_deadline, deadline_ns)
    elif action in (LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2):
        if deadline_ns is not None or lease.recovery != (action is LocalAction.RESTART_NO_TX2):
            raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_O2_SCOPE_REQUIRED")
        evidence = LocalEvidence(action, now)
        observation_deadline = normal_deadline
    else:
        raise InvalidCommit("PAPER_JOURNAL_LOCAL_ACTION_NOT_OWNED")
    if owner.repository._capture_root() is not before or _snapshot(actor) is not machine:
        raise InvalidCommit("PAPER_JOURNAL_CAPTURE_CHANGED_DURING_ORIGINAL_SAMPLE")
    kind = native_paper_journal_input_type()
    return kind(
        owner.repository,
        weakref.ref(actor),
        weakref.ref(engine),
        weakref.ref(task),
        lease,
        before,
        machine,
        record,
        evidence,
        observation_deadline,
    )


def _journal_capture_financially_current(captured: _NativePaperJournalInput) -> bool:
    """CONTENT-NOT-POINTER-ON-ORDER-PATH-20261122: the current Root still carries the captured
    Root's financial content and the machine publication is still the captured one. Measured
    (DIAG-PATHNEXT-950865ed-B): the TX2 journal check on the retained worker refused with only
    "root_ne": a market publication on the loop replaced the Root pointer. A risk FULL changes
    the financial content; a journal or economic FULL installs a new machine publication; both
    still refuse."""
    current, coordinate = captured.repository._root_and_coordinate()
    return (
        same_financial_root(current, captured.root)
        and coordinate[1] == captured.machine.publication_id
    )


def _system_capture_financially_current(captured: _NativePaperSystemInput) -> bool:
    """CONTENT-NOT-POINTER-ON-ORDER-PATH-20261122 at the SYSTEM capture: the current Root still
    carries the captured Root's financial content. Measured (DIAG-CAPCUR3-56dad994-B): the TX2
    SYSTEM check on the Writer refused PAPER_SYSTEM_CURRENT_CAPTURE_CHANGED with only the Root
    pointer replaced (financial content, lease, machine snapshot and ~1.1 s of deadline all
    unchanged): a volatile publication had replaced the pointer. A risk FULL builds new financial
    content and still refuses; the machine snapshot, lease and deadline are checked separately."""
    return same_financial_root(captured.repository._capture_root(), captured.root)


def _journal_capture_current(captured: _NativePaperJournalInput, *, caller: bool) -> None:
    kind = native_paper_journal_input_type()
    if type(captured) is not kind:
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_CAPTURE_REQUIRED")
    _repository_originals(captured.repository)
    _ACTOR_SURFACE.check()
    owner_type, state_type = _holder_types()
    _TASK_SURFACE.check()
    if _ActorTask is not _TASK_SURFACE.cls:
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_TASK_CLASS_REQUIRED")
    actor, engine, task = captured.actor(), captured.engine(), captured.task()
    if type(actor) is not NativePaperOrderRecords or engine is None or task is None:
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_CAPTURE_OWNERS_REQUIRED")
    owner = _OWNERS.get(actor)
    if type(owner) is not owner_type or type(owner.state) is not state_type:
        raise InvalidCommit("PAPER_JOURNAL_UNISSUED_CAPTURE_ACTOR")
    lease = owner.state.tasks.get(task)
    if (
        type(lease) is not _ActorTask
        or lease is not captured.lease
        or lease.task() is not task
        or lease.engine() is not engine
        or owner.state.engine is None
        or owner.state.engine() is not engine
        or owner.repository is not captured.repository
        or not _journal_capture_financially_current(captured)
        or (caller and asyncio.current_task() is not task)
    ):
        raise InvalidCommit("PAPER_JOURNAL_CAPTURE_OWNER_OR_TASK_CHANGED")
    _original(engine, _ENGINE)
    engine = cast("ExecEngine", engine)
    if (
        not all(
            value is actor
            for value in (engine._journal, engine._orders, engine._settlement, engine._machine_port)
        )
        or engine._admission is not owner.admission
        or engine._clock is not owner.state.clock
        or engine._plans is not owner.state.plans
        or engine._boot_id != owner.state.boot_id
        or type(engine._bounds) is not AcceptanceBounds
        or engine.bounds != owner.state.bounds
        or captured.record.scope != owner.state.scope
    ):
        raise InvalidCommit("PAPER_JOURNAL_CAPTURE_ENGINE_BINDING_CHANGED")


def _repository_originals(repository: NativePaperRiskRepository) -> None:
    _journal_repository_definition(repository)
    if type(repository) is not _NATIVE_PAPER_JOURNAL_CLASS:
        raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_REPOSITORY_REQUIRED")
    for name, operation, code, globals_ in (
        *_NATIVE_PAPER_READ_ORIGINALS,
        *_NATIVE_PAPER_JOURNAL_ORIGINALS,
    ):
        if (
            vars(_NATIVE_PAPER_JOURNAL_CLASS).get(name) is not operation
            or operation.__code__ is not code
            or operation.__globals__ is not globals_
            or name in object.__getattribute__(repository, "__dict__")
        ):
            raise InvalidCommit("PAPER_JOURNAL_ORIGINAL_REPOSITORY_OPERATION_CHANGED")


def _setting_plan_methods(owner: _ActorOwner) -> dict[str, FunctionType]:
    from trader.risk.paper_prepared import _ENTRY_PLAN_METADATA_SURFACE  # noqa: PLC0415 -- Defining closed capsule surface precedes capsule field lookup.
    from trader.sys.service.paper_plans import _NATIVE_PAPER_ENTRY_STAGE_METADATA  # noqa: PLC0415 -- Original defining module is complete before an actor starts a setting.

    _ENTRY_PLAN_METADATA_SURFACE.check()
    metadata = _NATIVE_PAPER_ENTRY_STAGE_METADATA
    if metadata is None or type(metadata) is not _ENTRY_PLAN_METADATA_SURFACE.cls:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PLAN_DECLARATION_REQUIRED")
    metadata.check()
    planned = _PLAN_OWNED(cast("NativePaperPlans", owner.state.plans))
    if planned.repository is not owner.repository or planned.runtime is not owner.runtime:
        raise InvalidCommit("PAPER_SYSTEM_SAME_PLAN_OWNER_REQUIRED")
    result = {name: value for name, value in metadata.surface.slots if type(value) is FunctionType}
    if "setting_inputs" not in result:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_SETTING_INPUTS_REQUIRED")
    return result


def _system_runtime_metadata(captured: _NativePaperSystemInput) -> _RuntimeMetadata:
    actor = captured.actor()
    if type(actor) is not NativePaperOrderRecords:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_ACTOR_REQUIRED")
    owner = _cleanup_owned(actor)
    owner.metadata.check()
    return owner.metadata


def _system_runtime_storage(
    captured: _NativePaperSystemInput, runtime: object
) -> dict[str, object]:
    actor = captured.actor()
    if type(actor) is not NativePaperOrderRecords:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_ACTOR_REQUIRED")
    owner = _cleanup_owned(actor)
    if owner.runtime is not runtime or owner.repository is not captured.repository:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_RUNTIME_REQUIRED")
    storage = _runtime_storage(owner.metadata, owner.runtime)
    check = dict(owner.metadata.runtime.slots).get("_check_system_workers")
    if type(check) is not staticmethod:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_WORKER_METHODS_REQUIRED")
    check.__func__()
    return storage


def _system_recovery_task(
    actor: NativePaperOrderRecords, owner: _ActorOwner, task: asyncio.Task[object]
) -> _ActorTask:
    _TASK_SURFACE.check()
    lease = owner.state.system_recovery.get(task)
    engine = _engine(actor, owner)
    port = owner.state.system
    if (
        type(lease) is not _ActorTask
        or owner.state.tasks.get(task) is not lease
        or lease.task() is not task
        or lease.engine() is not engine
        or not lease.recovery
        or not lease.system
        or engine._submitted
        or port is None
        or cast("object", engine._system) is not port
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_RECOVERY_LEASE_REQUIRED")
    _system_ledger_owner(port)
    return lease


async def _recover_system_created(
    actor: NativePaperOrderRecords, owner: _ActorOwner, task: asyncio.Task[object], key: DispatchKey
) -> None:
    lease = _system_recovery_task(actor, owner, task)
    if type(key) is not DispatchKey or key.purpose is not DispatchPurpose.SETTING_LEVERAGE:
        raise InvalidCommit("PAPER_SYSTEM_RECOVERY_EXACT_SETTING_KEY_REQUIRED")
    state = actor.dispatch_state(key)
    if state == "NOT_SENT":
        return
    if state != "CREATED":
        raise InvalidCommit("PAPER_SYSTEM_RECOVERY_CANNOT_RESEND_SENT")
    wait = owner.metadata.get(owner.storage.get("_settings"), EXEC_REPORT_WAIT_MS)
    now = owner.clock.monotonic_ns()
    if type(wait) is not int or wait <= 0 or owner.storage.get("_report_wait") != wait:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_RECOVERY_WAIT_REQUIRED")
    deadline = now + wait * 1_000_000
    before, machine = owner.repository._capture_root(), _snapshot(actor)
    source, read = _setting_source_method(owner, "read_system_origin")
    record, origin_json = await read(source, actor, key, machine, deadline_ns=deadline)
    if (
        _system_recovery_task(actor, owner, task) is not lease
        or owner.repository._capture_root() is not before
        or _snapshot(actor) is not machine
        or owner.clock.monotonic_ns() >= deadline
        or type(record) is not DispatchRecord
        or record.key != key
        or actor.record(key) != record
        or actor.order(key) is not None
        or actor.dispatch_state(key) != "CREATED"
        or type(origin_json) is not str
    ):
        raise InvalidCommit("PAPER_SYSTEM_RECOVERY_ORIGIN_OR_CURRENTNESS_CHANGED")
    origin = loads_strict(origin_json.encode("ascii"))
    if type(origin) is not dict or origin.get("format") != "trader.native-setting-origin.v1":
        raise InvalidCommit("PAPER_SYSTEM_RECOVERY_TYPED_ORIGIN_REQUIRED")
    # Preserve actual original parent JSON; only this non-SEND phase changes.
    origin["phase"], origin["outcome_json"] = "O2", None
    evidence = LocalEvidence(LocalAction.RESTART_NO_TX2, now)
    captured = native_paper_system_input_type()(
        owner.repository,
        weakref.ref(actor),
        cast("weakref.ReferenceType[object]", lease.engine),
        lease.task,
        lease,
        before,
        machine,
        record,
        NativePaperSystemPhase.O2,
        evidence,
        canonical_bytes(origin).decode("ascii"),
        None,
        deadline,
    )
    owner.state.recovery_captures[captured] = tuple(
        getattr(captured, name) for name in _SYSTEM_CAPTURE_FIELDS
    )
    async with owner.repository.admission(RiskBook.PAPER):
        if (
            not await owner.repository.commit_system_async(captured)
            or actor.dispatch_state(key) != "NOT_SENT"
        ):
            raise InvalidCommit("PAPER_SYSTEM_RECOVERY_ACTUAL_O2_FULL_REQUIRED")


def _system_stage(
    actor: NativePaperOrderRecords,
    owner: _ActorOwner,
    task: asyncio.Task[object],
    *,
    cleanup: bool = False,
    metadata_owner: object | None = None,
) -> _SystemStage:
    _SYSTEM_STAGE_SURFACE.check()
    stage = owner.state.settings.get(task)
    engine = owner.state.engine
    if (
        type(stage) is not _SystemStage
        or stage.actor() is not actor
        or stage.task() is not task
        or engine is None
        or stage.engine() is not engine()
    ):
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_SETTINGS_STAGE")
    witness = _SYSTEM_STAGES.get(stage)
    if witness is None or any(
        actual is not original
        for actual, original in zip(
            (stage.actor, stage.engine, stage.task, stage.inputs, stage.deadline_ns),
            witness[:-1],
            strict=True,
        )
    ):
        raise InvalidCommit("PAPER_SYSTEM_SETTINGS_STAGE_ISSUANCE_CHANGED")
    from trader.sys.service.paper_plans import (  # noqa: PLC0415 -- Original defining parent completion is authenticated BEFORE its helper.
        _NATIVE_PAPER_SETTING_PARENT_COMPLETION,
        _held,
        _require_native_paper_setting_parent,
        _setting_parent_metadata,
    )

    if not isinstance(witness[-1], weakref.ReferenceType) or witness[-1]() is not stage.parent:
        raise InvalidCommit("PAPER_SYSTEM_SETTINGS_PARENT_CAPTURE_CHANGED")
    _require_native_paper_setting_parent(_NATIVE_PAPER_SETTING_PARENT_COMPLETION)()
    if metadata_owner is None:
        _setting_plan_methods(owner)
        planned = _PLAN_OWNED(cast("NativePaperPlans", owner.state.plans))
    else:
        planned = _setting_parent_metadata(
            cast("NativePaperPlans", owner.state.plans),
            stage.parent if metadata_owner is stage else metadata_owner,
            stage.inputs,
        )
    held = stage.inputs.held
    approval = None if held.answer is None else held.answer.approval
    now = owner.clock.monotonic_ns()
    if (
        approval is None
        or _held(planned, approval) is not held
        or held.answer is None
        or held.answer.verdict.policy_hash != stage.inputs.inputs.policy_hash
        or (not cleanup and stage.revoked)
        or type(now) is not int
        or now < 0
        or (not cleanup and now >= stage.deadline_ns)
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PARENT_OR_HORIZON_CHANGED")
    if not cleanup:
        snapshot = owner.repository.read(RiskBook.PAPER)
        if snapshot is None or snapshot.stamp != stage.inputs.inputs.expected:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_H5_FINANCIAL_STAMP_CHANGED")
        from trader_domain.exchange_models import MarginType  # noqa: PLC0415 -- Original H5 checker, no financial effect.
        from trader_domain.risk_evaluate import (  # noqa: PLC0415
            _NATIVE_PAPER_SETTING_CHECK_COMPLETION,
            _require_native_paper_setting_check,
        )

        check = _require_native_paper_setting_check(_NATIVE_PAPER_SETTING_CHECK_COMPLETION)
        if type(check) is not FunctionType:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_H5_CHECK_REQUIRED")
        codes = check(
            stage.inputs.inputs.inputs,
            stage.inputs.inputs.limits,
            key=stage.inputs.spec.key,
            leverage=approval.target_leverage,
            margin_type=MarginType.ISOLATED,
        )
        if codes:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_H5_REFUSED")
    return stage


def _system_request(
    actor: NativePaperOrderRecords,
    record: DispatchRecord,
    phase: NativePaperSystemPhase,
    deadline_ns: int | None,
) -> _NativePaperSystemInput:
    owner = _cleanup_owned(actor) if phase is NativePaperSystemPhase.O2 else _owned(actor)
    engine = _engine(actor, owner)
    task, lease = _task(actor, owner, engine)
    stage = _system_stage(actor, owner, task, cleanup=phase is NativePaperSystemPhase.O2)
    if (
        not lease.system
        or record.key.purpose is not DispatchPurpose.SETTING_LEVERAGE
        or record.scope != owner.state.scope
        or record.instrument != stage.inputs.spec.key
    ):
        raise InvalidCommit("PAPER_SYSTEM_EXACT_NO_ORDER_SETTING_REQUIRED")
    before, machine = owner.repository._capture_root(), _snapshot(actor)
    now = owner.clock.monotonic_ns()
    wait = owner.metadata.get(owner.storage.get("_settings"), EXEC_REPORT_WAIT_MS)
    if type(wait) is not int or wait <= 0 or owner.storage.get("_report_wait") != wait:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_REPORT_WAIT_REQUIRED")
    bound = now + wait * 1_000_000
    evidence = None
    if phase is NativePaperSystemPhase.TX1:
        if (
            deadline_ns is None
            or record.tx2_boot_id != engine._boot_id
            or dict(machine.dispatches).get(record.key) is not None
        ):
            raise InvalidCommit("PAPER_SYSTEM_FRESH_ORIGINAL_TX1_REQUIRED")
        bound = min(bound, stage.deadline_ns, deadline_ns)
    else:
        if actor.record(record.key) != record or actor.order(record.key) is not None:
            raise InvalidCommit("PAPER_SYSTEM_CANONICAL_NO_ORDER_RECORD_REQUIRED")
        if phase is NativePaperSystemPhase.TX2:
            corrected = _corrected_sample(owner.repository)
            last_handoff, _last_sign = send_window(record, engine.bounds)
            if (
                deadline_ns is None
                or corrected is None
                or deadline_ns > last_handoff
                or dict(lease.entries).get(record.key) != canonical_bytes(record.body())
            ):
                raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_TX1_SEND_CUSTODY_REQUIRED")
            evidence = LocalEvidence(
                LocalAction.TX2_COMMITTED, now, corrected // 1_000_000, record.horizon_local_ns
            )
            bound = min(bound, stage.deadline_ns, deadline_ns)
        elif phase is NativePaperSystemPhase.O2:
            if deadline_ns is not None:
                raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_O2_BUDGET_REQUIRED")
            evidence = LocalEvidence(LocalAction.NOT_SENT, now)
        elif phase is not NativePaperSystemPhase.SETTING_OUTCOME:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PHASE_REQUIRED")
    if now >= bound:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_HORIZON_EXPIRED")
    origin_json = _system_origin(stage, record, phase)
    kind = native_paper_system_input_type()
    capture = kind(
        owner.repository,
        weakref.ref(actor),
        weakref.ref(engine),
        weakref.ref(task),
        lease,
        before,
        machine,
        record,
        phase,
        evidence,
        origin_json,
        stage.outcome if phase is NativePaperSystemPhase.SETTING_OUTCOME else None,
        bound,
    )
    stage.captures[capture] = (
        *tuple(getattr(capture, name) for name in _SYSTEM_CAPTURE_FIELDS),
        stage.parent,
    )
    return capture


def _system_origin(
    stage: _SystemStage, record: DispatchRecord, phase: NativePaperSystemPhase
) -> str:
    from trader.sys.service.paper_plans import _json  # noqa: PLC0415 -- Existing original canonical model codec.
    from trader_domain.risk_inputs import RiskInputs  # noqa: PLC0415
    from trader_domain.risk_limits import RiskLimitSet  # noqa: PLC0415
    from trader_domain.risk_ports import GateAnswer  # noqa: PLC0415
    from trader_domain.venue_models import SettingRequest  # noqa: PLC0415

    held = stage.inputs.held
    if held.answer is None or held.answer.approval is None:
        raise InvalidCommit("PAPER_SYSTEM_ACTUAL_PARENT_ANSWER_REQUIRED")
    approval = held.answer.approval
    request = SettingRequest(
        scope=record.scope,
        key=record.instrument,
        dispatch_key=record.key,
        leverage=approval.target_leverage,
        margin_type=None,
    )
    return canonical_bytes(
        {
            "format": "trader.native-setting-origin.v1",
            "phase": phase.value,
            "intent_json": _json(TradeIntent, held.intent),
            "answer_json": _json(GateAnswer, held.answer),
            "inputs_json": _json(RiskInputs, stage.inputs.inputs.inputs),
            "limits_json": _json(RiskLimitSet, stage.inputs.inputs.limits),
            "request_json": _json(SettingRequest, request),
            "record_json": canonical_bytes(record.body()).decode("ascii"),
            "outcome_json": stage.outcome_json
            if phase is NativePaperSystemPhase.SETTING_OUTCOME
            else None,
        }
    ).decode("ascii")


def _system_capture_current(  # noqa: C901 -- Separate issued recovery and send capture; original caller checks remain intact.
    captured: _NativePaperSystemInput, *, caller: bool, current: bool
) -> None:
    kind = native_paper_system_input_type()
    if type(captured) is not kind:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CAPTURE_REQUIRED")
    actor, engine, task = captured.actor(), captured.engine(), captured.task()
    if type(actor) is not NativePaperOrderRecords or engine is None or task is None:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CAPTURE_OWNERS_REQUIRED")
    if current and not caller:
        from trader.risk.native_paper import (  # noqa: PLC0415 -- Authenticate defining completion BEFORE the actual Work checker.
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION,
            _require_native_paper_system_execution,
        )

        _require_native_paper_system_execution(
            _NATIVE_PAPER_SYSTEM_EXECUTION_COMPLETION, "_require_system_execution"
        )(captured)
    owner = _cleanup_owned(actor) if current else _retiring_owned(actor)
    recovery = owner.state.recovery_captures.get(captured)
    if recovery is not None:
        if (
            any(
                getattr(captured, name) is not expected
                for name, expected in zip(_SYSTEM_CAPTURE_FIELDS, recovery, strict=True)
            )
            or captured.repository is not owner.repository
            or (caller and asyncio.current_task() is not task)
        ):
            raise InvalidCommit("PAPER_SYSTEM_RECOVERY_CAPTURE_CHANGED")
        if (
            captured.phase is not NativePaperSystemPhase.O2
            or captured.evidence is None
            or captured.evidence.action is not LocalAction.RESTART_NO_TX2
            or captured.outcome is not None
        ):
            raise InvalidCommit("PAPER_SYSTEM_RECOVERY_ONLY_O2")
        if current and (
            _system_recovery_task(actor, owner, task) is not captured.lease
            or owner.repository._capture_root() is not captured.root
            or _snapshot(actor) is not captured.machine
            or owner.clock.monotonic_ns() >= captured.deadline_ns
        ):
            raise InvalidCommit("PAPER_SYSTEM_RECOVERY_CURRENTNESS_CHANGED")
        return
    _SYSTEM_STAGE_SURFACE.check()
    stage = owner.state.settings.get(task)
    if type(stage) is not _SystemStage:
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_CAPTURE_STAGE")
    witness = stage.captures.get(captured)
    if witness is None or any(
        getattr(captured, name) is not expected
        for name, expected in zip(_SYSTEM_CAPTURE_FIELDS, witness[:-1], strict=True)
    ):
        raise InvalidCommit("PAPER_SYSTEM_CAPTURE_ISSUANCE_CHANGED")
    if (
        owner.repository is not captured.repository
        or stage.engine() is not engine
        or stage.task() is not task
        or (caller and asyncio.current_task() is not task)
    ):
        raise InvalidCommit("PAPER_SYSTEM_CAPTURE_OWNER_OR_TASK_CHANGED")
    if current:
        _system_stage(
            actor,
            owner,
            task,
            cleanup=captured.phase is NativePaperSystemPhase.O2,
            metadata_owner=None if caller else witness[-1],
        )
        if (
            owner.state.tasks.get(task) is not captured.lease
            or not _system_capture_financially_current(captured)
            or _snapshot(actor) is not captured.machine
            or owner.clock.monotonic_ns() >= captured.deadline_ns
        ):
            _diag_root, _diag_coord = captured.repository._root_and_coordinate()
            _diag_machine = _snapshot(actor)
            print(  # noqa: T201 -- DIAG (temporary, to be reverted)
                "DIAG_CAPCUR2_REFUSED",
                {
                    "caller": caller,
                    "phase": str(captured.phase),
                    "lease_changed": owner.state.tasks.get(task) is not captured.lease,
                    "root_pointer_changed": _diag_root is not captured.root,
                    "root_financial_same": same_financial_root(_diag_root, captured.root),
                    "machine_changed": _diag_machine is not captured.machine,
                    "machine_publication_same": getattr(_diag_machine, "publication_id", None)
                    == getattr(captured.machine, "publication_id", None),
                    "deadline_left_ms": (captured.deadline_ns - owner.clock.monotonic_ns()) / 1e6,
                    "task": getattr(task, "get_name", lambda: "?")(),
                    "lease_type": type(owner.state.tasks.get(task)).__name__,
                    "captured_lease_type": type(captured.lease).__name__,
                    "task_done": task.done(),
                },
                flush=True,
            )
            raise InvalidCommit("PAPER_SYSTEM_CURRENT_CAPTURE_CHANGED")


def _system_outcome_json(captured: _NativePaperSystemInput) -> str:
    _system_capture_current(captured, caller=False, current=True)
    actor, task = captured.actor(), captured.task()
    if type(actor) is not NativePaperOrderRecords or task is None:
        raise InvalidCommit("PAPER_SYSTEM_OUTCOME_OWNER_REQUIRED")
    stage = _cleanup_owned(actor).state.settings.get(task)
    if (
        type(stage) is not _SystemStage
        or captured.outcome is not stage.outcome
        or stage.outcome is None
        or type(stage.outcome_json) is not str
    ):
        raise InvalidCommit("PAPER_SYSTEM_ACTUAL_OUTCOME_PROOF_REQUIRED")
    source, method = _setting_source_method(_cleanup_owned(actor), "setting_outcome_metadata")
    record, payload = method(source, stage.outcome)
    if type(payload) is not str or record != captured.record or payload != stage.outcome_json:
        raise InvalidCommit("PAPER_SYSTEM_SOURCE_OUTCOME_CHANGED")
    return payload


def _setting_source_method(owner: _ActorOwner, name: str) -> tuple[object, FunctionType]:
    from trader.store.repos.paper import _NATIVE_FLAT_PORTS_CANONICAL, PaperRepository  # noqa: PLC0415 -- Only original closed source declaration is used; no Store work here.

    storage = _runtime_storage(owner.metadata, owner.runtime)
    if storage is not owner.storage:
        raise InvalidCommit("PAPER_SYSTEM_SOURCE_RUNTIME_CHANGED")
    paper, source = storage.get("_paper"), storage.get("_open_source")
    if type(paper) is not PaperRepository:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PAPER_REQUIRED")
    ports = paper._native_flat_ports
    if ports is None:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_SOURCE_PORTS_REQUIRED")
    _NATIVE_FLAT_PORTS_CANONICAL(ports)
    if type(source) is not tuple.__getitem__(ports, 0):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_SOURCE_REQUIRED")
    tuple.__getitem__(ports, 1)(source)
    method = dict(tuple.__getitem__(ports, 3)).get(name)
    if type(method) is not FunctionType:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_SOURCE_OPERATION_REQUIRED")
    return source, method


def _finish_system_capture(captured: _NativePaperSystemInput) -> None:
    actor, task = captured.actor(), captured.task()
    if type(actor) is not NativePaperOrderRecords or task is None:
        raise InvalidCommit("PAPER_SYSTEM_FINISH_OWNER_REQUIRED")
    owner = _retiring_owned(actor)
    if captured in owner.state.recovery_captures:
        _system_capture_current(captured, caller=False, current=False)
        del owner.state.recovery_captures[captured]
        owner.state.finished_recovery.add(captured)
        return
    if captured in owner.state.finished_recovery:
        return
    stage = owner.state.settings.get(task)
    if type(stage) is not _SystemStage:
        raise InvalidCommit("PAPER_SYSTEM_FINISH_STAGE_REQUIRED")
    if captured in stage.finished:
        return
    _system_capture_current(captured, caller=False, current=False)
    del stage.captures[captured]
    stage.finished.add(captured)


_SYSTEM_STAGE_SURFACE = _surface(_SystemStage)
_SYSTEM_STAGES: weakref.WeakKeyDictionary[_SystemStage, tuple[object, ...]] = (
    weakref.WeakKeyDictionary()
)
_SYSTEM_LEDGER_SURFACE = _surface(_SystemLedger)
_SYSTEM_LEDGER_ACTOR = vars(_SystemLedger)["actor"]
_SYSTEM_PORTS: weakref.WeakKeyDictionary[
    _SystemLedger, weakref.ReferenceType[NativePaperOrderRecords]
] = weakref.WeakKeyDictionary()
_SYSTEM_RESERVE = NativePaperOrderRecords.reserve_async
_SYSTEM_CLAIM = NativePaperOrderRecords.claim_sent_async
_SYSTEM_O2 = NativePaperOrderRecords.never_sent_async
_SYSTEM_CAPTURE_FIELDS = tuple(native_paper_system_input_type().__dataclass_fields__)


_NATIVE_PAPER_JOURNAL_ISSUER = _complete_native_paper_journal_issuer()
