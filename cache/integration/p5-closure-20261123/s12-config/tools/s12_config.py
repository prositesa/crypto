"""Source-only S12 refactor; AST manipulation never imports product modules."""
import ast
import copy
from pathlib import Path
import re
import textwrap

root=Path(__file__).resolve().parents[1]
path=root/'src/trader/risk/paper_config.py'
text=path.read_text(encoding='utf-8')
tree=ast.parse(text)
nodes={n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
ops=[]
def replace(name,new):
    n=nodes[name]; start=min([n.lineno,*[d.lineno for d in getattr(n,'decorator_list',[])]])
    ops.append((start,n.end_lineno,new))
def apply(text,ops):
    lines=text.splitlines(keepends=True)
    for start,end,new in sorted(ops,reverse=True):lines[start-1:end]=[new.rstrip()+'\n' if new else '']
    value=''.join(lines);ast.parse(value);return value

# Keep these old record shapes only for the still-unmerged guard consumer. No config
# decision path captures or authenticates them. Root removes that separate consumer in S16.
replace('_native_function','''def _native_function(value: object) -> FunctionType:
    return cast("FunctionType", value)
''')
replace('_native_composition_descriptor','''def _native_composition_descriptor(producer_type: type[object], validate: FunctionType) -> GetSetDescriptorType:
    del validate
    return cast("GetSetDescriptorType", vars(producer_type)["__dict__"])
''')
replace('_make_native_composition','''def _make_native_composition(producer_type: type[object], validate: FunctionType) -> _NativeCompositionSeal:
    """Plain compatibility data for the remaining guard composition consumer."""
    return _NativeCompositionSeal(producer_type=producer_type, validate=validate,
        dict_descriptor=_native_composition_descriptor(producer_type, validate))
''')
replace('_checked_composition','')
replace('_native_record_current','''def _native_record_current(load: _NativePaperConfigLoad) -> bool:
    return getattr(load.producer, "_binding", None) is load
''')
replace('_native_validate','''def _native_validate(binding: _NativeBinding) -> None:
    binding.validate()
''')
replace('_NativePaperConfigLoad','''@dataclass(frozen=True, slots=True, kw_only=True)
class _NativePaperConfigLoad:
    producer: object
    invocation: object
    terminal: object
    loader_result: object
    genesis: object
    selection: PaperFeeSelection
    risk_selection: PaperRiskSelection
    clock: Clock
    validate: Callable[[], None]
''')
replace('_NativeBinding','''@dataclass(frozen=True, slots=True)
class _NativeBinding:
    load: _NativePaperConfigLoad
    producer: object
    invocation: object
    terminal: object
    loader_result: object
    genesis: object
    selection: PaperFeeSelection
    risk_selection: PaperRiskSelection
    clock: Clock
    validate: Callable[[], None]
''')
replace('_checked_load','''def _checked_load(load: _NativePaperConfigLoad) -> _NativeBinding:
    if not _native_record_current(load):
        raise PaperConfigurationUnavailable("native configuration registration changed")
    return _NativeBinding(load, load.producer, load.invocation, load.terminal, load.loader_result,
        load.genesis, load.selection, load.risk_selection, load.clock, load.validate)
''')
replace('_binding_current','''def _binding_current(binding: _NativeBinding, *, retained_model: bool = False) -> bool:
    if not _native_record_current(binding.load):
        return False
    if retained_model:
        return True
    return bool(getattr(binding.producer, "alive", False) and getattr(binding.producer, "stage", None) == "COMPLETE")
''')
replace('_record','''def _record[T](original: T, kind: type[T]) -> dict[str, object]:
    if type(original) is not kind:
        raise TypeError("paper configuration evidence has an invalid record type")
    return {field.name: getattr(original, field.name) for field in fields(kind)}
''')
replace('_risk_slots_current','''def _risk_slots_current(rows: tuple[_RiskSlotSnapshot, ...]) -> bool:
    """Compatibility for the old guard consumer; no slot authentication."""
    del rows
    return True
''')
for name in ('_capture_core_guards','_core_current','_check_owner_dispatch','_risk_slot_rows','_capture_fee_slots','_capture_risk_slots','_risk_read_slots','_risk_read_model_storage','_risk_read_model_guards','_risk_read_models_current','_retained_model_links_current','_owner_storage_preflight','_hold_owner_core'):
    replace(name,'')

class OwnerPlain(ast.NodeTransformer):
    route={'prepare':'_prepare','publish':'_publish_initial','historical':'_historical_result','retire':'_retire','registered':'_registered_in'}
    dead_names={'guards','control_guards','core_guards','dispatch','dispatch_check','source_current','models_current'}
    dead_attrs={'_dispatch','_core_check','_core_guards','_control_guards'}
    def visit_FunctionDef(self,node):
        node.decorator_list=[d for d in node.decorator_list if not (isinstance(d,ast.Name) and d.id=='_hold_owner_core')]
        node.args.args=[a for a in node.args.args if a.arg!='core_check']
        return self.generic_visit(node)
    def visit_Call(self,node):
        if isinstance(node.func,ast.Name) and node.func.id=='core_check':return ast.Constant(value=True)
        if isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Name) and node.func.value.id=='dispatch' and node.func.attr in self.route:
            args=node.args[1:] if node.args and isinstance(node.args[0],ast.Name) and node.args[0].id=='self' else node.args
            return self.visit(ast.Call(func=ast.Attribute(value=ast.Name(id='self'),attr=self.route[node.func.attr],ctx=ast.Load()),args=args,keywords=node.keywords))
        return self.generic_visit(node)
    def visit_Expr(self,node):
        if isinstance(node.value,ast.Call) and isinstance(node.value.func,ast.Name) and node.value.func.id=='dispatch_check':return None
        return self.generic_visit(node)
    def visit_Assign(self,node):
        if any(isinstance(t,ast.Name) and t.id in self.dead_names or isinstance(t,ast.Attribute) and t.attr in self.dead_attrs for t in node.targets):return None
        if isinstance(node.targets[0],ast.Tuple) and any(isinstance(t,ast.Name) and t.id in self.dead_names for t in node.targets[0].elts):return None
        return self.generic_visit(node)
    def visit_UnaryOp(self,node):
        node=self.generic_visit(node)
        if isinstance(node.op,ast.Not) and isinstance(node.operand,ast.Constant):return ast.Constant(value=not node.operand.value)
        return node
    def visit_BoolOp(self,node):
        node=self.generic_visit(node)
        if isinstance(node.op,ast.Or):
            node.values=[v for v in node.values if not (isinstance(v,ast.Constant) and v.value is False)]
        if isinstance(node.op,ast.And):
            node.values=[v for v in node.values if not (isinstance(v,ast.Constant) and v.value is True)]
        if not node.values:return ast.Constant(value=isinstance(node.op,ast.And))
        return node.values[0] if len(node.values)==1 else node
    def visit_If(self,node):
        node=self.generic_visit(node)
        if isinstance(node.test,ast.Constant):return node.body if node.test.value else node.orelse
        return node

