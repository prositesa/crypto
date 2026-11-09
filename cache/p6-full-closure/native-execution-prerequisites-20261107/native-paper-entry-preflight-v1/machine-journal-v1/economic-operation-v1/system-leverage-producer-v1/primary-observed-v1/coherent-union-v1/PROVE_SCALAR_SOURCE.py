import ast,copy,hashlib,json,subprocess
from pathlib import Path
BASE='b707423af'
FILES={
'src/trader/sys/service/paper_financial_source.py': ['NativePaperFinancialSource._run_economic','NativePaperFinancialSource.enroll_economic','_economic_worker_current','_economic_operation_current'],
'src/trader/store/repos/paper.py':['PaperRepository._verify_native_return','PaperRepository._publish_native_journal','PaperRepository._publish_native_decision','PaperRepository._consume','PaperRepository._check_native_restored_history'],
'src/trader/store/repos/paper_risk.py':['PaperRiskEvent.origin_bindings','PaperRiskRepository.verify','PaperRiskRepository.publish_pending','PaperRiskRepository._check_journal_binding'],
'src/trader/adapters/paper/venue.py':['PaperVenue._write','PaperVenue.submit_order','PaperVenue.events'],
'src/trader/risk/native_paper.py':['NativePaperJournalPhysicalCommit.__init__','_make_native_paper_issuer','_check_native_paper_journal','_finish_native_paper_journal','_issue_native_paper_journal_commit'],
'src/trader/sys/service/paper_runtime.py':['NativePaperRuntime._publish'],
'src/trader/sys/service/paper_order_records.py':['NativePaperOrderRecords.observed'],
}
def dump(x):return ast.dump(x,include_attributes=False)
def refs(x,text):return text in dump(x)
def funcs(raw):
 out={}
 def visit(node,prefix=''):
  for c in ast.iter_child_nodes(node):
   if isinstance(c,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
    name=prefix+c.name
    if not isinstance(c,ast.ClassDef):out[name]=c
    visit(c,name+'.')
   else:visit(c,prefix)
 visit(ast.parse(raw));return out
class Inverse(ast.NodeTransformer):
 def visit_Call(self,n):
  n=self.generic_visit(n)
  n.keywords=[k for k in n.keywords if k.arg!='observed_saved']
  if isinstance(n.func,ast.Name) and n.func.id=='cast' and isinstance(n.args[0],ast.Constant) and 'PaperObservedCalculation' in str(n.args[0].value):return n.args[1]
  return n
 def visit_BinOp(self,n):
  n=self.generic_visit(n)
  if isinstance(n.op,ast.BitOr):
   if isinstance(n.right,ast.Name) and n.right.id in {'PaperObservedCalculation','_NativePaperObservedInput'}:return n.left
   if isinstance(n.left,ast.Name) and n.left.id in {'PaperObservedCalculation','_NativePaperObservedInput'}:return n.right
  return n
 def visit_Compare(self,n):
  n=self.generic_visit(n)
  if len(n.comparators)==1 and isinstance(n.comparators[0],ast.Tuple):
   t=n.comparators[0];had=any(isinstance(e,ast.Name) and e.id=='PaperObservedCalculation' for e in t.elts)
   if had:
    t.elts=[e for e in t.elts if not(isinstance(e,ast.Name) and e.id=='PaperObservedCalculation')]
    if len(t.elts)==1 and isinstance(n.ops[0],ast.NotIn):n.ops=[ast.IsNot()];n.comparators=t.elts
  return n
 def visit_BoolOp(self,n):
  n=self.generic_visit(n)
  if isinstance(n.op,ast.Or):
   n.values=[v for v in n.values if not(isinstance(v,ast.Compare) and refs(v,'PaperObservedCalculation'))]
   if len(n.values)==1:return n.values[0]
  return n
 def visit_If(self,n):
  if (refs(n.test,'_OBSERVED_INPUT_CLASS') or refs(n.test,'_NativePaperObservedInput') or refs(n.test,'_is_primary_observed') or any(isinstance(c,ast.Constant) and c.value=='trader.native-paper-primary-observed.v1' for c in ast.walk(n.test))):return None
  if any(isinstance(c,ast.Constant) and c.value=='PAPER_PRIMARY_ORIGINAL_REQUEST_CHANGED' for c in ast.walk(n)):return None
  return self.generic_visit(n)
 def visit_Expr(self,n):
  if refs(n,'_check_primary_core_data') or refs(n,'_check_primary_observed_economic'):return None
  return self.generic_visit(n)
 def visit_Assign(self,n):
  if (len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='captured' and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=='cast' and isinstance(n.value.args[0],ast.Constant) and n.value.args[0].value=='_NativePaperJournalInput'):return None
  return self.generic_visit(n)
report={'scope':'SOURCE-only declared function inverses; no native/whole-module acceptance','base':BASE,'files':{}}
for f,allowed in FILES.items():
 raw=Path(f).read_bytes();a=funcs(subprocess.check_output(['git','show',BASE+':'+f]).decode('utf-8'));b=funcs(raw.decode('utf-8'))
 changed=[k for k,v in a.items() if k not in b or dump(v)!=dump(b[k])]
 assert set(changed)==set(allowed),(f,changed,allowed)
 inverses={}
 for name in changed:
  old=a[name];new=copy.deepcopy(b[name])
  if name.endswith('.events'):
   i=next(i for i,n in enumerate(new.body) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='previous' for t in n.targets))
   new.body=[new.body[0],*new.body[i:]]
  elif name.endswith('.submit_order'):
   new.body=[n for n in new.body if not(isinstance(n,ast.If) and refs(n.test,'OrderRequest'))]
  elif name.endswith('._write'):
   oi=next(n for n in old.body if isinstance(n,ast.If) and refs(n.test,'envelope'))
   for i,n in enumerate(new.body):
    if isinstance(n,ast.If) and dump(n.test)==dump(oi.test):
     assert any(dump(c)==dump(oi.body[0]) for c in ast.walk(n))
     new.body[i]=copy.deepcopy(oi);break
   else:raise AssertionError('original envelope predicate lost')
  elif name.endswith('._run_economic'):
   ot=next(n for n in old.body if isinstance(n,ast.Try));nt=next(n for n in new.body if isinstance(n,ast.Try))
   oc=ot.finalbody[0].body;nc=nt.finalbody[0].body
   cursor=0
   for stmt in oc:
    while cursor<len(nc) and dump(nc[cursor])!=dump(stmt):cursor+=1
    assert cursor<len(nc),('original cleanup changed',dump(stmt));cursor+=1
   nt.finalbody[0].body=copy.deepcopy(oc)
  elif name.endswith('._check_native_restored_history'):
   new.body=[n for n in new.body if not(isinstance(n,ast.For) and refs(n,'check_primary_core_projection'))]
  elif name=='_make_native_paper_issuer':
   additions={'_check_native_restored_history','_publish_native_primary_observed','_native_event_window','_native_event_cursor','_check_native_event_window','_native_event_cursor_pending','_native_event_window_originals','_native_event_window_bytes','_native_primary_observed_value','_native_primary_effects'}
   for n in ast.walk(new):
    if isinstance(n,ast.For) and isinstance(n.iter,ast.Tuple) and any(refs(e,'_native_event_window') for e in n.iter.elts):
     n.iter.elts=[e for e in n.iter.elts if not(isinstance(e,ast.Tuple) and isinstance(e.elts[0],ast.Constant) and e.elts[0].value in additions)]
  elif name.endswith('.observed'):
   assert all(dump(x)==dump(y) for x,y in zip(old.body[:-1],new.body,strict=False))
   assert isinstance(old.body[-1],ast.Return) and isinstance(old.body[-1].value,ast.Constant) and old.body[-1].value.value is None
   new.body=copy.deepcopy(old.body)
  new=Inverse().visit(new)
  # Remove only the declared optional DATA association parameter.
  if 'observed_saved' in [arg.arg for arg in new.args.kwonlyargs]:
   pairs=[(arg,default) for arg,default in zip(new.args.kwonlyargs,new.args.kw_defaults,strict=True) if arg.arg!='observed_saved']
   new.args.kwonlyargs=[arg for arg,_ in pairs];new.args.kw_defaults=[default for _,default in pairs]
  inverses[name]=dump(new)==dump(old)
  if not inverses[name]:
   import difflib
   print('\n'.join(difflib.unified_diff(ast.unparse(old).splitlines(),ast.unparse(new).splitlines(),fromfile=name+' old',tofile='inverse')))
   raise SystemExit(1)
 report['files'][f]={'sha256':hashlib.sha256(raw).hexdigest(),'old_function_count':len(a),'unchanged_old':len(a)-len(changed),'declared_inverses':inverses,'new_functions':sorted(set(b)-set(a))}
