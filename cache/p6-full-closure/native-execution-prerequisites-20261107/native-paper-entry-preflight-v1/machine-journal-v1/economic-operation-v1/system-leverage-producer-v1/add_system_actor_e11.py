from pathlib import Path

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings')
p=W/'src/trader/sys/service/paper_order_records.py'
text=p.read_text(encoding='utf-8')
text=text.replace('    _JOURNAL_ISSUER_CHECK,\n','    NativePaperSystemPhase,\n    _JOURNAL_ISSUER_CHECK,\n    native_paper_system_input_type,\n',1)
text=text.replace('from trader_domain.exec_ids import DispatchKey\n','from trader_domain.exec_ids import DispatchKey, DispatchPurpose\n',1)
text=text.replace('from trader_domain.risk_intent import RiskBook\n','from trader_domain.risk_intent import RiskBook, TradeIntent\n',1)
text=text.replace('        _NativePaperJournalInput,\n','        _NativePaperJournalInput,\n        _NativePaperSystemInput,\n',1)
text=text.replace('    from trader.sys.service.paper_runtime import NativePaperRuntime\n','    from trader.sys.service.paper_runtime import NativePaperRuntime\n    from trader.sys.service.paper_plans import NativePaperSettingInputs\n',1)
anchor='    tasks: weakref.WeakKeyDictionary[asyncio.Task[object], _ActorTask] = field(\n        default_factory=weakref.WeakKeyDictionary\n    )'
assert text.count(anchor)==1
text=text.replace(anchor,anchor+'''
    settings: weakref.WeakKeyDictionary[asyncio.Task[object], _SystemStage] = field(
        default_factory=weakref.WeakKeyDictionary
    )''',1)
