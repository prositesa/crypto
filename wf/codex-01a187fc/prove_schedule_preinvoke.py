import ast,copy,hashlib,itertools,json,os,subprocess,types
from pathlib import Path
R=Path(r'C:/Users/NSDAA/CRYPTO');W=Path.cwd();O=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1';O.mkdir(parents=True,exist_ok=True);env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');base='5301590e4430990255bcb3a5115606ddc1ddd2b3'
def git(*a):return subprocess.check_output(['git','--no-optional-locks',*a],env=env)
def sha(b):return hashlib.sha256(b).hexdigest()
def same(a,b):return ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
def parse(p,old=False):return ast.parse(git('show',f'{base}:{p}').decode() if old else (W/p).read_text(encoding='utf-8'))
def top(t,name):return next(n for n in t.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name==name)
def fn(t,name):return next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==name)
domain='src/trader_domain/market_source.py';admin='src/trader/admin/ctl/market_source.py';test='tests/unit/risk/test_market_source_quality_copy.py';a=parse(domain,True);n=parse(domain)
c=top(n,'_QualityPassOperations');c.body=[x for x in c.body if not(isinstance(x,ast.AnnAssign) and x.target.id=='schedule_session_type')]
t=next(x for x in n.body if isinstance(x,ast.TypeAlias) and x.name.id=='_RowPassFunctions');assert len(t.value.slice.elts)==6;t.value.slice.elts.pop(3)
f=top(n,'_complete_row_pass_copy');f.body=[x for x in f.body if not(isinstance(x,ast.FunctionDef) and x.name=='schedule_session_type') and not(isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Name) and x.targets[0].id=='original_session_type')]
for x in f.body:
 if isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Name) and x.targets[0].id in {'holder_names','expected'}:
  x.value.elts=[y for y in x.value.elts if not(isinstance(y,ast.Name) and y.id=='schedule_session_type') and not(isinstance(y,ast.Constant) and y.value=='schedule_session_type')]
 if isinstance(x,ast.Return):x.value.elts=[y for y in x.value.elts if not(isinstance(y,ast.Name) and y.id=='schedule_session_type')]
f=top(n,'_complete_quality_pass_update');of=top(a,'_complete_quality_pass_update')
for name in ['current','prepare','copy','require']:assert same(fn(f,name),fn(of,name)),name
for x in f.body:
 if isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Tuple):x.targets[0].elts=[y for y in x.targets[0].elts if not(isinstance(y,ast.Name) and y.id=='schedule_session_type')]
 if isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Name):
  if x.targets[0].id=='operations':x.value.args=[y for y in x.value.args if not(isinstance(y,ast.Name) and y.id=='schedule_session_type')]
  if x.targets[0].id=='operation_roles':x.value.args[0].generators[0].iter.elts=[y for y in x.value.args[0].generators[0].iter.elts if not(isinstance(y,ast.Name) and y.id=='schedule_session_type')]
assert same(n,a),'Domain whole inverse'
a=parse(admin,True);n=parse(admin);c=top(n,'BinanceMarketSource');m=fn(c,'_schedule_updates');removed=[x for x in m.body if isinstance(x,ast.If) and any(isinstance(y,ast.Attribute) and y.attr=='schedule_session_type' for y in ast.walk(x.test))];assert len(removed)==1;m.body.remove(removed[0]);assert same(n,a),'Admin whole inverse';assert same(fn(c,'_sessions'),fn(top(a,'BinanceMarketSource'),'_sessions'))
a=parse(test,True);n=parse(test);oldnames={x.name for x in a.body if isinstance(x,(ast.FunctionDef,ast.ClassDef))};newnodes=[x for x in n.body if isinstance(x,(ast.FunctionDef,ast.ClassDef)) and x.name not in oldnames];n.body=[x for x in n.body if x not in newnodes];assert same(n,a),'all66 old test AST exact'
selectors=[]
for f in newnodes:
 if not isinstance(f,ast.FunctionDef) or not f.name.startswith('test_'):continue
  
 groups=[]
 for d in reversed(f.decorator_list):
  if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
   names=ast.literal_eval(d.args[0]);assert 'request' not in names.replace(' ','').split(',');groups.append(ast.literal_eval(d.args[1]))
 ids=['-'.join(x) for x in itertools.product(*groups)] if groups else [''];selectors.extend(test+'::'+f.name+('['+x+']' if x else '') for x in ids)
assert len(selectors)==5
for p in [domain,admin,test]:compile((W/p).read_text(encoding='utf-8'),p,'exec')
def codes(c):
 yield c
 for v in c.co_consts:
  if isinstance(v,types.CodeType):yield from codes(v)
c=list(codes(compile((W/domain).read_text(encoding='utf-8'),domain,'exec')));r=next(x for x in c if x.co_qualname=='_complete_quality_pass_update.<locals>.require');assert len(r.co_freevars)==4
held=['src/trader/risk/market_source.py','src/trader_domain/__init__.py','tests/unit/service/test_native_paper_order_records.py']
for p in held:assert (W/p).read_bytes()==git('show',f'{base}:{p}')
files={p:sha((W/p).read_bytes()) for p in [domain,admin,test]}
p=O/'SCHEDULE_PREINVOKE_SOURCE_PROOF.json';p.write_text(json.dumps({'base':base,'whole_Domain_inverse':True,'whole_Admin_inverse':True,'old66_AST_payload_oracles_exact':True,'old_quality6_current_prepare_copy_require_literal':True,'old_sessions_helper_literal':True,'parent_Risk_PAGE_byte_exact':True,'require4_cells':list(r.co_freevars),'new_test_nodes':[x.name for x in newnodes],'new_literal_cases':5,'whole_current_cases':71,'selectors':selectors,'reserved_request':False,'files_sha256':files,'causal_witness':'Already-primed keeper/session graph before taint; original ctor Code-entry count0 AND donorhits0 before error. Domain class alias alone can cause only late baseline refusal, so ctor-entry witness is required. Healthy restoration same genuine producer. No hit clearing/no initial capture while tainted.','all_runtime':'UNRUN; old530PG0/207paths preserved, review7813 remains OPEN until samebatch fixed review','no_imports_tests_probes_PG_native':True,'protected_name':'not physically accessed; no full physical claim'},indent=2)+'\n',encoding='utf-8',newline='\n');(O/'SCHEDULE_PREINVOKE_SOURCE.patch').write_bytes(git('diff',base,'--',domain,admin,test));print(p,sha(p.read_bytes()))
