import ast,copy,hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
B=Q/'systemclock-fixture-before'
def dump(n):return ast.dump(n,include_attributes=False)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def names(n):return {x.id for x in ast.walk(n) if isinstance(x,ast.Name)}
def imports(t):
 return {(n.module,a.name,a.asname) if isinstance(n,ast.ImportFrom) else ('',a.name,a.asname) for n in t.body if isinstance(n,(ast.Import,ast.ImportFrom)) for a in n.names}
class Legacy(ast.NodeTransformer):
 def __init__(self,kind,old):self.kind,self.old=kind,old
 def visit_If(self,n):
  if self.kind=='machine' and names(n.test)&{'fixture_clock','fixture_world'}:return None
  if self.kind=='parts' and ast.unparse(n.test)=='fixture_clock is None':return [self.visit(x) for x in n.body]
  if self.kind=='receiver' and ast.unparse(n.test)=='type(clock) is ManualClock':
   oldassert=next(x for x in ast.walk(self.old) if isinstance(x,ast.Assert) and ast.unparse(x.test)=='type(clock) is ManualClock')
   return [copy.deepcopy(oldassert),*[self.visit(x) for x in n.body]]
  return self.generic_visit(n)
 def visit_AnnAssign(self,n):
  if isinstance(n.target,ast.Name) and n.target.id=='transport':return None
  return self.generic_visit(n)
 def visit_Assign(self,n):
  if self.kind=='machine' and any(isinstance(t,ast.Name) and t.id=='fixture_config' for t in n.targets):return None
  return self.generic_visit(n)
 def visit_IfExp(self,n):
  if names(n.test)&{'clock','fixture_clock','fixture_world'}:return self.visit(n.body)
  return self.generic_visit(n)
 def visit_Call(self,n):
  if self.kind=='machine' and isinstance(n.func,ast.Name) and n.func.id=='replace' and n.args and isinstance(n.args[0],ast.Name) and n.args[0].id=='fixture_config':
   n.args[0]=ast.Call(func=ast.Name(id='clock_config',ctx=ast.Load()),args=[ast.Name(id='world',ctx=ast.Load())],keywords=[])
  return self.generic_visit(n)
rows=[]
info=json.loads((B/'BEFORE.json').read_text(encoding='utf-8'))
for index,row in enumerate(info['nodes']):
 rel,name=row['file'],row['node'];old=ast.parse((B/f'{index}.bin').read_bytes().decode('utf-8'));cur=ast.parse((W/rel).read_text(encoding='utf-8'))
 target=next(n for n in old.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
 candidates=[n for n in cur.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name and not any(isinstance(d,ast.Name) and d.id=='overload' for d in n.decorator_list)]
 assert len(candidates)==1
 node=copy.deepcopy(candidates[0]);keep=[i for i,a in enumerate(node.args.kwonlyargs) if a.arg not in {'fixture_clock','fixture_world'}];node.args.kwonlyargs=[node.args.kwonlyargs[i] for i in keep];node.args.kw_defaults=[node.args.kw_defaults[i] for i in keep];node.returns=copy.deepcopy(target.returns)
 kind=['machine','parts','receiver'][index];node=Legacy(kind,target).visit(node)
 if dump(node)!=dump(target):
  (Q/f'SYSTEMCLOCK_{kind}_NORMALIZED.ast').write_text(dump(node),encoding='utf-8',newline='\n');(Q/f'SYSTEMCLOCK_{kind}_ORIGINAL.ast').write_text(dump(target),encoding='utf-8',newline='\n');raise AssertionError(kind+' old default body inverse differs')
 normalized=[]
 for n in cur.body:
  if isinstance(n,(ast.Import,ast.ImportFrom)):continue
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name:
   if any(isinstance(d,ast.Name) and d.id=='overload' for d in n.decorator_list):continue
   normalized.append(copy.deepcopy(target))
  else:normalized.append(n)
 assert dump(ast.Module(body=normalized,type_ignores=[]))==dump(ast.Module(body=[n for n in old.body if not isinstance(n,(ast.Import,ast.ImportFrom))],type_ignores=[])),rel
 assert imports(old)<=imports(cur),rel
 rows.append({'file':rel,'node':name,'old_manual_default_function_inverse_exact':True,'whole_other_module_nodes_inverse_exact':True,'all_old_imports_retained':True,'new_imports':sorted(imports(cur)-imports(old)),'sha256':sha(W/rel)})

rel='tests/unit/service/test_runtime_inputs.py';old=ast.parse((B/'deny-start-ports.bin').read_bytes().decode('utf-8'));cur=ast.parse((W/rel).read_text(encoding='utf-8'))
before=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name=='_deny_start_ports');after=next(n for n in cur.body if isinstance(n,ast.FunctionDef) and n.name=='_deny_start_ports')
assert dump(ast.Module(body=before.body,type_ignores=[]))==dump(ast.Module(body=after.body,type_ignores=[]))
normalized=copy.deepcopy(cur)
for n in normalized.body:
 if isinstance(n,ast.FunctionDef) and n.name=='_deny_start_ports':n.args.args[0].annotation=copy.deepcopy(before.args.args[0].annotation)
 if isinstance(n,ast.ImportFrom) and n.module=='trader_domain.clock':n.names=[a for a in n.names if a.name!='Clock']
assert dump(normalized)==dump(old),'annotation-only whole module inverse'
rows.append({'file':rel,'node':'_deny_start_ports','annotation_only_whole_module_inverse_exact':True,'entire_original_body_traps_and_all_tests_exact':True,'sha256':sha(W/rel)})
assert not subprocess.check_output(['git','-C',str(W),'diff','--name-only','--','src']).strip()
assert subprocess.check_output(['git','-C',str(W),'diff','--name-only','--','tests/unit/service/test_native_system_query_receiver.py']).strip()==b''
out={'grade':'SOURCE_WIP_TEST_HELPER_STATIC_NOT_N1_READY_OR_NATIVE','lease':'4add46df +Root annotation-only cofactor','census':'503e77a0','proof':rows,'product_and_original_113_receiver_bytes_unchanged':True,'static':'Full-config Ruff/check/format5 PASS, strictMypy5 PASS; initial preparation-only type/format errors corrected before any native','N1_new_test':'NOT_YET_AUTHORED; no native or readiness claim','systemclock_module_sha256':sha(W/'tests/support/recon_real_clock.py')}
p=Q/'SYSTEMCLOCK_HELPERS_INVERSE.json';p.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8',newline='\n');print(json.dumps({'sha256':sha(p),'rows':len(rows)},indent=2))
