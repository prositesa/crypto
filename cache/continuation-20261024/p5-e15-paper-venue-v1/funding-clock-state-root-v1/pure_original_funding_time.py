from pathlib import Path
import ast,sys,hashlib,json
r=Path(r'C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/linux-archives/P5-E15-CAPTURE-BOUNDARY-REPAIR-SOURCE-20261029/source');out=Path(__file__).parent
p=r/'tests/unit/sim/__init__.py';t=ast.parse(p.read_text(encoding='utf-8'));nodes=[]
for n in t.body:
 if isinstance(n,ast.ImportFrom) and n.module and (n.module.startswith('trader_domain.') or n.module=='decimal'):nodes.append(n)
 elif isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id in {'D','NOW'} for x in n.targets):nodes.append(n)
 elif isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in {'D','NOW'}:nodes.append(n)
 elif isinstance(n,ast.FunctionDef) and n.name in {'core','profile','frame','order'}:nodes.append(n)
m=ast.fix_missing_locations(ast.Module(body=nodes,type_ignores=[]));sys.path.insert(0,str(r/'src'));ns={};exec(compile(m,str(p)+'::actual-data-builders','exec'),ns)
D=ns['D'];results=[]
for inverse in (False,True):
 e,c=ns['core'](ns['profile'](inverse=inverse));e.observe(ns['frame']());e.accept(ns['order'](e.profile));before=e.export_state();c.advance_ns(1);income=e.funding('PUBLIC-OWNED-TIME-CAUSAL',D('.001'),utc_ns=c.now_utc_ns())
 try:e.export_state()
 except ValueError as exc:results.append({'inverse':inverse,'expected_old_snapshot_failure':str(exc),'income_utc':income.utc_ns,'prior_snapshot_utc':before.last_time_ns});assert 'snapshot' in str(exc)
 else:raise AssertionError('original missing clock update not reproduced')
e,c=ns['core']();e.observe(ns['frame']());e.accept(ns['order'](e.profile));before=e.export_state();c.step_utc_ns(-1);row=e.funding('PUBLIC-REGRESSED-CLOCK-CAUSAL',D('.001'),utc_ns=c.now_utc_ns());assert row.utc_ns<before.last_time_ns
result={'status':'EXPECTED_OLD_PRODUCER_TIME_BUG_REPRODUCED_PURE','source_head':'622e4683e9284df74fc5a63fa968065b5935c3e9','source_sha256':hashlib.sha256((r/'src/trader_domain/venue_core.py').read_bytes()).hexdigest(),'fixture_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'forward_native_failures':results,'regressed_clock_original_incorrectly_mutates_money':True,'Store_pytest_Docker_or_tests_module_imports':False,'native_runs':0}
f=out/'original-preimage-causal-result.json';assert not f.exists();f.write_bytes((json.dumps(result,indent=2)+'\n').encode('utf-8'));print('PURE_PREIMAGE',hashlib.sha256(f.read_bytes()).hexdigest(),json.dumps(result))
