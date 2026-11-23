import ast
from pathlib import Path
import textwrap

root=Path(__file__).resolve().parents[1]
def rewrite(text,changes):
    lines=text.splitlines(keepends=True)
    for start,end,new in sorted(changes,reverse=True):lines[start-1:end]=[new.rstrip()+'\n' if new else '']
    value=''.join(lines);ast.parse(value);return value
def source(text,n):return ''.join(text.splitlines(keepends=True)[n.lineno-1:n.end_lineno])

name='src/trader/admin/ctl/virtual_account.py';text=(root/name).read_text(encoding='utf-8')
t=ast.parse(text);nodes={n.name:n for n in t.body if isinstance(n,(ast.ClassDef,ast.FunctionDef))}
ops=[]
def replace(name,new):
    n=nodes[name];start=min([n.lineno,*[d.lineno for d in getattr(n,'decorator_list',[])]])
    ops.append((start,n.end_lineno,new))
replace('_risk_model_storage','''def _risk_model_storage(original: object, kind: type[BaseModel]) -> _NativeStorage:
    return _NativeStorage(owner=original, kind=kind, descriptor=None, storage=vars(original))
''')
replace('_risk_model_guards','''def _risk_model_guards(selection: PaperRiskSelection) -> tuple[tuple[_NativeStorage, ...], tuple[_NativeIdentityLink, ...]]:
    """Compatibility until the remaining guard consumer moves to direct data."""
    del selection
    return (), ()
''')
replace('_native_storage','''def _native_storage(obj: object) -> _NativeStorage:
    return _NativeStorage(owner=obj, kind=type(obj), descriptor=None, storage=vars(obj))
''')
replace('_NativeClockGraph','''class _NativeClockGraph:
    """The initial composition's actual resource owners."""
    def __init__(self, bundle: BinanceClockBundle, clock: Clock, book: RiskBook, risk_selection: PaperRiskSelection) -> None:
        del risk_selection
        self.bundle, self.clock, self.book = bundle, clock, book
        self.configuration_owner = _fixed_configuration_owner(bundle, book)
        self.guard_owner = _fixed_guard_owner(bundle, book)
        self.storages: tuple[_NativeStorage, ...] = ()
        self.links: tuple[_NativeIdentityLink, ...] = ()
        self.validate()

    def validate(self) -> None:
        repository = self.bundle.repository
        owner = repository.clock_source()
        if (not self.bundle._ready or self.bundle._clock is not self.clock
            or owner._repository is not repository or owner._clock is not self.clock
            or self.configuration_owner is not repository._paper_configurations[self.book]
            or self.guard_owner is not repository._paper_guards[self.book]):
            raise PaperConfigurationUnavailable("native configuration resource owner changed")
''')
replace('_validate_guard_links','''def _validate_guard_links(source: _NativePaperConfiguration, binding: _NativePaperGuardLoad) -> None:
    """Compatibility for the removed field-origin census."""
    del source, binding
''')
replace('_hold_guard_operation','''def _hold_guard_operation[**P, R](operation: Callable[P, R]) -> Callable[P, R]:
    """Compatibility decorator; normal method dispatch carries no origin proof."""
    return operation
''')
replace('_make_native_finalizer','''def _make_native_finalizer(kind: type[_NativePaperConfiguration], descriptor: object) -> Callable[[_NativePaperConfiguration], Callable[[], None]]:
    del kind, descriptor
    return lambda source: source.finish
''')
cls=nodes['_NativePaperConfiguration']; method_ops=[]
for n in cls.body:
    if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
    old=source(text,n)
    if n.name=='_bind_terminal':
        new='''    def _bind_terminal(self) -> None:
        if self.graph is None or self.stage != "COMPLETE" or self.terminal is None:
            raise PaperConfigurationUnavailable("native configuration terminal is incomplete")
'''
    elif n.name=='_binding_record':
        new=old
        new=new.replace('            composition=_NATIVE_COMPOSITION,\n','').replace('            identity_links=graph.links,\n','').replace('            identity_storages=graph.storages,\n','')
    elif n.name=='validate':
        new=old
        start=new.index('            validator = binding.validate')
        end=new.index('        risk = _RISK_SELECTION_NATIVE',start)
        new=new[:start]+'''            if (binding.producer is not self or binding.invocation is not self.invocation
                or binding.terminal is not self.terminal or binding.genesis is not self.genesis
                or binding.clock is not self.bundle._clock):
                raise PaperConfigurationUnavailable("native configuration owner association changed")
'''+new[end:]
    elif n.name=='_guard_binding_record':
        new=old
        start=new.index('        guard = _native_storage(self)')
        end=new.index('        binding = _NativePaperGuardLoad(',start)
        new=new[:start]+new[end:]
        new=new.replace('            identity_links=links,','            identity_links=(),').replace('            identity_storages=self.graph.storages,','            identity_storages=(),')
    elif n.name=='validate_guard':
        new=old
        start=new.index('        validator = binding.validate')
        end=new.index('        root = self.bundle.repository._capture_root()',start)
        new=new[:start]+'''        if (binding.producer is not self or binding.configuration_load is not configuration_load
            or binding.genesis is not self.genesis or binding.clock is not self.bundle._clock):
            raise PaperGuardUnavailable("native guard owner association changed")
'''+new[end:]
        new=new.replace('        validate_links = _VALIDATE_GUARD_LINKS_NATIVE\n','')
    else:new=old
    new=new.replace('        _original_native_functions()\n','').replace('        check = _original_native_functions\n','').replace('            check()\n','').replace('        check()\n','')
    start=min([n.lineno,*[d.lineno for d in n.decorator_list]])
    method_ops.append((start,n.end_lineno,new.replace('    @_hold_guard_operation\n','')))
