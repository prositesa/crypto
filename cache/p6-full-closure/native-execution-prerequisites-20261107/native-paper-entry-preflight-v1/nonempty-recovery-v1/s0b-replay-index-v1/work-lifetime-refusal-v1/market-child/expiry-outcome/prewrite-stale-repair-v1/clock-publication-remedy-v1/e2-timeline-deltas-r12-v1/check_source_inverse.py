
from pathlib import Path
import ast,copy,hashlib,json,difflib
D=Path(__file__).parent
names=('primary_observed','primary_effect_receiver')
new_helpers={'_OriginalPreparationTimeline','_original_preparation_timeline','_mark_preparation','_preparation_codes','_record_preparation_entry','_arm_preparation_codes','_clear_preparation_codes','_finish_preparation_observer'}
new_calls={'_mark_preparation','_arm_preparation_codes','_clear_preparation_codes','_finish_preparation_observer'}
sha=lambda b:hashlib.sha256(b).hexdigest()
def key(call):
 return call.func.id if isinstance(call.func,ast.Name) else call.func.attr if isinstance(call.func,ast.Attribute) else ''
def instrument_call(call):
 return isinstance(call,ast.Call) and (key(call) in new_calls or isinstance(call.func,ast.Attribute) and isinstance(call.func.value,ast.Name) and call.func.value.id=='timeline')
class Project(ast.NodeTransformer):
 def visit_ClassDef(self,n):
  return None if n.name in new_helpers else self.generic_visit(n)
 def visit_FunctionDef(self,n):
  if n.name in new_helpers:return None
  for i in range(len(n.args.kwonlyargs)-1,-1,-1):
   if n.args.kwonlyargs[i].arg=='timeline':
    assert isinstance(n.args.kw_defaults[i],ast.Constant) and n.args.kw_defaults[i].value is None
    del n.args.kwonlyargs[i];del n.args.kw_defaults[i]
  stack=getattr(self,"stack",[]);self.stack=stack;stack.append(n.name)
  try:return self.generic_visit(n)
  finally:stack.pop()
 visit_AsyncFunctionDef=visit_FunctionDef
 def visit_Call(self,n):
  n.keywords=[x for x in n.keywords if x.arg!='timeline']
  return self.generic_visit(n)
 def visit_With(self,n):
  if len(n.items)==1 and isinstance(n.items[0].context_expr,ast.Call) and key(n.items[0].context_expr)=='_original_preparation_timeline':
   result=[]
   for child in n.body:
    v=self.visit(child)
    if isinstance(v,list):result+=v
    elif v is not None:result.append(v)
   return result
  return self.generic_visit(n)
 def visit_If(self,n):
  if isinstance(n.test,ast.Compare) and isinstance(n.test.left,ast.Name) and n.test.left.id=='timeline':
   assert ast.unparse(n.test)=='timeline is not None'
   return None
  if isinstance(n.test,ast.BoolOp) and isinstance(n.test.op,ast.Or) and isinstance(n.test.values[0],ast.Call) and key(n.test.values[0])=='_record_preparation_entry':
   assert len(n.test.values)==2;n.test=n.test.values[1]
  return self.generic_visit(n)
 def visit_Expr(self,n):
  if isinstance(n.value,ast.Call) and key(n.value) in {'_arm_preparation_codes','_clear_preparation_codes'}:
   keywords={x.arg:ast.unparse(x.value) for x in n.value.keywords}
   assert keywords=={'monitor':'monitor','fault_code':'code'}
   value='monitor.events.PY_START' if key(n.value)=='_arm_preparation_codes' else '0'
   return ast.parse('monitor.set_local_events(tool, code, '+value+')').body[0]
  if instrument_call(n.value):return None
  if isinstance(n.value,ast.Tuple) and any(instrument_call(x) for x in n.value.elts):
   old=[x for x in n.value.elts if not instrument_call(x)]
   assert len(old)==1
   n.value=old[0]
  return self.generic_visit(n)
 def visit_Assign(self,n):
  if len(n.targets)==1 and isinstance(n.targets[0],ast.Tuple) and [ast.unparse(x) for x in n.targets[0].elts]==['funding_code','timing_codes']:
   assert isinstance(n.value,ast.Tuple) and ast.unparse(n.value.elts[0])=='forecast.__code__'
   assert isinstance(n.value.elts[1],ast.Call) and key(n.value.elts[1])=='_preparation_codes'
   return ast.Assign(targets=[ast.Name(id='funding_code',ctx=ast.Store())],value=n.value.elts[0])
  if getattr(self,'stack',[])[-1:] == ['_observe_original_evaluate_fault'] and [ast.unparse(x) for x in n.targets]==['observation_failed','overflow']:
   assert isinstance(n.value,ast.Constant) and n.value.value is False
   return [ast.Assign(targets=[ast.Name(id=x,ctx=ast.Store())],value=ast.Constant(False)) for x in ('observation_failed','overflow')]
  return self.generic_visit(n)
 def visit_AnnAssign(self,n):
  if getattr(self,'stack',[])[-1:] == ['_original_funding_pair_facts'] and isinstance(n.target,ast.Name) and n.target.id=='facts' and isinstance(n.value,ast.Dict):
   return ast.Return(value=n.value)
  return self.generic_visit(n)
 def visit_Return(self,n):
  if getattr(self,'stack',[])[-1:] == ['_original_funding_pair_facts'] and isinstance(n.value,ast.Name) and n.value.id=='facts':return None
  return self.generic_visit(n)
