from __future__ import annotations
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

OUT=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-hyg-owner-repair-01a20b61/clock')
REPO=Path('C:/Users/NSDAA/CRYPTO');ROOT_WT=REPO/'.claude/worktrees/p6-phase-join-01a20b61'
ROOT='c7c1ca418cb48260afd7052e2ec0f19489d58fee'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args: str) -> bytes:
    return subprocess.run(['git',*args],cwd=REPO,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout
def dump(node: ast.AST) -> str:return ast.dump(node,include_attributes=False)
initial=json.loads((OUT/'PROOF.json').read_bytes());paths=initial['paths']
for name in ['PROOF.json','STATIC.json','CLOCK_RESOURCE_PORT.patch']:
    original=OUT/name;target=OUT/('initial-preformat-'+name)
    if not target.exists():target.write_bytes(original.read_bytes())
for path in paths:
    target=OUT/'source'/path
    result=subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--stdin-filename',path,'-'],cwd=ROOT_WT,input=target.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
    ast.parse(result.stdout,filename=path);target.write_bytes(result.stdout)
before={path:git('show',f'{ROOT}:{path}') for path in paths}
after={path:(OUT/'source'/path).read_bytes() for path in paths}
patch=''.join(''.join(difflib.unified_diff(before[path].decode().splitlines(True),after[path].decode().splitlines(True),fromfile='a/'+path,tofile='b/'+path)) for path in paths).encode()
(OUT/'CLOCK_RESOURCE_PORT.patch').write_bytes(patch)
old=ast.parse(before[paths[1]]);new=ast.parse(after[paths[1]])
old_class=next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperClockBundle')
new_class=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperClockBundle')
added=[n for n in new_class.body if isinstance(n,ast.FunctionDef) and n.name in {'native_paper_market_bundle_values','native_paper_market_owned_reader'}]
assert len(added)==2
class Rename(ast.NodeTransformer):
    def visit_Name(self,node: ast.Name) -> ast.Name:
        if node.id=='value':node.id='self'
        return node
for method in added:
    original=copy.deepcopy(next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name==method.name))
    original.body=[n for n in original.body if not isinstance(n,ast.If)]
    Rename().visit(original);original.args.args[0].arg='self';original.args.args[0].annotation=None
    assert dump(original)==dump(method)
new_class.body=[n for n in new_class.body if n not in added];assert dump(old_class)==dump(new_class)
def function_bytes(raw: bytes,node: ast.FunctionDef|ast.AsyncFunctionDef) -> bytes:
    return b''.join(raw.splitlines(keepends=True)[min([node.lineno]+[n.lineno for n in node.decorator_list])-1:node.end_lineno])
new_full=ast.parse(after[paths[1]])
new_full_class=next(n for n in new_full.body if isinstance(n,ast.ClassDef) and n.name=='NativePaperClockBundle')
held=[]
for method in old_class.body:
    if isinstance(method,ast.FunctionDef|ast.AsyncFunctionDef):
        match=next(n for n in new_full_class.body if isinstance(n,ast.FunctionDef|ast.AsyncFunctionDef) and n.name==method.name)
        assert function_bytes(before[paths[1]],method)==function_bytes(after[paths[1]],match)
        held.append(method.name)
old_other=[n for n in old.body if n is not old_class and not (isinstance(n,ast.FunctionDef) and n.name in {m.name for m in added}) and not (isinstance(n,ast.ImportFrom) and n.module=='trader.admin.ctl.paper_clock_binding') and not (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='register_native_paper_clock')]
new_other=[n for n in new.body if n is not new_class]
assert [dump(n) for n in old_other]==[dump(n) for n in new_other]
# Retain the public helpers' actual signatures. Registration alone is intentionally removed.
old_binding=ast.parse(before[paths[0]]);new_binding=ast.parse(after[paths[0]])
for name in ['is_native_paper_market_bundle','native_paper_market_bundle_values','native_paper_market_owned_reader']:
    a=next(n for n in old_binding.body if isinstance(n,ast.FunctionDef) and n.name==name)
    b=next(n for n in new_binding.body if isinstance(n,ast.FunctionDef) and n.name==name)
    assert dump(a.args)==dump(b.args) and dump(a.returns)==dump(b.returns)
assert not any(isinstance(n,ast.Global) for n in ast.walk(new_binding))
assert not any(isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='register_native_paper_clock' for n in new_full.body)
old_test=ast.parse(before[paths[2]]);new_test=ast.parse(after[paths[2]])
old_asserts=[dump(n) for n in ast.walk(old_test) if isinstance(n,ast.Assert)]
new_asserts=[dump(n) for n in ast.walk(new_test) if isinstance(n,ast.Assert)]
assert all(value in new_asserts for value in old_asserts)
callers=git('grep','-n','-e','is_native_paper_market_bundle','-e','native_paper_market_bundle_values','-e','native_paper_market_owned_reader',ROOT,'--','src','tests')
(OUT/'actual-caller-inventory.txt').write_bytes(callers)
initial.update({'status':'CACHE_REVIEWABLE_CLOCK_PORT_AST_INVERSES_GREEN_STATIC_FINAL_PENDING_RUNTIME_UNRUN','patch_sha256':SHA(patch),'source_files':{path:{'before_sha256':SHA(before[path]),'after_sha256':SHA(after[path])} for path in paths},'all_existing_bundle_method_source_bytes_held':held,'all_other_service_module_AST_except_moved_functions_registration_import_call_held':True,'binding_public_helper_signatures_and_return_types_held':True,'actual_caller_inventory_sha256':SHA(callers),'global_registration_and_import_work_removed':True,'no_shape_auth_test_or_marker_added':True})
(OUT/'PROOF.json').write_bytes((json.dumps(initial,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'patch_sha256':SHA(patch),'proof_sha256':SHA((OUT/'PROOF.json').read_bytes()),'held_existing_methods':len(held),'runtime':'UNRUN'}))
