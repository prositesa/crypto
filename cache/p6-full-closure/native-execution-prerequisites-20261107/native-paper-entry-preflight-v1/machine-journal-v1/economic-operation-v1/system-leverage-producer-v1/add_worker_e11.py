from pathlib import Path
import ast, subprocess
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings')
def edit(rel,fn):
 p=W/rel;t=p.read_text(encoding='utf-8');n=fn(t);assert n!=t,rel;ast.parse(n);p.write_text(n,encoding='utf-8',newline='\n')
def once(t,old,new):
 assert t.count(old)==1,(old[:100],t.count(old));return t.replace(old,new,1)
def risk(t):
 t=once(t,'from dataclasses import dataclass, replace','from contextvars import ContextVar, Token\nfrom dataclasses import dataclass, replace')
 t=once(t,'from threading import Lock, RLock, get_ident','from threading import Lock, RLock, current_thread, get_ident')
 t=once(t,'    system: object | None = None\n    system_owners: tuple[object, ...] = ()\n','    system: object | None = None\n    system_owners: tuple[object, ...] = ()\n    system_execution: tuple[object, ...] | None = None\n')
 marker='\n\nclass NativePaperWork:\n'
 addition='''

_SYSTEM_WORK: ContextVar[NativePaperWork | None] = ContextVar("native_paper_system_work", default=None)
_SYSTEM_CONTEXT_GET = ContextVar.get
_SYSTEM_CONTEXT_SET = ContextVar.set
_SYSTEM_CONTEXT_RESET = ContextVar.reset
_SYSTEM_CURRENT_THREAD = current_thread
_SYSTEM_CURRENT_THREAD_CODE = current_thread.__code__


def _system_execution_current(work: NativePaperWork) -> tuple[object, ...]:
    """Actual pending physical execution, never authority from copied Context alone."""
    _system_execution_originals()
    NativePaperWork._issued(work)
    captured = work._capture
    execution = captured.system_execution
    if captured.kind is not NativePaperWorkKind.SYSTEM or execution is None:
        raise InvalidCommit("PAPER_SYSTEM_ISSUED_EXECUTION_REQUIRED")
    runtime, job, future, pool, retained, writer_pool, writer_thread = execution
    storage = _system_actor_operation("_system_runtime_storage")(captured.system, runtime)
    job_state = object.__getattribute__(job, "__dict__")
    writer = captured.backend._writer
    if (
        storage.get("_job") is not job
        or storage.get("_writer") is not writer
        or job_state.get("_native") is not future
        or job_state.get("_pool") is not pool
        or future.done()
        or not future.running()
        or object.__getattribute__(writer, "__dict__").get("_executor") is not writer_pool
        or retained not in object.__getattribute__(pool, "__dict__").get("_threads", ())
        or writer_thread not in object.__getattribute__(writer_pool, "__dict__").get("_threads", ())
        or _SYSTEM_CURRENT_THREAD() not in (retained, writer_thread)
    ):
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PHYSICAL_EXECUTION_CHANGED")
    return execution


def _bind_system_execution(work: NativePaperWork, runtime: object) -> None:
    _system_execution_originals()
    NativePaperWork._issued(work)
    work.check(caller=True)
    captured = work._capture
    if captured.kind is not NativePaperWorkKind.SYSTEM or captured.system_execution is not None:
        raise InvalidCommit("PAPER_SYSTEM_EXECUTION_BOUND_ONCE")
    storage = _system_actor_operation("_system_runtime_storage")(captured.system, runtime)
    metadata = _system_actor_operation("_system_runtime_metadata")(captured.system)
    operation = dict(metadata.runtime.slots).get("_capture_system_execution")
    if type(operation) is not FunctionType:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_CAPTURE_REQUIRED")
    execution = operation(runtime)
    if type(execution) is not tuple or len(execution) != 7 or storage.get("_job") is not execution[1]:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_REQUIRED")
    replacement = replace(captured, system_execution=execution)
    work._capture = replacement
    captured.registry[work] = replacement


def _enter_system_execution(work: NativePaperWork) -> Token[NativePaperWork | None]:
    _system_execution_current(work)
    if _SYSTEM_CONTEXT_GET(_SYSTEM_WORK) is not None:
        raise InvalidCommit("PAPER_SYSTEM_EXECUTION_NOT_REENTRANT")
    return _SYSTEM_CONTEXT_SET(_SYSTEM_WORK, work)


def _leave_system_execution(token: Token[NativePaperWork | None]) -> None:
    _system_execution_originals()
    _SYSTEM_CONTEXT_RESET(_SYSTEM_WORK, token)


def _require_system_execution(captured: object) -> NativePaperWork:
    _system_execution_originals()
    work = _SYSTEM_CONTEXT_GET(_SYSTEM_WORK)
    if type(work) is not NativePaperWork or work._capture.system is not captured:
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_WORK_EXECUTION")
    _system_execution_current(work)
    return work


def _make_system_execution_originals() -> Callable[[], None]:
    namespace = globals()
    context = _SYSTEM_WORK
    operations = tuple(
        (name, operation, operation.__code__, operation.__globals__)
        for name in (
            "_system_execution_current", "_bind_system_execution", "_enter_system_execution",
            "_leave_system_execution", "_require_system_execution",
        )
        for operation in (namespace[name],)
    )
    thread = _SYSTEM_CURRENT_THREAD
    code, original_globals = thread.__code__, thread.__globals__
    def check() -> None:
        if (
            namespace.get("_SYSTEM_WORK") is not context
            or type(context) is not ContextVar
            or namespace.get("_SYSTEM_CONTEXT_GET") is not ContextVar.get
            or namespace.get("_SYSTEM_CONTEXT_SET") is not ContextVar.set
            or namespace.get("_SYSTEM_CONTEXT_RESET") is not ContextVar.reset
            or namespace.get("_SYSTEM_CURRENT_THREAD") is not thread
            or thread.__code__ is not code or thread.__globals__ is not original_globals
            or any(namespace.get(name) is not fn or fn.__code__ is not expected or fn.__globals__ is not scope
                   for name, fn, expected, scope in operations)
        ):
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_OPERATIONS_REQUIRED")
    return check


_system_execution_originals = _make_system_execution_originals()
del _make_system_execution_originals
'''
 t=once(t,marker,addition+marker)
 return t