results={};patches=[]
for name in names:
 oldb=(D/('original_'+name+'.py')).read_bytes();newb=(D/('candidate_'+name+'.py')).read_bytes()
 old,new=oldb.decode(),newb.decode();ot,nt=ast.parse(old),ast.parse(new)
 projected=Project().visit(copy.deepcopy(nt))
 assert ast.dump(projected,include_attributes=False)==ast.dump(ot,include_attributes=False),name
 oldnodes={n.name:n for n in ot.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
 newnodes={n.name:n for n in nt.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
 changed=[n for n in oldnodes if ast.dump(oldnodes[n],include_attributes=False)!=ast.dump(newnodes[n],include_attributes=False)]
 added=set(newnodes)-set(oldnodes)
 expected={'_prepare_original_primary_for_source_error'} if name=='primary_observed' else {'_fresh_actual_manual_funding','_observe_original_evaluate_fault','_original_funding_pair_facts','test_genuine_prewrite_metadata_stale_has_no_full_retires_and_recollects_current_decision','test_genuine_stale_refusal_matrix_retires_without_recollection'}
 assert set(changed)==expected
 assert added==(set() if name=='primary_observed' else new_helpers)
 # Raw inverse outside precisely projected function blocks and additive helper block.
 s=new
 if added:
  lines=s.splitlines(keepends=True);starts=[0]
  for line in lines:starts.append(starts[-1]+len(line))
  begin=newnodes['_OriginalPreparationTimeline'].lineno-1;end=newnodes['_fresh_actual_manual_funding'].lineno-1
  s=s[:starts[begin]]+s[starts[end]:]
 for n in changed:
  cur=next(x for x in ast.parse(s).body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==n)
  seg=ast.get_source_segment(s,cur);s=s.replace(seg,ast.get_source_segment(old,oldnodes[n]),1)
 assert s.encode()==oldb,name
 if name=='primary_observed':
  original=oldnodes['_prepare_original_primary_for_source_error'];candidate=newnodes[original.name]
  assert all(ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False) for a,b in zip(original.body[:3],candidate.body[:3]))
 else:
  for testname in ('test_genuine_prewrite_metadata_stale_has_no_full_retires_and_recollects_current_decision','test_genuine_stale_refusal_matrix_retires_without_recollection'):
   test=newnodes[testname]
   assert len(test.body)==3 and isinstance(test.body[0],ast.Expr) and isinstance(test.body[0].value,ast.Constant)
   scenario=test.body[1];run=test.body[2]
   assert isinstance(scenario,ast.AsyncFunctionDef) and scenario.name=='scenario'
   assert isinstance(run,ast.Expr) and ast.unparse(run.value)=='asyncio.run(scenario())'
   assert not any(isinstance(c,ast.Call) and ast.unparse(c.func)=='asyncio.run' for c in ast.walk(scenario))
  arm=newnodes['_arm_preparation_codes'];clear=newnodes['_clear_preparation_codes']
  assert ast.unparse(arm.body[0])=='monitor.set_local_events(tool, fault_code, monitor.events.PY_START)'
  assert ast.unparse(clear.body[-1])=='monitor.set_local_events(tool, fault_code, 0)'
  n='_one_original_decision_commit'
  assert ast.get_source_segment(old,oldnodes[n])==ast.get_source_segment(new,newnodes[n])
  scope=json.loads((D.parent/'genuine-timeline-repair-r7-v1/SOURCE_SCOPE_AND_COVERAGE_PROOF.json').read_text(encoding='utf-8'))
  for n in scope['original_negative_helper_bodies_unchanged']:
   assert ast.get_source_segment(old,oldnodes[n])==ast.get_source_segment(new,newnodes[n])
  cls=newnodes['_OriginalPreparationTimeline'];text=ast.get_source_segment(new,cls)
  assert 'len(self.rows) >= 24' in text and '-(1 << 63)' in text
  assert not any(x in text for x in ('perf_counter','now_utc_ns','deadline'))
  captures=[n for n in ast.walk(nt) if isinstance(n,ast.Attribute) and n.attr=='monotonic_ns']
  beforecaptures=[n for n in ast.walk(ot) if isinstance(n,ast.Attribute) and n.attr=='monotonic_ns']
  assert len(captures)-len(beforecaptures)==2
 compile(nt,'<R12-source-metadata-only-NOT-EXECUTED>','exec')
 results[name]={'original_sha256':sha(oldb),'candidate_sha256':sha(newb),'only_changed_original_defs':changed,'only_added_defs':sorted(added),'whole_AST_projection_exact':True,'whole_RAW_inverse_exact':True}
 logical='tests/unit/service/test_native_paper_'+name+'.py'
 patches.append(''.join(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+logical,tofile='b/'+logical)))
