import ast
from pathlib import Path

root=Path(__file__).resolve().parents[1]
name='src/trader/risk/memory_store.py';text=(root/name).read_text(encoding='utf-8')
dead={'_GuardMatch','_GuardCurrent','_GuardOperations','_make_guard_operation_binding','_BIND_GUARD_COMMIT_OPERATIONS','_READ_GUARD_COMMIT_OPERATIONS'}
t=ast.parse(text);lines=text.splitlines(keepends=True)
for n in reversed(t.body):
    named=n.name if isinstance(n,ast.FunctionDef) else n.name.id if isinstance(n,ast.TypeAlias) else None
    targets={v.id for v in ast.walk(n.targets[0]) if isinstance(v,ast.Name)} if isinstance(n,ast.Assign) else set()
    if named in dead or targets&dead:lines[n.lineno-1:n.end_lineno]=[]
text=''.join(lines);ast.parse(text);(root/name).write_text(text,encoding='utf-8',newline='\n')

name='src/trader/admin/ctl/virtual_account.py';text=(root/name).read_text(encoding='utf-8');t=ast.parse(text)
changes=[]
for n in t.body:
    if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name):
        if n.targets[0].id=='_NATIVE_METHOD_NAMES':
            bad=[r for r in n.value.elts if isinstance(r,ast.Tuple) and len(r.elts)!=2]
            assert len(bad)==2,[(r.lineno,ast.unparse(r)) for r in bad]
            # The removed S12 SlotSnapshot and OwnerDispatch entries have no remaining
            # class, so remove their whole metadata rows rather than leaving 1-tuples.
            assert all(len(r.elts)==1 and isinstance(r.elts[0],ast.Tuple) for r in bad)
            n.value.elts=[r for r in n.value.elts if r not in bad]
            changes.append((n.lineno,n.end_lineno,ast.unparse(n)))
        if n.targets[0].id=='_NATIVE_GLOBAL_NAMES':
            for row in n.value.elts:
                if isinstance(row,ast.Tuple) and len(row.elts)==2 and isinstance(row.elts[1],ast.Tuple):
                    row.elts[1].elts=[v for v in row.elts[1].elts if not (isinstance(v,ast.Constant) and v.value in dead)]
            changes.append((n.lineno,n.end_lineno,ast.unparse(n)))
lines=text.splitlines(keepends=True)
for start,end,new in sorted(changes,reverse=True):lines[start-1:end]=[new+'\n']
text=''.join(lines);ast.parse(text);(root/name).write_text(text,encoding='utf-8',newline='\n')
print('Removed unused guard-auth binding and repaired measured metadata row grammar')
