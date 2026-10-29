from pathlib import Path
import ast,sys,hashlib,json
r=Path(r'C:/Users/NSDAA/.codex/worktrees/p5-dispatch-runtime/CRYPTO');out=Path(__file__).parent;p=r/'tests/unit/sim/__init__.py';t=ast.parse(p.read_text(encoding='utf-8'));nodes=[]
for n in t.body:
 if isinstance(n,ast.ImportFrom) and n.module and (n.module.startswith('trader_domain.') or n.module=='decimal'):nodes.append(n)
 elif isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id in {'D','NOW'} for x in n.targets):nodes.append(n)
 elif isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in {'D','NOW'}:nodes.append(n)
 elif isinstance(n,ast.FunctionDef) and n.name in {'core','profile','frame','order'}:nodes.append(n)
sys.path.insert(0,str(r/'src'));ns={};exec(compile(ast.fix_missing_locations(ast.Module(body=nodes,type_ignores=[])),str(p)+'::actual-data-only','exec'),ns);D=ns['D'];pf=ns['profile'](inverse=True);clock=ns['ManualClock'](ns['NOW']);e=ns['VenueCore'](pf,clock,wallet=D('.01'),isolated_collateral=D('.01'),leverage=10)
e.observe(ns['frame'](mark='20000',contract='20000',bids=(('19999','100'),),asks=(('20000','100'),)))
assert e.accept(ns['order'](pf)).executed_quantity==1
clock.advance_ns(1);income=e.funding('PUBLIC-LIQUIDATION-TIME',D('1.9995'),utc_ns=clock.now_utc_ns())
assert income.amount==D('-.0099975') and e.quantity==0 and e.fills[-1].liquidation
state=e.export_state();assert state.last_time_ns==income.utc_ns and len(e.wallet.as_tuple().digits)==400
assert 'fcntl' not in sys.modules and 'pytest' not in sys.modules and not any(n.startswith('trader.store') for n in sys.modules)
result={'status':'GREEN_ONLY_PREVIOUSLY_UNEXECUTED_ACTUAL_INVERSE_LIQUIDATION400_TIME_EXPORT_PURE','source_sha256':hashlib.sha256((r/'src/trader_domain/venue_core.py').read_bytes()).hexdigest(),'funding_amount':str(income.amount),'last_time_ns':state.last_time_ns,'actual_wallet400':str(e.wallet),'old_four_controls_retained_no_replay':'repaired-pure-first-four-and-fifth-fixture-refusal.json','native':0,'Store_pytest_Docker_or_tests_module_imports':False}
f=out/'repaired-pure-liquidation-only-result.json';assert not f.exists();f.write_bytes((json.dumps(result,indent=2)+'\n').encode('utf-8'));print('PURE_LIQUIDATION',hashlib.sha256(f.read_bytes()).hexdigest())
