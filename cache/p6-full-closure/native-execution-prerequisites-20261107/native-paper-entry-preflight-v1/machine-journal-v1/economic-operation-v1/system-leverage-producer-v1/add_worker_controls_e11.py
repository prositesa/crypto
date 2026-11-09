from pathlib import Path
import ast
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings')
def edit(rel,fn):
 p=W/rel;t=p.read_text(encoding='utf-8');n=fn(t);assert n!=t;ast.parse(n);p.write_text(n,encoding='utf-8',newline='\n')
def once(t,a,b):assert t.count(a)==1,(a[:90],t.count(a));return t.replace(a,b,1)
def plans(t):
 marker='def _setting_parent_capture('
 idx=t.index(marker)
 t=t[:idx]+'''@dataclass(frozen=True, slots=True, weakref_slot=True, eq=False)
class _SettingParentMetadata:
    owner: _Owners
    configuration: NativePaperConfigurationOwner
    record: object
    epoch: object
    raw: bytes


_SETTING_PARENT_METADATA_SURFACE = _surface(_SettingParentMetadata)


'''+t[idx:]
 t=once(t,') -> tuple[object, ...]:\n    owner = _PLAN_OWNED(plans)',') -> _SettingParentMetadata:\n    owner = _PLAN_OWNED(plans)')
 t=once(t,'    result = (owner, configuration, record, configuration._epoch, record.raw)','    _SETTING_PARENT_METADATA_SURFACE.check()\n    result = _SettingParentMetadata(owner, configuration, record, configuration._epoch, record.raw)')
 start=t.index('    if type(owner) is not tuple',t.index('def _setting_parent_metadata'));end=t.index('    _PLAN_SURFACE.check()',start)
 t=t[:start]+'''    _SETTING_PARENT_METADATA_SURFACE.check()
    if type(owner) is not _SettingParentMetadata:
        raise NativePaperPlanUnavailableError("PAPER_SETTINGS_ORIGINAL_PARENT_CAPTURE_REQUIRED")
    parent = owner
    original_owner, configuration, record, epoch, raw = (
        parent.owner, parent.configuration, parent.record, parent.epoch, parent.raw
    )
    owner = original_owner
'''+t[end:]
 # Narrow the exact historical record from the authenticated configuration
 # after its class fence; no user-owned record getter is trusted.
 t=once(t,'    _CONFIGURATION_CURRENT(configuration)\n    if (','    _CONFIGURATION_CURRENT(configuration)\n    actual_record = configuration._record\n    if (')
 t=once(t,'        configuration._record is not record','        actual_record is None\n        or actual_record is not record')
 t=once(t,'or record.raw != raw','or actual_record.raw != raw')
 t=once(t,'    _CONFIGURATION_MATCH(configuration, record)','    _CONFIGURATION_MATCH(configuration, actual_record)')
 t=once(t,'or record.activation is not inputs.configuration.activation','or actual_record.activation is not inputs.configuration.activation')
 t=once(t,'or record.publication_id != inputs.configuration.publication_id','or actual_record.publication_id != inputs.configuration.publication_id')
 return t
edit('src/trader/sys/service/paper_plans.py',plans)
def records(t):
 t=once(t,'inputs.deadline_ns, stage.parent)','inputs.deadline_ns, weakref.ref(stage.parent))') if 'inputs.deadline_ns, stage.parent)' in t else t
 # Formatter expanded the tuple in the expected current source.
 t=once(t,'            stage.parent,\n        )\n        owner.state.settings[task]', '            weakref.ref(stage.parent),\n        )\n        owner.state.settings[task]') if '            stage.parent,\n        )\n        owner.state.settings[task]' in t else t
 old='''(stage.actor, stage.engine, stage.task, stage.inputs, stage.deadline_ns, stage.parent),
            witness,'''
 new='''(stage.actor, stage.engine, stage.task, stage.inputs, stage.deadline_ns),
            witness[:-1],'''
 if old in t:t=once(t,old,new)
 else:
  old='''                stage.deadline_ns,
                stage.parent,
            ),
            witness,'''
  t=once(t,old,'''                stage.deadline_ns,
            ),
            witness[:-1],''')
 t=once(t,'    _require_native_paper_setting_parent(_NATIVE_PAPER_SETTING_PARENT_COMPLETION)()','''    if not isinstance(witness[-1], weakref.ReferenceType) or witness[-1]() is not stage.parent:
        raise InvalidCommit("PAPER_SYSTEM_SETTINGS_PARENT_CAPTURE_CHANGED")
    _require_native_paper_setting_parent(_NATIVE_PAPER_SETTING_PARENT_COMPLETION)()''')
 return t
edit('src/trader/sys/service/paper_order_records.py',records)
def risk(t):
 t=once(t,'''    if type(work) is not NativePaperWork or work._capture.system is not captured:  # noqa: SLF001 -- Original issued work/physical execution custody.
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_WORK_EXECUTION")''','''    if type(work) is not NativePaperWork:
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_WORK_EXECUTION")
    namespace = object.__getattribute__(work, "__dict__")
    original = namespace.get("_capture")
    if type(original) is not _WorkCapture or original.system is not captured:
        raise InvalidCommit("PAPER_SYSTEM_UNISSUED_WORK_EXECUTION")''')
 t=once(t,'    classes = tuple(\n','''    for kind in (NativePaperWork, _WorkCapture):
        vars(copyreg)["_slotnames"](kind)
    classes = tuple(
''')
 return t
edit('src/trader/risk/native_paper.py',risk)
print('pure weak parent witness and pre-getter issued-context check finalized')