edit('src/trader/risk/native_paper.py',risk)
def runtime(t):
 t=once(t,'import weakref','import weakref\nfrom concurrent.futures import Future, ThreadPoolExecutor\nfrom threading import Event')
 t=once(t,'    _check_native_paper_journal,','    _bind_system_execution,\n    _check_native_paper_journal,\n    _enter_system_execution,\n    _leave_system_execution,')
 t=once(t,'from trader.risk.paper_prepared import _declare_native_paper_preparation_runtime','from trader.risk.paper_prepared import _declare_native_paper_preparation_runtime, _surface')
 old='        self._job.start(lambda: self._run(operation), deadline_ns=deadline)'
 new='''        if type(work) is NativePaperWork and work._kind is NativePaperWorkKind.SYSTEM:  # noqa: SLF001
            gate = Event()
            self._job.start(lambda: self._run_system(work, operation, gate), deadline_ns=deadline)
            try:
                _bind_system_execution(work, self)
            finally:
                gate.set()
        else:
            self._job.start(lambda: self._run(operation), deadline_ns=deadline)'''
 t=once(t,old,new)
 marker='    @staticmethod\n    def _run(operation: Callable[[], object]) -> _Outcome:'
 add='''    def _capture_system_execution(self) -> tuple[object, ...]:
        self._current()
        for surface in _SYSTEM_WORKER_SURFACES:
            surface.check()
        job = self._job
        writer = self._writer
        if type(job) is not RetainedJob or writer is None:
            raise RuntimeError("PAPER_SYSTEM_ORIGINAL_JOB_AND_WRITER_REQUIRED")
        state = object.__getattribute__(job, "__dict__")
        pool, future = state.get("_pool"), state.get("_native")
        writer_pool = object.__getattribute__(writer, "__dict__").get("_executor")
        if type(pool) is not ThreadPoolExecutor or type(writer_pool) is not ThreadPoolExecutor or type(future) is not Future:
            raise RuntimeError("PAPER_SYSTEM_ORIGINAL_POOL_AND_FUTURE_REQUIRED")
        retained = tuple(object.__getattribute__(pool, "__dict__")["_threads"])
        writer_threads = tuple(object.__getattribute__(writer_pool, "__dict__")["_threads"])
        if len(retained) != 1 or len(writer_threads) != 1 or future.done() or not future.running():
            raise RuntimeError("PAPER_SYSTEM_PENDING_SINGLE_WORKER_REQUIRED")
        return self, job, future, pool, retained[0], writer_pool, writer_threads[0]

    @staticmethod
    def _run_system(work: NativePaperWork, operation: Callable[[], object], gate: Event) -> _Outcome:
        gate.wait()
        try:
            token = _enter_system_execution(work)
            try:
                return NativePaperRuntime._run(operation)
            finally:
                _leave_system_execution(token)
        except BaseException as failure:  # noqa: BLE001 -- Original physical error transported to its actual observer.
            return _Outcome(error=failure)

'''
 t=once(t,marker,add+marker)
 t=once(t,'_NATIVE_FLAT_RUNTIME_ABSENT = object()','_SYSTEM_WORKER_SURFACES = tuple(_surface(kind) for kind in (RetainedJob, Future, ThreadPoolExecutor, Event))\n\n\n_NATIVE_FLAT_RUNTIME_ABSENT = object()')
 return t
