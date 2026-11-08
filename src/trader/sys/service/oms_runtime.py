"""Actual OMS/financial ports over borrowed native owners; no sender or authority.

Close ends this logical component only. Escaped native ports are borrowed and
not revoked; service callers must quiesce before Store teardown. Original native
publication waits/late-commit semantics remain a separate bounded-wait debt.
"""

# ruff: noqa: SLF001 -- Validate actual native binding fields, never replacement metadata.
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from enum import Enum
from threading import Lock, RLock, get_ident
from typing import TYPE_CHECKING

from trader.config.keys import REGISTERED_KEYS
from trader.config.settings import Settings
from trader.execution.dispatch import DispatchClaimHeldError, DispatchClaimPendingError, send_window
from trader.execution.engine import (
    _SYSTEM_ORIGIN_ENGINE_METHODS,
    _SYSTEM_PURPOSES,
    ExecEngine,
    OrderRecords,
)
from trader.execution.oms import OMS, FillTransition, OrderOutcomeTransition, OrderTransition
from trader.risk.durable_repository import (
    DurableRiskRepository,
    NativeFinancialStore,
    native_method_matches,
)
from trader.store.journal_db import (
    _SYSTEM_ORDER_JOURNAL_ORIGINAL_METHODS,
    DbJournal,
    system_orders_for,
)
from trader.store.repos.order_machine import OrderMachineDataHeldError
from trader.store.repos.risk_publication import RiskPublicationRepository
from trader.store.repos.system_orders import (
    _SYSTEM_OBSERVATION_BEGIN,
    _SYSTEM_OBSERVATION_CAPTURE,
    _SYSTEM_OBSERVATION_FINISH,
    _SYSTEM_OBSERVATION_OBSERVE,
    _SYSTEM_ORIGIN_OBSERVE_RETURN,
    _SYSTEM_ORIGIN_PHYSICAL_WORK,
    _SYSTEM_ORIGIN_REAP,
    _SYSTEM_ORIGIN_RETAIN,
    _SYSTEM_ORIGIN_RETIRE_OBSERVED,
    _SYSTEM_RECOVERY_BEGIN,
    _SYSTEM_RECOVERY_CAPTURE,
    _SYSTEM_RECOVERY_FINISH,
    _SYSTEM_RECOVERY_OBSERVE,
    _SYSTEM_RECOVERY_READS,
    SystemOrderSnapshots,
    _OriginStage,
    _SystemObservationKind,
    _SystemObservationRead,
    _SystemPhysicalOrigin,
    _SystemRecoveryRead,
    new_system_order_snapshots,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.service.entry_admission import NativeEntryAdmission
from trader.sys.service.financial_owner import FinancialOwner
from trader.sys.service.oms_publication import NativeOmsPublication
from trader.sys.service.retained_job import RetainedJob
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import (
    EvidenceSource,
    LocalAction,
    LocalEvidence,
    OrderRecord,
    OrderState,
    apply_evidence,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.store.connection import WriterConnection
    from trader_domain.clock import Clock
    from trader_domain.exec_machine import OrderEvidence


class OmsRuntime:
    def __init__(self, store: ExecutionStoreRuntime, financial: DurableRiskPublication) -> None:
        if (
            type(store) is not ExecutionStoreRuntime
            or type(financial) is not DurableRiskPublication
        ):
            raise TypeError("OMS_ACTUAL_OWNERS_REQUIRED")
        budget = store.journal_timeout_ms
        if type(budget) is not int or budget <= 0:
            raise ValueError("OMS_REGISTERED_WAIT_REQUIRED")
        self._lock, self._closed = RLock(), False
        self._store, self._financial, self._clock, self._budget = (
            store,
            financial,
            store.clock,
            budget,
        )
        self._writer, self._journal = store.core_writer, store.journal
        self._repository, self._financial_store = financial.repository, financial._store
        if type(self._repository) is not DurableRiskRepository:
            raise TypeError("OMS_ACTUAL_FINANCIAL_REPOSITORY_REQUIRED")
        self._native = self._repository._store
        if (
            type(self._native) is not NativeFinancialStore
            or type(self._financial_store) is not RiskPublicationRepository
            or self._native._writer is not self._writer
            or self._financial_store.owner is not self._writer
        ):
            raise ValueError("OMS_SAME_FINANCIAL_WRITER_REQUIRED")
        self._oms = OMS(self._journal)
        self._publication = NativeOmsPublication(self._oms, financial)
        self._check()

    def _check(self) -> None:
        if self._closed:
            raise RuntimeError("OMS_RUNTIME_CLOSED")
        if (
            self._store.clock is not self._clock
            or self._writer.clock is not self._clock
            or type(self._store.journal_timeout_ms) is not int
            or self._store.journal_timeout_ms != self._budget
            or self._journal.timeout_ms != self._budget
            or self._journal.owner is not self._writer
            or self._journal.clock is not self._clock
            or self._financial.repository is not self._repository
            or self._financial._store is not self._financial_store
            or self._repository._store is not self._native
            or self._native._source is not self._financial_store
            or self._native._writer is not self._writer
            or self._financial_store.owner is not self._writer
            or self._publication._oms is not self._oms
            or self._publication._repository is not self._repository
            or self._publication._writer is not self._writer
        ):
            raise ValueError("OMS_BORROWED_BINDING_CHANGED")
        methods = (
            (self._writer.call, self._writer, WriterThread.call),
            (self._oms.acknowledge, self._oms, OMS.acknowledge),
            (self._publication.fill, self._publication, NativeOmsPublication.fill),
            (self._publication.outcome, self._publication, NativeOmsPublication.outcome),
        )
        for operation, owner, original in methods:
            if not native_method_matches(operation, owner, original):
                raise ValueError("OMS_ORIGINAL_OPERATION_CHANGED")
        if self._store.core_writer is not self._writer:
            raise ValueError("OMS_CORE_WRITER_CHANGED")

        def verify(_writer: WriterConnection) -> None:
            # No risk publication lock: preserve the existing lock-before-writer ordering.
            self._oms.verify_native_owner()
            self._native._check()

        self._writer.call(verify, wait_timeout_ms=self._budget)

    @property
    def oms(self) -> OMS:
        with self._lock:
            self._check()
            return self._oms

    @property
    def publication(self) -> NativeOmsPublication:
        with self._lock:
            self._check()
            return self._publication

    def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition:
        with self._lock:
            self._check()
            return self._oms.acknowledge(key, order, evidence)

    def fill(self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence) -> FillTransition:
        with self._lock:
            self._check()
            return self._publication.fill(key, order, evidence)

    def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition:
        with self._lock:
            self._check()
            return self._publication.outcome(key, order, evidence)

    def close(self) -> None:
        with self._lock:
            self._closed = True  # Neither borrowed writer nor financial owner is closed.


@dataclass(slots=True)
class _NativeRead:
    key: DispatchKey
    reader: OrderRecords | None
    thread_id: int | None = None
    engine: ExecEngine | None = None


class _ClaimRefusal(Enum):
    CELL_HELD = "CELL_HELD"


class _SystemOperation(Enum):
    KEYS = "KEYS"
    RECORD = "RECORD"
    STATE = "STATE"
    NEVER_SENT = "NEVER_SENT"


type _SystemValue = tuple[DispatchKey, ...] | DispatchRecord | str | None


@dataclass(slots=True, eq=False)
class _NativeSystemCall:
    owner: AsyncOmsRuntime
    task: asyncio.Task[object]
    engine: ExecEngine
    records: object
    journal: DbJournal
    writer: WriterThread
    clock: Clock
    scope: VenueScope
    operation: _SystemOperation
    key: DispatchKey | None
    record: DispatchRecord | None
    deadline_ns: int
    thread_id: int | None = None
    result: _NativeSystemResult | None = None
    recovery_read: _SystemRecoveryRead | None = None
    recovery_origin: _SystemPhysicalOrigin | None = None
    observation: _SystemObservationRead | None = None


@dataclass(frozen=True, slots=True)
class _NativeSystemResult:
    operation: _SystemOperation
    call: _NativeSystemCall
    value: _SystemValue


@dataclass(frozen=True, slots=True)
class _SystemRecordOrigin:
    call: _NativeSystemCall
    record: DispatchRecord


class AsyncOmsRuntime:
    """Owned asynchronous native settlement; no approval, sender, or retry producer.

    The deadline limits only callback start/observation, never a venue authority.
    A timed-out job remains owned and prevents another admission until cleanup.
    """

    def __init__(
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        financial: DurableRiskPublication | None,
        *,
        factory: Callable[[], ExecutionInputs] | None = None,
    ) -> None:
        if (
            type(settings) is not Settings
            or type(store) is not ExecutionStoreRuntime
            or (type(financial) is not DurableRiskPublication and factory is None)
            or (financial is not None and factory is not None)
        ):
            raise TypeError("ASYNC_OMS_NATIVE_OWNERS_REQUIRED")
        keys = tuple(k for k in REGISTERED_KEYS if k.name == "exec.report_wait_ms")
        if len(keys) != 1:
            raise ValueError("ASYNC_OMS_REGISTERED_REPORT_WAIT_REQUIRED")
        wait = settings.get(keys[0])
        if type(wait) is not int or wait <= 0:
            raise ValueError("ASYNC_OMS_REGISTERED_REPORT_WAIT_REQUIRED")
        self._settings, self._key, self._wait_ms = settings, keys[0], wait
        self._store, self._financial, self._clock = store, financial, store.clock
        self._factory = factory
        self._factory_inputs: ExecutionInputs | None = None
        self._startup = RetainedJob[OmsRuntime](self._clock, wait_ms=wait)
        self._acks = RetainedJob[OrderTransition](self._clock, wait_ms=wait)
        self._claims = RetainedJob[bool | _ClaimRefusal](self._clock, wait_ms=wait)
        self._reads = RetainedJob[OrderRecord | _NativeSystemResult | None](
            self._clock, wait_ms=wait
        )
        self._orders: OrderRecords | None = None
        self._system_snapshots: SystemOrderSnapshots | None = None
        self._original_system_snapshots: SystemOrderSnapshots | None = None
        self._read_call: _NativeRead | None = None
        self._system_call: _NativeSystemCall | None = None
        # At most one origin per genuine registered actor; no scan-sized cache.
        self._system_origins: dict[ExecEngine, _SystemRecordOrigin] = {}
        self._system_unobserved: dict[ExecEngine, _NativeSystemCall] = {}
        self._loop_thread = get_ident()
        self._engine: ExecEngine | None = None
        self._engine_ports: tuple[object, ...] = ()
        self._engine_actors: dict[ExecEngine, tuple[object, ...]] = {}
        self._engine_scopes: dict[VenueScope, ExecEngine] = {}
        self._registration_closed = False
        self._users: dict[asyncio.Task[object], tuple[asyncio.Future[None], int, ExecEngine]] = {}
        self._active: tuple[DispatchKey, int] | None = None
        self._time_lock = Lock()
        self._native: OmsRuntime | None = None
        self._settlement: FinancialOwner | None = None
        self._startup_deadline: int | None = None
        self._last_now = -1
        self._closed = False
        self._cleaning: asyncio.Task[None] | None = None
        self._sample()

    def _sample(self) -> int:
        wait = self._settings.get(self._key)
        if (
            type(wait) is not int
            or wait != self._wait_ms
            or self._store.clock is not self._clock
            or self._store._closed
            or self._system_snapshots is not self._original_system_snapshots
        ):
            raise ValueError("ASYNC_OMS_BINDING_CHANGED")
        with self._time_lock:
            now = self._clock.monotonic_ns()
            if type(now) is not int or now < 0 or now < self._last_now:
                raise ValueError("ASYNC_OMS_CLOCK_REFUSED")
            self._last_now = now
        return now

    def _deadline(self) -> int:
        return self._sample() + self._wait_ms * 1_000_000

    def _create_native(self) -> OmsRuntime:
        self._sample()
        if self._financial is None:
            if self._factory is None:
                raise RuntimeError("NATIVE_EXECUTION_INPUT_PRODUCER_REQUIRED")
            inputs = self._factory()
            if type(inputs) is not ExecutionInputs:
                raise TypeError("ACTUAL_EXECUTION_INPUTS_REQUIRED")
            self._factory_inputs = inputs
            self._financial = inputs.financial
        return OmsRuntime(self._store, self._financial_owner())

    @property
    def borrowed_store(self) -> ExecutionStoreRuntime:
        return self._store

    def _financial_owner(self) -> DurableRiskPublication:
        financial = self._financial
        if type(financial) is not DurableRiskPublication:
            raise TypeError("ACTUAL_FINANCIAL_PUBLICATION_REQUIRED")
        return financial

    def _acknowledge(
        self,
        native: OmsRuntime,
        key: DispatchKey,
        order: OrderRecord,
        evidence: OrderEvidence,
        actor: ExecEngine | None = None,
    ) -> OrderTransition:
        self._sample()
        if actor is not None:
            captured = self._engine_actors.get(actor)
            if (
                captured is None
                or any(
                    current is not original
                    for current, original in zip(self._ports(actor), captured, strict=True)
                )
                or order.scope != actor._writes.scope
            ):
                raise ValueError("ASYNC_OMS_CAPTURED_ACK_ACTOR_CHANGED")
        return native.acknowledge(key, order, evidence)

    async def start(self) -> None:
        if self._closed:
            raise RuntimeError("ASYNC_OMS_CLOSED")
        if self._native is not None:
            return
        if self._startup_deadline is None:
            self._startup_deadline = self._deadline()
            self._startup.start(
                self._create_native,
                deadline_ns=self._startup_deadline,
            )
        # An expired observer never submits another constructor or renews its deadline.
        native = await self._startup.collect(deadline_ns=self._startup_deadline)
        if type(native) is not OmsRuntime:
            raise RuntimeError("ASYNC_OMS_STARTUP_UNAVAILABLE")
        self._native = native
        self._settlement = FinancialOwner(
            self._settings, self._store, self._financial_owner(), native._publication
        )

    def check_available(self) -> None:
        """Refusal-only fence before another Engine admission; no writer I/O."""
        self._sample()
        settlement = self._settlement
        if (
            (self._closed and asyncio.current_task() not in self._users)
            or self._native is None
            or settlement is None
            or self._active is not None
            or self._claims.uncollected
            or self._claims.last_error is not None
            or self._reads.uncollected
            or self._reads.last_error is not None
            or self._system_unobserved
            or self._acks.uncollected
            or settlement.uncollected
            or self._acks.last_error is not None
            or settlement.last_error is not None
        ):
            raise RuntimeError("ASYNC_OMS_SETTLEMENT_HELD")
        settlement._check()  # Captured native identities/config only; no writer call.
        if self._engine is not None and (
            self._engine not in self._engine_actors
            or any(
                bound is not captured
                for bound, captured in zip(
                    self._engine_actors[self._engine], self._engine_ports, strict=True
                )
            )
        ):
            raise ValueError("ASYNC_OMS_ENGINE_BINDING_CHANGED")
        for engine, captured_ports in self._engine_actors.items():
            if any(
                current is not captured
                for current, captured in zip(self._ports(engine), captured_ports, strict=True)
            ):
                raise ValueError("ASYNC_OMS_ENGINE_BINDING_CHANGED")
            admission = engine._admission
            if (
                type(admission) is not NativeEntryAdmission
                or admission._store is not self._store
                or admission._repository is not self._financial_owner().repository
                or engine._intake._risk_gate is not admission._engine
                or engine._intake._entry_fence is not admission._entry_fence
                or engine._clock is not self._clock
                or engine._orders is not self._orders
                or engine._oms is not self._native._oms
                or engine._outcomes is not self._native._publication
                or engine._settlement is not self
            ):
                raise ValueError("ASYNC_OMS_ENGINE_BINDING_CHANGED")

    def check_local_idle(self) -> None:
        """Observe this actual owner's work on its loop, never grant restoration."""
        if get_ident() != self._loop_thread:
            raise RuntimeError("ASYNC_OMS_LOCAL_CENSUS_LOOP_REQUIRED")
        self.check_available()
        jobs = (self._startup, self._claims, self._reads, self._acks)
        if (
            self._users
            or self._active is not None
            or self._cleaning is not None
            or not self._registration_closed
            or any(
                type(job) is not RetainedJob or job.uncollected or job.last_error is not None
                for job in jobs
            )
        ):
            raise RuntimeError("ASYNC_OMS_LOCAL_WORK_HELD")
        settlement = self._settlement
        if (
            type(settlement) is not FinancialOwner
            or settlement.uncollected
            or settlement.last_error is not None
        ):
            raise RuntimeError("ASYNC_OMS_LOCAL_FINANCIAL_WORK_HELD")
        from trader.sys.service.order_records import NativeOrderRecords  # noqa: PLC0415 -- Original concrete call-time cycle boundary.

        orders = self._orders
        if type(orders) is not NativeOrderRecords or orders._runtime is not self:
            raise RuntimeError("ASYNC_OMS_LOCAL_NATIVE_RECORDS_REQUIRED")
        if orders._recovery_task is not None:
            raise RuntimeError("ASYNC_OMS_LOCAL_RECOVERY_HELD")
        if self._financial_owner().repository._entry_leases:
            raise RuntimeError("ASYNC_OMS_LOCAL_ENTRY_LEASE_HELD")
        if self._system_snapshots is not None and (
            _SYSTEM_ORIGIN_PHYSICAL_WORK(self._system_snapshots)
            or _SYSTEM_RECOVERY_READS(self._system_snapshots)
        ):
            raise RuntimeError("ASYNC_OMS_LOCAL_SYSTEM_WRITER_WORK_HELD")

    def _enter(self, engine: ExecEngine) -> None:
        if engine not in self._engine_actors or self._closed:
            raise RuntimeError("ASYNC_OMS_ENGINE_LIFETIME_CLOSED")
        task = asyncio.current_task()
        if task is None:
            raise RuntimeError("ASYNC_OMS_ACTUAL_TASK_REQUIRED")
        self._registration_closed = True
        previous = self._users.get(task)
        if previous is None:
            self._users[task] = asyncio.get_running_loop().create_future(), 1, engine
        else:
            if previous[2] is not engine:
                raise RuntimeError("ASYNC_OMS_NESTED_ACTOR_CHANGED")
            self._users[task] = previous[0], previous[1] + 1, engine

    def enter_primary(self, engine: ExecEngine) -> None:
        from trader.sys.service.order_records import NativeOrderRecords  # noqa: PLC0415 -- Explicit native startup exclusion only.

        orders = self._orders
        if (
            type(orders) is NativeOrderRecords
            and orders._recovery_task is not None
            and orders._recovery_task is not asyncio.current_task()
        ):
            raise RuntimeError("ASYNC_OMS_EXCLUSIVE_STARTUP_HELD")
        self.check_available()
        self._enter(engine)

    def enter_system(self, engine: ExecEngine) -> None:
        # Resource ownership only: no new report-budget/busy gate on risk reduction.
        if engine._system_recovery is not None:
            _SYSTEM_CHECK_PORTS(self, engine)
        self._enter(engine)

    def leave(self, engine: ExecEngine) -> None:
        task = asyncio.current_task()
        if (
            engine not in self._engine_actors
            or task is None
            or task not in self._users
            or self._users[task][2] is not engine
        ):
            raise RuntimeError("ASYNC_OMS_ENGINE_LIFETIME_CHANGED")
        future, depth, actor = self._users[task]
        if depth == 1:
            del self._users[task]
            future.set_result(None)
            origin = self._system_origins.get(engine)
            call = self._system_call
            if (
                origin is not None
                and origin.call.task is task
                and not (call is not None and call.task is task and self._reads.uncollected)
            ):
                self._system_origins.pop(engine, None)
        else:
            self._users[task] = future, depth - 1, actor

    def task_engine(self) -> ExecEngine:
        """Capture the original actual actor; singleton retains its legacy API."""
        task = asyncio.current_task()
        owned = self._users.get(task) if task is not None else None
        if owned is not None:
            engine = owned[2]
        elif len(self._engine_actors) == 1:
            engine = next(iter(self._engine_actors))
        else:
            raise RuntimeError("ASYNC_OMS_OWNED_ACTOR_REQUIRED")
        if engine not in self._engine_actors:
            raise RuntimeError("ASYNC_OMS_REGISTERED_ACTOR_REQUIRED")
        return engine

    def native_composition(self) -> OmsRuntime:
        """The actual borrowed native owner, not a ready/authority DTO."""
        self.check_available()
        native = self._native
        if native is None:
            raise RuntimeError("ASYNC_OMS_NOT_STARTED")
        return native

    @staticmethod
    def _ports(engine: ExecEngine) -> tuple[object, ...]:
        return (
            engine._clock,
            engine._journal,
            engine._admission,
            engine._intake,
            engine._orders,
            engine._oms,
            engine._outcomes,
            engine._plans,
            engine._writes,
            engine._occupancy,
            engine._uncertainty,
            engine._rows,
            engine._timing,
            engine._boot_id,
            engine._machine_port,
            engine._settlement,
            engine._system,
            engine._system_recovery,
            engine._system_recovery_calls,
            engine._native_system_emitter,
        )

    def seal_engines(self) -> None:
        """End private actor construction; this grants no trading readiness."""
        self.check_available()
        if not self._engine_actors or self._users:
            raise ValueError("ASYNC_OMS_COMPLETE_NATIVE_ACTORS_REQUIRED")
        self._registration_closed = True

    def bind_engine(self, engine: ExecEngine) -> None:  # noqa: C901, PLR0912 -- Keep the complete actual pre-use native actor and explicitly bound SYSTEM port together.
        if self._registration_closed:
            raise ValueError("ASYNC_OMS_NATIVE_ENGINE_REGISTRATION_CLOSED")
        native = self.native_composition()
        if (
            type(engine) is not ExecEngine
            or engine in self._engine_actors
            or self._users
            or (self._orders is not None and engine._orders is not self._orders)
        ):
            raise ValueError("ASYNC_OMS_NATIVE_ENGINE_REQUIRED")
        admission = engine._admission
        journal = engine._journal
        database = journal
        if (
            type(admission) is not NativeEntryAdmission
            or admission._store is not self._store
            or admission._repository is not self._financial_owner().repository
            or engine._intake._risk_gate is not admission._engine
            or engine._intake._entry_fence is not admission._entry_fence
            or engine._clock is not self._clock
            or type(database) is not DbJournal
            or database.owner is not native._writer
            or database.clock is not self._clock
            or engine._oms is not native._oms
            or engine._outcomes is not native._publication
        ):
            raise ValueError("ASYNC_OMS_ENGINE_BINDING_CHANGED")
        from trader.sys.service.order_records import NativeOrderRecords  # noqa: PLC0415 -- Explicit native reader integration, avoid the fixed module cycle.

        scope: VenueScope | None = None
        if type(engine._orders) is NativeOrderRecords:
            scope = engine._writes.scope
            if type(scope) is not VenueScope or scope in self._engine_scopes:
                raise ValueError("ASYNC_OMS_UNIQUE_NATIVE_SCOPE_REQUIRED")
            if self._orders is None:
                engine._orders.bind_runtime(native, engine, self)
            else:
                engine._orders.register_runtime_actor(native, engine, self)
        elif self._orders is not None:
            raise ValueError("ASYNC_OMS_SHARED_NATIVE_RECORDS_REQUIRED")
        if type(engine._orders) is NativeOrderRecords and engine._system is not None:
            _SYSTEM_CHECK_METHODS(self)
            if engine._system is not native._journal or engine._journal is not native._journal:
                raise ValueError("ASYNC_OMS_NATIVE_SYSTEM_LEDGER_REQUIRED")
            snapshots = self._system_snapshots
            if snapshots is None:
                if system_orders_for(database) is not None:
                    raise ValueError("ASYNC_OMS_SYSTEM_SNAPSHOT_PREEMPTION_REFUSED")
                snapshots = new_system_order_snapshots(engine._orders._machine)
                database.bind_system_orders(snapshots)
                self._system_snapshots = self._original_system_snapshots = snapshots
            elif (
                snapshots.machine is not engine._orders._machine
                or system_orders_for(database) is not snapshots
            ):
                raise ValueError("ASYNC_OMS_SHARED_SYSTEM_SNAPSHOTS_REQUIRED")
            engine.bind_async_settlement(self, system_recovery=self)
            for name, original in _SYSTEM_ORIGIN_ENGINE_METHODS:
                if ExecEngine.__dict__.get(name) is not original or not native_method_matches(
                    object.__getattribute__(engine, name), engine, original
                ):
                    raise ValueError("ASYNC_OMS_ORIGINAL_SYSTEM_ENGINE_REQUIRED")
            engine._bind_native_system_origin(
                snapshots.bind_engine(
                    engine, self, engine._writes.scope, token=engine._orders._token
                )
            )
        else:
            engine.bind_async_settlement(self)
        self._orders = engine._orders
        if self._engine is None:
            self._engine = engine
            self._engine_ports = self._ports(engine)
        self._engine_actors[engine] = self._ports(engine)
        if scope is not None:
            self._engine_scopes[scope] = engine
        if type(self._orders) is NativeOrderRecords:
            self._orders._check()

    def _read_order(self, key: DispatchKey) -> OrderRecord | None:
        self._sample()
        native, orders = self._native, self._orders
        if native is None or orders is None:
            raise RuntimeError("ASYNC_OMS_ORDER_SOURCE_UNAVAILABLE")
        native._check()
        call = self._read_call
        thread_id = get_ident()
        if (
            type(call) is not _NativeRead
            or call.key != key
            or call.reader is not orders
            or call.thread_id is not None
            or call.engine not in self._engine_actors
            or thread_id == self._loop_thread
        ):
            raise RuntimeError("ASYNC_OMS_OWNED_READ_CALLBACK_REQUIRED")
        call.thread_id = thread_id
        try:
            return orders.order(key)
        finally:
            call.thread_id = None

    async def _order(self, key: DispatchKey, deadline: int) -> OrderRecord | None:
        if self._read_call is not None:
            raise RuntimeError("ASYNC_OMS_OWNED_READ_STILL_RETAINED")
        self._read_call = _NativeRead(key, self._orders, engine=self.task_engine())
        try:
            self._reads.start(lambda: self._read_order(key), deadline_ns=deadline)
            result = await self._reads.collect(deadline_ns=deadline)
            self._sample()
            if result is not None and type(result) is not OrderRecord:
                raise RuntimeError("ASYNC_OMS_PRIMARY_READ_RESULT_CHANGED")
            return result
        finally:
            if not self._reads.uncollected:
                self._read_call = None

    def _check_system_methods(self) -> None:
        slot = AsyncOmsRuntime.__dict__.get("_ports")
        if (
            type(slot) is not staticmethod
            or slot.__func__ is not _SYSTEM_PORTS
            or object.__getattribute__(self, "_ports") is not _SYSTEM_PORTS
        ):
            raise ValueError("ASYNC_OMS_ORIGINAL_SYSTEM_PORT_CAPTURE_CHANGED")
        for name, original in _SYSTEM_RUNTIME_METHODS:
            if AsyncOmsRuntime.__dict__.get(name) is not original or not native_method_matches(
                object.__getattribute__(self, name), self, original
            ):
                raise ValueError("ASYNC_OMS_ORIGINAL_SYSTEM_OPERATION_CHANGED")

    def _check_system_ports(self, engine: ExecEngine) -> None:
        """Short original metadata only; the native verifier belongs to the worker."""
        _SYSTEM_CHECK_METHODS(self)
        self._sample()
        native = self._native
        captured = self._engine_actors.get(engine)
        calls = engine._system_recovery_calls
        if (
            type(engine) is not ExecEngine
            or type(native) is not OmsRuntime
            or native._closed
            or captured is None
            or any(a is not b for a, b in zip(self._ports(engine), captured, strict=True))
            or engine._settlement is not self
            or engine._system_recovery is not self
            or calls is None
            or engine._journal is not native._journal
            or engine._system is not native._journal
            or type(native._journal) is not DbJournal
            or native._journal.owner is not native._writer
            or native._journal.clock is not self._clock
            or native._writer is not self._store._core
            or native._writer.clock is not self._clock
            or native._store is not self._store
            or native._financial is not self._financial
        ):
            raise ValueError("ASYNC_OMS_ACTUAL_SYSTEM_PORT_REQUIRED")
        for operation, original in zip(calls, _SYSTEM_PRIMITIVES, strict=True):
            if not native_method_matches(operation, self, original):
                raise ValueError("ASYNC_OMS_CAPTURED_SYSTEM_OPERATION_CHANGED")
        for name, original in _SYSTEM_JOURNAL_METHODS:
            if DbJournal.__dict__.get(name) is not original or not native_method_matches(
                object.__getattribute__(native._journal, name), native._journal, original
            ):
                raise ValueError("ASYNC_OMS_ORIGINAL_SYSTEM_JOURNAL_CHANGED")

    def _capture_system_call(
        self,
        operation: _SystemOperation,
        engine: ExecEngine,
        key: DispatchKey | None,
        record: DispatchRecord | None,
    ) -> _NativeSystemCall:
        from trader.sys.service.order_records import (  # noqa: PLC0415 -- Actual original machine capability, not a structural port.
            _SYSTEM_RECORDS_ACTOR,
            NativeOrderRecords,
        )

        _SYSTEM_CHECK_PORTS(self, engine)
        task, records, native = asyncio.current_task(), self._orders, self._native
        if (
            task is None
            or task not in self._users
            or self._users[task][2] is not engine
            or type(records) is not NativeOrderRecords
            or native is None
            or not self._registration_closed
            or engine._submitted
            or self._system_call is not None
            or self._read_call is not None
            or self._reads.uncollected
            or self._reads.last_error is not None
            or self._reads._closed
            or engine in self._system_unobserved
            or type(operation) is not _SystemOperation
        ):
            raise ValueError("ASYNC_OMS_ACTUAL_SYSTEM_TASK_REQUIRED")
        if not native_method_matches(records.check_system_actor, records, _SYSTEM_RECORDS_ACTOR):
            raise ValueError("ASYNC_OMS_ORIGINAL_SYSTEM_RECORD_GUARD_CHANGED")
        scope = _SYSTEM_RECORDS_ACTOR(records, engine, task)
        if operation is _SystemOperation.KEYS:
            if key is not None or record is not None:
                raise ValueError("ASYNC_OMS_SYSTEM_KEY_SCAN_CHANGED")
            self._system_origins.pop(engine, None)
        elif type(key) is not DispatchKey or key.purpose not in _SYSTEM_PURPOSES:
            raise ValueError("ASYNC_OMS_SYSTEM_KEY_REQUIRED")
        if operation in {_SystemOperation.STATE, _SystemOperation.NEVER_SENT}:
            origin = self._system_origins.get(engine)
            if (
                origin is None
                or type(record) is not DispatchRecord
                or origin.record is not record
                or origin.call.task is not task
                or origin.call.engine is not engine
                or origin.call.journal is not native._journal
                or record.key != key
                or record.scope != scope
            ):
                raise ValueError("ASYNC_OMS_ORIGINAL_SYSTEM_RECORD_REQUIRED")
        elif record is not None:
            raise ValueError("ASYNC_OMS_SYSTEM_RECORD_INPUT_CHANGED")
        return _NativeSystemCall(
            self,
            task,
            engine,
            records,
            native._journal,
            native._writer,
            self._clock,
            scope,
            operation,
            key,
            record,
            self._deadline(),
        )

    def _run_system_call(self, call: _NativeSystemCall) -> _NativeSystemResult:  # noqa: C901, PLR0912 -- Keep original operations and exact read/effect/metadata custody in one real worker.
        from trader.sys.service.order_records import (  # noqa: PLC0415 -- Same actual native reader/pool registration as PRIMARY.
            _SYSTEM_RECORDS_WORKER,
            NativeOrderRecords,
        )

        self._sample()
        native, records = self._native, self._orders
        thread = get_ident()
        if (
            type(call) is not _NativeSystemCall
            or self._system_call is not call
            or call.owner is not self
            or call.thread_id is not None
            or thread == self._loop_thread
            or native is None
            or type(records) is not NativeOrderRecords
            or call.records is not records
            or call.journal is not native._journal
            or call.writer is not native._writer
            or call.clock is not self._clock
        ):
            raise ValueError("ASYNC_OMS_ACTUAL_SYSTEM_WORKER_REQUIRED")
        call.thread_id = thread
        recovery_started = False
        observation_started = False
        try:
            if call.observation is not None:
                _SYSTEM_OBSERVATION_BEGIN(call.observation.snapshots, call.observation)
                observation_started = True
            if call.recovery_read is not None:
                _SYSTEM_RECOVERY_BEGIN(call.recovery_read.snapshots, call.recovery_read)
                recovery_started = True
            _SYSTEM_CHECK_PORTS(self, call.engine)
            if not native_method_matches(
                records._check_system_worker, records, _SYSTEM_RECORDS_WORKER
            ):
                raise ValueError("ASYNC_OMS_ORIGINAL_SYSTEM_RECORD_GUARD_CHANGED")
            _SYSTEM_RECORDS_WORKER(records, call)
            native._check()  # Original verifier/Writer observation ONLY off the Core loop.
            value: _SystemValue
            if call.operation is _SystemOperation.KEYS:
                value = _SYSTEM_JOURNAL_KEYS(call.journal, _observation=call.observation)
            elif call.operation is _SystemOperation.RECORD:
                if call.key is None:
                    raise ValueError("ASYNC_OMS_SYSTEM_KEY_REQUIRED")
                value = _SYSTEM_JOURNAL_RECORD(
                    call.journal, call.key, _recovery_read=call.recovery_read
                )
            elif call.operation is _SystemOperation.STATE:
                if call.key is None:
                    raise ValueError("ASYNC_OMS_SYSTEM_KEY_REQUIRED")
                value = _SYSTEM_JOURNAL_STATE(call.journal, call.key, _observation=call.observation)
            elif call.operation is _SystemOperation.NEVER_SENT:
                if call.key is None:
                    raise ValueError("ASYNC_OMS_SYSTEM_KEY_REQUIRED")
                _SYSTEM_JOURNAL_NEVER_SENT(
                    call.journal,
                    call.key,
                    _recovery_origin=call.recovery_origin,
                    _observation=call.observation,
                )
                value = None
            else:
                raise ValueError("ASYNC_OMS_SYSTEM_OPERATION_REQUIRED")
            # The result exists ONLY after the real original method returned.
            result = _NativeSystemResult(call.operation, call, value)
            call.result = result
            return result
        finally:
            if observation_started and call.observation is not None:
                _SYSTEM_OBSERVATION_FINISH(call.observation.snapshots, call.observation)
            if recovery_started and call.recovery_read is not None:
                _SYSTEM_RECOVERY_FINISH(call.recovery_read.snapshots, call.recovery_read)
            call.thread_id = None

    async def _system_primitive(
        self,
        operation: _SystemOperation,
        engine: ExecEngine,
        *,
        key: DispatchKey | None = None,
        record: DispatchRecord | None = None,
    ) -> _NativeSystemResult:
        call = _SYSTEM_CAPTURE(self, operation, engine, key, record)
        self._system_call = call
        try:
            snapshots = self._system_snapshots
            if snapshots is not None:
                if operation is _SystemOperation.RECORD:
                    call.recovery_read = _SYSTEM_RECOVERY_CAPTURE(snapshots, engine, call)
                else:
                    kind = {
                        _SystemOperation.KEYS: _SystemObservationKind.KEYS,
                        _SystemOperation.STATE: _SystemObservationKind.STATE,
                        _SystemOperation.NEVER_SENT: _SystemObservationKind.NEVER_SENT,
                    }[operation]
                    call.observation = _SYSTEM_OBSERVATION_CAPTURE(snapshots, engine, call, kind)
                    if operation is _SystemOperation.NEVER_SENT:
                        if record is None:
                            raise ValueError("ASYNC_OMS_ORIGINAL_SYSTEM_RECORD_REQUIRED")  # noqa: TRY301 -- Refuse before the original worker is queued, retaining the original failure path.
                        call.recovery_origin = _SYSTEM_ORIGIN_RETAIN(
                            snapshots, record, _OriginStage.O2
                        )
            self._reads.start(lambda: _SYSTEM_RUN(self, call), deadline_ns=call.deadline_ns)
            result = await self._reads.collect(deadline_ns=call.deadline_ns)
            if (
                type(result) is not _NativeSystemResult
                or result is not call.result
                or result.call is not call
                or result.operation is not operation
            ):
                raise RuntimeError("ASYNC_OMS_SYSTEM_PHYSICAL_COMPLETION_REQUIRED")  # noqa: TRY301 -- None/missing observation is never successful physical O2.
            self._sample()
            if call.observation is not None:
                _SYSTEM_CHECK_PORTS(self, engine)
                _SYSTEM_OBSERVATION_OBSERVE(call.observation.snapshots, call.observation)
        except BaseException:
            self._system_unobserved[engine] = call
            raise
        else:
            return result
        finally:
            if not self._reads.uncollected:
                self._system_call = None

    async def system_load_keys(self, engine: ExecEngine) -> tuple[DispatchKey, ...]:
        result = await _SYSTEM_PRIMITIVE(self, _SystemOperation.KEYS, engine)
        value = result.value
        if type(value) is not tuple or any(type(key) is not DispatchKey for key in value):
            raise ValueError("ASYNC_OMS_SYSTEM_KEYS_RESULT_CHANGED")
        return value

    async def system_record(self, engine: ExecEngine, key: DispatchKey) -> DispatchRecord | None:
        result = await _SYSTEM_PRIMITIVE(self, _SystemOperation.RECORD, engine, key=key)
        value = result.value
        if value is not None and (type(value) is not DispatchRecord or value.key != key):
            raise ValueError("ASYNC_OMS_SYSTEM_RECORD_RESULT_CHANGED")
        read = result.call.recovery_read
        if read is not None:
            _SYSTEM_CHECK_PORTS(self, engine)
            _SYSTEM_RECOVERY_OBSERVE(read.snapshots, read, value)
        if value is None:
            self._system_origins.pop(engine, None)
        else:
            self._system_origins[engine] = _SystemRecordOrigin(result.call, value)
        return value

    async def system_dispatch_state(self, engine: ExecEngine, record: DispatchRecord) -> str | None:
        result = await _SYSTEM_PRIMITIVE(
            self, _SystemOperation.STATE, engine, key=record.key, record=record
        )
        if result.value is not None and type(result.value) is not str:
            raise ValueError("ASYNC_OMS_SYSTEM_STATE_RESULT_CHANGED")
        return result.value

    async def system_never_sent(self, engine: ExecEngine, record: DispatchRecord) -> None:
        result = await _SYSTEM_PRIMITIVE(
            self, _SystemOperation.NEVER_SENT, engine, key=record.key, record=record
        )
        if result.value is not None:
            raise ValueError("ASYNC_OMS_SYSTEM_NEVER_SENT_RESULT_CHANGED")
        origin = result.call.recovery_origin
        if origin is not None:
            _SYSTEM_CHECK_PORTS(self, engine)
            _SYSTEM_ORIGIN_OBSERVE_RETURN(origin.snapshots, origin)
            _SYSTEM_ORIGIN_RETIRE_OBSERVED(origin.snapshots, origin)

    def _claim_native(self, record: DispatchRecord, engine: ExecEngine) -> bool | _ClaimRefusal:
        self._sample()
        native = self._native
        if (
            native is None
            or engine not in self._engine_actors
            or engine._journal is not native._journal
        ):
            raise RuntimeError("ASYNC_OMS_NATIVE_CLAIM_OWNER_CHANGED")
        native._check()
        orders = self._orders
        if orders is None or engine._machine_port is not orders:
            raise RuntimeError("ASYNC_OMS_NATIVE_CLAIM_OWNER_CHANGED")
        from trader.sys.service.order_records import NativeOrderRecords  # noqa: PLC0415 -- Exact retained primary owner.

        if type(orders) is not NativeOrderRecords:
            raise RuntimeError("ASYNC_OMS_NATIVE_CLAIM_OWNER_REQUIRED")
        orders.check_engine(engine)
        if record.scope != engine._writes.scope:
            raise ValueError("ASYNC_OMS_NATIVE_CLAIM_ACTOR_SCOPE_CHANGED")
        try:
            return native._journal._claim_sent_owned(orders._token, record)
        except OrderMachineDataHeldError:
            # Only the native occupied-cell refusal is an observed clean hold.
            # IO/corruption/rollback failures continue to retain error state.
            return _ClaimRefusal.CELL_HELD

    async def claim_sent_async(self, record: DispatchRecord, *, deadline_ns: int) -> bool:
        from trader.sys.service.order_records import NativeOrderRecords  # noqa: PLC0415 -- Explicit actual native owner only.

        self.check_available()
        engine, orders = self.task_engine(), self._orders
        if (
            type(record) is not DispatchRecord
            or record.key.purpose is not DispatchPurpose.PRIMARY
            or record.scope.book is not RiskBook.LIVE
            or record.scope != engine._writes.scope
            or type(orders) is not NativeOrderRecords
            or engine._orders is not orders
            or engine._machine_port is not orders
            or asyncio.current_task() not in self._users
            or deadline_ns != send_window(record, engine._bounds)[0]
        ):
            raise ValueError("ASYNC_OMS_ACTUAL_CLAIM_SCOPE_REQUIRED")
        orders.check_engine(engine)
        self._active = record.key, deadline_ns
        try:
            self._claims.start(lambda: self._claim_native(record, engine), deadline_ns=deadline_ns)
            claimed = await self._claims.collect(deadline_ns=deadline_ns)
        except TimeoutError:
            raise DispatchClaimPendingError("DISPATCH_CLAIM_COMPLETION_UNCONFIRMED") from None
        if claimed is _ClaimRefusal.CELL_HELD:
            self._sample()
            self._active = None  # This exact native callback physically returned.
            raise DispatchClaimHeldError("DISPATCH_OWNED_SIGN_DATA_HELD")
        if type(claimed) is not bool:
            raise RuntimeError("ASYNC_OMS_NATIVE_CLAIM_COMPLETION_REQUIRED")
        self._sample()
        self._active = None
        return claimed

    def _record_actor(self, record: DispatchRecord) -> ExecEngine:
        engine = self.task_engine()
        if type(record) is not DispatchRecord or record.scope != engine._writes.scope:
            raise ValueError("ASYNC_OMS_PERSISTED_ACTOR_SCOPE_CHANGED")
        return engine

    async def never_sent(self, record: DispatchRecord, observed_ns: int) -> OrderState:
        self.check_available()
        self._record_actor(record)
        deadline = self._deadline()
        self._active = record.key, deadline
        order = await self._order(record.key, deadline)
        if type(order) is not OrderRecord or order.state is not OrderState.CREATED:
            raise ValueError("EXEC_CREATED_ORDER_REQUIRED")
        settlement = self._settlement
        if settlement is None:
            raise RuntimeError("ASYNC_OMS_NOT_STARTED")
        transition = await settlement.outcome(
            record.key,
            order,
            LocalEvidence(LocalAction.NOT_SENT, observed_ns),
            deadline_ns=deadline,
        )
        state = transition.order.state
        if type(state) is not OrderState:
            raise RuntimeError("ASYNC_OMS_OUTCOME_UNAVAILABLE")
        self._active = None
        return state

    async def observed(self, record: DispatchRecord, evidence: OrderEvidence) -> OrderState | None:
        self.check_available()
        actor = self._record_actor(record)
        deadline = self._deadline()
        self._active = record.key, deadline
        order = await self._order(record.key, deadline)
        if type(order) is not OrderRecord:
            self._active = None
            return None
        try:
            updated, effects = apply_evidence(order, evidence)
        except ValueError:
            self._active = None
            return None
        if updated.state is OrderState.ACKED and not effects:
            native = self._native
            if native is None:
                raise RuntimeError("ASYNC_OMS_NOT_STARTED")
            self._acks.start(
                lambda: self._acknowledge(native, record.key, order, evidence, actor),
                deadline_ns=deadline,
            )
            result = await self._acks.collect(deadline_ns=deadline)
            state = None if result is None else result.order.state
        elif (
            updated.state in {OrderState.PARTIALLY_FILLED, OrderState.FILLED}
            and evidence.source is EvidenceSource.STREAM
        ):
            settlement = self._settlement
            if settlement is None:
                raise RuntimeError("ASYNC_OMS_NOT_STARTED")
            fill = await settlement.fill(record.key, order, evidence, deadline_ns=deadline)
            state = fill.order.state
        elif updated.state in {
            OrderState.REJECTED,
            OrderState.CANCELED,
            OrderState.EXPIRED,
            OrderState.UNKNOWN,
        }:
            settlement = self._settlement
            if settlement is None:
                raise RuntimeError("ASYNC_OMS_NOT_STARTED")
            result_outcome = await settlement.outcome(
                record.key, order, evidence, deadline_ns=deadline
            )
            state = result_outcome.order.state
        else:
            state = None
        self._active = None
        return state

    async def acknowledge(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence
    ) -> OrderTransition:
        self.check_available()
        native = self.native_composition()
        actor = self.task_engine() if self._engine_actors else None
        if actor is not None and order.scope != actor._writes.scope:
            raise ValueError("ASYNC_OMS_PERSISTED_ACTOR_SCOPE_CHANGED")
        deadline = self._deadline()
        self._acks.start(
            lambda: self._acknowledge(native, key, order, evidence, actor), deadline_ns=deadline
        )
        result = await self._acks.collect(deadline_ns=deadline)
        if type(result) is not OrderTransition:
            raise RuntimeError("ASYNC_OMS_ACK_UNAVAILABLE")
        return result

    async def outcome(
        self, key: DispatchKey, order: OrderRecord, evidence: OrderEvidence | LocalEvidence
    ) -> OrderOutcomeTransition:
        self.check_available()
        actor = self.task_engine() if self._engine_actors else None
        if actor is not None and order.scope != actor._writes.scope:
            raise ValueError("ASYNC_OMS_PERSISTED_ACTOR_SCOPE_CHANGED")
        settlement = self._settlement
        if settlement is None:
            raise RuntimeError("ASYNC_OMS_NOT_STARTED")
        return await settlement.outcome(key, order, evidence, deadline_ns=self._deadline())

    async def _reap(self) -> None:  # noqa: C901, PLR0912 -- Keep original joins/barrier and exact captured-call retirement in one physical lifetime.
        failures: list[BaseException] = []
        # The original admission/recheck/dispatch Task must exit before its Store
        # can be disposed; callback completion alone is not a whole-Engine lease.
        if self._users:
            await asyncio.shield(
                asyncio.gather(*(entry[0] for entry in tuple(self._users.values())))
            )
        retained = tuple(
            (engine, call, call.task, call.writer, call.clock)
            for engine, call in self._system_unobserved.items()
            if type(call) is _NativeSystemCall
        )
        captured_native, captured_snapshots = self._native, self._system_snapshots
        try:
            native = await self._startup.quiesce()
            if native is not None:
                self._native = native
        except BaseException as error:  # noqa: BLE001 -- Cleanup must still join every owned pool, then re-raise.
            failures.append(error)
        for owner in (self._startup, self._claims, self._reads, self._acks, self._settlement):
            if owner is None:
                continue
            try:
                await owner.reap()
            except BaseException as error:  # noqa: BLE001 -- Never discard a native failure or cancellation.
                failures.append(error)
        barrier_completed = False
        if self._system_snapshots is not None:
            try:
                await _SYSTEM_ORIGIN_REAP(self._system_snapshots)
            except BaseException as error:  # noqa: BLE001 -- Retain actual unknown Writer work and continue owned cleanup.
                failures.append(error)
            else:
                barrier_completed = True
        physical = False
        if (
            AsyncOmsRuntime.__dict__.get("physical_reaped") is not _SYSTEM_PHYSICAL_REAPED_PROPERTY
            or _SYSTEM_PHYSICAL_REAPED_GETTER is None
        ):
            failures.append(RuntimeError("ASYNC_OMS_ORIGINAL_PHYSICAL_REAPED_REQUIRED"))
        else:
            physical = _SYSTEM_PHYSICAL_REAPED_GETTER(self) is True
        if (
            barrier_completed
            and not failures
            and self._closed
            and not self._users
            and physical
            and captured_native is not None
            and self._native is captured_native
            and self._system_snapshots is captured_snapshots
            and captured_snapshots is self._original_system_snapshots
        ):
            for engine, call, task, writer, clock in retained:
                if (
                    self._system_unobserved.get(engine) is call
                    and call.owner is self
                    and call.engine is engine
                    and call.task is task
                    and call.writer is writer
                    and writer is captured_native._writer
                    and call.clock is clock
                    and clock is self._clock
                    and call.thread_id is None
                ):
                    del self._system_unobserved[engine]
        if self._reads.physical_reaped:
            self._read_call = None
            self._system_call = None
            self._system_origins.clear()
        if self._native is not None and physical:
            from trader.sys.service.order_records import NativeOrderRecords  # noqa: PLC0415 -- Actual physical cleanup, not observer cancellation.

            if type(self._orders) is NativeOrderRecords:
                self._orders._retire_recovery_after_reap(self)
            self._native.close()
        if failures:
            raise BaseExceptionGroup("native cleanup failures", failures)

    async def reap(self) -> None:
        self._closed = True
        if self._cleaning is None:
            self._cleaning = asyncio.create_task(self._reap())
            self._cleaning.add_done_callback(_observe_cleanup)
        await asyncio.shield(self._cleaning)

    @property
    def physical_reaped(self) -> bool:
        return (
            self._closed
            and self._startup.physical_reaped
            and self._claims.physical_reaped
            and self._reads.physical_reaped
            and self._acks.physical_reaped
            and (self._settlement is None or self._settlement.physical_reaped)
            and self._system_snapshots is self._original_system_snapshots
            and (
                self._system_snapshots is None
                or (
                    not _SYSTEM_ORIGIN_PHYSICAL_WORK(self._system_snapshots)
                    and not _SYSTEM_RECOVERY_READS(self._system_snapshots)
                )
            )
        )

    @property
    def disposal_ready(self) -> bool:
        """Known native scopes and pools retired; not trading/commit authority."""
        if self._users or not self.physical_reaped:
            return False
        if self._financial is None:
            return True
        if type(self._financial) is not DurableRiskPublication:
            return False
        leases = self._financial.repository._entry_leases
        return type(leases) is set and not leases


def _observe_cleanup(task: asyncio.Task[None]) -> None:
    if not task.cancelled():
        task.exception()


@dataclass(frozen=True, slots=True)
class ExecutionInputs:
    """Explicit native composition inputs, not readiness or approval evidence.

    Production has no default for the missing restored Risk/intake/plans/face/order
    source. The service stays uncomposed until its genuine producer supplies these.
    The returned actual Engine and native bindings are checked independently.
    """

    financial: DurableRiskPublication
    build_engine: Callable[[OmsRuntime], ExecEngine | tuple[ExecEngine, ...]]

    def create(self, settings: Settings, store: ExecutionStoreRuntime) -> AsyncOmsRuntime:
        if type(self.financial) is not DurableRiskPublication or not callable(self.build_engine):
            raise TypeError("ACTUAL_EXECUTION_INPUTS_REQUIRED")
        return AsyncOmsRuntime(settings, store, self.financial)

    def bind(self, runtime: AsyncOmsRuntime) -> None:
        if type(runtime) is not AsyncOmsRuntime or runtime._financial is not self.financial:
            raise TypeError("ACTUAL_EXECUTION_RUNTIME_REQUIRED")
        built = self.build_engine(runtime.native_composition())
        engines = (built,) if type(built) is ExecEngine else built
        if (
            type(engines) is not tuple
            or not engines
            or any(type(engine) is not ExecEngine for engine in engines)
            or len({id(engine) for engine in engines}) != len(engines)
        ):
            raise TypeError("ACTUAL_FINITE_EXECUTION_ENGINES_REQUIRED")
        for engine in engines:
            runtime.bind_engine(engine)
        runtime.seal_engines()


@dataclass(frozen=True, slots=True)
class ExecutionFactory:
    """Native restored-input producer called only inside owned startup after Store opens.

    There is no production default: genuine Risk/intake/market/order-source
    composition must be supplied, and native owner checks still decide binding.
    """

    open_inputs: Callable[[Settings, ExecutionStoreRuntime], ExecutionInputs]

    def create(self, settings: Settings, store: ExecutionStoreRuntime) -> AsyncOmsRuntime:
        return AsyncOmsRuntime(
            settings, store, None, factory=lambda: self.open_inputs(settings, store)
        )

    def bind(self, runtime: AsyncOmsRuntime) -> None:
        inputs = runtime._factory_inputs
        if type(inputs) is not ExecutionInputs:
            raise RuntimeError("NATIVE_EXECUTION_INPUT_PRODUCER_UNAVAILABLE")
        inputs.bind(runtime)


# Original fixed producer references: no late class lookup may issue an empty
# recovery scan or select an arbitrary journal callback.
_SYSTEM_JOURNAL_KEYS = DbJournal.load_keys
_SYSTEM_JOURNAL_RECORD = DbJournal.record
_SYSTEM_JOURNAL_STATE = DbJournal.dispatch_state
_SYSTEM_JOURNAL_NEVER_SENT = DbJournal.never_sent
_SYSTEM_JOURNAL_METHODS = (
    ("load_keys", _SYSTEM_JOURNAL_KEYS),
    ("record", _SYSTEM_JOURNAL_RECORD),
    ("dispatch_state", _SYSTEM_JOURNAL_STATE),
    ("never_sent", _SYSTEM_JOURNAL_NEVER_SENT),
    *_SYSTEM_ORDER_JOURNAL_ORIGINAL_METHODS,
)
_SYSTEM_CHECK_METHODS = AsyncOmsRuntime._check_system_methods
_SYSTEM_PHYSICAL_REAPED_PROPERTY: property = AsyncOmsRuntime.__dict__["physical_reaped"]
_SYSTEM_PHYSICAL_REAPED_GETTER = _SYSTEM_PHYSICAL_REAPED_PROPERTY.fget
_SYSTEM_CHECK_PORTS = AsyncOmsRuntime._check_system_ports
_SYSTEM_CAPTURE = AsyncOmsRuntime._capture_system_call
_SYSTEM_RUN = AsyncOmsRuntime._run_system_call
_SYSTEM_PRIMITIVE = AsyncOmsRuntime._system_primitive
_SYSTEM_PORTS = AsyncOmsRuntime._ports
_SYSTEM_PRIMITIVES = (
    AsyncOmsRuntime.system_load_keys,
    AsyncOmsRuntime.system_record,
    AsyncOmsRuntime.system_dispatch_state,
    AsyncOmsRuntime.system_never_sent,
)
_SYSTEM_RUNTIME_METHODS = (
    ("_check_system_methods", _SYSTEM_CHECK_METHODS),
    ("_check_system_ports", _SYSTEM_CHECK_PORTS),
    ("_capture_system_call", _SYSTEM_CAPTURE),
    ("_run_system_call", _SYSTEM_RUN),
    ("_system_primitive", _SYSTEM_PRIMITIVE),
    ("system_load_keys", _SYSTEM_PRIMITIVES[0]),
    ("system_record", _SYSTEM_PRIMITIVES[1]),
    ("system_dispatch_state", _SYSTEM_PRIMITIVES[2]),
    ("system_never_sent", _SYSTEM_PRIMITIVES[3]),
    ("_enter", AsyncOmsRuntime._enter),
    ("enter_system", AsyncOmsRuntime.enter_system),
)
