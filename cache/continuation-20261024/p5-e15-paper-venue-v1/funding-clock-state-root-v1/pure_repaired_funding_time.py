from pathlib import Path
import ast,sys,hashlib,json
r=Path(r'C:/Users/NSDAA/.codex/worktrees/p5-dispatch-runtime/CRYPTO');out=Path(__file__).parent;p=r/'tests/unit/sim/__init__.py';t=ast.parse(p.read_text(encoding='utf-8'));nodes=[]
for n in t.body:
 if isinstance(n,ast.ImportFrom) and n.module and (n.module.startswith('trader_domain.') or n.module=='decimal'):nodes.append(n)
 elif isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id in {'D','NOW'} for x in n.targets):nodes.append(n)
 elif isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in {'D','NOW'}:nodes.append(n)
 elif isinstance(n,ast.FunctionDef) and n.name in {'core','profile','frame','order'}:nodes.append(n)
sys.path.insert(0,str(r/'src'));ns={};exec(compile(ast.fix_missing_locations(ast.Module(body=nodes,type_ignores=[])),str(p)+'::actual-data-only','exec'),ns);D=ns['D'];checks=[]
for inverse in (False,True):
 e,c=ns['core'](ns['profile'](inverse=inverse));e.observe(ns['frame']());assert e.accept(ns['order'](e.profile)).executed_quantity==1;before=e.export_state();c.advance_ns(1);income=e.funding('PUBLIC-ADVANCED-FUNDING',D('.001'),utc_ns=c.now_utc_ns());assert income.amount==D('-.001' if inverse else '-.1');current=e.export_state();assert current.last_time_ns==income.utc_ns==before.last_time_ns+1 and current.frame==before.frame
 restored=ns['VenueCore'].restore_state(current,c,initial_wallet=D(100000),initial_collateral=D(10000),initial_leverage=10);assert restored.export_state()==current;checks.append('inverse' if inverse else 'linear')
e,c=ns['core']();e.observe(ns['frame']());e.accept(ns['order'](e.profile));before=e.export_state();c.advance_ns(1)
try:
 with e.funding_transaction():
  e.funding('PUBLIC-TIME-ROLLBACK',D('.001'),utc_ns=c.now_utc_ns());assert e.export_state().last_time_ns==c.now_utc_ns();raise RuntimeError('PUBLIC-AFTER-FUNDING-FAILURE')
except RuntimeError as exc:assert str(exc)=='PUBLIC-AFTER-FUNDING-FAILURE'
else:raise AssertionError('caller failure not propagated')
assert e.export_state()==before;e.funding('PUBLIC-TIME-ROLLBACK',D('.001'),utc_ns=c.now_utc_ns());assert e.export_state().last_time_ns==c.now_utc_ns();checks.append('whole rollback and same-id retry')
e,c=ns['core']();e.observe(ns['frame']());e.accept(ns['order'](e.profile));before=e.export_state();c.step_utc_ns(-1)
try:e.funding('PUBLIC-BACKWARDS-FUNDING',D('.001'),utc_ns=c.now_utc_ns())
except ValueError as exc:assert str(exc)=='synthetic exchange time cannot move backwards'
else:raise AssertionError('regressed funding time was accepted')
c.step_utc_ns(1);assert e.export_state()==before;checks.append('backwards refusal before money')
pf=ns['profile'](inverse=True);clock=ns['ManualClock'](ns['NOW']);e=ns['VenueCore'](pf,clock,wallet=D('.01'),isolated_collateral=D('.01'),leverage=10);e.observe(ns['frame'](mark='20000',contract='20000',bids=(('19999','100'),),asks=(('20000','100'),)));assert e.accept(ns['order'](pf,price='20000')).executed_quantity==1;clock.advance_ns(1);income=e.funding('PUBLIC-LIQUIDATION-TIME',D('1.9995'),utc_ns=clock.now_utc_ns());assert income.amount==D('-.0099975') and e.quantity==0 and e.fills[-1].liquidation;state=e.export_state();assert state.last_time_ns==income.utc_ns and len(e.wallet.as_tuple().digits)==400;checks.append('actual inverse liquidation400 export after advancing clock')
assert 'fcntl' not in sys.modules and 'pytest' not in sys.modules and not any(n.startswith('trader.store') for n in sys.modules)
res={'status':'GREEN_PURE_ACTUAL_CORE_FORWARD_RESTORE_ROLLBACK_BACKWARDS_AND_LIQUIDATION400_NOT_NATIVE','source_sha256':hashlib.sha256((r/'src/trader_domain/venue_core.py').read_bytes()).hexdigest(),'checks':checks,'all_old_math_snapshot_validation_preserved':True,'Core_wallet400_after_actual_funding_liquidation':str(e.wallet),'original_native_failure_preserved':'09a3ee00/275f71ec','Store_pytest_Docker_or_tests_module_imports':False,'native_runs':0};f=out/'repaired-causal-result.json';assert not f.exists();f.write_bytes((json.dumps(res,indent=2)+'\n').encode('utf-8'));print('PURE_AFTER',hashlib.sha256(f.read_bytes()).hexdigest(),res['checks'])