ops.extend(method_ops)
text=rewrite(text,ops)
text=text.replace('_NATIVE_COMPOSITION.validate','_NativePaperConfiguration.validate')
text=text.replace('_NATIVE_GUARD_COMPOSITION.validate','_NativePaperConfiguration.validate_guard')
# The remaining module exports are plain addresses for the later segment/guard cleanup.
t=ast.parse(text);ops=[]
for n in t.body:
    if isinstance(n,ast.Assign) and any(isinstance(v,ast.Name) and v.id=='_NATIVE_COMPOSITION' for v in n.targets):ops.append((n.lineno,n.end_lineno,'_NATIVE_COMPOSITION = None'))
    if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_GRAPH_FIELDS':ops.append((n.lineno,n.end_lineno,'_GRAPH_FIELDS: dict[type, tuple[str, ...]] = {}'))
text=rewrite(text,ops);(root/name).write_text(text,encoding='utf-8',newline='\n')

name='src/trader/risk/memory_store.py';text=(root/name).read_text(encoding='utf-8')
text=text.replace('    _NativeIdentityLink,\n','')
text=text.replace('tuple[_NativeIdentityLink, ...]','tuple[object, ...]')
# Keep the commit public ABI; the wrapper now invokes actual methods normally.
t=ast.parse(text);n=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='_fee_association')
old=source(text,n)
old=old.replace('    check_fees: _FeeMatch,\n','').replace('    check_risk: _RiskMatch,\n','').replace('    read_guards: Callable[[], _GuardOperations],\n','')
old=old.replace('risk_association = check_risk(owner, base, context.payload.decision.limits, policy)','risk_association = owner._check_risk_model(base, context.payload.decision.limits, policy)')
old=old.replace('        guard_kind, guard_check, _guard_current = read_guards()\n','        from trader.risk.paper_guard import PaperGuardOwner\n')
old=old.replace('if type(guard_owner) is not guard_kind:','if not isinstance(guard_owner, PaperGuardOwner):')
old=old.replace('guard_association = guard_check(\n            guard_owner, base, policy.ceiling, legacy_guard, policy.guard_origin\n        )','guard_association = guard_owner._check_guard_model(base, policy.ceiling, legacy_guard, policy.guard_origin)')
old=old.replace('active, slots = check_fees(\n            owner, base, selection, effective, context.payload.decision.inputs.fees\n        )','active, slots = owner._check_fee_model(base, selection, effective, context.payload.decision.inputs.fees)')
n2=next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name=='_hold_fee_operations')
new='''def _hold_fee_operations[RepositoryT, Result](operation: _FeeOperation[RepositoryT, Result]) -> Callable[[RepositoryT, PreparedDecision], Result]:
    """Preserve the commit ABI while using normal source method calls."""
    def current(owner: PaperConfigurationOwner, root: _Root, active: _ConfigActive,
        slots: tuple[_RiskSlotSnapshot, ...], risk: _RiskAssociation,
        guard_owner: PaperGuardOwner, guard: _GuardAssociation) -> bool:
        return (owner._fee_current(root, active, slots)
            and owner._risk_current(root, *risk)
            and guard_owner._guard_current(root, *guard))

    def invoke(repository: RepositoryT, unit: PreparedDecision) -> Result:
        return operation(repository, _fee_association, current, unit)

    return invoke
'''
text=rewrite(text,[(n.lineno,n.end_lineno,old),(n2.lineno,n2.end_lineno,new)])
(root/name).write_text(text,encoding='utf-8',newline='\n')
print('virtual/memory source written')