edit('src/trader/sys/service/paper_runtime.py',runtime)
def plans(t):
 marker='\n\ndef _setting_parent_operations_current() -> None:'
 add='''

def _setting_parent_metadata(plans: NativePaperPlans, owner: object, inputs: NativePaperSettingInputs) -> _Owners:
    """Recheck original captured ownership on a genuine worker; no loop API."""
    _PLAN_SURFACE.check()
    _SETTING_INPUT_SURFACE.check()
    if type(plans) is not NativePaperPlans or _OWNERS.get(plans) is not owner or type(owner) is not _Owners:
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PARENT_OWNER_REQUIRED")
    _original(plans, _PLAN_SURFACE)
    for value, surface in ((owner.runtime, _RUNTIME), (owner.repository, _REPOSITORY),
                           (owner.market, _MARKET), (owner.hub, _HUB),
                           (owner.intake, _INTAKE), (owner.venue, _VENUE)):
        _original(value, surface)
    _SETTINGS.check()
    _CLOCK.check()
    _check_risk(owner.risk)
    _runtime_storage(_RUNTIME_METADATA, owner.runtime)
    _NATIVE_FLAT_PORTS_CANONICAL(_NATIVE_FLAT_SOURCE_PORTS)
    source = tuple.__getitem__(_NATIVE_FLAT_SOURCE_PORTS, 1)(owner.financial)
    active = _active(owner)
    held = inputs.held
    if (
        type(inputs) is not NativePaperSettingInputs
        or held.answer is None or held.answer.approval is None
        or _held(owner, held.answer.approval) is not held
        or active is None or active[1] != inputs.configuration
        or source is not owner.source or source.closed[0]
        or len(source.bound) != 1 or source.bound[0] is not owner.binding
        or owner.binding.runtime() is not owner.runtime
        or owner.binding.financial is not owner.runtime._paper.financial
        or owner.binding.configuration is not owner.runtime._configuration_load
        or owner.runtime._open_source is not owner.financial
        or owner.runtime._open_policy is not source.policy
        or encode_financial(source.policy) != source.policy_bytes
        or owner.runtime._settings is not owner.settings
        or owner.settings is not source.settings
        or owner.settings.values is not owner.values or owner.settings.versions is not owner.versions
        or _RUNTIME_REPOSITORY(owner.runtime) is not owner.repository
        or _RUNTIME_STORE(owner.runtime) is not source.store
        or owner.runtime._clock is not source.clock
        or owner.runtime._store is not source.store
        or owner.venue.store is not owner.runtime._paper
        or owner.venue.financial_store is not owner.runtime._paper
        or owner.intake._risk_gate is not owner.risk
        or owner.risk._repository is not owner.repository
        or owner.risk._source is not owner.risk_source
    ):
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_CAPTURED_PARENT_METADATA_CHANGED")
    return owner
'''
 t=once(t,marker,add+marker)
 t=once(t,'        "_PLAN_OWNED",','        "_setting_parent_metadata",\n        "_PLAN_OWNED",')
 return t
