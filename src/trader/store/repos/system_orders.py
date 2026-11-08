"""Original SYSTEM order snapshots in the existing audited FULL transaction.

No PRIMARY machine row, reservation, transaction, clock conversion or retrofit is
created here. Historical journal rows without this original history stay held.
"""

# ruff: noqa: SLF001 -- Same original registered native Writer/reader metadata.
from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from enum import Enum
from threading import Event, Lock, get_ident
from types import MethodType
from typing import TYPE_CHECKING, Protocol, cast
from weakref import ReferenceType, ref

from pydantic import TypeAdapter

from trader.store.audit_db import AuditContext, AuditLog, now
from trader.store.migrate import require_full
from trader.store.repos.base import load_row, outbox_pending, replace_pending
from trader.store.repos.models import DispatchRow, OrderRow
from trader.store.repos.order_machine import (
    OrderMachineRepository,
    copy_order,
    decode_order,
    order_json,
    registered_machine,
)
from trader.store.writer_thread import WriterThread
from trader_domain.canonical_json import loads_strict
from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import OrderKind
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord, JournalConflictError
from trader_domain.exec_machine import (
    LocalAction,
    LocalEvidence,
    OrderEffect,
    OrderEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.guard_wire import GateEffect, GateOrigin, WriteRequest, decode
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import canonical_json
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection

_ACTION = "SYSTEM_ORDER_SNAPSHOT_V2"
_FORMAT = "trader.native-system-order.v2"
_EVIDENCE: TypeAdapter[LocalEvidence | OrderEvidence] = TypeAdapter(LocalEvidence | OrderEvidence)
_EFFECTS: TypeAdapter[tuple[OrderEffect, ...]] = TypeAdapter(tuple[OrderEffect, ...])


class _OriginRuntime(Protocol):
    _closed: bool
    _loop_thread: int
    _users: dict[asyncio.Task[object], tuple[asyncio.Future[None], int, object]]
    _system_call: object | None


class _RecoveryCall(Protocol):
    owner: object
    task: asyncio.Task[object]
    engine: object
    records: object
    journal: object
    writer: WriterThread
    clock: object
    scope: VenueScope
    key: DispatchKey | None
    record: DispatchRecord | None
    deadline_ns: int


class _OriginEngine(Protocol):
    _native_system_emitter: SystemDispatchEmitter | None
    _clock: object
    _journal: object
    _system: object
    _orders: object
    _boot_id: str
    _settlement: object


class _OriginStage(Enum):
    TX1 = "TX1"
    TX2 = "TX2"
    O2 = "O2"


class _SystemObservationKind(Enum):
    KEYS = "KEYS"
    STATE = "STATE"
    NEVER_SENT = "NEVER_SENT"


@dataclass(frozen=True, slots=True, eq=False)
class _SystemObservationRead:
    """Actual metadata-only operation custody; never native order authority."""

    snapshots: SystemOrderSnapshots
    emitter: SystemDispatchEmitter
    task: asyncio.Task[object]
    call: object
    kind: _SystemObservationKind
    key: DispatchKey | None
    record: DispatchRecord | None
    deadline_ns: int


@dataclass(frozen=True, slots=True, eq=False)
class _SystemObservationIdentity:
    emitter: SystemDispatchEmitter
    runtime: object
    engine: object
    records: object
    journal: object
    scope: VenueScope
    task: asyncio.Task[object]
    call: object
    kind: _SystemObservationKind
    key: DispatchKey | None
    record: DispatchRecord | None
    record_body: str | None
    deadline_ns: int
    writer: WriterThread
    clock: object


@dataclass(frozen=True, slots=True, eq=False)
class _SystemObservationReturn:
    work: _SystemObservationRead
    identity: _SystemObservationIdentity
    writer: WriterConnection


@dataclass(frozen=True, slots=True, eq=False)
class _IssuedSystemRecord:
    record: ReferenceType[DispatchRecord]
    task: ReferenceType[asyncio.Task[object]]
    emitter: ReferenceType[SystemDispatchEmitter]
    writer: ReferenceType[WriterThread]
    body: str


@dataclass(frozen=True, slots=True, eq=False)
class _RecoveredSystemRecord(_IssuedSystemRecord):
    baseline: OrderRecord


@dataclass(frozen=True, slots=True, eq=False)
class _SystemRecoveryRead:
    snapshots: SystemOrderSnapshots
    emitter: SystemDispatchEmitter
    task: asyncio.Task[object]
    call: object
    key: DispatchKey
    deadline_ns: int


@dataclass(frozen=True, slots=True, eq=False)
class _SystemRecoveryReadReceipt:
    work: _SystemRecoveryRead
    writer: WriterConnection
    record: DispatchRecord | None
    record_body: str | None
    baseline_json: str | None


@dataclass(slots=True, eq=False)
class _SystemPhysicalOrigin:
    """A real queued callback retains these actual objects, not its observer."""

    snapshots: SystemOrderSnapshots
    issued: _IssuedSystemRecord
    record: DispatchRecord
    task: asyncio.Task[object]
    emitter: SystemDispatchEmitter
    stage: _OriginStage
    started: Event
    done: Event
    error: BaseException | None = None
    sequence: int | None = None
    finalization_error: BaseException | None = None


@dataclass(frozen=True, slots=True, eq=False)
class _SystemSnapshotReceipt:
    work: _SystemPhysicalOrigin
    issued: _IssuedSystemRecord
    record: DispatchRecord
    task: asyncio.Task[object]
    emitter: SystemDispatchEmitter
    writer: WriterConnection
    key: tuple[int, _OriginStage]
    sequence: int
    row_hash: str
    payload_json: str


@dataclass(frozen=True, slots=True, eq=False)
class _SystemOriginIdentity:
    issued: _IssuedSystemRecord
    record: DispatchRecord
    task: asyncio.Task[object]
    emitter: SystemDispatchEmitter
    stage: _OriginStage
    writer: WriterThread


@dataclass(frozen=True, slots=True, eq=False)
class _SystemObservedReturn:
    work: _SystemPhysicalOrigin
    identity: _SystemOriginIdentity


_EMITTER_SEAL = object()


class SystemDispatchEmitter:
    """Concrete closed emitter; caller callbacks and DTO flags are never accepted."""

    def __init__(
        self,
        snapshots: SystemOrderSnapshots,
        engine: object,
        runtime: object,
        scope: VenueScope,
        *,
        seal: object,
    ) -> None:
        if hasattr(self, "snapshots"):
            raise JournalConflictError("SYSTEM_ORIGIN_EMITTER_ALREADY_INITIALIZED")
        if seal is not _EMITTER_SEAL:
            raise JournalConflictError("SYSTEM_ORIGIN_CLOSED_BINDER_REQUIRED")
        self.snapshots, self.scope = snapshots, scope
        self._engine, self._runtime = ref(engine), ref(runtime)
        self._loop = asyncio.get_running_loop()

    @property
    def engine(self) -> object:
        engine = self._engine()
        if engine is None:
            raise JournalConflictError("SYSTEM_ORIGIN_ACTOR_RETIRED")
        return engine

    @property
    def runtime(self) -> object:
        runtime = self._runtime()
        if runtime is None:
            raise JournalConflictError("SYSTEM_ORIGIN_RUNTIME_RETIRED")
        return runtime

    def check_binding(self) -> None:
        snapshots = self.snapshots
        _SYSTEM_ORDER_METADATA_CHECK(snapshots)
        engine = cast("_OriginEngine", self.engine)
        if (
            snapshots._emitters.get(id(self.engine)) is not self
            or engine._native_system_emitter is not self
            or engine._clock is not snapshots.clock
            or engine._journal is not snapshots._journal
            or engine._system is not snapshots._journal
            or engine._orders is not snapshots._reader
            or engine._settlement is not self.runtime
            or engine._boot_id != snapshots.boot_id
        ):
            raise JournalConflictError("SYSTEM_ORIGIN_BOUND_ACTOR_CHANGED")

    def _issue_original_record(self, record: DispatchRecord) -> None:
        _SYSTEM_EMITTER_BINDING_CHECK(self)
        if not self.snapshots.eligible(record):
            return  # Original ALGO/setting/cancel paths remain separate.
        task = asyncio.current_task()
        runtime = cast("_OriginRuntime", self.runtime)
        user = None if task is None else runtime._users.get(task)
        if (
            task is None
            or runtime._closed
            or user is None
            or user[2] is not self.engine
            or get_ident() != runtime._loop_thread
            or asyncio.get_running_loop() is not self._loop
            or record.scope != self.scope
            or record.tx2_boot_id != self.snapshots.boot_id
        ):
            raise JournalConflictError("SYSTEM_ORIGIN_ACTUAL_ENGINE_TASK_REQUIRED")
        key = id(record)
        owner = self.snapshots

        def discard(dead: ReferenceType[DispatchRecord]) -> None:
            with owner._origin_lock:
                current = owner._issued.get(key)
                if current is not None and current.record is dead:
                    del owner._issued[key]
                    owner._committed.discard(key)

        entry = _IssuedSystemRecord(
            ref(record, discard),
            ref(task),
            ref(self),
            ref(owner.owner),
            canonical_json(record.body()),
        )
        with owner._origin_lock:
            if key in owner._issued:
                raise JournalConflictError("SYSTEM_ORIGIN_RECORD_ALREADY_ISSUED")
            owner._issued[key] = entry

    def current_owner_task(self) -> asyncio.Task[object]:
        _SYSTEM_EMITTER_BINDING_CHECK(self)
        task = asyncio.current_task()
        runtime = cast("_OriginRuntime", self.runtime)
        user = None if task is None else runtime._users.get(task)
        if (
            task is None
            or user is None
            or user[2] is not self.engine
            or get_ident() != runtime._loop_thread
            or asyncio.get_running_loop() is not self._loop
        ):
            raise JournalConflictError("SYSTEM_ORIGIN_ACTUAL_ENGINE_TASK_REQUIRED")
        return task


class SystemOrderSnapshots:
    """One journal's original registered native machine metadata, not its FSM."""

    def __init__(self, machine: OrderMachineRepository) -> None:
        if hasattr(self, "_origin_lock"):
            raise JournalConflictError("SYSTEM_ORIGIN_OWNER_ALREADY_INITIALIZED")
        if (
            type(machine) is not OrderMachineRepository
            or registered_machine(machine.owner) is not machine
            or machine._reader_token is None
            or machine._reader is None
        ):
            raise JournalConflictError("SYSTEM_ORDER_NATIVE_READER_REQUIRED")
        self.owner, self.clock, self.machine = machine.owner, machine.clock, machine
        self._reader, self._token = machine._reader, machine._reader_token
        self.boot_id, self.settle_window_ns = machine.boot_id, machine._settle_window_ns
        self._journal: object | None = None
        self._origin_lock = Lock()
        self._emitters: dict[int, SystemDispatchEmitter] = {}
        self._issued: dict[int, _IssuedSystemRecord] = {}
        self._physical: dict[tuple[int, _OriginStage], _SystemPhysicalOrigin] = {}
        self._committed: set[int] = set()
        self._receipts: dict[_SystemPhysicalOrigin, _SystemSnapshotReceipt] = {}
        self._physical_identity: dict[_SystemPhysicalOrigin, _SystemOriginIdentity] = {}
        self._observed: dict[_SystemPhysicalOrigin, _SystemObservedReturn] = {}
        self._recovery_reads: dict[
            _SystemRecoveryRead,
            tuple[SystemDispatchEmitter, asyncio.Task[object], object, DispatchKey, int],
        ] = {}
        self._recovery_threads: dict[_SystemRecoveryRead, int] = {}
        self._recovery_owners: dict[_SystemRecoveryRead, tuple[WriterThread, object]] = {}
        self._recovery_finished: set[_SystemRecoveryRead] = set()
        self._recovery_receipts: dict[_SystemRecoveryRead, _SystemRecoveryReadReceipt] = {}
        self._recovery_baselines: dict[_SystemRecoveryRead, OrderRecord] = {}
        self._observations: dict[_SystemObservationRead, _SystemObservationIdentity] = {}
        self._observation_threads: dict[_SystemObservationRead, int] = {}
        self._observation_finished: set[_SystemObservationRead] = set()
        self._observation_returns: dict[_SystemObservationRead, _SystemObservationReturn] = {}

    def bind_journal(self, journal: object) -> None:
        from trader.store.journal_db import DbJournal  # noqa: PLC0415 -- Same defining Store composition.

        if (
            type(journal) is not DbJournal
            or journal.owner is not self.owner
            or journal.clock is not self.clock
            or (self._journal is not None and self._journal is not journal)
        ):
            raise JournalConflictError("SYSTEM_ORIGIN_ORIGINAL_JOURNAL_REQUIRED")
        self._journal = journal

    def bind_engine(
        self, engine: object, runtime: object, scope: VenueScope, *, token: object
    ) -> SystemDispatchEmitter:
        """Called by the original concrete service binder, never a callback registry."""
        _SYSTEM_ORDER_METADATA_CHECK(self)
        if token is not self._token or self._journal is None or type(scope) is not VenueScope:
            raise JournalConflictError("SYSTEM_ORIGIN_ACTUAL_READER_BINDING_REQUIRED")
        if id(engine) in self._emitters:
            raise JournalConflictError("SYSTEM_ORIGIN_ENGINE_ALREADY_BOUND")
        if SystemDispatchEmitter.__dict__.get("__init__") is not _SYSTEM_ORIGIN_EMITTER_CONSTRUCTOR:
            raise JournalConflictError("SYSTEM_ORIGIN_ORIGINAL_EMITTER_CONSTRUCTOR_REQUIRED")
        emitter = SystemDispatchEmitter(self, engine, runtime, scope, seal=_EMITTER_SEAL)
        self._emitters[id(engine)] = emitter
        return emitter

    def capture_recovery_read(self, engine: object, call: object) -> _SystemRecoveryRead:
        """Loan for the original service's already-registered RECORD operation."""
        _SYSTEM_ORDER_METADATA_CHECK(self)
        emitter = self._emitters.get(id(engine))
        if emitter is None or emitter.engine is not engine:
            raise JournalConflictError("SYSTEM_RECOVERY_ACTUAL_ACTOR_REQUIRED")
        task = _SYSTEM_EMITTER_OWNER_TASK(emitter)
        runtime = cast("_OriginRuntime", emitter.runtime)
        original = cast("_RecoveryCall", call)
        if (
            runtime._system_call is not call
            or original.owner is not runtime
            or original.task is not task
            or original.engine is not engine
            or original.records is not self._reader
            or original.journal is not self._journal
            or original.writer is not self.owner
            or original.clock is not self.clock
            or original.scope != emitter.scope
            or type(original.key) is not DispatchKey
            or original.key.purpose is DispatchPurpose.PRIMARY
            or original.record is not None
            or type(original.deadline_ns) is not int
            or original.deadline_ns <= self.clock.monotonic_ns()
        ):
            raise JournalConflictError("SYSTEM_RECOVERY_ORIGINAL_READ_CALL_REQUIRED")
        work = _SystemRecoveryRead(self, emitter, task, call, original.key, original.deadline_ns)
        self._recovery_reads[work] = (emitter, task, call, original.key, original.deadline_ns)
        self._recovery_owners[work] = (self.owner, self.clock)
        return work

    def _recovery_read_identity(
        self, work: _SystemRecoveryRead
    ) -> tuple[SystemDispatchEmitter, asyncio.Task[object], object, DispatchKey, int]:
        if type(work) is not _SystemRecoveryRead:
            raise JournalConflictError("SYSTEM_RECOVERY_UNISSUED_READ_REQUIRED")
        captured = self._recovery_reads.get(work)
        owners = self._recovery_owners.get(work)
        if (
            type(work) is not _SystemRecoveryRead
            or captured is None
            or work.snapshots is not self
            or work.emitter is not captured[0]
            or work.task is not captured[1]
            or work.call is not captured[2]
            or work.key is not captured[3]
            or work.deadline_ns != captured[4]
            or owners is None
            or owners[0] is not self.owner
            or owners[1] is not self.clock
        ):
            raise JournalConflictError("SYSTEM_RECOVERY_UNISSUED_READ_REQUIRED")
        return captured

    def begin_recovery_call(self, work: _SystemRecoveryRead) -> None:
        _SYSTEM_ORDER_METADATA_CHECK(self)
        captured = _SYSTEM_RECOVERY_IDENTITY(self, work)
        runtime = cast("_OriginRuntime", captured[0].runtime)
        thread = get_ident()
        if (
            thread == runtime._loop_thread
            or runtime._system_call is not captured[2]
            or work in self._recovery_threads
            or work in self._recovery_finished
        ):
            raise JournalConflictError("SYSTEM_RECOVERY_ORIGINAL_WORKER_REQUIRED")
        self._recovery_threads[work] = thread

    def finish_recovery_call(self, work: _SystemRecoveryRead) -> None:
        _SYSTEM_RECOVERY_IDENTITY(self, work)
        if self._recovery_threads.get(work) != get_ident():
            raise JournalConflictError("SYSTEM_RECOVERY_ORIGINAL_WORKER_REQUIRED")
        self._recovery_finished.add(work)

    def record_recovery_read(
        self, writer: WriterConnection, work: _SystemRecoveryRead, record: DispatchRecord | None
    ) -> None:
        _SYSTEM_ORDER_CHECK(self, writer)
        emitter, _task, _call, key, _deadline = _SYSTEM_RECOVERY_IDENTITY(self, work)
        if work not in self._recovery_threads or work in self._recovery_receipts:
            raise JournalConflictError("SYSTEM_RECOVERY_ORIGINAL_READ_REQUIRED")
        baseline = None
        if (
            record is not None
            and record.key == key
            and record.scope == emitter.scope
            and self.eligible(record)
            and writer.query(
                "SELECT seq FROM audit_log WHERE action=? AND input_ref=? LIMIT 1",
                (_ACTION, record.request_hash),
            )
        ):
            self.current_pending(writer, record, recovery_read=work)
            baseline = self._recovery_baselines[work]
        self._recovery_receipts[work] = _SystemRecoveryReadReceipt(
            work,
            writer,
            record,
            None if record is None else canonical_json(record.body()),
            None if baseline is None else order_json(baseline),
        )

    def observe_recovery_read(
        self, work: _SystemRecoveryRead, record: DispatchRecord | None
    ) -> None:
        _SYSTEM_ORDER_METADATA_CHECK(self)
        emitter, task, _call, _key, deadline = _SYSTEM_RECOVERY_IDENTITY(self, work)
        receipt = self._recovery_receipts.get(work)
        if (
            asyncio.current_task() is not task
            or _SYSTEM_EMITTER_OWNER_TASK(emitter) is not task
            or self.clock.monotonic_ns() >= deadline
            or work not in self._recovery_finished
            or receipt is None
            or receipt.work is not work
            or receipt.writer is not self.owner._writer
            or receipt.record is not record
            or receipt.record_body != (None if record is None else canonical_json(record.body()))
        ):
            raise JournalConflictError("SYSTEM_RECOVERY_ORIGINAL_OBSERVED_READ_REQUIRED")
        if (
            record is not None
            and receipt.baseline_json is not None
            and receipt.record_body is not None
        ):
            identity = id(record)

            def discarded(dead: ReferenceType[DispatchRecord]) -> None:
                with self._origin_lock:
                    prior = self._issued.get(identity)
                    if prior is not None and prior.record is dead:
                        self._issued.pop(identity, None)
                        self._committed.discard(identity)

            entry = _RecoveredSystemRecord(
                ref(record, discarded),
                ref(task),
                ref(emitter),
                ref(self.owner),
                receipt.record_body,
                decode_order(receipt.baseline_json),
            )
            with self._origin_lock:
                self._issued[identity] = entry
                self._committed.add(identity)
        self._recovery_reads.pop(work)
        self._recovery_owners.pop(work)
        self._recovery_receipts.pop(work)
        self._recovery_baselines.pop(work, None)
        self._recovery_threads.pop(work)
        self._recovery_finished.remove(work)

    def capture_observation(
        self, engine: object, call: object, kind: _SystemObservationKind
    ) -> _SystemObservationRead:
        _SYSTEM_ORDER_METADATA_CHECK(self)
        emitter = self._emitters.get(id(engine))
        if (
            emitter is None
            or emitter.engine is not engine
            or type(kind) is not _SystemObservationKind
        ):
            raise JournalConflictError("SYSTEM_OBSERVATION_ACTUAL_ACTOR_REQUIRED")
        task = _SYSTEM_EMITTER_OWNER_TASK(emitter)
        runtime, original = cast("_OriginRuntime", emitter.runtime), cast("_RecoveryCall", call)
        if (
            runtime._closed
            or runtime._system_call is not call
            or original.owner is not runtime
            or original.task is not task
            or original.engine is not engine
            or original.records is not self._reader
            or original.journal is not self._journal
            or original.writer is not self.owner
            or original.clock is not self.clock
            or original.scope != emitter.scope
            or type(original.deadline_ns) is not int
            or original.deadline_ns <= self.clock.monotonic_ns()
        ):
            raise JournalConflictError("SYSTEM_OBSERVATION_ORIGINAL_CALL_REQUIRED")
        if kind is _SystemObservationKind.KEYS:
            if original.key is not None or original.record is not None:
                raise JournalConflictError("SYSTEM_OBSERVATION_ORIGINAL_KEYS_REQUIRED")
        elif (
            type(original.key) is not DispatchKey
            or type(original.record) is not DispatchRecord
            or original.record.key != original.key
            or original.record.scope != emitter.scope
        ):
            raise JournalConflictError("SYSTEM_OBSERVATION_ORIGINAL_RECORD_REQUIRED")
        work = _SystemObservationRead(
            self, emitter, task, call, kind, original.key, original.record, original.deadline_ns
        )
        self._observations[work] = _SystemObservationIdentity(
            emitter,
            runtime,
            engine,
            original.records,
            original.journal,
            original.scope,
            task,
            call,
            kind,
            original.key,
            original.record,
            None if original.record is None else canonical_json(original.record.body()),
            original.deadline_ns,
            self.owner,
            self.clock,
        )
        return work

    def _observation_identity(self, work: _SystemObservationRead) -> _SystemObservationIdentity:
        if type(work) is not _SystemObservationRead:
            raise JournalConflictError("SYSTEM_OBSERVATION_UNISSUED_WORK_REQUIRED")
        identity = self._observations.get(work)
        if (
            identity is None
            or work.snapshots is not self
            or work.emitter is not identity.emitter
            or work.task is not identity.task
            or work.call is not identity.call
            or work.kind is not identity.kind
            or work.key is not identity.key
            or work.record is not identity.record
            or work.deadline_ns != identity.deadline_ns
        ):
            raise JournalConflictError("SYSTEM_OBSERVATION_ORIGINAL_WORK_CHANGED")
        original = cast("_RecoveryCall", identity.call)
        if (
            original.owner is not identity.runtime
            or original.task is not identity.task
            or original.engine is not identity.engine
            or original.records is not identity.records
            or original.journal is not identity.journal
            or original.writer is not identity.writer
            or original.clock is not identity.clock
            or original.scope != identity.scope
            or original.key is not identity.key
            or original.record is not identity.record
            or original.deadline_ns != identity.deadline_ns
            or identity.record_body
            != (None if identity.record is None else canonical_json(identity.record.body()))
        ):
            raise JournalConflictError("SYSTEM_OBSERVATION_ORIGINAL_CALL_CHANGED")
        return identity

    def begin_observation(self, work: _SystemObservationRead) -> None:
        _SYSTEM_ORDER_METADATA_CHECK(self)
        identity = _SYSTEM_OBSERVATION_IDENTITY(self, work)
        runtime = cast("_OriginRuntime", identity.runtime)
        thread = get_ident()
        if (
            runtime._system_call is not identity.call
            or thread == runtime._loop_thread
            or work in self._observation_threads
            or work in self._observation_finished
        ):
            raise JournalConflictError("SYSTEM_OBSERVATION_ORIGINAL_WORKER_REQUIRED")
        self._observation_threads[work] = thread

    def finish_observation(self, work: _SystemObservationRead) -> None:
        _SYSTEM_OBSERVATION_IDENTITY(self, work)
        if self._observation_threads.get(work) != get_ident():
            raise JournalConflictError("SYSTEM_OBSERVATION_ORIGINAL_WORKER_REQUIRED")
        self._observation_finished.add(work)

    def record_observation_return(
        self, writer: WriterConnection, work: _SystemObservationRead, kind: _SystemObservationKind
    ) -> None:
        _SYSTEM_ORDER_CHECK(self, writer)
        identity = _SYSTEM_OBSERVATION_IDENTITY(self, work)
        if (
            identity.kind is not kind
            or identity.writer is not self.owner
            or identity.clock is not self.clock
            or writer.transaction_active
            or work not in self._observation_threads
            or work in self._observation_returns
        ):
            raise JournalConflictError("SYSTEM_OBSERVATION_ORIGINAL_WRITER_RETURN_REQUIRED")
        self._observation_returns[work] = _SystemObservationReturn(work, identity, writer)

    def observe_observation(self, work: _SystemObservationRead) -> None:
        _SYSTEM_ORDER_METADATA_CHECK(self)
        identity = _SYSTEM_OBSERVATION_IDENTITY(self, work)
        receipt = self._observation_returns.get(work)
        runtime = cast("_OriginRuntime", identity.runtime)
        if (
            runtime._closed
            or runtime._system_call is not identity.call
            or asyncio.current_task() is not identity.task
            or _SYSTEM_EMITTER_OWNER_TASK(identity.emitter) is not identity.task
            or identity.writer is not self.owner
            or identity.clock is not self.clock
            or self.clock.monotonic_ns() >= identity.deadline_ns
            or work not in self._observation_finished
            or receipt is None
            or receipt.work is not work
            or receipt.identity is not identity
            or receipt.writer is not identity.writer._writer
            or identity.record_body
            != (None if identity.record is None else canonical_json(identity.record.body()))
        ):
            raise JournalConflictError("SYSTEM_OBSERVATION_ORIGINAL_CURRENT_RETURN_REQUIRED")
        del self._observations[work]
        del self._observation_threads[work]
        del self._observation_returns[work]
        self._observation_finished.remove(work)

    def retain_origin(
        self, record: DispatchRecord, stage: _OriginStage
    ) -> _SystemPhysicalOrigin | None:
        """Capture actual physical work BEFORE queueing, on the original Core Task."""
        with self._origin_lock:
            entry = self._issued.get(id(record))
            if stage is _OriginStage.TX1 and id(record) in self._committed:
                return None  # Original idempotent DATA replay grants nothing new.
        if entry is None or entry.record() is not record:
            return None  # Original direct public Journal DATA remains legal.
        if type(entry) is _RecoveredSystemRecord and stage is not _OriginStage.O2:
            raise JournalConflictError("SYSTEM_RECOVERY_O2_ONLY")
        emitter = entry.emitter()
        task = None if emitter is None else _SYSTEM_EMITTER_OWNER_TASK(emitter)
        if (
            task is None
            or entry.task() is not task
            or emitter is None
            or entry.body != canonical_json(record.body())
        ):
            raise JournalConflictError("SYSTEM_ORIGIN_ORIGINAL_TASK_RECORD_REQUIRED")
        emitter.check_binding()
        key = id(record), stage
        with self._origin_lock:
            if key in self._physical:
                raise JournalConflictError("SYSTEM_ORIGIN_PHYSICAL_WORK_ALREADY_OWNED")
            if stage is _OriginStage.TX1 and id(record) in self._committed:
                return None  # Original idempotent Journal DATA, no second issuance.
            if stage is not _OriginStage.TX1 and id(record) not in self._committed:
                raise JournalConflictError("SYSTEM_ORIGIN_ACTUAL_TX1_REQUIRED")
            work = _SystemPhysicalOrigin(
                self,
                entry,
                record,
                task,
                emitter,
                stage,
                Event(),
                Event(),
            )
            self._physical[key] = work
            self._physical_identity[work] = _SystemOriginIdentity(
                entry, record, task, emitter, stage, self.owner
            )
        return work

    def retain_o2(self, key: object) -> _SystemPhysicalOrigin | None:
        try:
            task = asyncio.current_task()
        except RuntimeError:
            return None  # Original synchronous DATA caller has no native Task.
        with self._origin_lock:
            records = tuple(
                record
                for entry in self._issued.values()
                if entry.task() is task
                and (record := entry.record()) is not None
                and record.key == key
            )
        if len(records) > 1:
            raise JournalConflictError("SYSTEM_ORIGIN_AMBIGUOUS_O2_RECORD")
        if records:
            entry = self._issued[id(records[0])]
            emitter = entry.emitter()
            runtime = None if emitter is None else emitter._runtime()
            if runtime is None or task not in cast("_OriginRuntime", runtime)._users:
                return None  # A plain key is still the original legacy DATA API.
        return None if not records else _SYSTEM_ORIGIN_RETAIN(self, records[0], _OriginStage.O2)

    def check_origin(
        self, work: _SystemPhysicalOrigin, record: DispatchRecord, stage: _OriginStage
    ) -> None:
        # No asyncio.current_task on the Writer. The actual Task is already
        # strongly retained by this registered physical invocation.
        original = self._physical_identity.get(work)
        if (
            type(work) is not _SystemPhysicalOrigin
            or original is None
            or original.issued is not work.issued
            or original.record is not work.record
            or original.task is not work.task
            or original.emitter is not work.emitter
            or original.stage is not work.stage
            or original.writer is not self.owner
            or self._physical.get((id(work.record), stage)) is not work
            or work.snapshots is not self
            or work.stage is not stage
            or self._issued.get(id(work.record)) is not work.issued
            or work.issued.record() is not work.record
            or work.issued.task() is not work.task
            or work.issued.emitter() is not work.emitter
            or work.issued.body != canonical_json(record.body())
            or work.issued.body != canonical_json(work.record.body())
            or work.done.is_set()
        ):
            raise JournalConflictError("SYSTEM_ORIGIN_PHYSICAL_RECORD_CHANGED")

    def start_origin(self, writer: WriterConnection, work: _SystemPhysicalOrigin) -> None:
        _SYSTEM_ORDER_CHECK(self, writer)
        _SYSTEM_ORIGIN_CHECK(self, work, work.record, work.stage)
        work.started.set()

    def finish_origin(
        self, writer: WriterConnection, work: _SystemPhysicalOrigin, error: BaseException | None
    ) -> None:
        original = self._physical_identity.get(work)
        if original is None:
            raise JournalConflictError("SYSTEM_ORIGIN_PHYSICAL_INVOCATION_MISSING")
        owner = original.writer
        if owner._writer is not writer or get_ident() != owner._owner:
            raise JournalConflictError("SYSTEM_ORIGIN_PHYSICAL_WRITER_CHANGED")
        if writer.transaction_active:
            raise JournalConflictError("SYSTEM_ORIGIN_TRANSACTION_NOT_RETIRED")
        receipt = self._receipts.get(work)
        if receipt is None:
            _SYSTEM_ORIGIN_CHECK(self, work, work.record, work.stage)
        else:
            if (
                receipt.work is not work
                or receipt.writer is not writer
                or self._physical.get(receipt.key) is not work
                or self._issued.get(id(receipt.record)) is not receipt.issued
                or receipt.issued.record() is not receipt.record
                or receipt.issued.task() is not receipt.task
                or receipt.issued.emitter() is not receipt.emitter
            ):
                raise JournalConflictError("SYSTEM_ORIGIN_PHYSICAL_RECEIPT_CHANGED")
            if error is None:
                payload = AuditLog(writer, self.clock).payload(receipt.sequence)
                if canonical_json(payload) != receipt.payload_json or writer.query(
                    "SELECT row_hash FROM audit_log WHERE seq=?", (receipt.sequence,)
                ) != [(receipt.row_hash,)]:
                    raise JournalConflictError("SYSTEM_ORIGIN_PHYSICAL_AUDIT_CHANGED")
                if receipt.key[1] is _OriginStage.TX1:
                    self._committed.add(id(receipt.record))
        work.error = error
        work.done.set()

    def physical_work(self) -> tuple[_SystemPhysicalOrigin, ...]:
        with self._origin_lock:
            return tuple(self._physical.values())

    def recovery_reads(self) -> tuple[_SystemRecoveryRead | _SystemObservationRead, ...]:
        """Actual retained read invocations, never a readiness certificate."""
        return (*self._recovery_reads, *self._observations)

    def retire_observed(self, work: _SystemPhysicalOrigin) -> None:
        # Called ONLY after the original synchronous Writer.call returned.
        # The original Task could not resume here before that actual Future.
        observed = self._observed.get(work)
        if observed is None or observed.work is not work:
            raise JournalConflictError("SYSTEM_ORIGIN_ORIGINAL_FUTURE_RETURN_REQUIRED")
        original = observed.identity
        task = original.task
        if asyncio.current_task() is not task or not work.done.is_set() or work.error is not None:
            raise JournalConflictError("SYSTEM_ORIGIN_ORIGINAL_COMPLETION_REQUIRED")
        with self._origin_lock:
            key = id(original.record), original.stage
            if self._physical.get(key) is not work:
                raise JournalConflictError("SYSTEM_ORIGIN_PHYSICAL_WORK_CHANGED")
            del self._physical[key]
            self._receipts.pop(work, None)
            self._physical_identity.pop(work, None)
            self._observed.pop(work, None)

    def _observe_returned(self, work: _SystemPhysicalOrigin) -> None:
        original = self._physical_identity.get(work)
        if (
            original is None
            or asyncio.current_task() is not original.task
            or not work.done.is_set()
        ):
            raise JournalConflictError("SYSTEM_ORIGIN_REAL_RETURN_INVOCATION_REQUIRED")
        self._observed[work] = _SystemObservedReturn(work, original)

    def reject_unqueued(self, work: _SystemPhysicalOrigin, error: BaseException) -> None:
        """Only the original call's pre-submission/typed WriterClosed branch."""
        if asyncio.current_task() is not work.task or work.started.is_set():
            raise JournalConflictError("SYSTEM_ORIGIN_QUEUED_OUTCOME_STILL_HELD")
        _SYSTEM_ORIGIN_CHECK(self, work, work.record, work.stage)
        with self._origin_lock:
            key = id(work.record), work.stage
            if self._physical.get(key) is not work:
                raise JournalConflictError("SYSTEM_ORIGIN_PHYSICAL_WORK_CHANGED")
            work.error = error
            work.done.set()
            del self._physical[key]
            self._physical_identity.pop(work, None)

    async def reap_origins(self) -> None:  # noqa: C901, PLR0912 -- One actual Writer barrier retires effect, recovery and metadata observation custody together.
        """One barrier on the EXISTING Writer, never a new pool or send horizon."""
        with self._origin_lock:
            captured = tuple(self._physical.items())
        reads = tuple(self._recovery_reads)
        observations = tuple(self._observations.items())
        if not captured and not reads and not observations:
            return
        identities = tuple(self._physical_identity[work] for _key, work in captured)
        owner = (
            identities[0].writer
            if identities
            else self._recovery_owners[reads[0]][0]
            if reads
            else observations[0][1].writer
        )
        if any(identity.writer is not owner for identity in identities):
            raise JournalConflictError("SYSTEM_ORIGIN_PHYSICAL_WRITER_JOIN_CHANGED")
        if any(
            identity.writer is not owner or identity.clock is not owner.clock
            for _work, identity in observations
        ):
            raise JournalConflictError("SYSTEM_OBSERVATION_ORIGINAL_WRITER_JOIN_CHANGED")

        def barrier(writer: WriterConnection) -> None:
            if owner._writer is not writer or get_ident() != owner._owner:
                raise JournalConflictError("SYSTEM_ORIGIN_ORIGINAL_BARRIER_WRITER_REQUIRED")
            require_full(writer)
            if any(not work.done.is_set() for _key, work in captured):
                raise JournalConflictError("SYSTEM_ORIGIN_PHYSICAL_CALLBACK_UNREAPED")

        # Original Writer.run completes only after its own queue/retirement
        # finally. This also proves all preceding original callbacks retired.
        if WriterThread.__dict__.get("run") is not _SYSTEM_ORIGIN_WRITER_RUN:
            raise JournalConflictError("SYSTEM_ORIGIN_ORIGINAL_REAPER_REQUIRED")
        run = object.__getattribute__(owner, "run")
        if type(run) is not MethodType or run.__func__ is not _SYSTEM_ORIGIN_WRITER_RUN:
            raise JournalConflictError("SYSTEM_ORIGIN_ORIGINAL_REAPER_REQUIRED")
        await run(barrier)
        for observed_work, observed_identity in observations:
            if self._observations.get(observed_work) is not observed_identity or (
                observed_work in self._observation_threads
                and observed_work not in self._observation_finished
            ):
                raise JournalConflictError("SYSTEM_OBSERVATION_PHYSICAL_WORK_UNREAPED")
        for observed_work, _observed_identity in observations:
            del self._observations[observed_work]
            self._observation_threads.pop(observed_work, None)
            self._observation_returns.pop(observed_work, None)
            self._observation_finished.discard(observed_work)
        for read in reads:
            if read in self._recovery_threads and read not in self._recovery_finished:
                raise JournalConflictError("SYSTEM_RECOVERY_READ_WORKER_UNREAPED")
            self._recovery_reads.pop(read, None)
            self._recovery_owners.pop(read, None)
            self._recovery_threads.pop(read, None)
            self._recovery_receipts.pop(read, None)
            self._recovery_baselines.pop(read, None)
            self._recovery_finished.discard(read)
        with self._origin_lock:
            for key, work in captured:
                if self._physical.get(key) is not work or not work.done.is_set():
                    raise JournalConflictError("SYSTEM_ORIGIN_PHYSICAL_WORK_CHANGED")
            for key, work in captured:
                del self._physical[key]
                self._receipts.pop(work, None)
                self._physical_identity.pop(work, None)
                self._observed.pop(work, None)

    def check_metadata(self) -> None:
        from trader.store.journal_db import check_system_journal_originals  # noqa: PLC0415 -- Fixed Store producer, no caller callback.

        if (
            type(self) is not SystemOrderSnapshots
            or registered_machine(self.owner) is not self.machine
            or self.machine.owner is not self.owner
            or self.owner.clock is not self.clock
            or self.machine.clock is not self.clock
            or self.machine._reader is not self._reader
            or self.machine._reader_token is not self._token
            or self.machine.boot_id != self.boot_id
            or self.machine._settle_window_ns != self.settle_window_ns
        ):
            raise JournalConflictError("SYSTEM_ORDER_NATIVE_OWNER_CHANGED")
        if self._journal is not None:
            check_system_journal_originals(self._journal)
        for name, original in _SYSTEM_ORDER_ORIGINAL_METHODS:
            bound = (
                object.__getattribute__(self, name)
                if SystemOrderSnapshots.__dict__.get(name) is original
                else None
            )
            if (
                type(bound) is not MethodType
                or bound.__self__ is not self
                or bound.__func__ is not original
            ):
                raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_METHOD_CHANGED")
        for static_name, static_original in _SYSTEM_ORDER_ORIGINAL_STATIC_METHODS:
            slot = SystemOrderSnapshots.__dict__.get(static_name)
            if (
                type(slot) is not staticmethod
                or slot.__func__ is not static_original
                or object.__getattribute__(self, static_name) is not static_original
            ):
                raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_KIND_CHANGED")
        if (
            SystemDispatchEmitter.__dict__.get("engine") is not _SYSTEM_EMITTER_ENGINE
            or SystemDispatchEmitter.__dict__.get("runtime") is not _SYSTEM_EMITTER_RUNTIME
        ):
            raise JournalConflictError("SYSTEM_ORIGIN_ORIGINAL_EMITTER_CHANGED")
        for emitter in self._emitters.values():
            if (
                type(emitter) is not SystemDispatchEmitter
                or type(emitter).__dict__.get("engine") is not _SYSTEM_EMITTER_ENGINE
                or type(emitter).__dict__.get("runtime") is not _SYSTEM_EMITTER_RUNTIME
            ):
                raise JournalConflictError("SYSTEM_ORIGIN_ORIGINAL_EMITTER_CHANGED")
            for name, emitter_original in _SYSTEM_EMITTER_ORIGINAL_METHODS:
                bound = (
                    object.__getattribute__(emitter, name)
                    if SystemDispatchEmitter.__dict__.get(name) is emitter_original
                    else None
                )
                if (
                    type(bound) is not MethodType
                    or bound.__self__ is not emitter
                    or bound.__func__ is not emitter_original
                ):
                    raise JournalConflictError("SYSTEM_ORIGIN_ORIGINAL_EMITTER_CHANGED")

    def check(self, writer: WriterConnection) -> None:
        _SYSTEM_ORDER_METADATA_CHECK(self)
        if get_ident() != self.owner._owner or self.owner._writer is not writer:
            raise JournalConflictError("SYSTEM_ORDER_ACTUAL_WRITER_REQUIRED")
        require_full(writer)

    @staticmethod
    def eligible(record: DispatchRecord) -> bool:
        # Quantity-less closePosition cannot donate a quantity to the E2 model.
        # Its legal original dispatch remains unchanged; QUERY stays held.
        return (
            record.scope.book is RiskBook.LIVE
            and record.scope.venue_id is VenueId.BINANCE
            and record.origin.value == "SYSTEM"
            and record.key.purpose is not DispatchPurpose.PRIMARY
            and record.kind is OrderKind.ORDER
            and record.reduce_only
            and record.client_id is not None
            and record.quantity is not None
            and record.quantity > 0
            and record.side is not None
            and record.trade_id is not None
        )

    def current_pending(  # noqa: C901, PLR0912, PLR0915 -- Replay complete original history before returning any snapshot.
        self,
        writer: WriterConnection,
        record: DispatchRecord,
        *,
        native_origin: _SystemPhysicalOrigin | None = None,
        recovery_read: _SystemRecoveryRead | None = None,
    ) -> OrderRecord:
        from trader.store.journal_db import key_text  # noqa: PLC0415 -- Original fixed journal codec, no replacement caller key.

        self.check(writer)
        recovered = None if native_origin is None else native_origin.issued
        historical = type(recovered) is _RecoveredSystemRecord
        if recovery_read is not None:
            emitter, _task, _call, key, _deadline = _SYSTEM_RECOVERY_IDENTITY(self, recovery_read)
            if (
                recovery_read not in self._recovery_threads
                or recovery_read in self._recovery_finished
                or key != record.key
                or record.scope != emitter.scope
            ):
                raise JournalConflictError("SYSTEM_RECOVERY_ORIGINAL_WRITER_READ_REQUIRED")
        if historical and native_origin is not None:
            self.check_origin(native_origin, record, _OriginStage.O2)
        if not self.eligible(record) or (
            record.tx2_boot_id != self.boot_id and recovery_read is None and not historical
        ):
            raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_DISPATCH_REQUIRED")
        dispatch = load_row(writer, DispatchRow, (key_text(record.key),), self.clock)
        if dispatch is None or dispatch.record_json != canonical_json(record.body()):
            raise JournalConflictError("SYSTEM_ORDER_PHYSICAL_DISPATCH_CHANGED")
        audit = AuditLog(writer, self.clock)
        audit.verify_new()
        current: OrderRecord | None = None
        baseline = self._baseline(record)
        for (sequence,) in writer.query(
            "SELECT seq FROM audit_log WHERE action=? AND input_ref=? ORDER BY seq",
            (_ACTION, record.request_hash),
        ):
            if type(sequence) is not int:
                raise JournalConflictError("SYSTEM_ORDER_AUDIT_REFERENCE_CHANGED")
            body = audit.payload(sequence)
            if set(body) != {
                "format",
                "dispatch",
                "before",
                "after",
                "stage",
                "evidence",
                "effects",
            }:
                raise JournalConflictError("SYSTEM_ORDER_SNAPSHOT_FIELDS_CHANGED")
            if body["dispatch"] != canonical_json(record.body()):
                raise JournalConflictError("SYSTEM_ORDER_AUDIT_DISPATCH_CHANGED")
            if body["format"] != _FORMAT or type(body["after"]) is not str:
                raise JournalConflictError("SYSTEM_ORDER_SNAPSHOT_FORMAT_CHANGED")
            expected = None if current is None else order_json(current)
            if body["before"] != expected:
                raise JournalConflictError("SYSTEM_ORDER_HISTORY_LINK_CHANGED")
            after = decode_order(body["after"])
            if current is None:
                baseline = self._baseline(record)
                if recovery_read is not None:
                    baseline = replace(baseline, settle_window_ns=after.settle_window_ns)
                elif type(recovered) is _RecoveredSystemRecord:
                    baseline = recovered.baseline
            self._identity(record, after, settle_window_ns=baseline.settle_window_ns)
            if current is None and (body["stage"] != "CREATED" or after != baseline):
                raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_BASELINE_CHANGED")
            if current is not None:
                effects: tuple[OrderEffect, ...] = ()
                stage, encoded = body["stage"], body["evidence"]
                if stage == "CLAIMED" and encoded is None:
                    expected_after = self._claimed(record, current, after.sent_mono_ns)
                elif stage in {"QUERY", "NOT_SENT"} and type(encoded) is str:
                    evidence = _EVIDENCE.validate_json(encoded, strict=True)
                    if (
                        (stage == "QUERY" and type(evidence) is not OrderEvidence)
                        or (
                            stage == "NOT_SENT"
                            and (
                                type(evidence) is not LocalEvidence
                                or evidence.action is not LocalAction.NOT_SENT
                            )
                        )
                        or self._evidence_json(evidence) != encoded
                    ):
                        raise JournalConflictError("SYSTEM_ORDER_HISTORY_EVIDENCE_CHANGED")
                    expected_after, effects = apply_evidence(current, evidence)
                else:
                    raise JournalConflictError("SYSTEM_ORDER_HISTORY_STAGE_CHANGED")
                if after != expected_after:
                    raise JournalConflictError("SYSTEM_ORDER_HISTORY_REDUCER_CHANGED")
                if body["effects"] != loads_strict(_EFFECTS.dump_json(effects, warnings="error")):
                    raise JournalConflictError("SYSTEM_ORDER_HISTORY_EFFECTS_CHANGED")
            elif body["evidence"] is not None:
                raise JournalConflictError("SYSTEM_ORDER_BASELINE_EVIDENCE_CHANGED")
            elif body["effects"] != []:
                raise JournalConflictError("SYSTEM_ORDER_BASELINE_EFFECTS_CHANGED")
            current = after
        if current is None:
            raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_SNAPSHOT_MISSING")
        if recovery_read is not None:
            self._recovery_baselines[recovery_read] = copy_order(baseline)
        if native_origin is None:
            if (
                (dispatch.state == "CREATED" and current.state is not OrderState.CREATED)
                or (dispatch.state == "SENT" and current.sent_mono_ns is None)
                or (dispatch.state == "NOT_SENT" and current.state is not OrderState.REJECTED)
            ):
                raise JournalConflictError("SYSTEM_ORDER_NATIVE_PHYSICAL_STAGE_MISSING")
        else:
            self.check_origin(native_origin, record, native_origin.stage)
        return copy_order(current)

    def _identity(
        self, record: DispatchRecord, order: OrderRecord, *, settle_window_ns: int | None = None
    ) -> None:
        wire = decode(WriteRequest, record.canonical_request)
        if (
            record.quantity is None
            or order.scope != record.scope
            or order.key != record.instrument
            or order.family != record.family
            or order.client_id != record.client_id
            or order.quantity != record.quantity
            or order.settle_window_ns
            != (self.settle_window_ns if settle_window_ns is None else settle_window_ns)
            or record.side is None
            or wire.params.get("side") != record.side.value
            or wire.params.get("quantity") != decimal_text(record.quantity)
            or wire.params.get("reduceOnly") != "true"
            or wire.envelope is None
            or wire.envelope.origin is not GateOrigin.SYSTEM
            or wire.envelope.effect is not GateEffect.RISK_REDUCING
        ):
            raise JournalConflictError("SYSTEM_ORDER_DISPATCH_IDENTITY_CHANGED")

    def _baseline(self, record: DispatchRecord) -> OrderRecord:
        if record.client_id is None or record.quantity is None:
            raise JournalConflictError("SYSTEM_ORDER_QUANTITY_REQUIRED")
        return OrderRecord(
            scope=record.scope,
            key=record.instrument,
            family=record.family,
            client_id=str(record.client_id),
            quantity=record.quantity,
            settle_window_ns=self.settle_window_ns,
            fills_cursor=None,
            pre_dispatch_position=None,
            state=OrderState.CREATED,
        )

    def _append(
        self,
        writer: WriterConnection,
        record: DispatchRecord,
        before: OrderRecord | None,
        after: OrderRecord,
        stage: str,
        evidence: LocalEvidence | OrderEvidence | None = None,
        origin: _SystemPhysicalOrigin | None = None,
    ) -> None:
        self.check(writer)
        if not writer.transaction_active:
            raise JournalConflictError("SYSTEM_ORDER_EXISTING_FULL_REQUIRED")
        recovered = None if origin is None else origin.issued
        self._identity(
            record,
            after,
            settle_window_ns=(
                recovered.baseline.settle_window_ns
                if type(recovered) is _RecoveredSystemRecord
                else None
            ),
        )
        effects = () if evidence is None or before is None else apply_evidence(before, evidence)[1]
        payload = {
            "format": _FORMAT,
            "dispatch": canonical_json(record.body()),
            "before": None if before is None else order_json(before),
            "after": order_json(after),
            "stage": stage,
            "evidence": None if evidence is None else self._evidence_json(evidence),
            "effects": loads_strict(_EFFECTS.dump_json(effects, warnings="error")),
        }
        context = AuditContext(record.origin.value, "execution.system_orders", record.scope.book)
        head = AuditLog(writer, self.clock).append_pending(
            _ACTION,
            payload,
            context,
            input_ref=record.request_hash,
        )
        # Effects are retained as original DATA for the genuine SYSTEM/Cover
        # consumer; a RELEASE_RESERVATION effect never borrows an entry ledger.
        outbox_pending(writer, self.clock, context, _ACTION, payload, head.sequence)
        if origin is not None:
            origin.sequence = head.sequence
            # A mutable work/result pointer is not physical proof. This actual
            # original append registers immutable audit/record/writer custody;
            # transaction exit is checked independently by finish_origin.
            self._receipts[origin] = _SystemSnapshotReceipt(
                origin,
                origin.issued,
                origin.record,
                origin.task,
                origin.emitter,
                writer,
                (id(origin.record), origin.stage),
                head.sequence,
                head.row_hash,
                canonical_json(payload),
            )

    def create_pending(
        self,
        writer: WriterConnection,
        record: DispatchRecord,
        origin: _SystemPhysicalOrigin | None = None,
    ) -> None:
        if origin is None:
            return
        self.check(writer)
        if self.eligible(record):
            self.check_origin(origin, record, _OriginStage.TX1)
            if record.tx2_boot_id != self.boot_id:
                raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_BOOT_CHANGED")
            self._append(writer, record, None, self._baseline(record), "CREATED", origin=origin)

    def claim_pending(
        self,
        writer: WriterConnection,
        record: DispatchRecord,
        origin: _SystemPhysicalOrigin | None = None,
    ) -> None:
        if origin is None or not self.eligible(record):
            return
        self.check_origin(origin, record, _OriginStage.TX2)
        before = self.current_pending(writer, record, native_origin=origin)
        after = self._claimed(record, before, self.clock.monotonic_ns())
        self._append(writer, record, before, after, "CLAIMED", origin=origin)

    @staticmethod
    def _evidence_json(evidence: LocalEvidence | OrderEvidence) -> str:
        return canonical_json(loads_strict(_EVIDENCE.dump_json(evidence, warnings="error")))

    @staticmethod
    def _claimed(record: DispatchRecord, before: OrderRecord, mono: int | None) -> OrderRecord:
        if (
            before.state is not OrderState.CREATED
            or type(mono) is not int
            or mono < 0
            or mono > record.horizon_local_ns
        ):
            raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_HANDOFF_REFUSED")
        # Like the original native PRIMARY handoff, actual signed exchange time
        # is unavailable here. No signed timestamp or ACK is manufactured.
        return replace(
            before,
            state=OrderState.SENT,
            sent_mono_ns=mono,
            acceptance_horizon_mono_ns=record.horizon_local_ns,
        )

    def never_sent_pending(
        self,
        writer: WriterConnection,
        record: DispatchRecord,
        origin: _SystemPhysicalOrigin | None = None,
    ) -> None:
        if origin is None or not self.eligible(record):
            return
        self.check_origin(origin, record, _OriginStage.O2)
        before = self.current_pending(writer, record, native_origin=origin)
        evidence = LocalEvidence(LocalAction.NOT_SENT, self.clock.monotonic_ns())
        after, _effects = apply_evidence(before, evidence)
        if before.state is None or after.state is None or record.side is None:
            raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_O2_STATE_REQUIRED")
        row = load_row(writer, OrderRow, (before.client_id,), self.clock)
        if (
            row is None
            or row.state != before.state.value
            or row.reservation_id is not None
            or row.purpose != record.key.purpose.value
            or row.intent_id != record.key.intent_id
            or row.book is not record.scope.book
            or row.venue_id is not record.scope.venue_id
            or row.venue is not record.scope.segment
            or row.symbol != record.instrument.symbol
            or row.qty != record.quantity
            or row.side != record.side.value
        ):
            raise JournalConflictError("SYSTEM_ORDER_ORIGINAL_O2_ROW_CHANGED")
        updated = OrderRow.model_validate(
            {
                **vars(row),
                "state": after.state.value,
                "revision": row.revision + 1,
                "ts_utc_ns": now(self.clock),
            },
            strict=True,
        )
        replace_pending(
            writer,
            updated,
            row,
            self.clock,
            AuditContext(record.origin.value, "execution.system_orders", record.scope.book),
            "SYSTEM_ORDER_NOT_SENT",
        )
        self._append(writer, record, before, after, "NOT_SENT", evidence, origin)

    def query_pending(
        self,
        writer: WriterConnection,
        record: DispatchRecord,
        before: OrderRecord,
        evidence: OrderEvidence,
    ) -> OrderRecord:
        if self.current_pending(writer, record) != before:
            raise JournalConflictError("SYSTEM_ORDER_QUERY_PREDECESSOR_CHANGED")
        after, _effects = apply_evidence(before, evidence)
        self._append(writer, record, before, after, "QUERY", evidence)
        return after


_SYSTEM_ORDER_METADATA_CHECK = SystemOrderSnapshots.check_metadata
_SYSTEM_ORDER_CHECK = SystemOrderSnapshots.check
_SYSTEM_EMITTER_BINDING_CHECK = SystemDispatchEmitter.check_binding
_SYSTEM_EMITTER_OWNER_TASK = SystemDispatchEmitter.current_owner_task
_SYSTEM_ORDER_ORIGINAL_STATIC_METHODS = (
    ("eligible", SystemOrderSnapshots.eligible),
    ("_claimed", SystemOrderSnapshots._claimed),
    ("_evidence_json", SystemOrderSnapshots._evidence_json),
)
_SYSTEM_ORDER_ORIGINAL_METHODS = (
    ("capture_observation", SystemOrderSnapshots.capture_observation),
    ("_observation_identity", SystemOrderSnapshots._observation_identity),
    ("begin_observation", SystemOrderSnapshots.begin_observation),
    ("finish_observation", SystemOrderSnapshots.finish_observation),
    ("record_observation_return", SystemOrderSnapshots.record_observation_return),
    ("observe_observation", SystemOrderSnapshots.observe_observation),
    ("capture_recovery_read", SystemOrderSnapshots.capture_recovery_read),
    ("_recovery_read_identity", SystemOrderSnapshots._recovery_read_identity),
    ("begin_recovery_call", SystemOrderSnapshots.begin_recovery_call),
    ("finish_recovery_call", SystemOrderSnapshots.finish_recovery_call),
    ("record_recovery_read", SystemOrderSnapshots.record_recovery_read),
    ("observe_recovery_read", SystemOrderSnapshots.observe_recovery_read),
    ("check_metadata", SystemOrderSnapshots.check_metadata),
    ("check", SystemOrderSnapshots.check),
    ("current_pending", SystemOrderSnapshots.current_pending),
    ("create_pending", SystemOrderSnapshots.create_pending),
    ("claim_pending", SystemOrderSnapshots.claim_pending),
    ("never_sent_pending", SystemOrderSnapshots.never_sent_pending),
    ("query_pending", SystemOrderSnapshots.query_pending),
    ("_identity", SystemOrderSnapshots._identity),
    ("_baseline", SystemOrderSnapshots._baseline),
    ("_append", SystemOrderSnapshots._append),
    ("bind_journal", SystemOrderSnapshots.bind_journal),
    ("bind_engine", SystemOrderSnapshots.bind_engine),
    ("retain_origin", SystemOrderSnapshots.retain_origin),
    ("retain_o2", SystemOrderSnapshots.retain_o2),
    ("check_origin", SystemOrderSnapshots.check_origin),
    ("start_origin", SystemOrderSnapshots.start_origin),
    ("finish_origin", SystemOrderSnapshots.finish_origin),
    ("physical_work", SystemOrderSnapshots.physical_work),
    ("recovery_reads", SystemOrderSnapshots.recovery_reads),
    ("retire_observed", SystemOrderSnapshots.retire_observed),
    ("reject_unqueued", SystemOrderSnapshots.reject_unqueued),
    ("reap_origins", SystemOrderSnapshots.reap_origins),
    ("_observe_returned", SystemOrderSnapshots._observe_returned),
)
_SYSTEM_ORIGIN_PHYSICAL_WORK = SystemOrderSnapshots.physical_work
_SYSTEM_ORIGIN_WRITER_RUN = WriterThread.run
_SYSTEM_ORIGIN_OBSERVE_RETURN = SystemOrderSnapshots._observe_returned
_SYSTEM_ORIGIN_REAP = SystemOrderSnapshots.reap_origins
_SYSTEM_ORIGIN_START = SystemOrderSnapshots.start_origin
_SYSTEM_ORIGIN_FINISH = SystemOrderSnapshots.finish_origin
_SYSTEM_ORIGIN_CHECK = SystemOrderSnapshots.check_origin
_SYSTEM_ORIGIN_REJECT = SystemOrderSnapshots.reject_unqueued
_SYSTEM_ORIGIN_RETIRE_OBSERVED = SystemOrderSnapshots.retire_observed
_SYSTEM_ORIGIN_RETAIN = SystemOrderSnapshots.retain_origin
_SYSTEM_ORIGIN_RETAIN_O2 = SystemOrderSnapshots.retain_o2
_SYSTEM_RECOVERY_CAPTURE = SystemOrderSnapshots.capture_recovery_read
_SYSTEM_RECOVERY_IDENTITY = SystemOrderSnapshots._recovery_read_identity
_SYSTEM_RECOVERY_BEGIN = SystemOrderSnapshots.begin_recovery_call
_SYSTEM_RECOVERY_FINISH = SystemOrderSnapshots.finish_recovery_call
_SYSTEM_RECOVERY_RECORD = SystemOrderSnapshots.record_recovery_read
_SYSTEM_RECOVERY_OBSERVE = SystemOrderSnapshots.observe_recovery_read
_SYSTEM_RECOVERY_READS = SystemOrderSnapshots.recovery_reads
_SYSTEM_OBSERVATION_CAPTURE = SystemOrderSnapshots.capture_observation
_SYSTEM_OBSERVATION_IDENTITY = SystemOrderSnapshots._observation_identity
_SYSTEM_OBSERVATION_BEGIN = SystemOrderSnapshots.begin_observation
_SYSTEM_OBSERVATION_FINISH = SystemOrderSnapshots.finish_observation
_SYSTEM_OBSERVATION_RETURN = SystemOrderSnapshots.record_observation_return
_SYSTEM_OBSERVATION_OBSERVE = SystemOrderSnapshots.observe_observation
_SYSTEM_EMITTER_ENGINE = SystemDispatchEmitter.__dict__["engine"]
_SYSTEM_EMITTER_RUNTIME = SystemDispatchEmitter.__dict__["runtime"]
_SYSTEM_EMITTER_ORIGINAL_METHODS = (
    ("__init__", SystemDispatchEmitter.__init__),
    ("check_binding", SystemDispatchEmitter.check_binding),
    ("_issue_original_record", SystemDispatchEmitter._issue_original_record),
    ("current_owner_task", SystemDispatchEmitter.current_owner_task),
)
_SYSTEM_DISPATCH_ISSUE = SystemDispatchEmitter._issue_original_record
_SYSTEM_ORIGIN_EMITTER_CONSTRUCTOR = SystemDispatchEmitter.__init__
_SYSTEM_ORIGIN_SNAPSHOT_CONSTRUCTOR = SystemOrderSnapshots.__init__


def new_system_order_snapshots(machine: OrderMachineRepository) -> SystemOrderSnapshots:
    """Fixed native construction, not a supplied factory/type registration."""
    if SystemOrderSnapshots.__dict__.get("__init__") is not _SYSTEM_ORIGIN_SNAPSHOT_CONSTRUCTOR:
        raise JournalConflictError("SYSTEM_ORIGIN_ORIGINAL_SNAPSHOT_CONSTRUCTOR_REQUIRED")
    return SystemOrderSnapshots(machine)
