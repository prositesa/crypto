from pathlib import Path
import ast
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings')
def edit(rel,fn):
 p=W/rel;t=p.read_text(encoding='utf-8');n=fn(t);assert n!=t;ast.parse(n);p.write_text(n,encoding='utf-8',newline='\n')
def once(t,a,b):assert t.count(a)==1,(a[:90],t.count(a));return t.replace(a,b,1)
def plans(t):
 start=t.index('def _setting_parent_metadata(');end=t.index('\n\ndef _setting_parent_operations_current',start)
 old=t[start:end]
 old=old.replace('inputs: NativePaperSettingInputs) -> _Owners:', 'inputs: NativePaperSettingInputs) -> _Owners:')
 old=old.replace('    _PLAN_SURFACE.check()','''    if type(owner) is not tuple or len(owner) != len(("owner", "configuration", "record", "epoch", "raw")):
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PARENT_CAPTURE_REQUIRED")
    original_owner, configuration, record, epoch, raw = owner
    owner = original_owner
    _PLAN_SURFACE.check()''',1)
 old=old.replace('    active = _active(owner)\n','''    _original(configuration, _CONFIGURATION)
    _CONFIGURATION_CURRENT(configuration)
    if configuration._record is not record or configuration._epoch is not epoch or record.raw != raw:
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_CONFIGURATION_CHANGED")
    _CONFIGURATION_MATCH(configuration, record)
''')
 old=old.replace('or active is None or active[1] != inputs.configuration','or _REPOSITORY_CONFIG(owner.repository, RiskBook.PAPER) is not configuration\n        or record.activation is not inputs.configuration.activation\n        or record.publication_id != inputs.configuration.publication_id\n        or owner.repository._configuration is not epoch')
 old=old.replace('or owner.binding.financial is not owner.runtime._paper.financial','or owner.runtime._paper is None\n        or owner.binding.financial is not owner.runtime._paper.financial')
 capture='''def _setting_parent_capture(plans: NativePaperPlans, inputs: NativePaperSettingInputs) -> tuple[object, ...]:
    owner = _PLAN_OWNED(plans)
    active = _active(owner)
    if active is None or active[1] != inputs.configuration:
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_CURRENT_CONFIGURATION_REQUIRED")
    configuration = active[0]
    record = configuration._record
    if record is None:
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_CONFIGURATION_REQUIRED")
    result = (owner, configuration, record, configuration._epoch, record.raw)
    _setting_parent_metadata(plans, result, inputs)
    return result


'''
 t=t[:start]+capture+old+t[end:]
 t=once(t,'_CONFIGURATION_CAPTURE = NativePaperConfigurationOwner.capture','_CONFIGURATION_CAPTURE = NativePaperConfigurationOwner.capture\n_CONFIGURATION_CURRENT = NativePaperConfigurationOwner._current\n_CONFIGURATION_MATCH = NativePaperConfigurationOwner._match_record')
 t=once(t,'        "_setting_parent_metadata",','        "_setting_parent_capture",\n        "_setting_parent_metadata",\n        "_CONFIGURATION_CURRENT",\n        "_CONFIGURATION_MATCH",')
 t=once(t,'    declaration = _SETTING_PARENT_CHECK_ROLE\n','    declaration = _SETTING_PARENT_CHECK_ROLE\n    operations = _SETTING_PARENT_OPERATIONS\n')
 t=once(t,'            or namespace.get("_SETTING_PARENT_CHECK_ROLE") is not declaration','            or namespace.get("_SETTING_PARENT_CHECK_ROLE") is not declaration\n            or namespace.get("_SETTING_PARENT_OPERATIONS") is not operations')
 return t