# Existing twenty-six controls and helpers remain exact except named default-preserving cofactor.
f='tests/unit/service/test_native_paper_system_journal.py';a=funcs(subprocess.check_output(['git','show',BASE+':'+f]).decode('utf-8'));b=funcs(Path(f).read_text(encoding='utf-8'))
for name,old in a.items():
 new=copy.deepcopy(b[name])
 if name=='_reopen_actual_economic_case':
  i=[x.arg for x in new.args.kwonlyargs].index('expected_operation')
  assert isinstance(new.args.kw_defaults[i],ast.Constant) and new.args.kw_defaults[i].value=='LEVERAGE'
  del new.args.kwonlyargs[i];del new.args.kw_defaults[i]
  class Expected(ast.NodeTransformer):
   def visit_Name(self,node):return ast.copy_location(ast.Constant('LEVERAGE'),node) if node.id=='expected_operation' else node
  new=Expected().visit(new)
 assert dump(new)==dump(old),name
report['old_ledger_tests']={'all_old_functions':len(a),'inverse_exact':True,'only_cofactor':'expected_operation default literal LEVERAGE; PRIMARY caller explicitly SUBMIT_ORDER'}
new_path=Path('tests/unit/service/test_native_paper_primary_observed.py');tree=ast.parse(new_path.read_text(encoding='utf-8'));selectors=[]
for n in tree.body:
 if isinstance(n,ast.FunctionDef) and n.name.startswith('test_'):
  for d in n.decorator_list:
   if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
    names=ast.literal_eval(d.args[0]);names=(names,) if isinstance(names,str) else names
    assert all(name.strip()!='request' for name in names)
  selectors.append(new_path.as_posix()+'::'+n.name)
report['new_test_selectors_ast_only']=selectors
report['new_test_sha256']=hashlib.sha256(new_path.read_bytes()).hexdigest()
report['status']='SOURCE_WIP; no actual first PRIMARY PASS/currentPG/review/native; fault/cancel controls still OPEN'
Path(__file__).with_name('SCALAR_DECLARED_FUNCTION_INVERSES.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('Declared function inverses and old ledger tests EXACT; selectors AST-only')
