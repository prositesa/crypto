from pathlib import Path
import ast,copy,subprocess,json,hashlib
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-protection')
E=Path(__file__).parent
HEALTH='13884aa109eb6c4c7a7218b44980507086ef7119'
MERGE='30de7d666e9653c1c213df3a26a68218d88f989a'
def old(path,ref=MERGE):return ast.parse(subprocess.run(['git','show',f'{ref}:{path}'],cwd=W,check=True,capture_output=True).stdout)
def current(path):return ast.parse((W/path).read_text(encoding='utf-8'))
def dump(n):return ast.dump(n,include_attributes=False)
def functions(cls):return {n.name:n for n in cls.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
def has(n,text):return any((isinstance(x,ast.Name) and text in x.id) or (isinstance(x,ast.Attribute) and text in x.attr) or (isinstance(x,ast.Constant) and type(x.value)is str and text in x.value) for x in ast.walk(n))
def cls(t,name):return next(n for n in t.body if isinstance(n,ast.ClassDef) and n.name==name)
path='src/trader/store/connection.py';base=old(path,HEALTH);inv=current(path);wc=cls(inv,'WriterConnection');orig=functions(cls(base,'WriterConnection'));f=functions(wc)
new={'check_read_budget','_restore_read_budget','read_budget'}
wc.body=[n for n in wc.body if not (isinstance(n,ast.FunctionDef) and n.name in new)]
f['__init__'].body=[n for n in f['__init__'].body if not has(n,'_read_budget_')]
q=f['query'];assert has(q.body[1],'check_read_budget');del q.body[1]
outer=q.body[1];assert isinstance(outer,ast.Try)
inner=next(n for n in outer.body if isinstance(n,ast.Try));assert len(inner.body)==3
assign,check,ret=inner.body;assert isinstance(assign,ast.Assign) and isinstance(ret,ast.Return) and has(check,'check_read_budget') and isinstance(ret.value,ast.Name) and ret.value.id=='rows'
inner.body=[ast.Return(value=assign.value)]
outer.handlers[0].body=[n for n in outer.handlers[0].body if not isinstance(n,ast.If) or not has(n.test,'_read_budget_error')]
t=f['transaction'];t.body=[n for n in t.body if not isinstance(n,ast.If) or not has(n.test,'_read_budget_token')]
for n in t.body:
 if not isinstance(n,ast.Try):continue
 n.body=[x for x in n.body if not (isinstance(x,ast.AnnAssign) and has(x,'current_budget')) and not (isinstance(x,ast.If) and has(x.test,'current_budget'))]
 for handler in n.handlers:
  handler.body=[x for x in handler.body if not (isinstance(x,ast.AnnAssign) and has(x,'retained_budget')) and not (isinstance(x,ast.If) and has(x.test,'retained_budget'))]
h=f['_health_connection'];guard=next(n for n in h.body if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp) and has(n.test,'_NATIVE_STORE_READ_BUDGET'))
guard.test.values=[n for n in guard.test.values if not has(n,'_NATIVE_STORE_READ_BUDGET')]
inv.body=[n for n in inv.body if not (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id.startswith('_NATIVE_STORE_READ_BUDGET') for t in n.targets))]
for n in inv.body:
 if not isinstance(n,ast.Assign):continue
 names=[t.id for t in n.targets if isinstance(t,ast.Name)]
 if '_NATIVE_STORE_HEALTH_DEFINITION' in names:
  for x in ast.walk(n.value):
   if isinstance(x,ast.Tuple):x.elts=[v for v in x.elts if not (isinstance(v,ast.Constant) and v.value in new)]
 if '_NATIVE_STORE_IO_CODES' in names:
  generator=n.value.args[0];assert isinstance(generator,ast.GeneratorExp)
  values=generator.generators[0].iter;assert isinstance(values,ast.Tuple)
  values.elts=[v for v in values.elts if not ((isinstance(v,ast.Attribute) and v.attr in new) or (isinstance(v,ast.Name) and v.id=='_NATIVE_STORE_READ_BUDGET_BODY'))]
assert dump(inv)==dump(base),'Complete PR165 Writer inverse differs'
# Existing health/Store provider whole source remains identical after removing
# exactly the additive native holder census/accessor/operation.
path='src/trader/store/runtime.py';base=old(path);inv=current(path)
factory=next(n for n in inv.body if isinstance(n,ast.FunctionDef) and n.name=='_make_paper_service_provider_completions')
for n in factory.body:
 if isinstance(n,ast.ImportFrom) and n.module=='types':n.names=[a for a in n.names if a.name!='MemberDescriptorType']
wire=next(n for n in factory.body if isinstance(n,ast.FunctionDef) and n.name=='declare_wiring')
start=next(i for i,n in enumerate(wire.body) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='runtime_module' for t in n.targets))
end=next(i for i,n in enumerate(wire.body) if isinstance(n,ast.FunctionDef) and n.name=='fields')
assert any(isinstance(n,ast.FunctionDef) and n.name=='native_source' for n in wire.body[start:end]);del wire.body[start:end]
returned=wire.body[-1];assert isinstance(returned,ast.Return) and isinstance(returned.value,ast.Call)
ops=returned.value.args[-1];assert isinstance(ops,ast.Tuple);ops.elts=[n for n in ops.elts if not (isinstance(n,ast.Tuple) and isinstance(n.elts[0],ast.Constant) and n.elts[0].value=='native_source')]
assert dump(inv)==dump(base),'Full Store runtime inverse differs'
# All inherited Writer tests held byte-equivalent at AST function granularity.
path='tests/unit/store/test_single_writer.py';before=functions(old(path));after=functions(current(path))
assert all(dump(n)==dump(after[name]) for name,n in before.items()),'Old Writer test changed'
old_writer_count=len(before)
newtests={name:n for name,n in after.items() if name not in before and name.startswith('test_')}
counts=[]
for n in newtests.values():
 count=1
 for d in n.decorator_list:
  if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
   labels=ast.literal_eval(d.args[0]);assert 'request' not in labels.split(',');count*=len(ast.literal_eval(d.args[1]))
 counts.append(count)
assert sum(counts)==8
# Original four cold import cases kept exact after the syntax repair.
p='tests/unit/service/test_native_paper_protection.py';before=functions(old(p,'74f3eab95fb155eafe51abe885db1b5e41d62db0'));after=functions(current(p));cold='test_protection_defining_declarations_complete_from_actual_cold_import';assert dump(before[cold])==dump(after[cold])
result={'status':'STATIC_INVERSES_GREEN_RUNTIME_UNRUN','writer_complete_inverse_to':HEALTH,'store_runtime_complete_inverse_to':MERGE,'old_writer_tests_held':old_writer_count,'new_writer_literal_cases':8,'new_writer_selectors':list(newtests),'original_cold_import_cases_held':4,'source_tests_total':21,'all_new_and_retained_controls_unrun_on_current_source':True}
(E/'REPAIR_INVERSE_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result))
