
from pathlib import Path
import ast,copy,json,hashlib,difflib
D=Path(__file__).parent
changed_receiver={'_arm_preparation_codes','_clear_preparation_codes','_finish_preparation_observer','_observe_original_evaluate_fault'}
class Project(ast.NodeTransformer):
 def visit_ClassDef(self,n):return None if n.name=='_OriginalReturnCause' else self.generic_visit(n)
 def visit_FunctionDef(self,n):
  if n.name=='_make_return_cause':return None
  stack=getattr(self,'stack',[]);self.stack=stack;stack.append(n.name)
  for i in range(len(n.args.kwonlyargs)-1,-1,-1):
   if n.args.kwonlyargs[i].arg in ('returns','expected') and n.name in changed_receiver:
    assert isinstance(n.args.kw_defaults[i],ast.Constant) and n.args.kw_defaults[i].value is None
    del n.args.kwonlyargs[i];del n.args.kw_defaults[i]
  try:return self.generic_visit(n)
  finally:stack.pop()
 visit_AsyncFunctionDef=visit_FunctionDef
 def visit_ImportFrom(self,n):
  removals={'trader.risk.memory_store':{'CashBudgetRejected','Committed'},'trader_domain.risk_intent':{'TradeIntent'},'types':{'FrameType'}}
  n.names=[a for a in n.names if a.name not in removals.get(n.module,set())]
  return n
 def visit_Call(self,n):
  n.keywords=[k for k in n.keywords if k.arg not in ('expected','returns')]
  return self.generic_visit(n)
 def visit_If(self,n):
  if getattr(self,'stack',[])[-1:] and self.stack[-1] in changed_receiver and ast.unparse(n.test)=='returns is not None':
   assert len(n.body)==1 and isinstance(n.body[0],ast.Expr) and isinstance(n.body[0].value,ast.Call) and isinstance(n.body[0].value.func,ast.Attribute) and isinstance(n.body[0].value.func.value,ast.Name) and n.body[0].value.func.value.id=='returns'
   return None
  return self.generic_visit(n)
 def visit_Assign(self,n):
  if getattr(self,'stack',[])[-1:]==['_observe_original_evaluate_fault'] and len(n.targets)==1 and isinstance(n.targets[0],ast.Tuple) and [ast.unparse(x) for x in n.targets[0].elts]==['funding_code','timing_codes','returns']:
   assert isinstance(n.value,ast.Tuple) and ast.unparse(n.value.elts[2])=='_make_return_cause(expected)'
   n.targets[0].elts=n.targets[0].elts[:2];n.value.elts=n.value.elts[:2]
  return self.generic_visit(n)
sha=lambda b:hashlib.sha256(b).hexdigest()
results={};patch=[]
for name in ('primary_observed','primary_effect_receiver'):
 oldb=(D/('original_'+name+'.py')).read_bytes();newb=(D/('candidate_'+name+'.py')).read_bytes();old,new=oldb.decode(),newb.decode()
 ot,nt=ast.parse(old),ast.parse(new);projected=Project().visit(copy.deepcopy(nt))
 assert ast.dump(projected,include_attributes=False)==ast.dump(ot,include_attributes=False),name
 o={n.name:n for n in ot.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))};n={x.name:x for x in nt.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
 changed=[k for k in o if ast.dump(o[k],include_attributes=False)!=ast.dump(n[k],include_attributes=False)]
 assert set(changed)==({'_prepare_original_primary_for_source_error'} if name=='primary_observed' else changed_receiver)
 s=new
 if name=='primary_effect_receiver':
  start=n['_OriginalReturnCause'].lineno-1;end=n['_OriginalPreparationTimeline'].lineno-1
  lines=s.splitlines(keepends=True);offset=[0]
  for line in lines:offset.append(offset[-1]+len(line))
  s=s[:offset[start]]+s[offset[end]:]
  s=s.replace('from trader.risk.memory_store import CashBudgetRejected, Committed, InvalidCommit, Stale, _Root','from trader.risk.memory_store import InvalidCommit, Stale, _Root',1).replace('from trader_domain.risk_intent import RiskBook, TradeIntent','from trader_domain.risk_intent import RiskBook',1).replace('    from types import CodeType, FrameType','    from types import CodeType',1)
  for k in ('_one_original_decision_commit','_observe_original_decision_step'):
   assert ast.get_source_segment(old,o[k])==ast.get_source_segment(new,n[k])
  for testname in ('test_genuine_prewrite_metadata_stale_has_no_full_retires_and_recollects_current_decision','test_genuine_stale_refusal_matrix_retires_without_recollection'):
   assert ast.get_source_segment(old,o[testname])==ast.get_source_segment(new,n[testname])
  rootflags=next(x for x in n['_OriginalReturnCause'].body if isinstance(x,ast.FunctionDef) and x.name=='_root_flags')
  assert isinstance(rootflags.body[0],ast.If) and isinstance(rootflags.body[0].body[0],ast.Return)
  text=ast.get_source_segment(new,rootflags)
  assert all('"'+k+'"' in text for k in ('head','books','receipts','contexts','records','clock','market','head_equal'))
  whole=ast.get_source_segment(new,n['_OriginalReturnCause'])
  assert not any(k in whole for k in ('monotonic_ns','now_utc_ns','perf_counter','model_dump','content_hash','repr('))
 else:
  assert all(ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False) for a,b in zip(o['_prepare_original_primary_for_source_error'].body[:3],n['_prepare_original_primary_for_source_error'].body[:3]))
 for k in changed:
  current=next(x for x in ast.parse(s).body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name==k)
  s=s.replace(ast.get_source_segment(s,current),ast.get_source_segment(old,o[k]),1)
 assert s.encode()==oldb,name
 compile(nt,'<R13-metadata-only-NOT-EXECUTED>','exec')
 logical='tests/unit/service/test_native_paper_'+name+'.py'
 patch.append(''.join(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+logical,tofile='b/'+logical)))
 results[name]={'original_sha256':sha(oldb),'candidate_sha256':sha(newb),'changed_old_defs':changed,'AST_projection_exact':True,'RAW_inverse_exact':True}
proof={'status':'PASS_WHOLE_SOURCE_SCOPE_RAW_AST_INVERSE_BEFORE_STATIC','files':results,'original_first3_deadline':'BYTE/AST_EXACT','all_test_signatures_fixture_defaults_runners_and_oracles':'BYTE_EXACT','original_one_decide_Task_Unitapproval_commit_Stale_driver_and_existing_bounded_step_formatter':'BYTE_EXACT','no_new_timeline_Clock_capture_getter_producer_call_retry_or_authority':True,'Task_metadata':'Root-approved single retained asyncio.current_task callable atcontext; callback usesheldlookup, unknown on no-loop/error','only_new_masks':'Same original tool, PY_RETURN original_decide/_commit/NativeRepo._capture_root; before masks restored before originalclear, Code/alias/callback retirement checks','root_data':'Only direct original_decide caller +heldrepo, then exactRoottypes, 7fixedidentityflags/headEqual fromreturned/localRoot. No freshrootread.','runtime':'UNRUN'}
(D/'SOURCE_SCOPE_INVERSE_PROOF.json').write_bytes((json.dumps(proof,indent=2)+'\n').encode())
(D/'RETURN_CAUSE_ONLY.patch').write_bytes(''.join(patch).encode())
print(json.dumps({'proof':sha((D/'SOURCE_SCOPE_INVERSE_PROOF.json').read_bytes()),'patch':sha((D/'RETURN_CAUSE_ONLY.patch').read_bytes()),'files':results}))
