from pathlib import Path
import ast,collections,copy,hashlib,json,subprocess
R=Path(__file__).resolve().parent;S=R/'shadow';B=R/'before';P=R.parent
paths=[row['path'] for row in json.loads((R/'SOURCE_PATHS.json').read_text())];base='e191dd12a31089c465ce56c54016e378a58c9b56'
h=lambda b:hashlib.sha256(b).hexdigest();dump=lambda n:ast.dump(n,include_attributes=False)
def text(root,rel):return (root/rel).read_text(encoding='utf-8')
def tree(root,rel):return ast.parse((root/rel).read_bytes(),filename=rel)
def defs(root,rel):return {n.name:n for n in tree(root,rel).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
def decl(root,rel,key):
 for n in tree(root,rel).body:
  if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==key for t in n.targets):return n
  if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id==key:return n
 raise KeyError(key)
def expression(root,rel,key):return decl(root,rel,key).value
allowed={paths[0]:{'brain_composed_native_findings','router_role_main'},paths[1]:{'_b6_export','run_brain_composed_fixture'},paths[2]:{'CorpusCase','prepare_case','runner_worker','helper_connection','_b6_worker','_b6_start_worker','native_composed_case'},paths[3]:{'write_fake'},paths[4]:{'_Plan','_config','main'},paths[5]:set(),paths[8]:{'_grammar_data'}}
rows=[]
for rel,changed in allowed.items():
 a,b=defs(B,rel),defs(S,rel)
 held=[];actual_changed=[];missing=[]
 for key,node in a.items():
  if key not in b:missing.append(key)
  elif dump(node)==dump(b[key]):held.append(key)
  else:actual_changed.append(key)
 assert not missing,(rel,missing)
 assert set(actual_changed)<=changed,(rel,actual_changed,changed)
 rows.append({'path':rel,'old_definitions':len(a),'unchanged_definitions':len(held),'unchanged_names':held,'changed_names':actual_changed,'permitted_changed_names':sorted(changed),'missing':missing})
# Exact inverse of the only ordinary router report label change.
rel=paths[0];a=defs(B,rel)['router_role_main'];b=copy.deepcopy(defs(S,rel)['router_role_main'])
class Label(ast.NodeTransformer):
 def visit_Constant(self,n):
  if n.value=='NATIVE_BRAIN_B6_COMPOSED_REGULAR_CALLS_SECURITY_ONLY':return ast.copy_location(ast.Constant(value='NATIVE_BRAIN_B6_COMPOSED_TWO_CASES_ONLY'),n)
  return n
assert dump(a)==dump(Label().visit(b))
# Original Root lifetime remains exact after inverse of doc/scenario declaration only.
rel=paths[1];a=defs(B,rel)['run_brain_composed_fixture'];b=copy.deepcopy(defs(S,rel)['run_brain_composed_fixture'])
class OriginalRootLoop(ast.NodeTransformer):
 def visit_Expr(self,n):
  if isinstance(n.value,ast.Constant) and isinstance(n.value.value,str) and n.value.value.startswith('Eighteen ordinary calls with public security controls'):
   return copy.deepcopy(a.body[0])
  return self.generic_visit(n)
 def visit_For(self,n):
  self.generic_visit(n)
  if isinstance(n.iter,ast.Name) and n.iter.id=='B6_SCENARIOS':n.iter=ast.Tuple(elts=[ast.Constant('S01'),ast.Constant('S09')],ctx=ast.Load())
  return n
 def visit_Call(self,n):
  if isinstance(n.func,ast.Name) and n.func.id=='list' and len(n.args)==1 and isinstance(n.args[0],ast.Name) and n.args[0].id=='B6_SCENARIOS':return ast.List(elts=[ast.Constant('S01'),ast.Constant('S09')],ctx=ast.Load())
  return self.generic_visit(n)
assert dump(a)==dump(OriginalRootLoop().visit(b))
# _b6_export has only the closed tests/input set extension.
a=defs(B,rel)['_b6_export'];b=copy.deepcopy(defs(S,rel)['_b6_export'])
old_set=next(n.value for n in ast.walk(a) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='tests')
for n in ast.walk(b):
 if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='tests':n.value=copy.deepcopy(old_set)
