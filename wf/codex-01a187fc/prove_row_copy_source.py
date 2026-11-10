import ast,copy,hashlib,itertools,json,os,subprocess,types
from pathlib import Path
R=Path(r'C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-quality-copy-baseline';O=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1';base='2bd6888f26ed793c4ba19aa9e287e8a5c55d453f';env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*a):return subprocess.check_output(['git','--no-optional-locks',*a],cwd=W,env=env)
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(n,v):
 p=O/n;p.write_text(json.dumps(v,indent=2,ensure_ascii=False)+'\n',encoding='utf-8',newline='\n');return {'path':str(p),'sha256':sha(p.read_bytes())}
def parse(p,old=False):return ast.parse(git('show',f'{base}:{p}').decode() if old else (W/p).read_text(encoding='utf-8'))
def same(a,b):return ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
def top(t,name):return next(n for n in t.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name==name)
def child(t,name):return next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==name)
domain='src/trader_domain/market_source.py';admin='src/trader/admin/ctl/market_source.py';risk='src/trader/risk/market_source.py';tests='tests/unit/risk/test_market_source_quality_copy.py';page='tests/unit/service/test_native_paper_order_records.py'
a=parse(domain,True);n=parse(domain);newdomain=copy.deepcopy(n)
newnames={'_InstrumentPassUpdate','_SchedulePassUpdate','_copy_instrument_pass','_copy_schedule_pass','_make_row_pass_metadata','_complete_row_pass_copy'}
n.body=[x for x in n.body if not (isinstance(x,(ast.FunctionDef,ast.ClassDef)) and x.name in newnames) and not (isinstance(x,ast.TypeAlias) and x.name.id=='_RowPassFunctions')]
for x in n.body:
 if isinstance(x,ast.ImportFrom) and x.module=='types':x.names=[v for v in x.names if v.name!='MemberDescriptorType']
 if isinstance(x,ast.TypeAlias) and x.name.id=='_MarketUpdate':
  def flatten(v):return flatten(v.left)+flatten(v.right) if isinstance(v,ast.BinOp) and isinstance(v.op,ast.BitOr) else [v]
  leaves=[v for v in flatten(x.value) if not (isinstance(v,ast.Name) and v.id in {'_InstrumentPassUpdate','_SchedulePassUpdate'})];v=leaves[0]
  for item in leaves[1:]:v=ast.BinOp(left=v,op=ast.BitOr(),right=item)
  x.value=v
ops=top(n,'_QualityPassOperations');ops.body=[v for v in ops.body if not (isinstance(v,ast.AnnAssign) and v.target.id in {'prepare_instrument','prepare_schedule','copy_row'})]
f=top(n,'_complete_quality_pass_update');oldf=top(a,'_complete_quality_pass_update')
for name in ['current','prepare','copy']:assert same(child(f,name),child(oldf,name)),name
for name in ['kinds','functions']:
 x=next(x for x in f.body if isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Name) and x.targets[0].id==name);y=next(x for x in oldf.body if isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Name) and x.targets[0].id==name);assert same(x,y),name
f.body=[x for x in f.body if not (isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Tuple) and any(isinstance(y,ast.Name) and y.id=='row_current' for y in x.targets[0].elts))]
for x in f.body:
 if isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Name) and x.targets[0].id=='operations':x.value.args=x.value.args[:2]
 if isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Name) and x.targets[0].id=='operation_roles':
  x.value.args[0].generators[0].iter.elts=x.value.args[0].generators[0].iter.elts[:3]
r=child(f,'require');assert isinstance(r.body[-2],ast.Expr) and 'operation_roles' in ast.dump(r.body[-2]);r.body.pop(-2)
assert same(n,a),'whole Domain inverse'
# Admin only actual TWO producer bodies and their obsolete import changed.
a=parse(admin,True);n=parse(admin);ac=top(a,'BinanceMarketSource');nc=top(n,'BinanceMarketSource')
for name in ['_instrument','_schedule','_listing_updates','_source_complete','_consume','_quality_updates']:assert same(child(nc,name),child(ac,name)),name
for name in ['_instrument_updates','_schedule_updates']:
 idx=next(i for i,x in enumerate(nc.body) if isinstance(x,ast.FunctionDef) and x.name==name);nc.body[idx]=copy.deepcopy(child(ac,name))
ni=next(x for x in n.body if isinstance(x,ast.ImportFrom) and x.module=='trader_domain.market_source');oi=next(x for x in a.body if isinstance(x,ast.ImportFrom) and x.module=='trader_domain.market_source');assert {x.name for x in oi.names}-{x.name for x in ni.names}=={'_ScheduleUpdate'};ni.names=copy.deepcopy(oi.names);assert same(n,a),'whole Admin inverse'
# Risk selection has one closed extra alternative; all other logic exact.
a=parse(risk,True);n=parse(risk)
for x in n.body:
 if isinstance(x,ast.ImportFrom):x.names=[v for v in x.names if v.name not in {'_InstrumentPassUpdate','_SchedulePassUpdate'}]
