from pathlib import Path
import ast,json,subprocess,sys,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');directory=root/'.cache/continuation-20261024';original=directory/'run_uid_context_diag_leg_a_v2.py'
text=original.read_text(encoding='utf-8');old="assert tests == ['tests/unit/execution/test_native_oms_outcome.py::test_actual_sql_failure_rolls_back_order_h1_effects_and_all_financial_steps[fill]'], 'EXACT_FAILED_NODE_ONLY'"
assert text.count(old)==1
nodes=['tests/unit/execution/test_native_oms_outcome.py::test_native_fill_commits_original_effects_and_complete_financial_successors','tests/unit/execution/test_native_oms_outcome.py::test_native_duplicate_uses_committed_effects_without_financial_or_sql_replay','tests/unit/execution/test_native_oms_outcome.py::test_actual_sql_failure_rolls_back_order_h1_effects_and_all_financial_steps[fill]']
new='assert tests == '+repr(nodes)+", 'EXACT_REVIEWED_LOCAL_PREFIX_ONLY'";text=text.replace(old,new);ast.parse(text)
runner=directory/'run_uid_context_diag_leg_a_prefix5.py';assert not runner.exists();runner.write_bytes(text.encode('utf-8'))
archive=directory/'linux-archives/UID-PEER-LEG-A-CONTEXT-DIAGNOSTIC-V2'
(archive/'local-prefix5-scope-proof.json').write_bytes(json.dumps({'review':'f32f54b1f9baf0c8adc6eb91f8cded06c139e7a0c88e8734937cadb2e30a591f','only_runner_scope_guard_changed':True,'source2046_and_passive_plugin_unchanged':True,'nodes_in_original_order':nodes,'expected_cases':5,'runner_sha256':hashlib.sha256(runner.read_bytes()).hexdigest(),'diagnostic_only':True,'original_failure_cause':'UNKNOWN','if_all_pass':'NONREPRODUCTION_ONLY_NO_GATE_UPGRADE'},indent=2).encode('utf-8'))
subprocess.run([sys.executable,'-I','-X','utf8',str(runner),str(archive),'UID-PEER-LOCAL-PREFIX5-LEG-A-V2',*nodes],cwd=root,check=True)