text=text.replace('    entries: tuple[tuple[DispatchKey, bytes], ...] = ()\n','    entries: tuple[tuple[DispatchKey, bytes], ...] = ()\n    system: bool = False\n',1)
anchor='\n\n@dataclass(frozen=True, slots=True)\nclass _ActorOwner:'
assert text.count(anchor)==1
text=text.replace(anchor,'''

@dataclass(slots=True)
class _SystemStage:
    actor: weakref.ReferenceType[NativePaperOrderRecords]
    engine: weakref.ReferenceType[ExecEngine]
    task: weakref.ReferenceType[asyncio.Task[object]]
    inputs: NativePaperSettingInputs
    deadline_ns: int
    captures: dict[_NativePaperSystemInput, tuple[object, ...]] = field(default_factory=dict)
    finished: weakref.WeakSet[_NativePaperSystemInput] = field(default_factory=weakref.WeakSet)
    outcome: object | None = None
    outcome_json: str | None = None
'''+anchor,1)
old='''    def enter_system(self, engine: ExecEngine) -> None:
        del engine
        _owned(self)
        raise InvalidCommit("PAPER_RECORDS_PRIMARY_ACTOR_NOT_SYSTEM_LEDGER")
'''
new='''    async def begin_settings(self, intent: TradeIntent, *, deadline_ns: int) -> NativePaperSettingInputs:
        """Read the actual latest P4/H5 on this Task; no supplied approval or target."""
        owner = _owned(self)
        engine = _engine(self, owner)
        task = asyncio.current_task()
        if task is None or task in owner.state.tasks or task in owner.state.settings:
            raise InvalidCommit("PAPER_SYSTEM_FRESH_SETTINGS_TASK_REQUIRED")
        methods = _setting_plan_methods(owner)
        inputs = await methods["setting_inputs"](owner.state.plans, intent, deadline_ns=deadline_ns)
        _owned(self)
        _setting_plan_methods(owner)
        if asyncio.current_task() is not task or _engine(self, owner) is not engine:
            raise InvalidCommit("PAPER_SYSTEM_SETTINGS_READER_CHANGED")
        _SYSTEM_STAGE_SURFACE.check()
        stage = _SystemStage(weakref.ref(self), weakref.ref(engine), weakref.ref(task), inputs, inputs.deadline_ns)
        owner.state.settings[task] = stage
        _system_stage(self, owner, task)
        return inputs

    def end_settings(self) -> None:
        owner = _retiring_owned(self)
        task = asyncio.current_task()
        if task is None:
            raise InvalidCommit("PAPER_SYSTEM_SETTINGS_TASK_REQUIRED")
        stage = owner.state.settings.get(task)
        if type(stage) is not _SystemStage or stage.captures or task in owner.state.tasks:
            raise InvalidCommit("PAPER_SYSTEM_SETTINGS_PHYSICAL_WORK_UNCONFIRMED")
        del owner.state.settings[task]

    def enter_system(self, engine: ExecEngine) -> None:
        owner = _owned(self)
        if _engine(self, owner) is not engine or engine._system is not self:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_ENGINE_LEDGER_REQUIRED")
        task = asyncio.current_task()
        if task is None:
            raise InvalidCommit("PAPER_SYSTEM_SETTINGS_TASK_REQUIRED")
        _system_stage(self, owner, task)
        _enter_task(owner, engine, recovery=False)
        owner.state.tasks[task] = replace(owner.state.tasks[task], system=True)

    def reserve(self, record: DispatchRecord) -> None:
        del record
        _owned(self)
        raise InvalidCommit("PAPER_SYSTEM_ASYNC_TX1_REQUIRED")

    async def reserve_async(self, record: DispatchRecord, *, deadline_ns: int) -> None:
        owner = _owned(self)
        engine = _engine(self, owner)
        task, lease = _task(self, owner, engine)
        if not lease.system or self.record(record.key) is not None:
            raise InvalidCommit("PAPER_SYSTEM_FRESH_NO_ORDER_TX1_REQUIRED")
        capture = _system_request(self, record, NativePaperSystemPhase.TX1, deadline_ns)
        async with owner.repository.admission(RiskBook.PAPER):
            if not await owner.repository.commit_system_async(capture):
                raise InvalidCommit("PAPER_SYSTEM_ACTUAL_TX1_FULL_REQUIRED")
            _owned(self)
            current_task, current_lease = _task(self, owner, engine)
            if current_task is not task or current_lease is not lease or self.record(record.key) != record or self.dispatch_state(record.key) != "CREATED" or self.order(record.key) is not None:
                raise InvalidCommit("PAPER_SYSTEM_TX1_MACHINE_REQUIRED")
            owner.state.tasks[task] = replace(lease, entries=(*lease.entries, (record.key, canonical_bytes(record.body()))))

    async def never_sent_async(self, key: DispatchKey) -> None:
        owner = _cleanup_owned(self)
        record = self.record(key)
        if record is None:
            raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_O2_RECORD_REQUIRED")
        if self.dispatch_state(key) == "NOT_SENT":
            return
        capture = _system_request(self, record, NativePaperSystemPhase.O2, None)
        async with owner.repository.admission(RiskBook.PAPER):
            if not await owner.repository.commit_system_async(capture) or self.dispatch_state(key) != "NOT_SENT":
                raise InvalidCommit("PAPER_SYSTEM_ACTUAL_O2_FULL_REQUIRED")
'''
assert text.count(old)==1
text=text.replace(old,new,1)
anchor='''        state = self.dispatch_state(record.key)
        if state in ("SENT", "NOT_SENT"):'''
