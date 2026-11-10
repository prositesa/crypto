import ast,copy,hashlib,json,pathlib,subprocess,sys
W=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-paper-operating-recovery')
E=pathlib.Path(r'C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1').resolve()
E=pathlib.Path('\\\\?\\'+str(E))/'current-bridge-source-v1'/'review-remedy-v1'
BASE='9e2297c15a35f0feb91e7c0eba549faaac7d52c8'
FILES=['src/trader/risk/__init__.py','src/trader/sys/service/paper_financial_source.py','src/trader/sys/service/paper_recovery.py','src/trader/sys/service/paper_runtime.py','src/trader/store/repos/paper.py','src/trader/risk/native_paper.py','src/trader/recon/recovery.py','src/trader/risk/paper_prepared.py','tests/unit/service/test_native_paper_operating_recovery.py']
NEW_NAMES={'NativePaperRecoveryOperations','_OperatingRecoveryPending','_bind_operating_execution','_check_native_operating_recovery','_issue_operating_cut','_make_native_operating_recovery_completion','_make_operating_runtime_declaration','_operating_definition','_operating_execution_current','_operating_observed','_operating_pending_current','_operating_pending_issued','_operating_preparation_data','_operating_runtime_baseline','_operating_work_inputs','_read_native_operating_recovery','_read_operating_recovery','_restore_operating_async','_restore_operating_owned','_retire_operating_recovery','_run_operating','operating_state_unit','restore_operating_risk','restore_operating_state','test_actual_operating_bridge_reads_genesis_without_inventing_completed_primary','test_actual_operating_runtime_requires_original_constructor_before_callback','test_operating_capture_defining_origin_before_source_consumer','test_operating_runtime_defining_completion_before_callbacks'}
NEW_ROLES={'_DECLARE_NATIVE_OPERATING_RECOVERY','_NATIVE_OPERATING_RECOVERY_CANONICAL','_OperatingRecoveryPending','_check_native_operating_recovery','_declare_operating_preparation','_declare_operating_runtime','_operating_preparation_current','_operating_preparation_data','_operating_runtime_baseline','_operating_runtime_operations','_operating_work_inputs','_read_native_operating_recovery','_restore_operating_async'}
D=lambda n:ast.dump(n,include_attributes=False)
def operating(n):return 'operating_' in D(n) or "id='operating'" in D(n)
def scope_nodes(tree,prefix=''):
 out={}
 for n in tree.body:
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
   name=prefix+n.name;out[name]=n
   if isinstance(n,ast.ClassDef):out.update(scope_nodes(n,name+'.'))
 return out