owner=copy.deepcopy(nodes['PaperConfigurationOwner']);owner=OwnerPlain().visit(owner);ast.fix_missing_locations(owner)
ownertext=ast.unparse(owner)
ownertext=ownertext.replace('self._shells = _Shells(_Root, _Book, constructor, _OwnedVirtual, _copy_receipt, self._dispatch)','self._shells = _Shells(_Root, _Book, constructor, _OwnedVirtual, _copy_receipt)')
ownertext=ownertext.replace('or self._dispatch is not self._shells.dispatch','')
ownertext=ownertext.replace(' or not _risk_slots_current(slots)','')
ownertext=ownertext.replace('or self._repository._root is not root','')
ownertext=ownertext.replace('SystemClock.read_bracket is not _READ_BRACKET','False')
ownertext=ownertext.replace('or False','').replace(' and True','')
# Replace the metadata capture statements, preserving every fee and risk content comparison.
ownerast=ast.parse(ownertext); cls=ownerast.body[0]
for fn in cls.body:
    if not isinstance(fn,ast.FunctionDef):continue
    if fn.name in {'_check_fee_model','_check_risk_model'}:
        class RemoveCaptures(ast.NodeTransformer):
            def visit_Assign(self,n):
                if isinstance(n.targets[0],ast.Name) and n.targets[0].id=='slots':
                    n.value=ast.Tuple(elts=[],ctx=ast.Load());return n
                if isinstance(n.targets[0],ast.Tuple) and any(isinstance(v,ast.Name) and v.id in {'storages','links','original_storages','original_links'} for v in n.targets[0].elts):
                    n.value=ast.Tuple(elts=[ast.Tuple(elts=[],ctx=ast.Load()) for _ in n.targets[0].elts],ctx=ast.Load());return n
                return self.generic_visit(n)
        RemoveCaptures().visit(fn)
    if fn.name=='_risk_current':
        fn.body=ast.parse('''del storages, links
return self._fee_current(root, active, slots)''').body
    if fn.name=='_read_risk_selection':
        fn.body=ast.parse('''root = self._repository._capture_root()
current = root.books.get(self._book)
if current is None or current.virtual is None:
    raise PaperConfigurationUnavailable("owned risk source book is absent")
active = _state(current.virtual)
if not isinstance(active, _ConfigActive) or not self._fee_current(root, active, ()):
    raise PaperConfigurationUnavailable("owned risk source is not active")
binding = self._binding
if binding is None:
    raise PaperConfigurationUnavailable("owned risk source registration is absent")
result = copy_paper_risk_selection(active.activation.payload.risk_selection)
original = copy_paper_risk_selection(binding.risk_selection)
if result.book is not self._book or not same_paper_risk_selection(result, original):
    raise PaperConfigurationUnavailable("owned risk selection differs from registered model")
if not self._fee_current(root, active, ()):
    raise PaperConfigurationUnavailable("owned risk source closed during read")
return result''').body
    if fn.name=='risk_selection':
        # No held original getter; preserve the public unavailable-on-error contract.
        fn.body=ast.parse('''try:
    return self._read_risk_selection()
except (AttributeError, KeyError, TypeError, ValueError, PaperConfigurationUnavailable):
    return None''').body
