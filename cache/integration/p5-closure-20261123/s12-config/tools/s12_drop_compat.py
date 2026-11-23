import ast
from pathlib import Path
import re

root=Path(__file__).resolve().parents[1]
def strip_defs(text,names):
    lines=text.splitlines(keepends=True)
    for n in reversed(ast.parse(text).body):
        nname=n.name if isinstance(n,(ast.ClassDef,ast.FunctionDef)) else n.name.id if isinstance(n,ast.TypeAlias) else n.target.id if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) else None
        targets={v.id for v in ast.walk(n.targets[0]) if isinstance(v,ast.Name)} if isinstance(n,ast.Assign) else set()
        if nname in names or targets & names:
            start=min([n.lineno,*[d.lineno for d in getattr(n,'decorator_list',[])]])
            lines[start-1:n.end_lineno]=[]
    return ''.join(lines)

name='src/trader/risk/paper_config.py';text=(root/name).read_text(encoding='utf-8')
removed={'_NativeCompositionSeal','_native_function','_native_composition_descriptor','_make_native_composition','_NativeIdentityLink','_NativeStorage','_RiskSlotSnapshot','_risk_slots_current','_OwnerDispatch','_CoreGuards','_OWNER_DISPATCH_NATIVE'}
text=strip_defs(text,removed)
for token in ('_RiskSlotSnapshot','_NativeStorage','_NativeIdentityLink'):
    text=text.replace('tuple['+token+', ...]','tuple[()]')
text=text.replace('        binding = self._binding\n        if (\n            type(root)', '        del slots\n        binding = self._binding\n        if (\n            type(root)')
text=text.replace('            or (not _binding_current(binding, retained_model=True))\n','')
text=text.replace('result = copy_paper_risk_selection(active.activation.payload.risk_selection)','result = _copy_retained_paper_risk_selection(active.activation.payload.risk_selection)')
text=text.replace('original = copy_paper_risk_selection(binding.risk_selection)','original = _copy_retained_paper_risk_selection(binding.risk_selection)')
text=text.replace('        if SystemClock.read_bracket is not SystemClock.read_bracket:\n            raise PaperConfigurationUnavailable("native configuration final clock primitive changed")\n','')
text=text.replace('''        """Bounded original identities only; usable under the existing final CAS.

        The held private check operation constructs slots off-lock; callers
        cannot supply this table to commit or donate a positive source.
        """''','''        """Require this owner's ACTIVE registration and unchanged genesis association."""''')
ast.parse(text);(root/name).write_text(text,encoding='utf-8',newline='\n')

name='src/trader/admin/ctl/virtual_account.py';text=(root/name).read_text(encoding='utf-8')
dead=removed|{'_make_native_guard_composition','_NATIVE_COMPOSITION','_NATIVE_GUARD_COMPOSITION','_native_storage','_risk_model_storage','_risk_model_guards','_RISK_MODEL_STORAGE_NATIVE','_RISK_MODEL_GUARDS_NATIVE'}
text=strip_defs(text,dead)
t=ast.parse(text)
class DropMetadata(ast.NodeTransformer):
    def visit_ImportFrom(self,n):
        n.names=[a for a in n.names if a.name not in dead]
        return n if n.names else None
    def visit_Tuple(self,n):
        if n.elts and isinstance(n.elts[0],ast.Constant) and n.elts[0].value in dead:return None
        # A removed class is the first operand of a metadata (kind, names) row.
        # Drop the row as a whole; keeping only names silently changes its arity.
        if n.elts and isinstance(n.elts[0],ast.Name) and n.elts[0].id in dead:return None
        n.elts=[e for e in n.elts if not (isinstance(e,ast.Name) and e.id in dead)]
        n.elts=[e for e in (self.visit(e) for e in n.elts) if e is not None]
        return n
    def visit_Assign(self,n):
        # Only module/producer temporary metadata fields; actual owner/fee data remains.
        if any(isinstance(v,ast.Attribute) and v.attr in {'storages','links'} for v in n.targets):return None
        return self.generic_visit(n)
    def visit_AnnAssign(self,n):
        if isinstance(n.target,ast.Attribute) and n.target.attr in {'storages','links'}:return None
        return self.generic_visit(n)
    def visit_Call(self,n):
        n=self.generic_visit(n)
        if isinstance(n.func,ast.Name) and n.func.id=='_NativePaperGuardLoad':
            n.keywords=[k for k in n.keywords if k.arg not in {'composition','identity_links','identity_storages'}]
        return n

# Limit source rewriting to nodes with actual removed-symbol/producer-field uses; the rest
# of this file, including its unrelated risk factory, stays byte-for-byte as on the pinned base.
changes=[]
for n in t.body:
    if isinstance(n,ast.ImportFrom) and any(a.name in dead for a in n.names):
        new=DropMetadata().visit(n);changes.append((n.lineno,n.end_lineno,ast.unparse(new) if new else ''))
    elif isinstance(n,ast.ClassDef) and n.name in {'_NativeClockGraph','_NativePaperConfiguration'}:
        new=DropMetadata().visit(n);ast.fix_missing_locations(new);changes.append((n.lineno,n.end_lineno,ast.unparse(new)))
    elif isinstance(n,(ast.Assign,ast.AnnAssign,ast.AugAssign)) and any(isinstance(v,ast.Name) and v.id in dead for v in ast.walk(n)):
        new=DropMetadata().visit(n);ast.fix_missing_locations(new);changes.append((n.lineno,n.end_lineno,ast.unparse(new)))
lines=text.splitlines(keepends=True)
for start,end,new in sorted(changes,reverse=True):lines[start-1:end]=[new+'\n' if new else '']
text=''.join(lines)
prepared=ast.parse(text)
for row in prepared.body:
    if isinstance(row,ast.Assign) and isinstance(row.targets[0],ast.Name) and row.targets[0].id=='_NATIVE_METHOD_NAMES':
        assert all(isinstance(item,ast.Starred) or isinstance(item,ast.Tuple) and len(item.elts)==2 for item in row.value.elts)
(root/name).write_text(text,encoding='utf-8',newline='\n')

name='src/trader/risk/memory_store.py';text=(root/name).read_text(encoding='utf-8')
text=text.replace('    _NativeStorage,\n','').replace('    _RiskSlotSnapshot,\n','')
text=text.replace('tuple[_RiskSlotSnapshot, ...]','tuple[()]').replace('tuple[_NativeStorage, ...]','tuple[()]').replace('tuple[object, ...],\n]\n\ntype _FeeCurrent','tuple[()],\n]\n\ntype _FeeCurrent')
ast.parse(text);(root/name).write_text(text,encoding='utf-8',newline='\n')
print('S12 compatibility records removed after S16 consumer coordination')
