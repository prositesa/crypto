"""Root source/harness metadata closure, without running a mutant."""
import ast
import copy
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent; B = H.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
dump = lambda node: ast.dump(node, include_attributes=False)
fixed = {'preparation-packet-v1.json': '71be71105c319454ebb18e3c66e258106d49deb5c307d3189c1da176fec3c10d',
 'preparation-independent-source-harness-review-worker-v1.json': 'fd367824e18eb72bed433e00be2f65741c2e4d537dca3ef07d72f1f613f400d1',
 'run_causal6_host_r11_v1.py': '765e86729d74c86ea39a66318a87aeb04d2cfcf0d2afbf32e2990fcbff173088',
 'run_causal6_inner_r11_v1.py': '629fbffe127acfeef6c638e54a55f448ab77bf0a77f4283cd509e083484ac0d4',
 'runtime-plan-v1.json': '3aedc01d0bf0f58d2cc1dbad38c04f07aee79c73155579405eebe3c315216351',
 'source-preparation-proof-v1.json': '87bb0189f01d9fcd5ae9c0ac5fa82bede230d686fd78a3c2d823e14888ee1c8d',
 'evidence-pins-v1.json': '2287a95bd3267c9e69eadbec37cf0bb1c70a62585ffac22f6bb48619f0db22c7'}
assert all(sha(H / n) == d for n, d in fixed.items())
evidence = load(H / 'evidence-pins-v1.json')
assert len(evidence) == 203 and all(sha(H / n) == d for n, d in evidence.items())
peer = load(H / 'preparation-independent-source-harness-review-worker-v1.json')
assert not peer['findings']
assert all(sha(B / row['path']) == row['sha256'] for row in peer['immutable_basis'])
plan = load(H / 'runtime-plan-v1.json'); oldpins = load(B / 'runtime-input-pins-v1.json')
assert plan['MAXONE'] and plan['hard_timeout_seconds'] == 300
assert plan['owned_kill_timeout_seconds'] == plan['owned_exact_name_query_timeout_seconds'] == 30
assert plan['architecture'] == 'amd64' and plan['leg'] == 'A'
assert [c['id'] for c in plan['cases']] == ['BC01', 'BC02', 'BC03', 'BC04', 'BC05', 'BC06']
original = load(B / 'fresh-runtime/epoch-1792657970823371700/amd64-A/proof.json')
assert original['pytest_exit'] == 1 and len(original['collected_unique_nodeids']) == 65
passed = {r['nodeid'] for r in original['phase_reports'] if r['when'] == 'call' and r['outcome'] == 'passed'}
assert len(passed) == 63
checks = []
for case in plan['cases']:
 assert case['nodeid'] in passed
 pins = load(H / case['pins_relative'])
 assert len(pins) == len(oldpins) == 30
 assert sha(H / case['pins_relative']) == case['pins_sha256']
 assert {n for n in pins if pins[n] != oldpins[n]} == {case['changed_path']}
 assert all(sha(H / case['source_relative'] / n) == d for n, d in pins.items())
 old = ast.parse((B / 'frozen-source-v1' / case['changed_path']).read_bytes())
 new = ast.parse((H / case['source_relative'] / case['changed_path']).read_bytes())
 oldparent, newparent = old, new
 for field, index in case['AST_path'][:-1]:
  oldparent = getattr(oldparent, field); newparent = getattr(newparent, field)
  if index is not None: oldparent, newparent = oldparent[index], newparent[index]
 field, index = case['AST_path'][-1]
 if case['id'] == 'BC03':
  assert index is not None and isinstance(getattr(oldparent, field)[index], ast.Assign)
  getattr(newparent, field).insert(index, copy.deepcopy(getattr(oldparent, field)[index]))
 elif index is None:
  assert dump(getattr(oldparent, field)) != dump(getattr(newparent, field))
  setattr(newparent, field, copy.deepcopy(getattr(oldparent, field)))
 else:
  assert dump(getattr(oldparent, field)[index]) != dump(getattr(newparent, field)[index])
  getattr(newparent, field)[index] = copy.deepcopy(getattr(oldparent, field)[index])
 assert dump(old) == dump(new), case['id']
 checks.append({'id': case['id'], 'baseline_actual_PASS': True, 'one_route_inverse_whole_AST_exact': True,
  'other29_tests_config_conftest_raw_exact': True, 'first_oracle_rules': case['first_oracle_rules']})
out = H / 'preparation-completed-root-source-harness-review-v1.json'; assert not out.exists()
result = {'status': 'ROOT_FINITE_CAUSAL6_SOURCE_HARNESS_CLEAR_PENDING_FRESH_RELEASE',
 'basis_pins': fixed, 'evidence203_exact': True, 'cases': checks,
 'root_review': 'Full host/inner read. One fresh AMD-A selected actual-PASS node per mutant, full original conftest/config and private30/security/image retained. Exact callFAIL and declared location/statement/message fragments only classify intended first oracle. Survivor is zero kill; unexpected failure/infra/guard/timeout/absence uncertainty stops. Actual setup+call+teardown/XML/vv required; root and different peer must still inspect actual first failing assertion. No later assertions donated.',
 'runtime_release_or_guard_freeze': False, 'observed_mutant_results': None,
 'metadata_STOP_preserved': 'path_STOP selected nonexistent runtime-source; inverse_STOP treated deleted BC03 assignment as replacement. Root-only reviewer corrected old input location to registered frozen-source-v1 and inserted deleted node for BC03 inverse; both scripts retained. No source, fixture, harness or runtime rerun.',
 'limits': 'Six finite trusted fixture snapshots only; no original65 baseline rerun and no GREEN65 claim. Original RED/source/static immutable. Fresh actual clean published HEAD/SAME2 guard required. No actual B8/CFE-S01 opening or Clock/UTC/provider/financial authority.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'status': result['status']}))