ast.fix_missing_locations(ownerast);replace('PaperConfigurationOwner',ast.unparse(ownerast))

replace('_make_prepare_config_activation','''def _prepare_config_activation(owner: PaperConfigurationOwner) -> _Prepared:
    binding, token, load = owner._binding, owner._attempt_token, owner._load
    if binding is None or not _binding_current(binding) or token is None or load is None:
        raise PaperConfigurationUnavailable("configuration has no open initial attempt")
    root = owner._repository._capture_root()
    if not owner._registered_in(root):
        raise PaperConfigurationUnavailable("configuration native registration changed")
    current = root.books[owner._book]
    virtual = cast("_OwnedVirtual", current.virtual)
    state = _state(virtual)
    if not isinstance(state, _ConfigUnavailable) or state.reason is not PaperConfigUnavailableReason.NOT_ACTIVATED:
        raise PaperConfigurationUnavailable("configuration initial source is no longer open")
    return owner._prepare(root, current, virtual, load, token)
''')
replace('_native_configuration_source','''class _NativeConfigurationSource(Protocol):
    def check_capture(self) -> None: ...
    def check_generation(self, *, deadline_ns: int) -> None: ...
    def repository(self) -> NativePaperRiskRepository: ...
    def runtime(self) -> object: ...
    def publication_inputs(self) -> tuple[bytes, bytes]: ...
    def configuration_audit(self) -> tuple[int, str]: ...
    def check_historical_origin(self, sequence: int, row_hash: str, *, deadline_ns: int) -> None: ...
    def historical_settings(self) -> object: ...


def _native_configuration_source(source: object) -> _NativeConfigurationSource:
    actual = cast("_NativeConfigurationSource", source)
    actual.check_capture()
    return actual
''')
replace('_make_native_paper_account_reader','''def _NATIVE_PAPER_ACCOUNT_KEYS(owner: NativePaperConfigurationOwner, root: _Root) -> tuple[InstrumentKey, ...]:
    return owner.read_account_keys(root)
''')
text=apply(text,ops)
# Remove old factory invocations; keep only temporary plain type/data shapes needed by guard.
t=ast.parse(text);ops=[]
for n in t.body:
    if isinstance(n,ast.Assign):
        names={v.id for v in ast.walk(n.targets[0]) if isinstance(v,ast.Name)}
        if names & {'_OWNER_DISPATCH_NATIVE','_prepare_config_activation','_NATIVE_PAPER_ACCOUNT_KEYS','_NATIVE_PAPER_ACCOUNT_KEYS_DEFINITION','_CONFIGURATION_WORK_SEAL','_CONFIGURATION_COMMIT_SEAL','_CONFIGURATION_RESULT_SEAL','_NATIVE_MONOTONIC','_READ_BRACKET','_COMPILE_PLAN','_CHECK_PLAN','_PROJECT_BRACKET'}:ops.append((n.lineno,n.end_lineno,''))
text=apply(text,ops)
text=text.replace('    dispatch: _OwnerDispatch\n','')
text=text.replace('from typing import TYPE_CHECKING, cast','from typing import TYPE_CHECKING, Protocol, cast')
for old,new in (('_READ_BRACKET','SystemClock.read_bracket'),('_COMPILE_PLAN','compile_clock_plan'),('_CHECK_PLAN','check_clock_plan'),('_PROJECT_BRACKET','ClockOffsetSnapshot.project_bracket'),('_NATIVE_MONOTONIC','SystemClock.monotonic_ns')):text=re.sub(r'\b'+old+r'\b',new,text)
# Ordinary native Source methods replace composition capsules.
text=text.replace('        capsule = _native_configuration_source(source)','        source = _native_configuration_source(source)')
text=text.replace('cast("Callable[[object], object]", capsule["repository"])(source)','source.repository()')
text=text.replace('cast("Callable[[object], object]", capsule["publication_inputs"])(source)','source.publication_inputs()')
text=text.replace('self._repository, self._source, self._capsule = repository, source, capsule','self._repository, self._source = repository, source')
text=text.replace('            or _native_configuration_source(self._source) is not self._capsule\n','')
# AST rewriting of current cast(callback)(self._source, ...) forms.
t=ast.parse(text)
class DirectSource(ast.NodeTransformer):
    def visit_Call(self,n):
        n=self.generic_visit(n)
        if isinstance(n.func,ast.Call) and isinstance(n.func.func,ast.Name) and n.func.func.id=='cast' and len(n.func.args)==2:
            value=n.func.args[1]
            if isinstance(value,ast.Subscript) and isinstance(value.value,ast.Attribute) and value.value.attr=='_capsule' and isinstance(value.slice,ast.Constant):
                return ast.Call(func=ast.Attribute(value=ast.Attribute(value=ast.Name(id='self'),attr='_source',ctx=ast.Load()),attr=value.slice.value,ctx=ast.Load()),args=n.args[1:],keywords=n.keywords)
        return n
