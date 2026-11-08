"""Native PRIMARY machine DATA owned by the actual service composition.

No market/cursor/position fact, sender, readiness, approval or clock estimate is
invented. The missing production input factory and SYSTEM/ALGO producers remain
separate prerequisites. Actual calls run in the existing owned A worker.
"""

# ruff: noqa: SLF001 -- Validate the exact native composition, never replacement DTO proofs.
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from threading import get_ident
from typing import TYPE_CHECKING, Final, cast

from trader.adapters.base.gate_face import GateFaceCore, NativeGateData
from trader.adapters.base.sbox_client import SignedVenueClient
from trader.adapters.binance.trade_face import BinanceTradeFace
from trader.adapters.bybit.trade_face import BybitTradeFace
from trader.adapters.okx.trade_face import OkxTradeFace
from trader.config.keys import REGISTERED_KEYS
from trader.config.settings import Settings
from trader.execution.engine import AdmittedEntry, ExecEngine
from trader.risk.durable_repository import native_method_matches
from trader.store.repos.order_machine import OrderMachineRepository, _retire_machine
from trader.store.runtime import ExecutionStoreRuntime
from trader.store.writer_thread import WriterThread
from trader.sys.power.boot import read_boot_id
from trader.sys.service.entry_admission import NativeAdmittedEntry, NativeEntryAdmission
from trader.sys.service.production_ports import StoreDispatchContexts
from trader.sys.service.retained_job import RetainedJob
from trader.sys.service.risk_wiring import DurableRiskPublication
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import OrderRecord, OrderState
from trader_domain.venue_models import VenueScope

if TYPE_CHECKING:
    from trader.sys.service.oms_runtime import AsyncOmsRuntime, OmsRuntime
    from trader_domain.risk_codes import RiskCode
    from trader_domain.venue_ports import VenueWrites

_FACE_METHODS: Final = (
    (BybitTradeFace, BybitTradeFace.submit_order),
    (OkxTradeFace, OkxTradeFace.submit_order),
    (BinanceTradeFace, BinanceTradeFace.submit_order),
)
_CORE_RUN: Final = GateFaceCore.run
_CORE_PREPARE: Final = GateFaceCore._prepare
_CORE_WRITE: Final = GateFaceCore._write_gate
_BINANCE_RUN: Final = BinanceTradeFace._run
_BINANCE_PREPARE: Final = BinanceTradeFace._prepare
_BINANCE_WRITE: Final = BinanceTradeFace._write_gate
_READ_RUN: Final = RetainedJob._run
_READ_START: Final = RetainedJob.start
_CONTEXT_METHODS: Final = tuple(
    (name, getattr(StoreDispatchContexts, name))
    for name in ("context", "_reading", "_bound", "_journaled")
)


@dataclass(frozen=True, slots=True)
class _RecordsActor:
    engine: ExecEngine
    writes: VenueWrites
    face: GateFaceCore | BinanceTradeFace
    contexts: StoreDispatchContexts
    data: NativeGateData
    plans: object
    scope: VenueScope