class Inverse(ast.NodeTransformer):
 def __init__(self,name):self.name=name
 def visit_BoolOp(self,n):
  self.generic_visit(n)
  if self.name in {'NativePaperWork.__init__','NativePaperWork._issued','_make_system_execution_originals'}:
   n.values=[v for v in n.values if not operating(v) and not (isinstance(n.op,ast.Or) and isinstance(v,ast.Constant) and v.value is False)]
   if not n.values:return ast.Constant(value=False)
   if len(n.values)==1:return n.values[0]
  return n
 def visit_Compare(self,n):
  self.generic_visit(n)
  if self.name in {'_NativePaperIssuer.canonical','_make_native_paper_issuer'} and isinstance(n.left,ast.Name) and n.left.id=='name' and len(n.comparators)==1 and isinstance(n.comparators[0],ast.Set):
   if {getattr(e,'value',None) for e in n.comparators[0].elts}=={'_native_system_context','_NATIVE_OPERATING_RECOVERY_CANONICAL','_DECLARE_NATIVE_OPERATING_RECOVERY'}:
    return ast.Compare(n.left,[ast.Eq()],[ast.Constant('_native_system_context')])
  return n
 def visit_If(self,n):
  if self.name=='NativePaperWork.check' and operating(n.test):return []
  if self.name=='PaperRepository._publish_native_decision' and isinstance(n.test,ast.Compare) and isinstance(n.test.left,ast.Name) and n.test.left.id=='operating':
   return [self.visit(x) for x in n.orelse]
  if self.name=='NativePaperRuntime._observe' and (operating(n.test) or ('attr=\'STATE\'' in D(n.test) and operating(ast.Module(body=n.body,type_ignores=[])))):
   out=[]
   for x in n.orelse:
    y=self.visit(x)
    out.extend(y if isinstance(y,list) else [y])
   return out
  if self.name=='NativePaperFinancialSource.quiesce_economic' and operating(n.test):return []
  return self.generic_visit(n)
 def visit_For(self,n):
  if self.name=='NativePaperFinancialSource.close' and operating(n.target):return []
  return self.generic_visit(n)
 def visit_Assign(self,n):
  if self.name=='_make_system_execution_originals' and any(getattr(x,'id',None)=='operating_closures' for x in n.targets):return []
  if self.name=='NativePaperWork.__init__' and any(operating(x) for x in n.targets):return []
  if self.name=='PaperRepository._publish_native_decision' and any(isinstance(x,ast.Name) and x.id=='operating' for x in n.targets):return []
  if self.name=='NativePaperFinancialSource.quiesce_economic' and any(isinstance(x,ast.Name) and x.id in {'binding','operating_tasks'} for x in n.targets):return []
  if self.name=='NativePaperFinancialSource.close' and operating(n):return []
  return self.generic_visit(n)
 def visit_AnnAssign(self,n):
  if self.name=='NativePaperWork.__init__' and operating(n.target):return []
  return self.generic_visit(n)
 def visit_Call(self,n):
  self.generic_visit(n)
  if self.name=='NativePaperWork.__init__':n.keywords=[x for x in n.keywords if x.arg not in {'operating_state','operating_deadline_ns'}]
  return n
 def visit_Tuple(self,n):
  self.generic_visit(n)
  if self.name=='_make_system_execution_originals':n.elts=[x for x in n.elts if not (isinstance(x,ast.Constant) and x.value in NEW_ROLES)]
  if self.name=='_make_native_paper_issuer':
   n.elts=[x for x in n.elts if not (isinstance(x,ast.Tuple) and x.elts and isinstance(x.elts[0],ast.Constant) and x.elts[0].value in NEW_ROLES)]
  return n

def reverse_function(fn,name):
 fn=copy.deepcopy(fn)
 if name=='NativePaperWork.__init__':
  pairs=[(a,d) for a,d in zip(fn.args.kwonlyargs,fn.args.kw_defaults,strict=True) if a.arg not in {'operating_state','operating_deadline_ns'}]
  fn.args.kwonlyargs=[a for a,d in pairs];fn.args.kw_defaults=[d for a,d in pairs]
 fn=Inverse(name).visit(fn)
 return ast.fix_missing_locations(fn)
def class_inverse(node,old,qual):
 node=copy.deepcopy(node); old_names={getattr(n,'name',None):n for n in old.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))};out=[]
 for n in node.body:
  if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
   if n.name in NEW_NAMES:continue
   n=reverse_function(n,qual+'.'+n.name)
  elif isinstance(n,ast.AnnAssign):
   field=getattr(n.target,'id',None)
   if qual in {'_RuntimeBinding','_WorkCapture'} and field and field.startswith('operating_'):continue
   if qual=='NativePaperRecoveryCut' and field=='venues':
    n=next(copy.deepcopy(x) for x in old.body if isinstance(x,ast.AnnAssign) and getattr(x.target,'id',None)=='venues')
  out.append(n)
 node.body=out;return node
records=[];fail=[]
for f in FILES:
 old_raw=subprocess.check_output(['git','show',BASE+':'+f],cwd=W);raw=(W/f).read_bytes()
 a=scope_nodes(ast.parse(old_raw.decode('utf-8')));b=scope_nodes(ast.parse(raw.decode('utf-8')))
 exact=[];inverse=[];bad=[]
 for name,old in a.items():
  cur=b.get(name)
  if cur is None:bad.append(name+':REMOVED');continue
  if D(old)==D(cur):exact.append(name);continue
  restored=class_inverse(cur,old,name) if isinstance(old,ast.ClassDef) else reverse_function(cur,name)
  if D(restored)==D(old):inverse.append(name)
  else:
   bad.append(name)
   (E/(f.replace('/','_')+'.'+name+'.inverse.ast')).write_text(D(restored),encoding='utf-8')
   (E/(f.replace('/','_')+'.'+name+'.old.ast')).write_text(D(old),encoding='utf-8')
 
 if f in {'src/trader/risk/__init__.py','src/trader/risk/paper_prepared.py'}:assert raw.startswith(old_raw)
 record={'path':f,'old_sha256':hashlib.sha256(old_raw).hexdigest(),'current_sha256':hashlib.sha256(raw).hexdigest(),'old_named_definitions':len(a),'exact':exact,'inverse':inverse,'fail':bad,'new':[n for n in b if n not in a]}
 records.append(record);fail.extend(f+':'+n for n in bad)
 print(f,'old',len(a),'exact',len(exact),'inverse',inverse,'FAIL',bad)