for n in t.body:
    if isinstance(n,ast.ClassDef) and n.name=='NativePaperConfigurationOwner':
        changed=DirectSource().visit(n);ast.fix_missing_locations(changed)
        ops=[(min(n.lineno,*[d.lineno for d in n.decorator_list]),n.end_lineno,ast.unparse(changed))] if n.decorator_list else [(n.lineno,n.end_lineno,ast.unparse(changed))]
        text=apply(text,ops);break
text=text.replace('operation = cast(\'Callable[..., None]\', self._capsule[\'check_generation\'])\n        operation(self._source, deadline_ns=deadline_ns)','self._source.check_generation(deadline_ns=deadline_ns)')
text=text.replace('NativePaperConfigurationWork(self, seal=_CONFIGURATION_WORK_SEAL)','NativePaperConfigurationWork(self)')
text=re.sub(r'^\s+work._issued\(\)[^\n]*\n','\n',text,flags=re.M)
text=text.replace(' or SystemClock.monotonic_ns is not SystemClock.monotonic_ns','')
text=re.sub(r'^\s+or SystemClock.monotonic_ns is not SystemClock.monotonic_ns\n','\n',text,flags=re.M)
# Constructor seals are canceled. The owned work registry and its physical receipts remain.
text=text.replace('configuration: NativePaperConfigurationOwner, *, seal: object','configuration: NativePaperConfigurationOwner')
text=text.replace('            seal is not _CONFIGURATION_WORK_SEAL\n            or type(configuration)','            type(configuration)')
text=text.replace('            or SystemClock.read_bracket is not SystemClock.read_bracket\n','')
text=text.replace('            or SystemClock.monotonic_ns is not SystemClock.monotonic_ns\n','')
text=text.replace('            registry=configuration._works,  # noqa: SLF001 -- Concrete original owner/closed work boundary; original algorithms retained.\n','')
text=text.replace('    registry: dict[NativePaperConfigurationWork, _ConfigurationWorkCapture]\n','').replace('    seal: object\n','')
text=text.replace('            seal=seal,\n','')
# Replace only configuration Work._issued with actual resource membership.
t=ast.parse(text);cls=next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperConfigurationWork');n=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_issued')
text=apply(text,[(n.lineno,n.end_lineno,'''    def _issued(self) -> None:
        if self._configuration._works.get(self) is not self._capture:
            raise PaperConfigurationUnavailable("native configuration operation is not active")
''')])
text=text.replace('captured.registry[self] = captured','self._configuration._works[self] = captured')
text=text.replace('        if SystemClock.read_bracket is not SystemClock.read_bracket:\n            raise PaperConfigurationUnavailable("native configuration final clock primitive changed")\n','')
text=text.replace('    _seal: object\n','')
text=text.replace('        *,\n        seal: object,\n','')
text=text.replace('if seal is not _CONFIGURATION_COMMIT_SEAL or type(record) is not _NativeConfigurationRecord:','if type(record) is not _NativeConfigurationRecord:')
text=text.replace('if seal is not _CONFIGURATION_RESULT_SEAL or type(record) is not _NativeConfigurationRecord:','if type(record) is not _NativeConfigurationRecord:')
text=text.replace('            ("_seal", seal),\n','')
text=text.replace(', seal=_CONFIGURATION_COMMIT_SEAL','').replace(', seal=_CONFIGURATION_RESULT_SEAL','')
# Plain compatibility exports, only for consumers not owned by S12.
text+='\n\n_OWNER_DISPATCH_NATIVE = None\n_NATIVE_PAPER_ACCOUNT_KEYS_DEFINITION = (_NATIVE_PAPER_ACCOUNT_KEYS, None, None)\n'
ast.parse(text);path.write_text(text,encoding='utf-8',newline='\n')
print('paper_config written',len(text.splitlines()))
