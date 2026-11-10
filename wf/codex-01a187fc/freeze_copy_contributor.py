import ast, copy, hashlib, json, os, subprocess, types
from pathlib import Path
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-quality-copy-baseline'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1';O=Q/'typed-copy-contributor-v1';O.mkdir(parents=True,exist_ok=True)
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*a):return subprocess.check_output(['git','--no-optional-locks',*a],cwd=W,env=env)
def sha(b):return hashlib.sha256(b).hexdigest()
def save(n,v):
 p=O/n;p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n');return {'path':str(p),'sha256':sha(p.read_bytes())}
base='a80f5de19b37b5e5a53963c966749fbea1fcdff6';head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
order='tests/unit/service/test_native_paper_order_records.py';market='tests/unit/service/test_native_paper_market_refresh.py';wrapper='test_actual_positive_rtt_market_copy_contributor_diagnostic'
def parse(p,old=False):return ast.parse(git('show',f'{base}:{p}').decode() if old else (W/p).read_text(encoding='utf-8'))
a=parse(order,True);n=parse(order);actual=copy.deepcopy(n)
n.body=[x for x in n.body if not (isinstance(x,ast.Assign) and any(isinstance(y,ast.Name) and y.id=='_COPY_CONTRIBUTOR_PROBE' for y in x.targets))]
for x in list(n.body):
 if isinstance(x,ast.ImportFrom):
  x.names=[y for y in x.names if y.asname not in {'copy_callers','copy_values'} and not (x.module=='trader_domain.market_models' and y.name=='BookTop')]
  if x.module=='trader_domain.market_quality' or not x.names:n.body.remove(x)
c=next(x for x in n.body if isinstance(x,ast.ClassDef) and x.name=='_OriginalHttpObservation')
fields={'observe_copy_contributors','copy_kinds','copy_callers','copy_rows','copy_open','copy_unknown','copy_overflow'};methods={'configure_copy_contributors','copy_begin','copy_end','copy_data'}
c.body=[x for x in c.body if not (isinstance(x,ast.AnnAssign) and isinstance(x.target,ast.Name) and x.target.id in fields) and not (isinstance(x,ast.FunctionDef) and x.name in methods)]
for x in c.body:
 if isinstance(x,ast.FunctionDef) and x.name in {'begin','returned'}:x.body=[y for y in x.body if not (isinstance(y,ast.If) and any(isinstance(z,ast.Attribute) and z.attr=='observe_copy_contributors' for z in ast.walk(y.test)))]
 if isinstance(x,ast.FunctionDef) and x.name=='data':
  d=x.body[0].value;assert isinstance(d,ast.Dict);pairs=[(k,v) for k,v in zip(d.keys,d.values) if not (isinstance(k,ast.Constant) and k.value=='typed_copy_contributors')];d.keys=[k for k,v in pairs];d.values=[v for k,v in pairs]
f=next(x for x in n.body if isinstance(x,ast.FunctionDef) and x.name=='_observe_original_http')
for x in f.body:
 if isinstance(x,ast.Assign) and any(isinstance(y,ast.Name) and y.id=='observation' for y in x.targets):
  assert isinstance(x.value,ast.Call) and isinstance(x.value.func,ast.Attribute) and x.value.func.attr=='configure_copy_contributors';x.value=x.value.func.value
assert ast.dump(n,include_attributes=False)==ast.dump(a,include_attributes=False)
om=parse(market,True);nm=parse(market);w=next(x for x in nm.body if isinstance(x,ast.FunctionDef) and x.name==wrapper);nm.body.remove(w);assert ast.dump(nm,include_attributes=False)==ast.dump(om,include_attributes=False)
for p in [order,market]:compile((W/p).read_text(encoding='utf-8'),p,'exec')
products=['src/trader_domain/__init__.py','src/trader_domain/market_source.py','src/trader/admin/ctl/market_source.py','src/trader/risk/market_source.py'];held=products+['tests/unit/risk/test_market_source_quality_copy.py','src/trader/risk/inputs.py','src/trader/marketdata/publisher.py'];files={}
for p in held+[order,market]:
 b=(W/p).read_bytes();same=b==git('show',f'{base}:{p}');assert same or p in [order,market];files[p]={'sha256':sha(b),'git_oid':git('rev-parse',f'HEAD:{p}').decode().strip(),'byte_exact_a80':same}
def codes(c):
 yield c
 for x in c.co_consts:
  if isinstance(x,types.CodeType):yield from codes(x)