# Actual old top-level inputs are checked separately from function inverses.
def top_inputs(tree):
 out={}
 for node in tree.body:
  if isinstance(node,(ast.Assign,ast.AnnAssign)):
   targets=node.targets if isinstance(node,ast.Assign) else [node.target]
   key=tuple(x.id for target in targets for x in ast.walk(target) if isinstance(x,ast.Name))
   out[key]=node
 return out
class ReverseInventories(ast.NodeTransformer):
 def visit_Tuple(self,node):
  self.generic_visit(node)
  node.elts=[x for x in node.elts if not (isinstance(x,ast.Constant) and x.value=='_restore_operating_async') and not (isinstance(x,ast.Tuple) and x.elts and isinstance(x.elts[0],ast.Constant) and x.elts[0].value=='_OperatingRecoveryPending')]
  return node
module_inputs=[]
for filename in FILES:
 older=ast.parse(subprocess.check_output(['git','show',BASE+':'+filename],cwd=W).decode('utf-8'));newer=ast.parse((W/filename).read_text(encoding='utf-8'))
 old_inputs,new_inputs=top_inputs(older),top_inputs(newer);bad=[]
 for key,value in old_inputs.items():
  if key not in new_inputs:bad.append(str(key)+':REMOVED');continue
  restored=ReverseInventories().visit(copy.deepcopy(new_inputs[key]))
  if D(value)!=D(restored):bad.append(str(key))
 assert not bad,(filename,bad)
 module_inputs.append({'path':filename,'old_assignments':len(old_inputs),'all_old_exact_or_two_declared_inventory_rows':True,'new_assignments':[list(x) for x in new_inputs if x not in old_inputs]})
(E/'MODULE_INPUT_QUALIFICATION.json').write_text(json.dumps(module_inputs,indent=2)+'\n',encoding='utf-8')
# Old literal harness is held, and selectors are AST data without importing tests.
test=ast.parse((W/FILES[-1]).read_text(encoding='utf-8'));selectors=[];reserved=[];cases=0
for n in test.body:
 if isinstance(n,ast.FunctionDef) and n.name.startswith('test_'):
  count=1
  for d in n.decorator_list:
   if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
    names=ast.literal_eval(d.args[0]); names=names.split(',') if isinstance(names,str) else names
    if any(x.strip()=='request' for x in names):reserved.append(n.name)
    count*=len(ast.literal_eval(d.args[1]))
  selectors.append({'name':n.name,'cases':count});cases+=count
old_tree=ast.parse(subprocess.check_output(['git','show',BASE+':'+FILES[-1]],cwd=W).decode('utf-8'))
def constant(tree,name):return next(D(n) for n in tree.body if isinstance(n,ast.Assign) and any(getattr(x,'id',None)==name for x in n.targets))
old_harness=constant(test,'_COLD_RECOVERY_ORIGIN')==constant(old_tree,'_COLD_RECOVERY_ORIGIN')
assert old_harness and not reserved and cases==38
proof={'base':BASE,'kind':'SOURCE_ONLY_STDLIB_AST_NO_IMPORT_NO_TEST','records':records,'old_harness_exact':old_harness,'selectors':selectors,'expanded_cases':cases,'reserved_request':reserved,'failures':fail,'all_old_named_definition_inverses':not fail,'known_acceptance_debt':['all38UNRUN','actual completed PRIMARY/effect receiver missing','true operating worker-positive/cancel/barrier controls blocked by actual producer','midnight/default consumer/native/default gates OPEN']}
(E/'SOURCE_INVERSE.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
if fail:sys.exit(1)