proof={'status':'PASS_SOURCE_ONLY_EXACT_AST_RAW_INVERSE_ORACLES_UNRUN','files':results,'observed_first3_deadline':'EXACT','original_one_decide_Unitapproval_Task_commit_Stale_driver':'BYTE_EXACT','original16negativehelpers':'BYTE_EXACT','all_original_fresh_Writer_census_financial_age_and_faultrow_oracles':'AST_EXACT_AFTER_ONLY_MEASUREMENT_PROJECTION','ordered_tuple_projections':['funding_code computed first, then additive timing-code capture','original monitor arm before additive arm','additive masks cleared before original mask clear'],'constant_flag_initialization':'False singleton assigned observation_failed then overflow, same order/value/no effects; split by projection','Clock':'one bound callback retained per3preparations, diagnostic reads only; no deadline resampling; max24 bounded relative rows; no absolute/raw financial output','callback':'existing tool only; capture/decide held original code metadata + assertions on code/alias/maskretirement; old fault branch uses actual selected point only','runtime':'UNRUN','no_cure_performance_or_acceptance':True}
(D/'SOURCE_INVERSE_PROOF.json').write_bytes((json.dumps(proof,indent=2)+'\n').encode())
(D/'MEASUREMENT_ONLY.patch').write_bytes(''.join(patches).encode())
print(json.dumps({'proof':sha((D/'SOURCE_INVERSE_PROOF.json').read_bytes()),'patch':sha((D/'MEASUREMENT_ONLY.patch').read_bytes()),'files':results}))