edit('src/trader/sys/service/paper_plans.py',plans)
def records(t):
 t=once(t,'    _check_native_paper_journal,','    _check_native_paper_journal,') if '    _check_native_paper_journal,' in t else t
 marker='\n\ndef _system_recovery_task('
 add='''

def _system_runtime_metadata(captured: _NativePaperSystemInput) -> _RuntimeMetadata:
    actor = captured.actor()
    if type(actor) is not NativePaperOrderRecords:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_ACTOR_REQUIRED")
    owner = _cleanup_owned(actor)
    owner.metadata.check()
    return owner.metadata


def _system_runtime_storage(captured: _NativePaperSystemInput, runtime: object) -> dict[str, object]:
    actor = captured.actor()
    if type(actor) is not NativePaperOrderRecords:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_ACTOR_REQUIRED")
    owner = _cleanup_owned(actor)
    if owner.runtime is not runtime or owner.repository is not captured.repository:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_EXECUTION_RUNTIME_REQUIRED")
    return _runtime_storage(owner.metadata, owner.runtime)
'''
 t=once(t,marker,add+marker)
 t=once(t,'    cleanup: bool = False,\n) -> _SystemStage:','    cleanup: bool = False,\n    metadata_owner: object | None = None,\n) -> _SystemStage:')
 old='''    _setting_plan_methods(owner)
    from trader.sys.service.paper_plans import _held  # noqa: PLC0415 -- Actual latest native intake, not a copied pre-entry receipt.

    planned = _PLAN_OWNED(cast("NativePaperPlans", owner.state.plans))'''
 new='''    from trader.sys.service.paper_plans import (  # noqa: PLC0415 -- Original defining parent completion is authenticated BEFORE its helper.
        _NATIVE_PAPER_SETTING_PARENT_COMPLETION,
        _held,
        _require_native_paper_setting_parent,
        _setting_parent_metadata,
    )

    _require_native_paper_setting_parent(_NATIVE_PAPER_SETTING_PARENT_COMPLETION)()
    if metadata_owner is None:
        _setting_plan_methods(owner)
        planned = _PLAN_OWNED(cast("NativePaperPlans", owner.state.plans))
    else:
        planned = _setting_parent_metadata(cast("NativePaperPlans", owner.state.plans), metadata_owner, stage.inputs)'''
 t=once(t,old,new)
 old='    stage.captures[capture] = tuple(getattr(capture, name) for name in _SYSTEM_CAPTURE_FIELDS)'
 new='''    stage.captures[capture] = (
        *tuple(getattr(capture, name) for name in _SYSTEM_CAPTURE_FIELDS),
        _PLAN_OWNED(cast("NativePaperPlans", owner.state.plans)),
    )'''
 t=once(t,old,new)
 old='''    owner = _cleanup_owned(actor) if current else _retiring_owned(actor)
    recovery = owner.state.recovery_captures.get(captured)'''
 new='''    if current and not caller:
        from trader.risk.native_paper import _require_system_execution  # noqa: PLC0415 -- Actual work context is not an actor/metadata substitute.

        _require_system_execution(captured)
    owner = _cleanup_owned(actor) if current else _retiring_owned(actor)
    recovery = owner.state.recovery_captures.get(captured)'''
 t=once(t,old,new)
 t=once(t,'for name, expected in zip(_SYSTEM_CAPTURE_FIELDS, witness, strict=True)','for name, expected in zip(_SYSTEM_CAPTURE_FIELDS, witness[:-1], strict=True)')
 t=once(t,'        _system_stage(actor, owner, task, cleanup=captured.phase is NativePaperSystemPhase.O2)','''        _system_stage(
            actor, owner, task, cleanup=captured.phase is NativePaperSystemPhase.O2,
            metadata_owner=None if caller else witness[-1],
        )''')
 t=once(t,'source, method = _setting_source_method(_cleanup_owned(actor), "setting_outcome_details")','source, method = _setting_source_method(_cleanup_owned(actor), "setting_outcome_metadata")')
 return t
edit('src/trader/sys/service/paper_order_records.py',records)
# The issuer authenticates these two new owner/Runtime metadata readers before
# it permits the Work execution helper to obtain any original instance fields.
p=W/'src/trader/risk/native_paper.py';t=p.read_text(encoding='utf-8');t=once(t,'        "_system_recovery_task",','        "_system_runtime_metadata",\n        "_system_runtime_storage",\n        "_system_recovery_task",');p.write_text(t,encoding='utf-8',newline='\n')
def source(t):
 old='''    def setting_outcome_details(self, candidate: object) -> tuple[DispatchRecord, str]:
        _economic_originals()'''
 new='''    def setting_outcome_details(self, candidate: object) -> tuple[DispatchRecord, str]:
        _origin, binding = _economic_bound(self)
        if binding.economic is None:
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_UNISSUED_OUTCOME")
        _setting_read_current(self, binding.economic.venue)
        return self.setting_outcome_metadata(candidate)

    def setting_outcome_metadata(self, candidate: object) -> tuple[DispatchRecord, str]:
        _economic_originals()'''
 t=once(t,old,new)
 old='        context = _setting_read_current(self, economic.venue)\n        pending = economic.setting_results.get(id(operation.setting))'
 new='''        task = operation.caller
        context = economic.setting_reads.get(task)
        _SETTING_READ_SURFACE.check()
        if (
            type(context) is not _SettingRead or context.binding is not economic
            or context.source() is not self or context.task() is not task
            or operation.binding is not economic or operation.actor is not economic.records
        ):
            raise NativePaperFinancialUnavailableError("PAPER_SETTING_READ_UNISSUED_CONTEXT")
        pending = economic.setting_results.get(id(operation.setting))'''
 t=once(t,old,new)
 return t
edit('src/trader/sys/service/paper_financial_source.py',source)
print('worker source authored; not checked/native/ready')