assert dump(a)==dump(b)
role_modes=expression(S,rel,'ROLE_LIBRARY_MODES');assert dump(decl(B,rel,'ROLE_LIBRARY_MODES'))==dump(decl(S,rel,'ROLE_LIBRARY_MODES'));assert len(ast.literal_eval(role_modes))==22
assert ast.literal_eval(expression(S,rel,'ROLE_SECONDS'))==180
for key in ['ROLE_REQUIRED_SOURCE','ROLE_PRECONDITIONS','ROLE_ORACLE_AST_SHA256','ADV12_ORACLE_AST_SHA256']:
 assert dump(decl(B,rel,key))==dump(decl(S,rel,key)),key
# Actual partial-allocation finalizers and detach-before-close controls, never old R2 replacements.
rel=paths[2];before=defs(B,rel);after=defs(S,rel)
try_old=next(n for n in before['_b6_start_worker'].body if isinstance(n,ast.Try));try_new=next(n for n in after['_b6_start_worker'].body if isinstance(n,ast.Try));assert dump(ast.Module(body=try_old.finalbody,type_ignores=[]))==dump(ast.Module(body=try_new.finalbody,type_ignores=[]))
old_final=next(n for n in before['native_composed_case'].body if isinstance(n,ast.Try)).finalbody
new_final=copy.deepcopy(next(n for n in after['_native_composed_security_case'].body if isinstance(n,ast.Try)).finalbody)
class RemoveOnlyNewLogFDs(ast.NodeTransformer):
 def visit_Tuple(self,n):
  self.generic_visit(n);n.elts=[el for el in n.elts if not (isinstance(el,ast.Starred) and isinstance(el.value,ast.Call) and isinstance(el.value.func,ast.Attribute) and isinstance(el.value.func.value,ast.Name) and el.value.func.value.id=='log_fds' and el.value.func.attr=='values')];return n
assert dump(ast.Module(body=old_final,type_ignores=[]))==dump(RemoveOnlyNewLogFDs().visit(ast.Module(body=new_final,type_ignores=[])))
old_detaches=[n for n in ast.walk(before['_b6_start_worker']) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Tuple) and any(isinstance(el,ast.Name) and el.id=='closing' for el in n.targets[0].elts)]
new_detaches=[n for n in ast.walk(after['_b6_start_worker']) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Tuple) and any(isinstance(el,ast.Name) and el.id=='closing' for el in n.targets[0].elts)]
assert [dump(x) for x in old_detaches]==[dump(x) for x in new_detaches]
finish_detach=next(n for n in ast.walk(before['native_composed_case']) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Tuple) and ast.unparse(n.targets[0])=='(closing, finish_read)')
assert any(dump(n)==dump(finish_detach) for n in ast.walk(after['_native_composed_security_case']))
# Actual e191 real-pipe test and native descriptor identity helper held exactly.
rel=paths[8];a,b=defs(B,rel),defs(S,rel)
for key in ['_descriptor_identity','test_partial_worker_pipe_acquisition_retires_the_first_owned_pair']:assert dump(a[key])==dump(b[key])
# Every R2-only security/ordinary control keeps its original AST; every R3-only control also held.
control_held={}
for packet in ['b6-security-controls-r2','b6-call-scenarios-r3']:
 frozen=defs(P/packet/'source',rel);held=[]
 for key,node in frozen.items():
  if key=='_grammar_data':continue
  assert key in b and dump(node)==dump(b[key]),(packet,key)
  held.append(key)
 control_held[packet]=held
