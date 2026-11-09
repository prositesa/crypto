from pathlib import Path
import ast
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-system-settings')
def edit(rel,fn):
 p=W/rel;s=p.read_text(encoding='utf-8');t=fn(s);assert t!=s;ast.parse(t);p.write_text(t,encoding='utf-8',newline='\n')
def once(s,a,b):assert s.count(a)==1,(a[:70],s.count(a));return s.replace(a,b,1)
def setting(s):
 tree=ast.parse(s);lines=s.splitlines(keepends=True)
 for cls in reversed(tree.body):
  if isinstance(cls,ast.ClassDef) and cls.name=='SettingsWriter':
   for n in reversed(cls.body):
    if isinstance(n,ast.AsyncFunctionDef) and n.name in ('prepare','_read_back'):
     text=''.join(lines[n.lineno-1:n.end_lineno]);text=text.replace('SettingsVerdict.READY','_ready').replace('SettingsVerdict.NOT_SENT','_not_sent')
     first=n.body[0]
     insert=first.end_lineno-n.lineno+1 if isinstance(first,ast.Expr) and isinstance(first.value,ast.Constant) and isinstance(first.value.value,str) else first.lineno-n.lineno
     part=text.splitlines(keepends=True);part[insert:insert]=['        _ready, _not_sent = _require_native_paper_settings_writer(\n','            _NATIVE_PAPER_SETTINGS_WRITER_COMPLETION, verdict=True\n','        )\n'];lines[n.lineno-1:n.end_lineno]=part
 s=''.join(lines)
 s=once(s,'    kinds = (SettingsWriter, SettingTarget, SettingsOutcome, SettingAuditEntry)','''    kinds = (SettingsWriter, SettingTarget, SettingsOutcome, SettingAuditEntry)
    verdict_kind = SettingsVerdict
    verdict_mro = verdict_kind.__mro__
    verdict_layout = tuple(vars(verdict_kind).items())
    verdict_lookups = tuple(
        (base, name, vars(base).get(name))
        for base in verdict_mro
        for name in ("__getattribute__", "__getattr__", "__dict__", "__eq__", "__hash__")
    )
    verdict_members = tuple(
        (name, member, tuple(object.__getattribute__(member, "__dict__").items()))
        for name, member in verdict_kind.__members__.items()
    )''')
 s=once(s,'    def definition() -> tuple[type[object], ...]:\n        if (','''    def definition() -> tuple[type[object], ...]:
        if (
            namespace.get("SettingsVerdict") is not verdict_kind
            or verdict_kind.__mro__ != verdict_mro
            or any(vars(verdict_kind).get(name) is not value for name, value in verdict_layout)
            or any(vars(base).get(name) is not value for base, name, value in verdict_lookups)
        ):
            raise SettingsError("PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED")
        for name, member, fields in verdict_members:
            actual = object.__getattribute__(member, "__dict__")
            if vars(verdict_kind).get(name) is not member or any(actual.get(key) is not value for key, value in fields):
                raise SettingsError("PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED")
        if (''')
 s=once(s,'    def require(candidate: object) -> object:\n','    def require(candidate: object, *, verdict: bool = False) -> object:\n')
 s=once(s,'    issued = object()\n\n    def require(candidate: object, *, verdict: bool = False)', '''    issued = object()
    verdict_kind = SettingsVerdict
    verdict_members = (verdict_kind.READY, verdict_kind.NOT_SENT)

    def require(candidate: object, *, verdict: bool = False)''')
 s=once(s,'        return original()\n','        kinds = original()\n        return verdict_members if verdict else kinds\n')
 # The completion's parameter remains source-compatible; native members are
 # returned only after all original four-kind/enum guards have succeeded.
 s=s.replace('_SettingCallable[[object], object]','_SettingCallable[..., object]')
 # Explicit cast is used only for static return narrowing, not a new validation.
 s=s.replace('        _ready, _not_sent = _require_native_paper_settings_writer(\n            _NATIVE_PAPER_SETTINGS_WRITER_COMPLETION, verdict=True\n        )','''        _ready, _not_sent = _setting_cast(
            "tuple[SettingsVerdict, SettingsVerdict]",
            _require_native_paper_settings_writer(
                _NATIVE_PAPER_SETTINGS_WRITER_COMPLETION, verdict=True
            ),
        )''')
 return s