cc=list(codes(compile((W/products[1]).read_text(encoding='utf-8'),products[1],'exec')));match=[x for x in cc if x.co_name=='_copy_market_value'];assert len(match)==1 and match[0].co_varnames[:2]==('value','kind')
cl=next(x for x in actual.body if isinstance(x,ast.ClassDef) and x.name=='_OriginalHttpObservation');setup=next(x for x in cl.body if isinstance(x,ast.FunctionDef) and x.name=='configure_copy_contributors');labels={}
for x in ast.walk(setup):
 if isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Attribute) and x.targets[0].attr in {'copy_kinds','copy_callers'}:labels[x.targets[0].attr]=[ast.literal_eval(y.elts[1]) for y in x.value.elts]
assert len(labels['copy_kinds'])==18 and len(labels['copy_callers'])==7
for t in [actual,parse(market)]:
 for x in ast.walk(t):
  if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='parametrize' and x.args and isinstance(x.args[0],ast.Constant) and isinstance(x.args[0].value,str):assert 'request' not in x.args[0].value.replace(' ','').split(',')
front=Q/'DIAG-PAPER-CALLCOST-A80-ARM-A/ROOT_CALLCOST_FRONTIER.json';fv=json.loads(front.read_text(encoding='utf-8'))
proof=save('COPY_CONTRIBUTOR_SOURCE_PROOF.json',{'base':base,'head':head,'tree':tree,'whole_order_records_AST_inverse':True,'whole_market_refresh_AST_inverse_ONE_appended_wrapper':True,'old_default_scenario_AST_exact':True,'all_old_PAGE_methods_AST_exact':True,'old_product4_quality22_byte_exact':True,'new_methods':sorted(methods),'declared_old_nodes':['begin additive copy branch','returned additive copy branch','data extra copy row','_observe_original_http construction chain only'],'labels':labels,'max_aggregate_rows':64,'fixed_ephemeral_frame_reads':['f_code','f_locals[kind]','f_locals[value]','f_back.f_code'],'retained_only':['exact predefined labels','count','inclusive total_ns','inclusive max_ns','open label/start_ns'],'never_retained':['frame','argument value','raw names','caller arguments','body'],'original3costCode_flags5_global0_PAGE_masks_held':True,'copy_Code_varnames':list(match[0].co_varnames[:2]),'compile_only':True,'reserved_request':False,'files':files,'prior_actual':{'path':str(front),'sha256':sha(front.read_bytes()),'cost':fv['cost']},'preparation_failures_preserved':['Mypy non-exported attribute3 corrected actual declaring modules','Ruff existing helper51 statements corrected NEW setup chaining only; no old movement/waiver','import sort','flat generic Code lookup StopIteration: recursively collect unique original Code; no source delta']})
stat=save('COPY_CONTRIBUTOR_STATIC.json',{'scope':[order,market],'actual_last_terminal_checks':[{'name':'configured Ruff format','exit':0,'stdout':'1 file reformatted, 1 file left unchanged'},{'name':'configured Ruff check','exit':0,'stdout':'All checks passed!'},{'name':'configured Mypy2','exit':0,'stdout':'Success: no issues found in 2 source files'}],'no_replay_to_write_record':True,'ONE_new_runtime_case':'UNRUN'})
patch=git('diff',base,'HEAD','--',order,market);(O/'COPY_CONTRIBUTOR_SOURCE.patch').write_bytes(patch)
p=save('COPY_CONTRIBUTOR_FROZEN.json',{'status':'SOURCE_ONLY_DIAGNOSTIC_UNRUN; not performance/solecause/permission','branch':'codex/p5-quality-copy-baseline','worktree':str(W),'head':head,'tree':tree,'proof':proof,'statics':stat,'patch_sha256':sha(patch),'selector':market+'::'+wrapper,'new_literal_cases':1,'source_paths':git('diff','--name-only',base,'HEAD').decode().splitlines(),'public_scoped_clean':git('status','--porcelain','--','.',':(exclude)deploy/router/bootstrap.toml').decode(),'protected_name':'no physical access; no whole-source physical claim','grade':'unknown/overlap/open/overflow/count mismatch UNKNOWN; all timing inclusive OVERHEAD_UNQUALIFIED','restoration':'existing original observer finally restores masks/callbacks on error; appended wrapper monkeypatch context restores both mode flags then asserts original False','Root_next':'qualify source then ONE new diagnostic only; no old PAPER/default/control replay by author'})
print(json.dumps(p))
