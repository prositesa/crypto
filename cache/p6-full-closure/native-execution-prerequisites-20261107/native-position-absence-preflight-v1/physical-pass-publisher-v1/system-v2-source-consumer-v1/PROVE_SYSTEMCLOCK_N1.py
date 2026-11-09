import ast,hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(n):return ast.dump(n,include_attributes=False)
oldpath=W/'tests/unit/service/test_native_system_query_receiver.py'
newpath=W/'tests/unit/service/test_native_system_history_real_clock.py'
old=ast.parse(oldpath.read_text(encoding='utf-8'));new=ast.parse(newpath.read_text(encoding='utf-8'))
oldcase=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name=='test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once')
newcase=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_'))
oa=[dump(n) for n in ast.walk(oldcase) if isinstance(n,ast.Assert)]
na=[dump(n) for n in ast.walk(newcase) if isinstance(n,ast.Assert)]
assert len(oa)==113,len(oa)
original=[x for x in na if x in set(oa)]
assert original==oa,'all original money/custody/physical/deadline assertions exact in same order'
assert len(na)==116,len(na)
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id.startswith('test_') for n in ast.walk(new))
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in {'advance_ns','step_utc_ns'} for n in ast.walk(new))
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='establish_restored' for n in ast.walk(new))
assert sha(oldpath)=='fd55adb49b9451b2675b19dae3f760b2a604f57b59c7a4bdaacde2744b110e01'
assert not subprocess.check_output(['git','-C',str(W),'diff','--name-only','--','src']).strip()
seed=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name=='_seed_system_clock_primary_history')
submit=[n for n in ast.walk(seed) if isinstance(n,ast.Call) and ast.unparse(n.func)=='current.engine.submit']
assert len(submit)==1
deadline=next(k.value for k in submit[0].keywords if k.arg=='deadline_ns')
assert ast.unparse(deadline)=='clock.monotonic_ns() + (DEADLINE - START_MONO)'
fns={n.name:n for n in new.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
cl=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='_SystemClockSourceHistory')
clock=next(n for n in cl.body if isinstance(n,ast.AnnAssign) and n.target.id=='clock')
assert ast.unparse(clock.annotation)=='SystemClock'
assert len([n for n in new.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')])==1
assert not any(isinstance(n,ast.Call) and ast.unparse(n.func)=='pytest.mark.parametrize' for n in ast.walk(new))
run_sites=[]
for node in ast.walk(new):
 if isinstance(node,ast.Call) and ast.unparse(node.func)=='asyncio.run':
  owners=[n for n in ast.walk(new) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.lineno<=node.lineno<=n.end_lineno]
  owner=max(owners,key=lambda n:n.lineno)
  assert isinstance(owner,ast.FunctionDef)
  run_sites.append({'line':node.lineno,'sync_owner':owner.name})
for label in ('native_machine_risk','_receiver'):
 for n in ast.walk(new):
  if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id==label:
   owners=[x for x in ast.walk(new) if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef)) and x.lineno<=n.lineno<=x.end_lineno]
   assert isinstance(max(owners,key=lambda x:x.lineno),ast.FunctionDef),label
proof={
 'grade':'SOURCE_FROZEN_CANDIDATE_NATIVE_UNRUN_NOT_DEFAULT_READY',
 'lease':'ROOT_SYSTEMCLOCK_N1_TEST_SOURCE_LEASE 4add46df +Root exact _deny_start_ports annotation cofactor',
 'helper_checkpoint':'f0abc7eac907ac42a74a01fd58257975cbc417a9',
 'typed_census':'HISTORICAL_SYSTEMCLOCK_TYPED_DATA_CENSUS_V2.json 503e77a0',
 'file_sha256':{str(p.relative_to(W)):sha(p) for p in [newpath,W/'tests/support/recon_real_clock.py',W/'tests/unit/store/test_order_machine.py',W/'tests/unit/service/test_binance_capabilities.py',W/'tests/unit/service/test_native_recon_absence_receiver.py',W/'tests/unit/service/test_runtime_inputs.py']},
 'all_original_one_113_assertions_exact_in_same_order':True,
 'new_assertions':'Only actual SystemClock type and positive measured original monotonic elapsed on prior/final FULL',
 'original_passed_test_body_and_file_byteexact':True,
 'no_old_test_invocation_no_virtual_advance_no_post_reopen_establish_restored':True,
 'sync_async_fixture_preflight':run_sites,
 'actual_chain':'Initial original SystemClock/Store/P4 decision/NativeMarketPlans/Engine TX1+TX2 with genuine lost send observation; sameSQLite/Clock/kernelboot originalrestore; originalSource/query/fill/firstCover/Desk genuineSYSTEM closing/priorpartialFULL/currentfinalFULL/B3/physicalreceipt/completion/retirement',
 'receipt_helper':'Original public frame Receipt two fields sampled from same actual Clock; DATA only, not Source capability. Legacy receipt_at stays untouched, no SystemClock→ManualClock cast.',
 'deadline':'Original1s seed delta derived immediately at original submit; source30s and all freshness/unknown/financial/custody checks unchanged',
 'source_measurement':'Only fixed perf_counter/SystemClock before-after on prior and final FULL; request native -s if actual timing must be printed, no broad monitor',
 'static':'Mypy2/Ruff2/format2 PASS; helper5 source checks retained unchanged except additive public frame DATA helper',
 'selector':'tests/unit/service/test_native_system_history_real_clock.py::test_actual_system_clock_source_adopts_prior_and_current_system_fills_once',
 'selector_ast_sha256':hashlib.sha256(dump(newcase).encode()).hexdigest(),
 'gate_and_native':'Current defaultPG +one integrated batch source review pending; Root N1 first, no author native',
 'remaining':'Four intended interval/hash/reception negatives notyet authored/accepted; scale NOTreleased; historical-only/crossboot/otherrecord/default/currentunion/fullgates/merge/release/P5P6 remainOPEN',
}
p=Q/'SYSTEMCLOCK_N1_SOURCE_PROOF.json';p.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n')
(Q/'SYSTEMCLOCK_N1_SELECTORS.txt').write_text(proof['selector']+'\n',encoding='utf-8',newline='\n')
print(json.dumps({'proof_sha256':sha(p),'source_test_sha256':sha(newpath),'assertions':len(na),'sync_run_sites':run_sites},indent=2))