class NativeOrderRecords:
    """One service-bound actual PRIMARY snapshot reader and TX1 DATA producer."""

    def __init__(  # noqa: C901, PLR0912, PLR0915 -- Keep the original native owner graph and off-loop metadata guards together.
        self,
        settings: Settings,
        store: ExecutionStoreRuntime,
        financial: DurableRiskPublication,
        writes: VenueWrites,
        *,
        boot_id: str,
    ) -> None:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise ValueError("ORDER_RECORDS_NATIVE_STARTUP_WORKER_REQUIRED")
        if (
            type(settings) is not Settings
            or type(store) is not ExecutionStoreRuntime
            or type(financial) is not DurableRiskPublication
        ):
            raise ValueError("ORDER_RECORDS_ACTUAL_NATIVE_INPUTS_REQUIRED")
        # This constructor belongs to the retained off-loop startup worker,
        # never the loaned Writer callback: the public metadata accessor takes
        # the original runtime lock even though it performs no Writer wait.
        financial_owner = financial._store.owner
        if type(financial_owner) is not WriterThread or get_ident() == financial_owner._owner:
            raise ValueError("ORDER_RECORDS_NATIVE_STARTUP_WORKER_REQUIRED")
        intents = store.intents
        owner = intents.owner
        if (
            owner is not financial_owner
            or type(owner) is not WriterThread
            or owner.closed
            or owner.clock is not store.clock
            or owner.schema.database_name != "core.db"
            or not native_method_matches(owner.call, owner, WriterThread.call)
            or financial.repository._store._writer is not owner
            or financial.repository._store._source is not financial._store
        ):
            raise ValueError("ORDER_RECORDS_ACTUAL_NATIVE_INPUTS_REQUIRED")
        observed_boot = read_boot_id()
        if type(boot_id) is not str or boot_id != observed_boot:
            raise ValueError("ORDER_RECORDS_NATIVE_KERNEL_BOOT_REQUIRED")
        self._kernel_boot = observed_boot
        keys = tuple(key for key in REGISTERED_KEYS if key.name == "exec.settle_window_ms")
        if len(keys) != 1:
            raise ValueError("ORDER_RECORDS_REGISTERED_SETTLE_WINDOW_REQUIRED")
        value = settings.get(keys[0])
        if type(value) is not int or value < 0:
            raise ValueError("ORDER_RECORDS_REGISTERED_SETTLE_WINDOW_REQUIRED")
        core: GateFaceCore | BinanceTradeFace
        if type(writes) in (BybitTradeFace, OkxTradeFace):
            core = cast("BybitTradeFace | OkxTradeFace", writes)._core
        elif type(writes) is BinanceTradeFace:
            core = writes
        else:
            raise ValueError("ORDER_RECORDS_NATIVE_FACE_PRODUCER_REQUIRED")
        if type(core) not in (GateFaceCore, BinanceTradeFace) or core._clock is not store.clock:
            raise ValueError("ORDER_RECORDS_SAME_NATIVE_FACE_CLOCK_REQUIRED")
        self._settings, self._settle_key, self._settle_ms = settings, keys[0], value
        self._store, self._financial, self._writes, self._face = store, financial, writes, core
        self._writer, self._clock = owner, store.clock
        contexts = core._contexts
        if (
            type(contexts) is not StoreDispatchContexts
            or contexts._owner is not self._writer
            or contexts._clock is not self._clock
            or contexts._boot_id != observed_boot
            or contexts._timeout_ms != store.journal_timeout_ms
        ):
            raise ValueError("ORDER_RECORDS_NATIVE_CONTEXT_OWNER_REQUIRED")
        self._contexts = contexts
        self._machine = OrderMachineRepository(
            self._writer,
            boot_id=boot_id,
            timeout_ms=store.journal_timeout_ms,
            settle_window_ns=value * 1_000_000,
        )
        self._token = self._machine._bind_reader(self)
        gate = core._gate
        if type(gate) is not SignedVenueClient:
            raise ValueError("ORDER_RECORDS_NATIVE_SIGNED_CLIENT_REQUIRED")
        self._data = NativeGateData(gate, self._clock)
        channel, producer_token = self._machine._gate_channel(self._token)
        self._data.bind_signed_channel(channel, producer_token)
        core.bind_native_data(self._data)
        financial._store.bind_order_machine(self._machine)
        self._native: OmsRuntime | None = None
        self._runtime: AsyncOmsRuntime | None = None
        self._reader_pool: ThreadPoolExecutor | None = None
        self._engine: ExecEngine | None = None
        self._plans: object | None = None
        self._actors: dict[ExecEngine, _RecordsActor] = {}
        self._recovery_task: asyncio.Task[object] | None = None
        self._pending_read_context: object | None = None
        self._check_face()

    def _check_face(self, actor: _RecordsActor | None = None) -> None:
        writes = self._writes if actor is None else actor.writes
        face = self._face if actor is None else actor.face
        contexts = self._contexts if actor is None else actor.contexts
        data = self._data if actor is None else actor.data
        methods = tuple(method for cls, method in _FACE_METHODS if type(writes) is cls)
        if len(methods) != 1 or not native_method_matches(writes.submit_order, writes, methods[0]):
            raise ValueError("ORDER_RECORDS_ORIGINAL_FACE_REQUIRED")
        if isinstance(writes, BybitTradeFace | OkxTradeFace) and writes._core is not face:
            raise ValueError("ORDER_RECORDS_NATIVE_FACE_CHANGED")
        originals = (
            ((_CORE_RUN, "run"), (_CORE_PREPARE, "_prepare"), (_CORE_WRITE, "_write_gate"))
            if type(face) is GateFaceCore
            else (
                (_BINANCE_RUN, "_run"),
                (_BINANCE_PREPARE, "_prepare"),
                (_BINANCE_WRITE, "_write_gate"),
            )
        )
        if (
            face._clock is not self._clock
            or face._contexts is not contexts
            or contexts._owner is not self._writer
            or contexts._clock is not self._clock
            or contexts._boot_id != self._kernel_boot
            or contexts._timeout_ms != self._store.journal_timeout_ms
            or face._native_data is not data
            or face._original_data is not data
            or data._face is not face
            or data._gate is not face._gate
            or data._signed_slot is not self._machine._gate_slot
            or data._signed_token is not self._machine._gate_token
        ):
            raise ValueError("ORDER_RECORDS_NATIVE_FACE_CHANGED")
        data._check()
        for name, original in _CONTEXT_METHODS:
            if not native_method_matches(getattr(contexts, name), contexts, original):
                raise ValueError("ORDER_RECORDS_ORIGINAL_CONTEXT_REQUIRED")
        for original, name in originals:
            if not native_method_matches(getattr(face, name), face, original):
                raise ValueError("ORDER_RECORDS_ORIGINAL_FACE_REQUIRED")

    def _check(self) -> None:
        self._check_face()
        if (
            type(self) is not NativeOrderRecords
            or self._machine._reader is not self
            or self._machine._reader_token is not self._token
            or self._machine.owner is not self._writer
            or self._machine.boot_id != self._kernel_boot
            or self._store._core is not self._writer
            or self._store.clock is not self._clock
            or self._store._closed
            or self._financial._store._machine is not self._machine
            or self._financial._store._original_machine is not self._machine
            or type(self._settings.get(self._settle_key)) is not int
            or self._settings.get(self._settle_key) != self._settle_ms
        ):
            raise ValueError("ORDER_RECORDS_NATIVE_BINDING_CHANGED")
        native, engine, runtime = self._native, self._engine, self._runtime
        if native is None or engine is None or runtime is None:
            raise ValueError("ORDER_RECORDS_NATIVE_RUNTIME_NOT_BOUND")
        if (
            engine._orders is not self
            or engine._plans is not self._plans
            or engine._settlement is not runtime
            or engine not in runtime._engine_actors
            or runtime._orders is not self
            or runtime._reads._pool is not self._reader_pool
            or engine._machine_port is not self
            or engine._writes is not self._writes
            or engine._clock is not self._clock
            or engine._boot_id != self._machine.boot_id
            or native._writer is not self._writer
            or native._oms._machine is not self._machine
            or engine._journal is not native._journal
            or type(engine._admission) is not NativeEntryAdmission
            or engine._admission._repository is not self._financial.repository
        ):
            raise ValueError("ORDER_RECORDS_NATIVE_BINDING_CHANGED")
        for actor in self._actors.values():
            self._check_face(actor)
            bound = actor.engine
            if (
                bound._orders is not self
                or bound._plans is not actor.plans
                or bound._writes is not actor.writes
                or bound._clock is not self._clock
                or bound._boot_id != self._kernel_boot
                or bound._journal is not native._journal
                or bound._oms is not native._oms
                or bound._outcomes is not native._publication
                or bound._settlement is not runtime
                or bound._machine_port is not self
                or actor.face._scope != actor.scope
                or bound not in runtime._engine_actors
            ):
                raise ValueError("ORDER_RECORDS_REGISTERED_NATIVE_ACTOR_CHANGED")

    def bind_runtime(
        self, native: OmsRuntime, engine: ExecEngine, runtime: AsyncOmsRuntime
    ) -> None:
        from trader.sys.service.oms_runtime import AsyncOmsRuntime, OmsRuntime  # noqa: PLC0415 -- Fixed actual native owner, avoid module cycle.

        if (
            type(native) is not OmsRuntime
            or type(runtime) is not AsyncOmsRuntime
            or runtime._native is not native
            or runtime._store is not self._store
            or runtime._clock is not self._clock
            or runtime._engine is not None
            or runtime._orders is not None
            or type(runtime._reads) is not RetainedJob
            or type(runtime._reads._pool) is not ThreadPoolExecutor
            or type(engine) is not ExecEngine
            or self._native is not None
            or self._engine is not None
            or native._store is not self._store
            or native._financial is not self._financial
            or engine._orders is not self
            or engine._writes is not self._writes
            or engine._clock is not self._clock
            or engine._boot_id != self._machine.boot_id
            or type(engine._admission) is not NativeEntryAdmission
            or engine._admission._repository is not self._financial.repository
        ):
            raise ValueError("ORDER_RECORDS_ACTUAL_ENGINE_REQUIRED")
        bounds = engine._bounds
        if self._contexts._bounds != bounds:
            raise ValueError("ORDER_RECORDS_ORIGINAL_ACCEPTANCE_BOUNDS_REQUIRED")
        self._machine.bind_bounds(
            bounds.clock_uncertainty_ns, bounds.acceptance_margin_ns, bounds.gate_timeout_ns
        )
        native._oms.bind_order_machine(self._machine)
        self._native, self._engine, self._runtime = native, engine, runtime
        self._plans = engine._plans
        self._reader_pool = runtime._reads._pool
        self._actors[engine] = _RecordsActor(
            engine,
            self._writes,
            self._face,
            self._contexts,
            self._data,
            engine._plans,
            self._face._scope,
        )
        engine.bind_order_machine(self)

    def register_runtime_actor(
        self, native: OmsRuntime, engine: ExecEngine, runtime: AsyncOmsRuntime
    ) -> None:
        """Bind another concrete scope to the same canonical machine/token lifetime."""
        self._check()
        if (
            native is not self._native
            or runtime is not self._runtime
            or engine in self._actors
            or type(engine) is not ExecEngine
            or engine._orders is not self
            or engine._clock is not self._clock
            or engine._journal is not native._journal
            or engine._oms is not native._oms
            or engine._outcomes is not native._publication
            or engine._boot_id != self._kernel_boot
            or type(engine._admission) is not NativeEntryAdmission
            or engine._admission._repository is not self._financial.repository
            or runtime._users
            or runtime._registration_closed
        ):
            raise ValueError("ORDER_RECORDS_SAME_NATIVE_ACTOR_ROOT_REQUIRED")
        writes = engine._writes
        face: GateFaceCore | BinanceTradeFace
        if type(writes) in (BybitTradeFace, OkxTradeFace):
            face = cast("BybitTradeFace | OkxTradeFace", writes)._core
        elif type(writes) is BinanceTradeFace:
            face = writes
        else:
            raise ValueError("ORDER_RECORDS_NATIVE_FACE_PRODUCER_REQUIRED")
        scope, contexts = face._scope, face._contexts
        if (
            type(scope) is not VenueScope
            or any(actor.scope == scope for actor in self._actors.values())
            or type(contexts) is not StoreDispatchContexts
            or contexts._owner is not self._writer
            or contexts._clock is not self._clock
            or contexts._boot_id != self._kernel_boot
            or contexts._bounds != engine._bounds
            or self._engine is None
            or engine._bounds != self._engine._bounds
            or contexts._timeout_ms != self._store.journal_timeout_ms
            or type(face._gate) is not SignedVenueClient
        ):
            raise ValueError("ORDER_RECORDS_UNIQUE_NATIVE_ACTOR_SCOPE_REQUIRED")
        data = NativeGateData(face._gate, self._clock)
        channel, token = self._machine._gate_channel(self._token)
        data.bind_signed_channel(channel, token)
        face.bind_native_data(data)
        actor = _RecordsActor(engine, writes, face, contexts, data, engine._plans, scope)
        self._check_face(actor)
        self._actors[engine] = actor
        engine.bind_order_machine(self)

    def check_engine(self, engine: ExecEngine) -> None:
        """Check a captured actual actor, never admit one by value or name."""
        self._check()
        actor = self._actors.get(engine)
        if actor is None:
            raise ValueError("ORDER_RECORDS_REGISTERED_NATIVE_ACTOR_REQUIRED")
        self._check_face(actor)
        if (
            engine._orders is not self
            or engine._plans is not actor.plans
            or engine._writes is not actor.writes
            or engine._settlement is not self._runtime
            or actor.scope != actor.face._scope
        ):
            raise ValueError("ORDER_RECORDS_REGISTERED_NATIVE_ACTOR_CHANGED")

    def _task_actor(self) -> _RecordsActor:
        runtime = self._runtime
        if runtime is None:
            raise ValueError("ORDER_RECORDS_NATIVE_RUNTIME_NOT_BOUND")
        engine = runtime.task_engine()
        self.check_engine(engine)
        return self._actors[engine]

    def check_system_actor(self, engine: ExecEngine, task: asyncio.Task[object]) -> VenueScope:
        """Authenticate the real current SYSTEM user; no singleton recovery fallback."""
        from trader.sys.service.oms_runtime import AsyncOmsRuntime  # noqa: PLC0415 -- Exact actual native owner after initialization.

        for name, original in _SYSTEM_RECORDS_METHODS:
            if not native_method_matches(getattr(self, name), self, original):
                raise ValueError("ORDER_RECORDS_ORIGINAL_SYSTEM_GUARD_CHANGED")
        self.check_engine(engine)
        runtime = self._runtime
        native = None if runtime is None else runtime._native
        if (
            type(runtime) is not AsyncOmsRuntime
            or native is None
            or task is not asyncio.current_task()
            or task not in runtime._users
            or runtime._users[task][2] is not engine
            or not runtime._registration_closed
            or engine._submitted
            or engine._system_recovery is not runtime
            or engine._system is not native._journal
        ):
            raise ValueError("ORDER_RECORDS_ACTUAL_SYSTEM_ACTOR_REQUIRED")
        return self._actors[engine].scope

    def _check_system_worker(self, call: object) -> None:
        from trader.sys.service.oms_runtime import _NativeSystemCall  # noqa: PLC0415 -- Closed call issued before this actual retained pool can run.

        runtime, pool = self._runtime, self._reader_pool
        if runtime is None or pool is None or type(call) is not _NativeSystemCall:
            raise ValueError("ORDER_RECORDS_ACTUAL_SYSTEM_WORKER_REQUIRED")
        for name, original in _SYSTEM_RECORDS_METHODS:
            if not native_method_matches(getattr(self, name), self, original):
                raise ValueError("ORDER_RECORDS_ORIGINAL_SYSTEM_GUARD_CHANGED")
        self.check_engine(call.engine)
        job = runtime._reads
        if (
            type(job) is not RetainedJob
            or job._pool is not pool
            or type(pool) is not ThreadPoolExecutor
            or runtime._system_call is not call
            or call.owner is not runtime
            or call.records is not self
            or call.writer is not self._writer
            or call.clock is not self._clock
            or call.scope != self._actors[call.engine].scope
            or call.thread_id != get_ident()
            or get_ident() == runtime._loop_thread
            or not native_method_matches(job._run, job, _READ_RUN)
            or not native_method_matches(job.start, job, _READ_START)
        ):
            raise ValueError("ORDER_RECORDS_ACTUAL_SYSTEM_WORKER_REQUIRED")

    def begin_recovery(self, engine: ExecEngine) -> None:
        from trader.sys.service.oms_runtime import AsyncOmsRuntime  # noqa: PLC0415 -- Actual registered Engine task, not a caller proof.

        self._check()
        task = asyncio.current_task()
        runtime = engine._settlement
        if (
            engine not in self._actors
            or engine._submitted
            or type(runtime) is not AsyncOmsRuntime
            or engine not in runtime._engine_actors
            or runtime._orders is not self
            or task is None
            or task not in runtime._users
            or runtime._users[task][2] is not engine
            or self._recovery_task is not None
        ):
            raise ValueError("ORDER_RECORDS_EXCLUSIVE_STARTUP_REQUIRED")
        self._machine._begin_recovery(self._token)
        self._recovery_task = task

    def owns_recovery(self, engine: ExecEngine, record: DispatchRecord) -> bool:
        """Restrict restart effects to this actual native face's complete scope."""
        self._check()
        runtime = self._runtime
        task = asyncio.current_task()
        if (
            engine not in self._actors
            or runtime is None
            or task is None
            or task not in runtime._users
            or runtime._users[task][2] is not engine
            or engine._submitted
            or type(record) is not DispatchRecord
        ):
            raise ValueError("ORDER_RECORDS_ACTUAL_RECOVERY_ACTOR_REQUIRED")
        self.check_engine(engine)
        return record.scope == self._actors[engine].scope

    def end_recovery(self, engine: ExecEngine) -> None:
        from trader.sys.service.oms_runtime import AsyncOmsRuntime  # noqa: PLC0415 -- Retain the actual callback lifetime.

        runtime = engine._settlement
        if (
            engine not in self._actors
            or type(runtime) is not AsyncOmsRuntime
            or asyncio.current_task() is not self._recovery_task
        ):
            raise ValueError("ORDER_RECORDS_STARTUP_LIFETIME_CHANGED")
        settlement = runtime._settlement
        if (
            runtime._active is not None
            or runtime._reads.uncollected
            or runtime._acks.uncollected
            or (settlement is not None and settlement.uncollected)
        ):
            # A cancelled observer is not physical callback retirement. The
            # actual runtime stays HELD and keeps this scope through reap.
            return
        self._machine._end_recovery(self._token)
        self._recovery_task = None

    def _retire_recovery_after_reap(self, runtime: object) -> None:
        from trader.sys.service.oms_runtime import AsyncOmsRuntime  # noqa: PLC0415 -- Only actual pool receipts can retire an escaped scope.

        if (
            type(runtime) is not AsyncOmsRuntime
            or runtime._orders is not self
            or runtime is not self._runtime
            or runtime._engine is not self._engine
            or runtime._users
            or not runtime.physical_reaped
        ):
            raise ValueError("ORDER_RECORDS_NATIVE_REAP_REQUIRED")
        if self._recovery_task is not None:
            self._machine._end_recovery(self._token)
            self._recovery_task = None
        _retire_machine(self._writer, self._machine)

    def commit(self, admitted: AdmittedEntry, record: DispatchRecord) -> RiskCode | None:
        self._check()
        if self._pending_read_context is not None:
            raise ValueError("ORDER_RECORDS_READ_CONTEXT_STILL_OWNED")
        actor = self._task_actor()
        engine, runtime = actor.engine, self._runtime
        if (
            runtime is None
            or (runtime._closed and asyncio.current_task() not in runtime._users)
            or self._recovery_task is not None
            or type(record) is not DispatchRecord
            or type(admitted) is not NativeAdmittedEntry
            or admitted._owner is not engine._admission
            or record.key.purpose is not DispatchPurpose.PRIMARY
            or record.scope != actor.scope
            or record.client_id is None
            or record.quantity is None
        ):
            raise ValueError("ORDER_RECORDS_ACTUAL_PRIMARY_ADMISSION_REQUIRED")
        seed = OrderRecord(
            scope=record.scope,
            key=record.instrument,
            family=record.family,
            client_id=record.client_id,
            quantity=record.quantity,
            settle_window_ns=self._settle_ms * 1_000_000,
            fills_cursor=None,
            pre_dispatch_position=None,
            state=OrderState.CREATED,
        )
        from trader.sys.service.runtime_inputs import NativeMarketPlans, _NativeDispatchReads  # noqa: PLC0415 -- Exact actual native producer, never a callback-shaped DTO.

        plans = actor.plans
        if type(plans) is not NativeMarketPlans:
            # Original memory/simulation compositions carry no native plan claim.
            return admitted.commit_order(record, seed)
        for operation, original in (
            (plans.retain_dispatch, NativeMarketPlans.retain_dispatch),
            (plans.take_dispatch_origin, NativeMarketPlans.take_dispatch_origin),
            (plans.take_dispatch_read_context, NativeMarketPlans.take_dispatch_read_context),
        ):
            if not native_method_matches(operation, plans, original):
                raise ValueError("ORDER_RECORDS_ORIGINAL_PLAN_PRODUCER_REQUIRED")
        approval = admitted.approval
        if approval is None:
            raise ValueError("ORDER_RECORDS_PLAN_APPROVAL_REQUIRED")
        # Consume on the original Engine task, before the complete native TX1 worker.
        context = plans.take_dispatch_read_context(engine, approval, record)
        if (
            type(context) is not _NativeDispatchReads
            or context.owner is not plans
            or context.task is not asyncio.current_task()
        ):
            raise ValueError("ORDER_RECORDS_REGISTERED_READ_CONTEXT_REQUIRED")
        seed = replace(
            seed, fills_cursor=str(context.cursor), pre_dispatch_position=context.position
        )
        origin = plans.take_dispatch_origin(engine, approval, record)
        self._pending_read_context = context
        try:
            staged = self._machine._stage_plan_origin(
                self._token,
                admitted._prepared,
                record,
                seed,
                origin,
                retained_read_context=context,
            )
        except BaseException:
            self._pending_read_context = None
            raise
        try:
            result = admitted.commit_order(record, seed)
        except BaseException as primary:
            try:
                self._machine._retire_plan_origin(staged)
                self._pending_read_context = None
            except BaseException as cleanup:  # noqa: BLE001 -- Preserve primary failure and separate owned retirement uncertainty.
                raise BaseExceptionGroup(
                    "native plan completion and retirement failed", [primary, cleanup]
                ) from None
            raise
        self._machine._retire_plan_origin(staged)
        self._pending_read_context = None
        return result

    async def claim_sent_async(self, record: DispatchRecord, *, deadline_ns: int) -> bool:
        self._check()
        runtime = self._runtime
        if runtime is None or self._recovery_task is not None:
            raise ValueError("ORDER_RECORDS_ACTUAL_DISPATCH_OWNER_REQUIRED")
        return await runtime.claim_sent_async(record, deadline_ns=deadline_ns)

    def _check_read_worker(self, key: DispatchKey) -> None:
        from trader.sys.service.oms_runtime import _NativeRead  # noqa: PLC0415 -- Exact registered callback, published before the pool can run.

        runtime, pool = self._runtime, self._reader_pool
        if runtime is None or pool is None:
            raise ValueError("ORDER_RECORDS_ACTUAL_A_WORKER_REQUIRED")
        job, call = runtime._reads, runtime._read_call
        if (
            type(job) is not RetainedJob
            or job._pool is not pool
            or type(pool) is not ThreadPoolExecutor
            or type(call) is not _NativeRead
            or call.reader is not self
            or call.key != key
            or call.thread_id != get_ident()
            or get_ident() == runtime._loop_thread
            or not native_method_matches(job._run, job, _READ_RUN)
            or not native_method_matches(job.start, job, _READ_START)
        ):
            raise ValueError("ORDER_RECORDS_ACTUAL_A_WORKER_REQUIRED")

    def order(self, key: DispatchKey) -> OrderRecord:
        self._check()
        self._check_read_worker(key)
        if type(key) is not DispatchKey or key.purpose is not DispatchPurpose.PRIMARY:
            raise ValueError("ORDER_RECORDS_PRIMARY_ONLY")
        call = self._runtime._read_call if self._runtime is not None else None
        if call is None or call.engine is None:
            raise ValueError("ORDER_RECORDS_CAPTURED_READ_ACTOR_REQUIRED")
        self.check_engine(call.engine)
        if self._recovery_task is not None and call.engine._submitted:
            raise ValueError("ORDER_RECORDS_EXCLUSIVE_STARTUP_REQUIRED")
        actor = self._actors[call.engine]
        actor.data.take(key)  # Optional raw reply only; native writer owns the shared sign slot.
        order = self._machine._read_owned(self._token, key)
        if order.scope != actor.scope:
            raise ValueError("ORDER_RECORDS_PERSISTED_ACTOR_SCOPE_CHANGED")
        return order


_SYSTEM_RECORDS_ACTOR = NativeOrderRecords.check_system_actor
_SYSTEM_RECORDS_WORKER = NativeOrderRecords._check_system_worker
_SYSTEM_RECORDS_METHODS = (
    ("_check", NativeOrderRecords._check),
    ("_check_face", NativeOrderRecords._check_face),
    ("check_engine", NativeOrderRecords.check_engine),
    ("owns_recovery", NativeOrderRecords.owns_recovery),
    ("check_system_actor", _SYSTEM_RECORDS_ACTOR),
    ("_check_system_worker", _SYSTEM_RECORDS_WORKER),
)
