"""Explicit reviewed nine-cohort continuation after dual completed split-RED audits."""
import ast
import hashlib
import json
import subprocess
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[3]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
fixed = {
 'arm_single_host_r11_v1.py': 'd43f5e62aa30d2f4e0269054a80d9befa13aaff96f1b5629dc2ed3c76c99cc8e',
 'arm_single_inner_r11_v1.py': 'c92dbe1c48f26aad2967bd73283fe71b7d9b331c04a309a87d37418d76c9d5f1',
 'arm-single-plan-r11-v1.json': 'd9c601ede6e2cc4cd950e591f16969e2a41b23e3d75740b6d5ef8c291478f4ec',
 'arm-split-runtime-RED-completed-root-v1.json': '93587714ac69b55c8e384c86f87c7cb9a7b01989360c9c678bb86b0000c2eb2b',
 'arm-split-runtime-completed-independent-peer-linux-01a16039-v1.json': '02d4782194ef165e2839db3733d25a8ec9d0d41b22ed60e1bdd8e2b4d1cad62a'}
assert all(sha(H / n) == h for n, h in fixed.items())
for n in ['arm_single_host_r11_v1.py', 'arm_single_inner_r11_v1.py']: ast.parse((H / n).read_bytes())
plan = read(H / 'arm-single-plan-r11-v1.json'); groups = plan['cohorts']
assert [(g['leg'], g['cohort'], g['expected_cases']) for g in groups] == [('B', 'NEW43', 43), ('A', 'CLOCK', 1), ('B', 'CLOCK', 1), ('A', 'HYG', 1), ('B', 'HYG', 1), ('A', 'SUPPRESS', 1), ('B', 'SUPPRESS', 1), ('A', 'SCOPE', 1), ('B', 'SCOPE', 1)]
assert all(g['hard_timeout_seconds'] == 300 and g['architecture'] == 'arm64' for g in groups)
reuse = plan['reused_complete_A_NEW43']
for n, digest in reuse['artifact_pins'].items(): assert sha(H / n) == digest
assert len(set(reuse['expected_nodeids'])) == 43
for leg in ['A', 'B']:
    new = set(reuse['expected_nodeids']) if leg == 'A' else set(groups[0]['expected_nodeids'])
    globals_ = [n for g in groups if g['leg'] == leg and g['cohort'] != 'NEW43' for n in g['expected_nodeids']]
    assert len(globals_) == len(set(globals_)) == 4 and not new & set(globals_)
    assert new | set(globals_) == set(plan['original47_expected_nodeids'])
guardpath = H / 'arm-split-actual-guard-root-v3.json'; assert sha(guardpath) == '6bee2839669a4fe486d7de205c5e3f6cb095a8a839fa71f392fd0ab81138902b'
guard = read(guardpath)
assert len(guard['actual_source_pins']) == 981 and all(sha(ROOT / n) == d for n, d in guard['actual_source_pins'].items())
assert all(sha(Path(n)) == d for n, d in guard['shared_memory_pins'].items())
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode()
assert git('rev-parse', 'HEAD').strip() == git('rev-parse', 'origin/main').strip() == guard['head'] and git('status', '--porcelain') == guard['git_status_porcelain'] == ''
assert git('ls-files', '-s', '--', '.claude/settings.json') == guard['excluded_tracked_Claude_config_git_metadata']
review = H / 'arm-single-harness-completed-root-review-v1.json'; assert not review.exists()
review.write_bytes((json.dumps({'status': 'ROOT_NINE_ARM_SINGLE_GLOBAL_HARNESS_REVIEW_CLOSED', 'evidence_pins': fixed, 'all_original47_preserved_per_leg': True, 'one_reused_complete_A43_only_partial2_and45_zero_credit': True, 'nine_fresh_cohorts_MAXONE_no_AMD_repeat': True, 'inspection': 'Original v3 bounded owned cleanup/query, metadata error retention, source guards, original conftest/config and hook/vv/XML unchanged in meaning. Four global selectors separated into independent native subprocesses, SCOPE last; no scanner rewrite or reduced source inventory. Each still hard300, source6 and product5s fixed.', 'actual_guard_revalidated_now_same_frozen_whole_epoch': sha(guardpath), 'no_execution_by_reviewer': True, 'next': 'Only exact released nine cohorts. Preserve any timeout/RED and remaining debt; no further repartition or budget increase without root review.'}, indent=2) + '\n').encode())
mapping = {'host_runner_sha256': 'arm_single_host_r11_v1.py', 'inner_runner_sha256': 'arm_single_inner_r11_v1.py', 'plan_sha256': 'arm-single-plan-r11-v1.json', 'runtime_source981_pins_sha256': 'runtime-source981-pins.json', 'source_static_packet_sha256': 'packet.json', 'root_source_static_review_sha256': 'source-static-completed-root-review-v1.json', 'independent_source_static_review_sha256': 'source-static-completed-independent-peer-r11-v1.json', 'independent_RED_peer_sha256': 'runtime-stopped-RED-independent-peer-r11-v2.json', 'independent_RED_manifest_sha256': 'runtime-stopped-RED-manifest-independent-addendum-r11-v1.json'}
out = H / 'arm-single-root-release-v1.json'; assert not out.exists()
out.write_bytes((json.dumps({'status': 'ROOT_RELEASE_DURATION_ARM_SINGLE_GLOBALS_NINE_COHORTS', **{k: sha(H / n) for k, n in mapping.items()}, 'actual_guard_path': str(guardpath), 'actual_guard_sha256': sha(guardpath), 'root_harness_review_sha256': sha(review), 'prior_split_root_review_path': str(H / 'arm-split-runtime-RED-completed-root-v1.json'), 'prior_split_root_review_sha256': fixed['arm-split-runtime-RED-completed-root-v1.json'], 'prior_split_independent_execution_review_path': str(H / 'arm-split-runtime-completed-independent-peer-linux-01a16039-v1.json'), 'prior_split_independent_execution_review_sha256': fixed['arm-split-runtime-completed-independent-peer-linux-01a16039-v1.json'], 'prior_split_author_packet_sha256': sha(H / 'arm-split-runtime-completed-author-packet-r11-v1.json'), 'prior_split_RED_diagnosis_sha256': sha(H / 'arm-split-runtime-RED-diagnosis-author-r11-v1.json'), 'scope': 'One BNEW43 and eight A/B single-global cases. Existing completeA43 retained, no partial donation, no source/config/hard300/product5s changes. Stop remaining on any RED.', 'functional_slot_released_after_owned_absence_confirmed': True}, indent=2) + '\n').encode())
print(json.dumps({'review_sha256': sha(review), 'release_sha256': sha(out)}))