edit('src/trader/execution/settings_writes.py',setting)
def coordinator(s):
 s=once(s,'            from trader.execution.settings_writes import SettingsVerdict  # noqa: PLC0415\n','')
 s=once(s,'                if outcome.verdict is SettingsVerdict.READY and outcome.writes:','''                verdicts = _require_native_paper_settings_writer(
                    _NATIVE_PAPER_SETTINGS_WRITER_COMPLETION, verdict=True
                )
                if type(verdicts) is not tuple:
                    raise NativePaperSettingsUnavailableError("PAPER_SETTINGS_ORIGINAL_VERDICT_REQUIRED")
                if outcome.verdict is verdicts[0] and outcome.writes:''')
 return s
edit('src/trader/sys/service/paper_settings.py',coordinator)
def runtime(s):
 s=once(s,'from threading import Event','from threading import Event, Thread')
 s=once(s,'        return self, job, future, pool, retained[0], writer_pool, writer_threads[0]','''        retained_thread, writer_thread = retained[0], writer_threads[0]
        if type(retained_thread) is not Thread or type(writer_thread) is not Thread:
            raise RuntimeError("PAPER_SYSTEM_ORIGINAL_THREAD_REQUIRED")
        retained_id = object.__getattribute__(retained_thread, "__dict__").get("_ident")
        writer_id = object.__getattribute__(writer_thread, "__dict__").get("_ident")
        if type(retained_id) is not int or type(writer_id) is not int:
            raise RuntimeError("PAPER_SYSTEM_ORIGINAL_NATIVE_THREAD_ID_REQUIRED")
        return self, job, future, pool, retained_thread, writer_pool, writer_thread, retained_id, writer_id''')
 s=once(s,'(RetainedJob, Future, ThreadPoolExecutor, Event)','(RetainedJob, Future, ThreadPoolExecutor, Event, Thread)')
 return s
edit('src/trader/sys/service/paper_runtime.py',runtime)
def meta(s):
 s=once(s,'("job", "future", "pool", "event")','("job", "future", "pool", "event", "thread")')
 s=once(s,'("RetainedJob", "Future", "ThreadPoolExecutor", "Event"),','("RetainedJob", "Future", "ThreadPoolExecutor", "Event", "Thread"),')
 return s
edit('src/trader/risk/paper_prepared.py',meta)
def risk(s):
 s=once(s,'_SYSTEM_CURRENT_THREAD = current_thread','_SYSTEM_NATIVE_IDENT = get_ident\n_SYSTEM_CURRENT_THREAD = current_thread')
 s=once(s,'    runtime, job, future, pool, retained, writer_pool, writer_thread = execution','    runtime, job, future, pool, retained, writer_pool, writer_thread, retained_id, writer_id = execution')
 s=once(s,'        or _SYSTEM_CURRENT_THREAD() not in (retained, writer_thread)','''        or type(retained_id) is not int
        or type(writer_id) is not int
        or _SYSTEM_NATIVE_IDENT() not in (retained_id, writer_id)
        or not (
            (_SYSTEM_NATIVE_IDENT() == retained_id and _SYSTEM_CURRENT_THREAD() is retained)
            or (_SYSTEM_NATIVE_IDENT() == writer_id and _SYSTEM_CURRENT_THREAD() is writer_thread)
        )''')
 s=once(s,'("runtime", "job", "future", "pool", "retained", "writer_pool", "writer_thread")','("runtime", "job", "future", "pool", "retained", "writer_pool", "writer_thread", "retained_id", "writer_id")')
 s=once(s,'    thread = _SYSTEM_CURRENT_THREAD\n','    native_ident = _SYSTEM_NATIVE_IDENT\n    thread = _SYSTEM_CURRENT_THREAD\n    thread_active = thread.__globals__.get("_active")\n')
 s=once(s,'            or namespace.get("_SYSTEM_CURRENT_THREAD") is not thread','''            or namespace.get("_SYSTEM_NATIVE_IDENT") is not native_ident
            or thread.__globals__.get("get_ident") is not native_ident
            or thread.__globals__.get("_active") is not thread_active
            or namespace.get("_SYSTEM_CURRENT_THREAD") is not thread''')
 return s
edit('src/trader/risk/native_paper.py',risk)
print('bounded enum and native-thread-ID remedies authored; static/tests/native pending')