# Real runner/client ready handshake precedes actual UTC run bracket; scan precedes summary.
rel=paths[2];runner=after['runner_worker'];source=text(S,rel);runner_src=ast.get_source_segment(source,runner)
assert runner_src.index('if ready is not None:')<runner_src.index('clock_reads["before_run_utc_ns"]')<runner_src.index('await runner.run(')<runner_src.index('clock_reads["after_run_utc_ns"]')
worker_src=ast.get_source_segment(source,after['_b6_worker']);assert worker_src.index('value.model_dump(mode="json")')<worker_src.index('security.serialize_result_read(')<worker_src.index('regular_result_summary(')
assert 'else {"reason": value.reason.value, "detail_code": value.detail_code}' in worker_src
refusal=defs(S,'src/trader_harness/supervisor/runner.py')['AdmissionRefusal'];assert [n.target.id for n in refusal.body if isinstance(n,ast.AnnAssign)]==['reason','detail_code']
# Frozen optional fake mode and its old defaults are carried byte-for-byte from R2.
r2manifest=json.loads((P/'b6-security-controls-r2/MANIFEST.json').read_text());r2hash={row['path']:row['after_sha256'] for row in r2manifest['source_paths']}
for rel in paths[3:8]:assert h((S/rel).read_bytes())==r2hash[rel],rel
assert len(defs(B,paths[5]))==39
# Independent corpus/finite declaration agreement, without importing any project module.
scenarios=ast.literal_eval(expression(S,paths[9],'REGULAR_CALL_SCENARIOS'));root_scenarios=ast.literal_eval(expression(S,paths[1],'B6_SCENARIOS'));oracle=ast.literal_eval(expression(S,paths[0],'_BRAIN_COMPOSED_EXPECTATIONS'));scaffold_scenarios=ast.literal_eval(expression(S,paths[8],'SCENARIOS'));assert tuple(oracle)==scenarios==root_scenarios==scaffold_scenarios and len(scenarios)==18
corpus=[]
for scenario in scenarios:
 files=list((S/'tests/fixtures/brain/claude_cli').glob(scenario.lower()+'-*.json'));assert len(files)==1;body=json.loads(files[0].read_text());assert body['input']['kind']=='call' and body['input']['stop'] is None
 expected=(body['expect']['reason'],body['expect']['detail_code'],body['input']['exit_code'],body['input']['signal']);assert oracle[scenario]==expected;corpus.append({'path':files[0].relative_to(S).as_posix(),'sha256':h(files[0].read_bytes()),'expectation':expected})
fixture_pin=ast.literal_eval(expression(S,paths[1],'B6_FIXTURE_SHA256'));assert fixture_pin==h((S/paths[2]).read_bytes())
# Every changed tree path is one of the ten declared paths; old outside source bytes held.
listing=subprocess.run(['git','-C','C:/Users/NSDAA/CRYPTO','ls-tree','-r','-z',base],capture_output=True,check=True).stdout
base_blobs={}
for row in listing.split(b'\0'):
 if not row:continue
 meta,path=row.split(b'\t',1);mode,kind,blob=meta.decode().split();
 if kind=='blob':base_blobs[path.decode()]=blob
changed=[];missing=[]
for rel,blob in base_blobs.items():
 p=S/rel
 if not p.exists():missing.append(rel);continue
 data=p.read_bytes();actual_blob=hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
 if blob!=actual_blob:changed.append(rel)
new=[p.relative_to(S).as_posix() for p in S.rglob('*.py') if p.relative_to(S).as_posix() not in base_blobs]
assert not missing,missing
assert set(changed)|set(new)==set(paths),(changed,new)
result={'format':'p7.b6.r23.outside-AST-contract-proof.v1','base_git':base,'old_outside_definitions':rows,'original_router_label_inverse_AST_held':True,'original_Root_run_inverse_AST_held':True,'Root_export_only_closed_set_extended':True,'Role22_Source_required_preconditions_oracle_pins_held':True,'Root180s_held':True,'actual_start_worker_finally_AST_held':True,'actual_case_finally_AST_held_except_new_logFDs':True,'actual_detach_before_close_AST_held':True,'actual_real_pipe_regression_and_descriptor_helper_AST_held':True,'frozen_packet_controls_AST_held':control_held,'actual_guard_client_runner_ready_precedes_run_bracket':True,'actual_full_result_scan_precedes_summary':True,'AdmissionRefusal_actual_fields':['reason','detail_code'],'R2_optional_modes_source5_byte_held':True,'old_test_fakecli_definitions_held':39,'case_scenario_count':18,'corpus':corpus,'fixture_sha256':fixture_pin,'tree_export_base_paths':len(base_blobs),'changed_existing_paths':changed,'new_paths':new,'outside_path_bytes_held':True,'runtime_executed':False,'static_proof_is_not_runtime_authority':True}
(R/'AST_CONTRACT_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'outsideAST':'GREEN','actualFDcontracts':'HELD','actualFaultRegression':'HELD','old39fakecli':'HELD','source_paths':len(paths),'corpus':len(corpus),'oldtreefiles':len(base_blobs),'fixture':fixture_pin},indent=2))