assert text.count(anchor)==1
text=text.replace(anchor,'''        _current_task, lease = _task(self, owner, engine)
        if lease.system:
            state = self.dispatch_state(record.key)
            if state in ("SENT", "NOT_SENT", "OUTCOME"):
                return False
            capture = _system_request(self, record, NativePaperSystemPhase.TX2, deadline_ns)
            async with owner.repository.admission(RiskBook.PAPER):
                return await owner.repository.commit_system_async(capture)
'''+anchor,1)
# Definitions must exist before the closed actual issuer's module-completion call.
anchor='\n\n_NATIVE_PAPER_JOURNAL_ISSUER = _complete_native_paper_journal_issuer()'
assert text.count(anchor)==1
addition='''

def _setting_plan_methods(owner: _ActorOwner) -> dict[str, object]:
    from trader.sys.service.paper_plans import _NATIVE_PAPER_ENTRY_STAGE_METADATA  # noqa: PLC0415 -- Original defining module is complete before an actor starts a setting.

    metadata = _NATIVE_PAPER_ENTRY_STAGE_METADATA
    if metadata is None:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PLAN_DECLARATION_REQUIRED")
    metadata.check()
    planned = _PLAN_OWNED(owner.state.plans)
    if planned.repository is not owner.repository or planned.runtime is not owner.runtime:
        raise InvalidCommit("PAPER_SYSTEM_SAME_PLAN_OWNER_REQUIRED")
    return dict(metadata.surface.slots)


def _system_stage(actor: NativePaperOrderRecords, owner: _ActorOwner, task: asyncio.Task[object]) -> _SystemStage:
    _SYSTEM_STAGE_SURFACE.check()
    stage = owner.state.settings.get(task)
    engine = owner.state.engine
    if type(stage) is not _SystemStage or stage.actor() is not actor or stage.task() is not task or engine is None or stage.engine() is not engine():
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_SETTINGS_STAGE")
    _setting_plan_methods(owner)
    from trader.sys.service.paper_plans import _held  # noqa: PLC0415 -- Actual latest native intake, not a copied pre-entry receipt.

    planned = _PLAN_OWNED(owner.state.plans)
    held = stage.inputs.held
    approval = None if held.answer is None else held.answer.approval
    now = owner.clock.monotonic_ns()
    if approval is None or _held(planned, approval) is not held or type(now) is not int or now < 0 or now >= stage.deadline_ns:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_PARENT_OR_HORIZON_CHANGED")
    return stage


def _system_request(actor: NativePaperOrderRecords, record: DispatchRecord, phase: NativePaperSystemPhase, deadline_ns: int | None) -> _NativePaperSystemInput:
    owner = _cleanup_owned(actor) if phase is NativePaperSystemPhase.O2 else _owned(actor)
    engine = _engine(actor, owner)
    task, lease = _task(actor, owner, engine)
    stage = _system_stage(actor, owner, task)
    if not lease.system or record.key.purpose is not DispatchPurpose.SETTING_LEVERAGE or record.scope != owner.state.scope or record.instrument != stage.inputs.spec.key:
        raise InvalidCommit("PAPER_SYSTEM_EXACT_NO_ORDER_SETTING_REQUIRED")
    before, machine = owner.repository._capture_root(), _snapshot(actor)
    now = owner.clock.monotonic_ns()
    wait = owner.metadata.get(owner.storage.get("_settings"), EXEC_REPORT_WAIT_MS)
    if type(wait) is not int or wait <= 0 or owner.storage.get("_report_wait") != wait:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_REPORT_WAIT_REQUIRED")
    bound = now + wait * 1_000_000
    evidence = None
    if phase is NativePaperSystemPhase.TX1:
        if deadline_ns is None or record.tx2_boot_id != engine._boot_id or dict(machine.dispatches).get(record.key) is not None:
            raise InvalidCommit("PAPER_SYSTEM_FRESH_ORIGINAL_TX1_REQUIRED")
        bound = min(bound, stage.deadline_ns, deadline_ns)
    else:
        if actor.record(record.key) != record or actor.order(record.key) is not None:
            raise InvalidCommit("PAPER_SYSTEM_CANONICAL_NO_ORDER_RECORD_REQUIRED")
        if phase is NativePaperSystemPhase.TX2:
            corrected = _corrected_sample(owner.repository)
            last_handoff, _last_sign = send_window(record, engine.bounds)
            if deadline_ns is None or corrected is None or deadline_ns > last_handoff or dict(lease.entries).get(record.key) != canonical_bytes(record.body()):
                raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_TX1_SEND_CUSTODY_REQUIRED")
            evidence = LocalEvidence(LocalAction.TX2_COMMITTED, now, corrected // 1_000_000, record.horizon_local_ns)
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
    capture = kind(owner.repository, weakref.ref(actor), weakref.ref(engine), weakref.ref(task), lease, before, machine, record, phase, evidence, origin_json, stage.outcome if phase is NativePaperSystemPhase.SETTING_OUTCOME else None, bound)
    stage.captures[capture] = tuple(getattr(capture, name) for name in _SYSTEM_CAPTURE_FIELDS)
    return capture


def _system_origin(stage: _SystemStage, record: DispatchRecord, phase: NativePaperSystemPhase) -> str:
    from trader.sys.service.paper_plans import _json  # noqa: PLC0415 -- Existing original canonical model codec.
    from trader_domain.risk_evaluate import GateAnswer  # noqa: PLC0415
    from trader_domain.risk_inputs import RiskInputs  # noqa: PLC0415
    from trader_domain.risk_limits import RiskLimitSet  # noqa: PLC0415
    from trader_domain.venue_models import SettingRequest  # noqa: PLC0415

    held = stage.inputs.held
    if held.answer is None or held.answer.approval is None:
        raise InvalidCommit("PAPER_SYSTEM_ACTUAL_PARENT_ANSWER_REQUIRED")
    approval = held.answer.approval
    request = SettingRequest(scope=record.scope, key=record.instrument, dispatch_key=record.key, leverage=approval.target_leverage, margin_type=None)
    return canonical_bytes({"format":"trader.native-setting-origin.v1", "phase":phase.value, "intent_json":_json(TradeIntent, held.intent), "answer_json":_json(GateAnswer, held.answer), "inputs_json":_json(RiskInputs, stage.inputs.inputs.inputs), "limits_json":_json(RiskLimitSet, stage.inputs.inputs.limits), "request_json":_json(SettingRequest, request), "record_json":canonical_bytes(record.body()).decode("ascii"), "outcome_json":stage.outcome_json if phase is NativePaperSystemPhase.SETTING_OUTCOME else None}).decode("ascii")


def _system_capture_current(captured: _NativePaperSystemInput, *, caller: bool, current: bool) -> None:
    kind = native_paper_system_input_type()
    if type(captured) is not kind:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CAPTURE_REQUIRED")
    actor, engine, task = captured.actor(), captured.engine(), captured.task()
    if type(actor) is not NativePaperOrderRecords or engine is None or task is None:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_CAPTURE_OWNERS_REQUIRED")
    owner = _cleanup_owned(actor)
    _SYSTEM_STAGE_SURFACE.check()
    stage = owner.state.settings.get(task)
    if type(stage) is not _SystemStage:
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_CAPTURE_STAGE")
    witness = stage.captures.get(captured)
    if witness is None or any(getattr(captured, name) is not expected for name, expected in zip(_SYSTEM_CAPTURE_FIELDS, witness, strict=True)):
        raise InvalidCommit("PAPER_SYSTEM_CAPTURE_ISSUANCE_CHANGED")
    if owner.repository is not captured.repository or stage.engine() is not engine or stage.task() is not task or (caller and asyncio.current_task() is not task):
        raise InvalidCommit("PAPER_SYSTEM_CAPTURE_OWNER_OR_TASK_CHANGED")
    if current:
        _system_stage(actor, owner, task)
        if owner.state.tasks.get(task) is not captured.lease or captured.repository._capture_root() is not captured.root or _snapshot(actor) is not captured.machine or owner.clock.monotonic_ns() >= captured.deadline_ns:
            raise InvalidCommit("PAPER_SYSTEM_CURRENT_CAPTURE_CHANGED")


def _system_outcome_json(captured: _NativePaperSystemInput) -> str:
    _system_capture_current(captured, caller=False, current=True)
    actor, task = captured.actor(), captured.task()
    if type(actor) is not NativePaperOrderRecords or task is None:
        raise InvalidCommit("PAPER_SYSTEM_OUTCOME_OWNER_REQUIRED")
    stage = _cleanup_owned(actor).state.settings.get(task)
    if type(stage) is not _SystemStage or captured.outcome is not stage.outcome or stage.outcome is None or type(stage.outcome_json) is not str:
        raise InvalidCommit("PAPER_SYSTEM_ACTUAL_OUTCOME_PROOF_REQUIRED")
    return stage.outcome_json


def _finish_system_capture(captured: _NativePaperSystemInput) -> None:
    actor, task = captured.actor(), captured.task()
    if type(actor) is not NativePaperOrderRecords or task is None:
        raise InvalidCommit("PAPER_SYSTEM_FINISH_OWNER_REQUIRED")
    stage = _retiring_owned(actor).state.settings.get(task)
    if type(stage) is not _SystemStage:
        raise InvalidCommit("PAPER_SYSTEM_FINISH_STAGE_REQUIRED")
    if captured in stage.finished:
        return
    _system_capture_current(captured, caller=False, current=False)
    del stage.captures[captured]
    stage.finished.add(captured)


_SYSTEM_STAGE_SURFACE = _surface(_SystemStage)
_SYSTEM_CAPTURE_FIELDS = tuple(native_paper_system_input_type().__dataclass_fields__)
'''
text=text.replace(anchor,addition+anchor,1)
p.write_text(text,encoding='utf-8',newline='\n')
p=W/'src/trader/risk/native_paper.py'
text=p.read_text(encoding='utf-8')
anchor='        "_snapshot",\n    ):\n'
assert text.count(anchor)==1
text=text.replace(anchor,'''        "_snapshot",
        "_setting_plan_methods",
        "_system_stage",
        "_system_request",
        "_system_origin",
        "_system_capture_current",
        "_system_outcome_json",
        "_finish_system_capture",
    ):
''',1)
p.write_text(text,encoding='utf-8',newline='\n')
print('Actual actor now starts native settings from original Plans P4/H5, distinct no-order TX1/TX2/O2 custody; outcome producer still pending')
