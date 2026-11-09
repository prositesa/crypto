import ast,hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
old=W/'tests/unit/service/test_native_system_query_receiver.py'
text=old.read_text(encoding='utf-8');lines=text.splitlines(keepends=True);tree=ast.parse(text)
new=W/'tests/unit/service/test_native_system_history_real_clock.py'
assert not new.exists()
def extract(name):
 n=next(n for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name)
 start=min([n.lineno,*[d.lineno for d in n.decorator_list]])
 return ''.join(lines[start-1:n.end_lineno])+'\n'
def change(s,a,b):
 assert s.count(a)==1,(a,s.count(a))
 return s.replace(a,b)
header=''.join(lines[:next(n for n in tree.body if isinstance(n,ast.FunctionDef)).lineno-1])
header=header[:header.index('\ndef test_actual_v2_')] if '\ndef test_actual_v2_' in header else header
header=header.replace('from trader_domain.clock import ManualClock','from trader_domain.clock import SystemClock')
header=header.replace('import sys\n','import sys\nimport json\nfrom time import perf_counter_ns\n')
header=header.replace('from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS\n','from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS\nfrom tests.support.recon_real_clock import declared_world_at\n')
header=header.replace('Native qualification and complete close/cancel/replay acceptance remain open.','Actual SystemClock from first write; source30s and entry1s remain original.\nThis is controlled genuine P4/Source proof, never default readiness or AAL.\nN1 is unprofiled FIRST; scale and hostile controls await its real outcome.')
cls=extract('_NativeSourceHistory').replace('_NativeSourceHistory','_SystemClockSourceHistory').replace('clock: ManualClock','clock: SystemClock')
seed=extract('_seed_native_primary_history')
seed=seed.replace('_seed_native_primary_history','_seed_system_clock_primary_history').replace('_NativeSourceHistory','_SystemClockSourceHistory')
seed=change(seed,'    _publish_data(monkeypatch)\n','    real_clock = SystemClock()\n    initial_world = declared_world_at(real_clock)\n    _publish_data(monkeypatch)\n')
seed=change(seed,'        directory, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS\n','        directory, requested_leverage=1, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS,\n        fixture_clock=real_clock, fixture_world=initial_world,\n')
seed=change(seed,'        assert type(clock) is ManualClock\n        clock.advance_ns(START_MONO)\n        clock.step_utc_ns(-START_MONO)\n','        assert type(clock) is SystemClock\n        assert clock is real_clock\n')
seed=change(seed,'_native_parts(tmp_path / "market", original, prepare_risk=True)','_native_parts(tmp_path / "market", original, prepare_risk=True, fixture_clock=clock)')
seed=change(seed,'                consumed_world = replace(\n                    original.world,\n                    inputs=original.world.inputs.model_copy(','                fresh = declared_world_at(clock, state=original.world.state)\n                consumed_world = replace(\n                    fresh,\n                    inputs=fresh.inputs.model_copy(')
seed=change(seed,'                                for item in original.world.inputs.instruments\n','                                for item in fresh.inputs.instruments\n')
seed=change(seed,'await current.engine.submit(intent, deadline_ns=DEADLINE)','await current.engine.submit(\n                                    intent,\n                                    deadline_ns=clock.monotonic_ns() + (DEADLINE - START_MONO),\n                                )')
reopen=extract('_reopen_native_source_history').replace('_reopen_native_source_history','_reopen_system_clock_history').replace('_NativeSourceHistory','_SystemClockSourceHistory')
receiver=extract('_historical_system_receiver').replace('_historical_system_receiver','_system_clock_receiver').replace('_NativeSourceHistory','_SystemClockSourceHistory').replace('_seed_native_primary_history','_seed_system_clock_primary_history').replace('_reopen_native_source_history','_reopen_system_clock_history')
case=extract('test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once')
case=case.replace('test_actual_source_close_adopts_system_fills_from_two_physical_full_intervals_once','test_actual_system_clock_source_adopts_prior_and_current_system_fills_once')
case=case.replace('_historical_system_receiver','_system_clock_receiver')
case=change(case,'        clock = history.clock\n','        clock = history.clock\n        assert type(clock) is SystemClock\n')
# Only fixed before/after measurements; no monitoring/frames/timeout changes.
needle='                prior_pass = await recon.full(\n'
case=change(case,needle,'                prior_started, prior_mono = perf_counter_ns(), clock.monotonic_ns()\n'+needle)
needle='                assert prior_pass is not None\n'
case=change(case,needle,needle+'                prior_elapsed = perf_counter_ns() - prior_started\n                assert clock.monotonic_ns() > prior_mono\n')
ct=ast.parse(case)
calls=[n for n in ast.walk(ct) if isinstance(n,ast.Assign) and isinstance(n.value,ast.Await) and isinstance(n.value.value,ast.Call) and ast.unparse(n.value.value.func)=='recon.full']
assert len(calls)==4,len(calls)
last=max(calls,key=lambda n:n.lineno)
target=ast.unparse(last.targets[0]);literal=last.value.value.args[0]
assert isinstance(literal,ast.Constant)
needle='                '+target+' = await recon.full(\n'
assert case.count(needle)==1
case=case.replace(needle,'                final_started, final_mono = perf_counter_ns(), clock.monotonic_ns()\n'+needle)
needle='                assert '+target+' is not None\n'
case=change(case,needle,needle+'                final_elapsed = perf_counter_ns() - final_started\n                final_real_elapsed = clock.monotonic_ns() - final_mono\n                assert final_real_elapsed > 0\n                print("SYSTEMCLOCK_B3_TIMING " + json.dumps({"old_causes": 1, "prior_ns": prior_elapsed, "final_ns": final_elapsed, "final_clock_ns": final_real_elapsed}))  # noqa: T201 -- Fixed timing DATA only; no payload/locals/authority.\n')
out=header+'\n\n'+cls+'\n\n'+seed+'\n\n'+reopen+'\n\n'+receiver+'\n\n'+case
nt=ast.parse(out)
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id.startswith('test_') for n in ast.walk(nt))
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr in {'advance_ns','step_utc_ns'} for n in ast.walk(nt))
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='establish_restored' for n in ast.walk(nt))
assert sum(isinstance(n,ast.FunctionDef) and n.name.startswith('test_') for n in nt.body)==1
new.write_text(out,encoding='utf-8',newline='\n')
proof={'grade':'NEW_SYSTEMCLOCK_N1_SOURCE_WIP_NATIVE_UNRUN','old_file_sha256':hashlib.sha256(old.read_bytes()).hexdigest(),'new_file_sha256':hashlib.sha256(new.read_bytes()).hexdigest(),'old_original_one_not_invoked_or_modified':True,'first_store_original_SystemClock':True,'same_clock_db_reopen_actual_original_producer_path':True,'seed_budget':'actual mono immediately before submit +originalDEADLINE-START_MONO1s','source_budget':'Original30s unchanged','measurement':'Only small perf/SystemClock beforeafter on prior and final FULL, fixed metrics output; no monitoring','hostile4_and_scale':'Not yet authored/not accepted; N1 first','new_selector':'tests/unit/service/test_native_system_history_real_clock.py::test_actual_system_clock_source_adopts_prior_and_current_system_fills_once'}
(Q/'SYSTEMCLOCK_N1_AUTHORED_WIP.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8',newline='\n')
print(json.dumps(proof,indent=2))
