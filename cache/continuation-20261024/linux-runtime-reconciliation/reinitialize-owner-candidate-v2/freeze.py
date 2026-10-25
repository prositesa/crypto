from pathlib import Path
import ast, copy, difflib, hashlib, json
ROOT=Path('C:/Users/NSDAA/CRYPTO'); WT=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
B=ROOT/'.cache/continuation-20261024/linux-runtime-reconciliation/reinitialize-owner-candidate-v2'
sha=lambda b:hashlib.sha256(b).hexdigest()
paths=['src/trader/admin/vault/filevault.py','tests/unit/vault/test_file_vault_io.py']
rows=[]; patch=[]
def named(t,name): return next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==name)
def is_sentinel_assignment(n): return isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='sentinel'
def is_consumer_assert(n): return isinstance(n,ast.Assert) and isinstance(n.test,ast.Call) and isinstance(n.test.func,ast.Name) and n.test.func.id=='_same_native_binding'
for p in paths:
 old=(B/'preimages'/p).read_bytes(); new=(B/'source'/p).read_bytes()
 assert (WT/p).read_bytes()==old,p
 a=ast.parse(old); n=ast.parse(new); inv=copy.deepcopy(n)
 if p.startswith('src/'):
  count=0
  target_function=named(inv,'_capture_reinitialization')
  for node in ast.walk(target_function):
   if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) and node.target.id=='names':
    assert ast.unparse(node.annotation)=='list[str]'
    replacement=ast.Assign(targets=[node.target],value=node.value)
    for parent in ast.walk(target_function):
     for field,value in ast.iter_fields(parent):
      if isinstance(value,list):
       for i,child in enumerate(value):
        if child is node: value[i]=replacement;count+=1
  assert count==1
  details=['one local annotation names:list[str]; runtime assignment unchanged']
 else:
  inv.body=[x for x in inv.body if not isinstance(x,ast.FunctionDef) or x.name!='_same_native_binding']
  for x in inv.body:
   if isinstance(x,ast.ImportFrom) and x.module=='trader.admin.vault.fileformat':
    x.names=[v for v in x.names if v.name not in ('MAX_FILE_BYTES','open_index_file')]
  first=named(inv,'test_reinitialize_archives_all_ten_generations_and_prev_without_old_key_reads')
  last=named(inv,'test_reinitialize_authenticates_new_candidate_before_archiving_or_publication')
  for fn,local,attr in ((first,'original','open_index_file'),(last,'sealer','seal_index_file')):
   assert sum(is_consumer_assert(x) for x in fn.body)==1
   fn.body=[x for x in fn.body if not is_consumer_assert(x)]
   assignment=next(x for x in fn.body if isinstance(x,ast.Assign) and any(isinstance(v,ast.Name) and v.id==local for v in x.targets))
   assert isinstance(assignment.value,ast.Name) and assignment.value.id==attr
   assignment.value=ast.Attribute(value=ast.Name(id='owner',ctx=ast.Load()),attr=attr,ctx=ast.Load())
  unsafe=named(inv,'test_reinitialize_refuses_unsafe_ciphertext_without_replacing_primary')
  class Constant(ast.NodeTransformer):
   def visit_Name(self,node):
    if node.id=='MAX_FILE_BYTES': return ast.Attribute(value=ast.Name(id='owner',ctx=ast.Load()),attr=node.id,ctx=ast.Load())
    return node
  Constant().visit(unsafe)
  sentinel=named(inv,'test_reinitialize_refuses_unknown_or_unsafe_archive_namespace')
  assert sum(is_sentinel_assignment(x) for x in sentinel.body)==1
  sentinel.body=[x for x in sentinel.body if not is_sentinel_assignment(x)]
  original_assignment=next(x for x in ast.walk(named(a,sentinel.name)) if is_sentinel_assignment(x))
  inserted=False
  for node in ast.walk(sentinel):
   for field,value in ast.iter_fields(node):
    if not isinstance(value,list): continue
    for i,child in enumerate(value):
     if isinstance(child,ast.Expr) and isinstance(child.value,ast.Call) and ast.unparse(child.value.func)=='sentinel.write_bytes':
      value.insert(i,copy.deepcopy(original_assignment));inserted=True;break
   if inserted:break
  assert inserted
  details=['defining-module imports for two callables and bound constant, no implicit owner reexports','both actual monkeypatch targets remain owner; two added plain-bool native-consumer identity assertions, no Any narrowing/casts/ignores','collision sentinel fixed Path moved before branch; same exact collision pathname, no new filesystem access, all pre-existing assertions unchanged']
 assert ast.dump(inv,include_attributes=False)==ast.dump(a,include_attributes=False),p
 compile(new,p,'exec',dont_inherit=True)
 rows.append({'path':p,'preimage_sha256':sha(old),'candidate_sha256':sha(new),'inverse_whole_AST_exact_after_explicit_normalizations':True,'details':details})
 patch.extend(difflib.unified_diff(old.decode().splitlines(True),new.decode().splitlines(True),fromfile='a/'+p,tofile='b/'+p))
(B/'proof/type-only.patch').write_text(''.join(patch),encoding='utf-8',newline='\n')
(B/'proof/AST-delta.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n',encoding='utf-8')
actual=ROOT/'.cache/continuation-20261024/linux-runtime-reconciliation/l6-recovery-source-checkpoint/actual-worktree-mypy.log'
reuse=ROOT/'.cache/continuation-20261024/linux-archives/L6-RECOVERY-SOURCE/L6-RECOVERY70/result.json'
mypy=json.loads((B/'proof/mypy-result.json').read_text(encoding='utf-8')); assert mypy['exit']==0
ready={'status':'FROZEN_TYPE_ONLY_PAIR_ACTUAL_CONTEXT_SHADOW_MYPY2_PASS','candidate_root':str(B/'source'),'files':rows,'previous_source_frozen':'d7a2ad00fd53f7ae08c7cd144cb8afc7a5e18158','before_actual49':{'log':str(actual),'sha256':sha(actual.read_bytes()),'errors':5,'only_owned_pair':True},'checks':{'Ruff2':'PASS','format2':'PASS','syntax':'compile only; no product execution','mypy2':mypy,'actual_context':'50 before/after files unchanged, exact same actualWT/config; fresh cache, two --shadow-file mappings only, no package mirror'},'native_reuse':{'result':str(reuse),'result_sha256':sha(reuse.read_bytes()),'actual':json.loads(reuse.read_text(encoding='utf-8')),'parent_actual_count':70,'mapping':'43 owner +27 CLI were actual PASS on pre-overlay d7 source; no repeated functional tests, no extra credit','qualification':'producer only local annotation; test defining import bindings equal real owner consumer, targeted unchanged; fixed collision Path is same original native fixture path; no assertion weakened, two identity assertions added; all old assert trees and whole AST exact after documented normalizations'},'proofs':{},'native_or_tests_by_this_slice':0,'tracked_files_unchanged':True,'next':'MV bounded delta peer; ROOT apply/checkpoint and final actual49 mypy; reuse actual70 no replay'}
for f in ('type-only.patch','AST-delta.json','static.json','mypy-request.json','mypy-result.json','mypy.log'): ready['proofs'][f]=sha((B/'proof'/f).read_bytes())
b=(json.dumps(ready,indent=2,sort_keys=True)+'\n').encode();(B/'proof/source-ready.json').write_bytes(b)
print(json.dumps({'receipt':str(B/'proof/source-ready.json'),'sha256':sha(b),'files':[{k:v[k] for k in ('path','candidate_sha256')} for v in rows],'mypy2':mypy['raw'],'native_replay':0},indent=2))