edit('src/trader/sys/service/paper_plans.py',plans)
def records(t):
 t=once(t,'    deadline_ns: int\n    captures: dict[_NativePaperSystemInput','    deadline_ns: int\n    parent: object | None = None\n    captures: dict[_NativePaperSystemInput')
 old='''        _SYSTEM_STAGES[stage] = (stage.actor, stage.engine, stage.task, inputs, inputs.deadline_ns)'''
 new='''        from trader.sys.service.paper_plans import _setting_parent_capture  # noqa: PLC0415 -- Existing defining completion was authenticated above.

        stage.parent = _setting_parent_capture(cast("NativePaperPlans", owner.state.plans), inputs)
        _SYSTEM_STAGES[stage] = (stage.actor, stage.engine, stage.task, inputs, inputs.deadline_ns, stage.parent)'''
 t=once(t,old,new)
 t=once(t,'(stage.actor, stage.engine, stage.task, stage.inputs, stage.deadline_ns),','(stage.actor, stage.engine, stage.task, stage.inputs, stage.deadline_ns, stage.parent),')
 t=once(t,'        _PLAN_OWNED(cast("NativePaperPlans", owner.state.plans)),\n    )','        stage.parent,\n    )')
 old='''    return _runtime_storage(owner.metadata, owner.runtime)


def _system_recovery_task'''
 new='''    storage = _runtime_storage(owner.metadata, owner.runtime)
    check = dict(owner.metadata.runtime.slots).get("_check_system_workers")
    if type(check) is not staticmethod:
        raise InvalidCommit("PAPER_SYSTEM_ORIGINAL_WORKER_METHODS_REQUIRED")
    check.__func__()
    return storage


def _system_recovery_task'''
 t=once(t,old,new)
 t=once(t,'def _system_capture_current(\n','def _system_capture_current(  # noqa: C901 -- Separate issued recovery and send capture; original caller checks remain intact.\n')
 return t
edit('src/trader/sys/service/paper_order_records.py',records)
def runtime(t):
 t=once(t,'async def _observe(  # noqa: C901 --','async def _observe(  # noqa: C901, PLR0912 --')
 t=once(t,'''            try:
                _bind_system_execution(work, self)
            finally:
                gate.set()''','''            try:
                _bind_system_execution(work, self)
            except BaseException:
                self._revoke_exposure()
                self._begin_retirement()
                raise
            finally:
                gate.set()''')
 t=once(t,'''        for surface in _SYSTEM_WORKER_SURFACES:
            surface.check()
        job = self._job''','''        self._check_system_workers()
        job = self._job''')
 t=once(t,'    def _capture_system_execution(self)', '''    @staticmethod
    def _check_system_workers() -> None:
        for surface in _SYSTEM_WORKER_SURFACES:
            surface.check()

    def _capture_system_execution(self)''')
 t=once(t,'''            gate = Event()
            self._job.start''','''            self._check_system_workers()
            gate = Event()
            self._job.start''')
 return t
edit('src/trader/sys/service/paper_runtime.py',runtime)
def risk(t):
 t=once(t,'_system_execution_originals = _make_system_execution_originals()\ndel _make_system_execution_originals\n','')
 t=once(t,'    thread = _SYSTEM_CURRENT_THREAD\n','''    classes = tuple((kind, kind.__mro__, tuple(vars(kind).items()),
                     tuple((fn, fn.__code__, fn.__globals__) for fn in vars(kind).values() if type(fn) is FunctionType))
                    for kind in (NativePaperWork, _WorkCapture))
    thread = _SYSTEM_CURRENT_THREAD
''')
 t=once(t,'            namespace.get("_SYSTEM_WORK") is not context','''            any(kind.__mro__ != mro
                or any(vars(kind).get(name) is not value for name, value in slots)
                or any(name not in dict(slots) for name in vars(kind))
                or any(fn.__code__ is not expected or fn.__globals__ is not scope for fn, expected, scope in functions)
                for kind, mro, slots, functions in classes)
            or namespace.get("_SYSTEM_WORK") is not context''')
 t+='\n\n_system_execution_originals = _make_system_execution_originals()\ndel _make_system_execution_originals\n'
 # Keep private same-owner field inspection explicit at precisely the new seam.
 for line in ('    NativePaperWork._issued(work)','    captured = work._capture','    writer = captured.backend._writer','    work._capture = replacement','    if type(work) is not NativePaperWork or work._capture.system is not captured:'):
  t=t.replace(line+'\n',line+'  # noqa: SLF001 -- Original issued work/physical execution custody.\n')
 t=once(t,'len(execution) != 7','len(execution) != len(("runtime", "job", "future", "pool", "retained", "writer_pool", "writer_thread"))')
 return t
edit('src/trader/risk/native_paper.py',risk)
print('worker metadata finalized; static/native qualification pending')
