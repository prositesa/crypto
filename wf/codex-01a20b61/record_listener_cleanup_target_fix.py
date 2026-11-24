from __future__ import annotations
import ast
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-architecture-reconcile-01a20b61')
AREA=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p6-architecture-reconcile-01a20b61')
OUT=AREA/'cleanup-mutant-target-v4';OUT.mkdir(exist_ok=True)
BASE='1e41a9695b45b78554747f8a31b103f5590adfc2'
PATH='tests/architecture/test_tripwires.py'
TEST='test_listener_grant_refuses_inherited_tls_boundary_corruptions'
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args: str) -> bytes:
    return subprocess.run(['git',*args],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout
def write(name: str,record: object) -> None:
    (OUT/name).write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
before=git('show',f'{BASE}:{PATH}');after=(ROOT/PATH).read_bytes()
oldtree=ast.parse(before);newtree=ast.parse(after)
oldfn=next(n for n in oldtree.body if isinstance(n,ast.FunctionDef) and n.name==TEST)
newfn=next(n for n in newtree.body if isinstance(n,ast.FunctionDef) and n.name==TEST)
oldassignment=next(n for n in oldfn.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='changed' for t in n.targets))
newbranch=next(n for n in newfn.body if isinstance(n,ast.If) and ast.unparse(n.test)=="fault == 'cleanup'")
newfn.body[newfn.body.index(newbranch)]=copy.deepcopy(oldassignment)
assert ast.dump(oldtree,include_attributes=False)==ast.dump(newtree,include_attributes=False)
oldlines=before.splitlines(True);newlines=after.splitlines(True)
assert oldlines[:oldfn.lineno-1]==newlines[:newfn.lineno-1]
assert oldlines[oldfn.end_lineno:]==newlines[newfn.end_lineno:]
server=git('show',f'{BASE}:src/trader_dash/server.py').decode();server_tree=ast.parse(server)
inherited=next(n for n in server_tree.body if isinstance(n,ast.FunctionDef) and n.name=='_inherited_tls_context')
lines=server.splitlines(keepends=True);start=inherited.lineno-1;end=inherited.end_lineno
assert end is not None
original=''.join(lines[start:end]);assert original.count('os.close(descriptor)')==1
lines[start:end]=[original.replace('os.close(descriptor)','pass',1)];scoped_mutant=''.join(lines)
mutant_tree=ast.parse(scoped_mutant);mutant_inherited=next(n for n in mutant_tree.body if isinstance(n,ast.FunctionDef) and n.name=='_inherited_tls_context')
calls=lambda node:[n.lineno for n in ast.walk(node) if isinstance(n,ast.Call) and ast.unparse(n)=='os.close(descriptor)']
assert len(calls(inherited))==1 and calls(mutant_inherited)==[]
old_outside=copy.deepcopy(server_tree);old_outside.body.remove(next(n for n in old_outside.body if isinstance(n,ast.FunctionDef) and n.name=='_inherited_tls_context'))
new_outside=copy.deepcopy(mutant_tree);new_outside.body.remove(next(n for n in new_outside.body if isinstance(n,ast.FunctionDef) and n.name=='_inherited_tls_context'))
assert ast.dump(old_outside,include_attributes=False)==ast.dump(new_outside,include_attributes=False)
(OUT/'scoped-cleanup-mutant.DATA.py').write_text(scoped_mutant,encoding='utf-8',newline='\n')
archive=Path('C:/Users/NSDAA/CRYPTO/.cache/integration/run-logs/DIAG-P6-ARCH-1E41-20261124.zip')
assert SHA(archive.read_bytes())=='45db97180d3c47eb5571ee5f060b0f2e002a965214d317fa86801231693a2ceb'
matches=[]
def collect(value: object) -> None:
    if isinstance(value,dict):
        if value.get('fingerprint')=='4529d8f48d48caeb3ff68848142e1458376d51222036283d051f95dd86a06780':
            matches.append(value)
        for child in value.values():collect(child)
    elif isinstance(value,list):
        for child in value:collect(child)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    for name in z.namelist():
        if name.endswith('.json'):
            collect(json.loads(z.read(name)))
