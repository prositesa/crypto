from pathlib import Path
import ast, copy, hashlib, json
R=Path('C:/Users/NSDAA/CRYPTO');WT=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
B=R/'.cache/continuation-20261024/linux-runtime-reconciliation/l7-strict-gate-candidate'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
ready=B/'proof/source-ready.json';assert sha(ready)=='72b6c5a0fef7c8167a6b0abe89cb90008c0a0ff6fc59fa910d700a33cb53bd6d'
spec=json.loads(ready.read_text(encoding='utf-8'));pins={}
for row in spec['files']:
 p=row['path'];before=B/'before'/p;assert sha(before)==row['before_sha256']
 if row['action']=='MODIFY':assert sha(B/'source'/p)==row['sha256']
 else:assert row['action']=='DELETE' and not(B/'source'/p).exists()
 pins[p]={'action':row['action'],'before_sha256':row['before_sha256'],'candidate_sha256':row['sha256'],'actual_WT_before_matches':sha(WT/p)==row['before_sha256']}
def defs(p,folder):return {n.name:n for n in ast.parse((B/folder/p).read_bytes()).body if isinstance(n,(ast.FunctionDef,ast.ClassDef,ast.AsyncFunctionDef))}
x,y=defs('scripts/linux_gate.py','before'),defs('scripts/linux_gate.py','source')
exact_gate=sorted(k for k in x.keys()&y.keys() if ast.dump(x[k])==ast.dump(y[k]));assert len(exact_gate)==78
changed_gate=sorted(k for k in x.keys()&y.keys() if ast.dump(x[k])!=ast.dump(y[k]))
def assignments(p,folder):
 out={}
 for n in ast.parse((B/folder/p).read_bytes()).body:
  if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name):out[n.target.id]=n
  elif isinstance(n,ast.Assign):
   for t in n.targets:
    if isinstance(t,ast.Name):out[t.id]=n
 return out
c,d=assignments('scripts/linux_gate.py','before'),assignments('scripts/linux_gate.py','source')
assert all(ast.dump(c[k])==ast.dump(d[k]) for k in c.keys()&d.keys());assert len(c.keys()&d.keys())==76
assert ast.literal_eval(d['PASSED_FLOOR'].value)==15800
assert ast.unparse(d['ALLOWED_NONWINDOWS_SKIPS'].value)=='frozenset()'
assert not any(k in d for k in ('LEDGER_PATH','LEDGER_BASELINE','_BASELINE_NODES','OWNER_TASKS'))
mapping=B/'proof/retirement-and-port-mapping.json';m=json.loads(mapping.read_text(encoding='utf-8'))
a,b=defs('tests/unit/scaffold/test_linux_gate.py','before'),defs('tests/unit/scaffold/test_linux_gate.py','source')
assert set(a)-set(b)=={r['name'] for r in m['retirements']};assert len(m['retirements'])==43
for row in m['retirements']:
 fn=a[row['name']];assert hashlib.sha256(ast.dump(fn).encode()).hexdigest()==row['old_AST_sha256']
 assert [ast.unparse(v) for v in ast.walk(fn) if isinstance(v,ast.Assert)]==row['old_assertions']
 assert all(t.split('::')[-1] in b for t in row['strict_target_nodes'])
for name in m['test_definitions_exact']:assert ast.dump(a[name])==ast.dump(b[name])
assert len(m['test_definitions_exact'])==47
for name in m['compare_call_only_ports']:
 n=copy.deepcopy(b[name]);old_call=next(v for v in ast.walk(a[name]) if isinstance(v,ast.Call) and isinstance(v.func,ast.Name) and v.func.id=='compare')
 for v in ast.walk(n):
  if isinstance(v,ast.Call) and isinstance(v.func,ast.Name) and v.func.id=='compare':
   assert len(v.args)==1;v.args=[copy.deepcopy(old_call.args[0]),v.args[0],copy.deepcopy(old_call.args[2])]
 assert ast.dump(a[name])==ast.dump(n)
