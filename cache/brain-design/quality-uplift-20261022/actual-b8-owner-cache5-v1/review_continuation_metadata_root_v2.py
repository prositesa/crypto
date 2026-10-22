"""Root completed metadata review; no runtime, source import or actual-state freeze."""
import ast
import collections
import hashlib
import json
from pathlib import Path
H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
fixed = {
 'runtime-continuation-harness-preparation-v2.json': 'b14aa80768908fa082b0842aa919ef228a904b4689c6fed98f8d031e4cdb5e5d',
 'runtime-continuation-harness-independent-metadata-review-worker-v1.json': 'd37cbdc617736dbaae2fefe2633cb233b628196612a4a34e6402fddbaf961bd6',
 'run_b8_owner_continuation_host_linux_01a16039_v2.py': '0b9a5a27de400b644f25e5614bf1391d236981032abed6bb7e834d334a052b2b',
 'run_b8_owner_continuation_inner_linux_01a16039_v2.py': 'bbe198a8321c9b7209ccdb121438eec0570b9182bcfa4391e6f9ced86c43abf5',
 'runtime-plan-v2.json': '96e824ca6f9add88711ad2ff5a31a2106375cc69f7212f38681ae9ec2dfe7420',
 'runtime-input-pins-v2.json': 'abeebcf67b4520e6030cdb57fa530f5f0b847938a346130a855b8e9bccadb377',
 'continuation-harness-evidence-pins-v2.json': 'ca8fda452231aa88583bf1425792907b2202231082f79236cd95e56d2e8efedf',
 'test-repair-source-static-completed-root-review-v1.json': '3fa4c853bf95d8dab0ad25c49ad5df7d7dc50c7a35bd2aa47dddf0a5f0dae1e9',
 'test-repair-source-static-independent-peer-r11-v1.json': 'b840ef2cef488855eddcca8c6087ed81d0a1607c733909f96911610f444356d5'}
assert all(sha(H / n) == d for n, d in fixed.items())
evidence = load(H / 'continuation-harness-evidence-pins-v2.json')
assert len(evidence) == 51 and all(sha(H / n) == d for n, d in evidence.items())
peer = load(H / 'runtime-continuation-harness-independent-metadata-review-worker-v1.json')
assert not peer['findings']
assert all(sha(H / row['path']) == row['sha256'] for row in peer['pins'])
plan = load(H / 'runtime-plan-v2.json')
runtime = load(H / 'runtime-input-pins-v2.json')
source = load(H / 'source-pins-final-v2.json')
assert len(runtime) == 30 and len(source) == 29
assert all(sha(H / 'runtime-source-v2' / n) == d for n, d in runtime.items())
assert all(sha(H / 'source-v2' / n) == sha(H / 'frozen-source-v2' / n) == runtime[n] == d for n, d in source.items())
reuse = plan['reused_AMD_A63']
assert all(sha(H / n) == d for n, d in reuse['artifact_pins'].items())
for label in ('old_source29_pins', 'source_projection_proof', 'closed_RED_packet', 'closed_RED_root', 'closed_RED_execution_peer'):
 assert sha(H / reuse[label + '_path']) == reuse[label + '_sha256']
old = load(H / reuse['proof_path'])
passed = [r['nodeid'] for r in old['phase_reports'] if r['when'] == 'call' and r['outcome'] == 'passed']
assert passed == reuse['ids'] and len(set(passed)) == 63 and old['pytest_exit'] == 1
assert len(old['collected_unique_nodeids']) == 65
assert [g['expected_cases'] for g in plan['legs']] == [3, 66, 66, 66]
assert [(g['architecture'], g['leg']) for g in plan['legs']] == [('amd64', 'A'), ('amd64', 'B'), ('arm64', 'A'), ('arm64', 'B')]
fresh = plan['legs'][0]['expected_nodeids']
full = plan['full66_expected_nodeids_prospective']
assert len(fresh) == len(set(fresh)) == 3 and not set(fresh) & set(passed)
assert set(fresh) | set(passed) == set(full) and len(set(full)) == 66
for g in plan['legs']:
 ids = g['expected_nodeids']
 assert g['hard_timeout_seconds'] == 300 and len(set(ids)) == g['expected_cases']
 assert dict(collections.Counter(n.split('::', 1)[0] for n in ids)) == g['expected_module_case_counts_from_AST_and_prior_actual_IDs']
 assert dict(collections.Counter(n.split('[', 1)[0] for n in ids)) == g['expected_family_case_counts_from_AST_and_prior_actual_IDs']
for n in ['run_b8_owner_continuation_host_linux_01a16039_v2.py', 'run_b8_owner_continuation_inner_linux_01a16039_v2.py']:
 ast.parse((H / n).read_bytes())
out = H / 'runtime-continuation-harness-completed-root-metadata-review-v2.json'
assert not out.exists()
result = {'status': 'ROOT_CONTINUATION_V2_METADATA_CLEAR_PENDING_FRESH_RELEASE',
 'fixed_basis_pins': fixed, 'evidence51_raw_exact': True, 'peer_basis_pin_count': len(peer['pins']),
 'source29_frozen29_runtime30_raw_exact': True, 'old_RED_actual65_with63PASS_retained': True,
 'future_AMD_A3_disjoint_plus_old63_union66_not_single66': True,
 'other_three_previously_unstarted_full66_once_each': True,
 'root_review': 'Read complete host/inner and v1 diffs. Root/peer agree original security/full conftest/config/500 profile, private30, per-leg exact ordered IDs and family/module counters, 3 actual phases/XML/vv, timeout300/kill30/query30, stop remaining legs on RED and owned-absence requirement. Helpers/check_actual retained; filtered count is dynamic.',
 'runtime_release_or_guard_freeze': False,
 'limits': 'Original v1 RED and all earlier source/static evidence immutable. Prospective201 cases are not observed results. Fresh root clean published HEAD/actual/SAME2 guard required after actual cohort checkpoint; old981 guard cannot be reused. No actual B8/CFE-S01 package opening, durable journal, Clock/UTC/provider delivery or phase acceptance.'}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'status': result['status']}))
