from pathlib import Path
import ast,subprocess,json,hashlib
w=Path(r'C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime');p=Path(__file__).parent;base='910d2fd4d'
def dump(x):return ast.dump(x,include_attributes=False)
def name(n):return n.id if isinstance(n,ast.Name) else n.attr if isinstance(n,ast.Attribute) else ''
def has(n,term):return any(isinstance(x,(ast.Name,ast.Attribute)) and name(x)==term for x in ast.walk(n))
fields={'_NativeLocalResult':{'close_pending'},'_NativeCapturedPass':{'closes'},'_NativePhysicalPass':{'closes','close_keys','close_proofs'}}
class Inverse(ast.NodeTransformer):
 def __init__(self,kind):self.kind=kind
 def visit_AnnAssign(self,n):
  if self.kind=='source' and name(n.target) in {'_issued_close_contexts','close_pending','closes','close_drafts','close_keys'}:return None
  return self.generic_visit(n)
 def visit_Assign(self,n):
  targets={name(t) for t in n.targets}
  if self.kind=='source' and targets&{'closes','has_closes','close_source','close_source_sequence','close_keys','close_proofs','close_pending'}:return None
  if self.kind=='store' and targets=={'close_pending'}:return None
  return self.generic_visit(n)
 def visit_Expr(self,n):
  if isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute) and n.value.func.attr in {'_require_native_closed_cover_proof','_validate_native_close_captures','_check_native_close_preparations'}:return None
  return self.generic_visit(n)
 def visit_If(self,n):
  if self.kind=='source':
   if isinstance(n.test,ast.Name) and n.test.id in {'closes','has_closes'}:return None
   if isinstance(n.test,ast.Attribute) and n.test.attr=='closes':return None
   if any(isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=='any' and has(x,'close') for x in ast.walk(n.test)):
    return [self.visit(x) for x in n.body] if isinstance(n.test,ast.UnaryOp) and isinstance(n.test.op,ast.Not) else None
  return self.generic_visit(n)
 def visit_For(self,n):
  if self.kind=='source' and isinstance(n.target,ast.Name) and n.target.id in {'close','context'} and has(n.iter,'closes'):return None
  if self.kind=='source' and isinstance(n.target,ast.Tuple) and any(isinstance(x,ast.Name) and x.id=='close_staged' for x in n.target.elts):return None
  return self.generic_visit(n)
 def visit_BoolOp(self,n):
  n=self.generic_visit(n)
  if self.kind=='source':n.values=[v for v in n.values if not(isinstance(v,ast.Name) and v.id=='has_closes') and not(isinstance(v,ast.Compare) and has(v,'close_pending'))]
  return n.values[0] if len(n.values)==1 else n
 def visit_Tuple(self,n):
  n=self.generic_visit(n)
  if self.kind=='source':n.elts=[v for v in n.elts if not(isinstance(v,ast.Starred) and name(v.value)=='_NATIVE_CLOSE_DESK_OPERATIONS') and not(isinstance(v,ast.Name) and v.id in addedOriginalNames)]
  return n
 def visit_Call(self,n):
  n=self.generic_visit(n)
  if isinstance(n.func,ast.Name) and n.func.id in {'_NativeCapturedPass','_NativeLocalResult','NativeLocalCensus'} and n.args and name(n.args[-1]) in {'closes','close_pending'}:n.args=n.args[:-1]
  return n
 def visit_GeneratorExp(self,n):
  n=self.generic_visit(n)
  for g in n.generators:
   if isinstance(g.iter,ast.Tuple) and len(g.iter.elts)==2 and all(isinstance(v,ast.Starred) for v in g.iter.elts) and {name(v.value) for v in g.iter.elts}=={'closes','algos'}:g.iter=next(v.value for v in g.iter.elts if name(v.value)=='algos')
  return n
reports={}
for kind,f in [('source','src/trader/sys/service/recon_runtime.py'),('store','src/trader/store/repos/recon_runtime.py')]:
 old=ast.parse(subprocess.check_output(['git','show',base+':'+f],cwd=w).decode('utf-8'));raw=(w/f).read_bytes();new=ast.parse(raw.decode('utf-8'));oldnames={n.name for n in old.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))};oldtargets={name(t) for n in old.body if isinstance(n,ast.Assign) for t in n.targets};oldimports={(n.module,a.name) for n in old.body if isinstance(n,ast.ImportFrom) for a in n.names};addedOriginalNames={name(t) for n in new.body if isinstance(n,ast.Assign) for t in n.targets if name(t).startswith('_SOURCE_ORIGINAL_') and name(t) not in oldtargets}
 new.body=[n for n in new.body if not(isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name not in oldnames) and not(isinstance(n,ast.Assign) and all(name(t) not in oldtargets for t in n.targets))]
 for n in new.body:
  if isinstance(n,ast.ImportFrom):n.names=[a for a in n.names if (n.module,a.name) in oldimports]
  if isinstance(n,ast.ClassDef):
   if kind=='source' and n.name in fields:n.body=[x for x in n.body if not(isinstance(x,ast.AnnAssign) and name(x.target) in fields[n.name])]
   if kind=='store' and n.name=='NativeLocalCensus':n.body=[x for x in n.body if not(isinstance(x,ast.AnnAssign) and name(x.target)=='close_pending')]
   if n.name in {'NativeLocalStateSource','NativeReconRepository'}:
    original=next(x for x in old.body if isinstance(x,ast.ClassDef) and x.name==n.name);keep={x.name for x in original.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef))};n.body=[x for x in n.body if not(isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.name not in keep)]
 new.body=[n for n in new.body if not(isinstance(n,ast.ImportFrom) and not n.names)]
 if kind=='source':
  for n in new.body:
   if isinstance(n,ast.Assign) and any(name(t)=='_NATIVE_RECON_STORE_OPERATIONS' for t in n.targets):n.value.elts=[e for e in n.value.elts if not(isinstance(e,ast.Attribute) and e.attr.startswith('_trade_close_'))]
 restored=Inverse(kind).visit(new);assert dump(restored)==dump(old),f
 reports[f]={'whole_module_inverse_exact':True,'old_ast_sha256':hashlib.sha256(dump(old).encode()).hexdigest(),'current_sha256':hashlib.sha256(raw).hexdigest(),'current_ast_sha256':hashlib.sha256(dump(ast.parse(raw.decode('utf-8'))).encode()).hexdigest()}
report={'grade':'ACTUAL_CURRENT_WHOLE2_MODULE_INVERSES_EXACT_SOURCE_ONLY','base':base,'modules':reports,'limitations':'Notbehaviour/native/sourceclosedB acceptance; allothercomponent/gates debt staysopen'}
x=(json.dumps(report,indent=2)+'\n').encode();(p/'SOURCE_CLOSE_WHOLE_CURRENT.json').write_bytes(x);print(hashlib.sha256(x).hexdigest())