# Native orchestration surfaces stay exact, including original plugin and diagnostic fixtures.
for name in ('tools_spec','leg_spec','arm64_main','_run_parallel','run_container','single_findings','PytestRecorder','observe','_observe_leg','report_problems','_report_findings','failure_evidence'):
 assert name in exact_gate,name
assert ast.dump(a['_results'])==ast.dump(b['_results'])
result={'status':'INDEPENDENT_STRICT3_SOURCE_REVIEW_CLOSED','issues':[],'reviewer':'KR4, independent of handoff author','source_ready_sha256':sha(ready),'pins':pins,'retirement43':{'exact_original_name_set_and_AST_hashes':True,'all_original_assertions_recorded_exact':True,'all_named_strict_port_targets_exist':True,'interpretation':'retire only removed waiver/owner/baseline/ceiling policy; report/clean/fingerprint/raw actual error obligations retained or explicitly ported, no runtime credit donated'},'preserved':{'gate_definitions_AST_exact':78,'all_76_common_constants_AST_exact':True,'PASSED_FLOOR':15800,'same_container_limits_timeouts_slots_locks_images_native_profiles_commands_ARM':True,'pytest_plugin_recorder_and_fingerprints_exact':True,'raw_result_fixture_results_exact':True,'retained_test_defs_AST_exact':47,'four_compare_API_ports_whole_AST_reverse_exact':True,'infrastructure_case':'only dead LEDGER_PATH setattr removed; original exitINFRA and message assertions retained','kind_leg_case':'two exact actual failure messages replace former third stale-exception finding; both leg/kind identities explicitly asserted'},'strict_policy_review':{'fail_collect_setup_teardown':'every observed failure tuple yields RED regardless of process status or a former known ledger entry; outcome counts without corresponding rows also RED','mypy':'each actual parsed diagnostic RED; exit1 without diagnostics RED','skip':'source-pinned empty non-Windows allowset; every positive reason or unaccounted skip and any xfailed outcome RED','reports':'no report, status/process mismatch, missing step, invalid/empty report/floor all RED','diagnostic_soft_collection':'original native PYTEST_OK/MYPY_OK0or1 and continue-on-collection-errors preserved solely to collect diagnostics; strict compare rejects them honestly','legacy_json':'no transition load/match/baseline path remains; new negative fixture writes arbitrary old exception JSON but actualfailure still RED','no_alternative_exceptions_added':True},'artifact_review':{'new':'observed-results.json actual-only failures/fingerprints/lines,mypy,skips,step exits,run identity; no owners/ceilings or reusable permission fields','failure_summary_unchanged_contract':'failures.json exact actual evidence, summary verdict/count/status/INFRA retained with strict policy metadata','consumer_search':'read-only rg across actual tracked scripts/tests/tools and original _wf *.py/*.js found only existing gate/test pair; no matches in run_pinned_gate.py/run_pinned_linux.py/freeze_committed_source.py','bounded_qualification':'historical ignored archives/old frozen runs remain untouched; no assertion that every arbitrary cache format was globally inventoried'},'review_method':'source/AST/JSON/hash only; no production imports/tests/native/mypy/Git/source edits','runtime_acceptance':False,'source_acceptance_scope':'only strict3 implementation/source review; L6/L7 fullgate and migration acceptance remain separate','next':'ROOT apply only after authorized acceptance preconditions, checkpoint coherent source, actual owned scaffold native check; current immutable old gates not restarted','proof_pins':{name:sha(B/'proof'/name) for name in ('changes.patch','retirement-and-port-mapping.json','native-selection-proposed.json')}}
encoded=(json.dumps(result,indent=2,sort_keys=True)+'\n').encode();(B/'proof/kr4-independent-review.json').write_bytes(encoded)
print(json.dumps({'receipt':str(B/'proof/kr4-independent-review.json'),'sha256':hashlib.sha256(encoded).hexdigest(),'status':result['status'],'issues':[],'all_actual_preimages_match':all(v['actual_WT_before_matches'] for v in pins.values())},indent=2))