f=child(top(n,'OwnedMarketController'),'_publish')
for x in ast.walk(f):
 if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='owned' for t in x.targets):
  assert isinstance(x.value,ast.IfExp) and isinstance(x.value.orelse,ast.IfExp);x.value.orelse=x.value.orelse.orelse
assert same(n,a),'whole Risk inverse'
# All old22 functions/helpers/payloads/oracles remain exact; imports+append only.
a=parse(tests,True);n=parse(tests);oldnames={x.name for x in a.body if isinstance(x,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))};newtests=[x for x in n.body if isinstance(x,ast.FunctionDef) and x.name.startswith('test_') and x.name not in oldnames]
newtop=[x for x in n.body if isinstance(x,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and x.name not in oldnames]
n.body=[x for x in n.body if x not in newtop and not (isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id=='_ROW_PASS_CALLBACK_CALLS')]
extraimports={'tests.unit.marketdata.support','trader.marketdata.refresh','trader.marketdata.state','trader_domain.market_ports','trader_domain.venues'};n.body=[x for x in n.body if not(isinstance(x,ast.ImportFrom) and x.module in extraimports)]
assert same(n,a),'whole old test inverse'
selectors=[];casecounts={}
for f in newtests:
 groups=[]
 for d in reversed(f.decorator_list):
  if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
   names=ast.literal_eval(d.args[0]);assert 'request' not in names.replace(' ','').split(',');values=ast.literal_eval(d.args[1]);assert all(type(v)is str for v in values);groups.append(values)
 ids=['-'.join(v) for v in itertools.product(*groups)] if groups else [''];casecounts[f.name]=len(ids)
 selectors += [tests+'::'+f.name+('['+v+']' if v else '') for v in ids]
assert len(selectors)==len(set(selectors))
# Only measured PAGE pin moves, entire callback/scenario body otherwise raw exact.
b=(W/page).read_bytes();assert b.count(b'(_SourceOperations, "_complete", 796, "PAGE_PUBLISH", 0)')==1
assert b.replace(b'(_SourceOperations, "_complete", 796, "PAGE_PUBLISH", 0)',b'(_SourceOperations, "_complete", 772, "PAGE_PUBLISH", 0)')==git('show',f'{base}:{page}')
def allcodes(c):
 yield c
 for v in c.co_consts:
  if isinstance(v,types.CodeType):yield from allcodes(v)
cc=list(allcodes(compile((W/domain).read_text(encoding='utf-8'),domain,'exec')));oc=list(allcodes(compile(git('show',f'{base}:{domain}').decode(),domain,'exec')))
q='_complete_quality_pass_update.<locals>.require';rc=next(x for x in cc if x.co_qualname==q);orc=next(x for x in oc if x.co_qualname==q);assert rc.co_freevars==orc.co_freevars and len(rc.co_freevars)==4
for p in [domain,admin,risk,tests,page]:compile((W/p).read_text(encoding='utf-8'),p,'exec')
files={p:{'sha256':sha((W/p).read_bytes()),'git_base_oid':git('rev-parse',f'{base}:{p}').decode().strip()} for p in [domain,admin,risk,tests,page]}
parent='src/trader_domain/__init__.py';assert (W/parent).read_bytes()==git('show',f'{base}:{parent}')
proof=dump('ROW_COPY_SOURCE_PROOF.json',{'base':base,'source_state':'UNCOMMITTED qualified source; freeze commit follows only after proof','whole_Domain_inverse':True,'whole_Admin_inverse':True,'whole_Risk_inverse':True,'whole_old22_test_AST_inverse':True,'whole_PAGE_raw_inverse_only772_to796':True,'original_quality_current_prepare_copy_and6kind_functions_tables_literal':True,'parent_byte_exact':True,'checked2kind_clone_typed_checkedfields_allold_bodies_held':True,'require_original4_cell_ABI':list(rc.co_freevars),'new_fixed_metadata_groups':{'instrument':['_InstrumentPassUpdate','_InstrumentUpdate','OwnedInstrument','InstrumentKey','SymbolSnapshot'],'schedule':['_SchedulePassUpdate','_ScheduleUpdate','OwnedSchedule','OwnedSession','TradingSchedule']},'all5callback_slot_identity_before_return':True,'new_test_nodes':[f.name for f in newtests],'new_literal_case_counts':casecounts,'new_literal_cases':len(selectors),'old_runtime22':'retained actualPASS on earlier source; NOT replayed/NOT new-input proof','whole_expected_literal_cases':22+len(selectors),'selectors':selectors,'reserved_request':False,'cold_payloads':'original byte/AST held; source compile only; new raw frozen-constructor cell-count assertion runtimeUNRUN','files':files,'protected_name':'not physically accessed; no whole physical source proof claimed'})
patch=git('diff',base,'--',domain,admin,risk,tests,page);(O/'ROW_COPY_SOURCE.patch').write_bytes(patch)
print(json.dumps({'proof':proof,'patch_sha256':sha(patch),'new_cases':len(selectors),'whole_cases':22+len(selectors)}))