assert matches,'Exact original actual failure must exist in verified archive'
write('ORIGINAL-FAILURE.json',{'archive':str(archive),'archive_sha256':SHA(archive.read_bytes()),'CRC_verified':True,'matching_actual_failure':matches[0]})
review=AREA/'tracked-review-repair-v3/independent-review-1e41.json'
assert SHA(review.read_bytes())=='a728f88631fc76fb6685b5a644ea51b9edacdca314d126dcfc7f90f456309c5b'
static={}
for name,command in [('ruff',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check',PATH]),('format',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--check',PATH]),('mypy',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe','--cache-dir',str(OUT/'mypy-cache'),PATH])]:
    result=subprocess.run(command,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (OUT/(name+'.txt')).write_bytes(result.stdout);static[name]={'command':command,'exit':result.returncode,'sha256':SHA(result.stdout)}
assert all(row['exit']==0 for row in static.values())
guard={'base_head':BASE,'path':PATH,'test_function':TEST,'status':'TEST_ONLY_ONE_MUTANT_TARGET_REPAIR_STATIC_GREEN_RUNTIME_UNRUN','before_sha256':SHA(before),'after_sha256':SHA(after),'whole_module_inverse_AST_exact_after_restoring_one_changed_assignment':True,'all_outside_test_function_bytes_held':True,'original_decorator_replacements_map_assertions_and_guard_ASTs_held':True,'other_five_mutation_inputs_held':True,'production_and_rule_AST_and_source_bytes_held':True,'actual_parent_DIAG':'123PASS_1FAIL75.5s_SOURCE_CLEAN_NONQUALIFYING','actual_original_failure_archive_sha256':SHA(archive.read_bytes()),'old_first_global_close_line':min(calls(server_tree)),'actual_inherited_close_line':calls(inherited)[0],'scoped_mutant_actual_inherited_close_count':0,'all_other_production_function_mutant_ASTs_held':True,'mutant_is_DATA_only_never_installed':True,'same_source_review_a728_context_held':True,'static':static,'normal_start_sync':{'session':43608,'state':'started; Root existing claim/postclaim65384 and Root51383 terminal explicitly covers writer'},'runtime':'UNRUN; only Root exact failed cleanup node rerun authorized later; no whole124 replay'}
write('SOURCE-GUARD.json',guard);digest=SHA((OUT/'SOURCE-GUARD.json').read_bytes())
entry=f'- **P6-INHERITED-TLS-CLEANUP-MUTANT-ONE-TARGET-FIX-20261124:** Actual narrow1e41 DIAG123PASS/1FAIL75.5s/archive45db9718/sourceCLEAN found cleanup negative DIDNOTRAISE/fp4529d8f4. First global os.close(descriptor) replacement hit unrelated server66; actual inherited TLS close is298. Under Root explicit one-test-function re-delegation/existing claim and normal start sync43608, ONLY cleanup mutation now selects original _inherited_tls_context AST/source span before exact-one replacement. Other5 inputs, original params/map/assertions, every guard/rule/production AST and all outside-test bytes held; whole-module inverse exact. Actual Ruff/format/strictMypy1 GREEN; guardSHA{digest}. Original1e/a728/45db preserved; test-only correction needs no new independent source review per Root, which will carry exact a728 context and rerun ONLY failed cleanup node. No runtime by helper/no whole124 repeat/P5/native/SSH/tool/source change or phase claim.\n\n'
path=ROOT/'docs/HANDOFF.md';raw=path.read_bytes();marker=b'# HANDOFF: current work\n';path.write_bytes(raw.replace(marker,marker+b'\n'+entry.encode(),1))
lesson='- Mutate the intended resource owner in a negative test (2026-11-24): a first global string replacement can hit an unrelated close in a helper even when the boundary guard is correct. Select the original owning function by AST and restrict the mutation to its actual source span, require one intended occurrence, and preserve all other source/guard ASTs. Reuse the healthy batch and rerun only the actual failed node; never relax the guard to make a mis-targeted mutation count.\n\n'
path=ROOT/'docs/spec/lessons.md';raw=path.read_bytes();index=raw.index(b'- An exception must');path.write_bytes(raw[:index]+lesson.encode()+raw[index:])
entry='## 2026-11-24 - A global string replacement hit the wrong close in a TLS negative fixture\n\nActual clean1e41 narrow x86 DIAG completed123PASS/1FAIL75.5s, archive45db9718. Only inherited TLS cleanup mutant DIDNOTRAISE (fp4529d8f4): source.replace(...,1) removed server.py66 in _open_owned, leaving the actual _inherited_tls_context close298 intact. The correct guard therefore accepted the intended TLS path. Correct only the cleanup test fixture to select the original inherited-function AST/source span and require exactly one target before replacement. All other five mutation inputs and all guard/rule/production ASTs remain held; full-module inverse restores the original test. Source static1 GREEN/runtime UNRUN. Root will rerun only this failed node, reuse123 healthy results and carry SAME a728 source context; no guard relaxation, blind pin, whole124 replay or new source review. Original failure and all prior deliveries remain immutable.\n\n'
path=ROOT/'docs/spec/mistakes-ledger.md';raw=path.read_bytes();index=raw.index(b'\n')+1;path.write_bytes(raw[:index]+b'\n'+entry.encode()+raw[index:])
print(json.dumps({'guard_sha256':digest,'static':'GREEN1','global_first_line':min(calls(server_tree)),'actual_close_line':calls(inherited)[0],'runtime':'UNRUN'}))
