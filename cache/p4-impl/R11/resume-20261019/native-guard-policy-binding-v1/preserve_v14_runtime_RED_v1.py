"""Preserve the exact terminal RED and pre-gate fixture failure, without relabelling."""
from pathlib import Path
import hashlib
import json
import re

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
RUN = ROOT / '.cache/linux-gate/R11-GUARD-BINDING-FOCUSED211/run-0001'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
freeze_path, bundle_path = HERE / 'prototype-before-d992815e-v1.json', HERE / 'candidate-bundle-v14-pinned.json'
assert sha(freeze_path) == '00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46'
assert sha(bundle_path) == 'ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300'
freeze, bundle = json.loads(freeze_path.read_text()), json.loads(bundle_path.read_text())
raw = (RUN / 'run.log').read_text(encoding='utf-8')
prefix = 'GUARD-FOCUSED211-RESULT '
markers = [json.loads(line.removeprefix(prefix)) for line in raw.splitlines() if line.startswith(prefix)]
assert len(markers) == 1
inner = markers[0]['receipt']
assert hashlib.sha256((json.dumps(inner, indent=2) + '\n').encode()).hexdigest() == markers[0]['sha256']
report = inner['pytest_report']
assert report['exit_status'] == inner['pytest_exit'] == 1
assert report['outcomes'] == {'failed': 1, 'passed': 52} and report['deselected'] == 0 and report['skips'] == {}
assert report['failures'] == [{'id': 'tests/unit/ctl/test_native_guard_policy_binding.py::test_a_new_verified_positive_cannot_reuse_the_old_financial_anchor', 'kind': 'failed', 'fingerprint': 'c73d2c07d09dcadbbf9ad487da943d6ee80f4333c55711ad10805aaa426df5be', 'lines': ["E   AssertionError: (<RiskCode.POSITION_CONFLICT: 'RISK.POSITION_CONFLICT'>,)"]}]
assert 'collected 176 items' in raw and '1 failed, 52 passed in 303.19s' in raw
passed = re.findall(r'^(tests/\S+) PASSED$', raw, flags=re.MULTILINE)
assert len(set(passed)) == len(passed) == 52
assert all(inner['source_stable'].values())
assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
assert all(sha(ROOT / p) == value for p, value in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())
assert all(sha(Path(row['candidate'])) == row['candidate_sha256'] for row in bundle['paths'].values())
summary = json.loads((RUN / 'summary.json').read_text())
assert summary['verdict'] == 'RED' and summary['steps']['run']['exit'] == 1
out = HERE / 'cache-v14-terminal-RED-preserved-v1.json'
assert not out.exists()
out.write_text(json.dumps({'schema': 'native-guard-cache-v14-terminal-RED-preserved-v1', 'verdict': 'RED', 'collected': 176, 'executed_passed': 52, 'executed_failed': 1, 'collected_not_executed_due_to_maxfail': 123, 'label_expected_count_error_preserved': 211, 'additional_native_risk_config35_not_in_original_command': True, 'pytest_report': report, 'passed52_nodeids': passed, 'failure_cause': 'Second ENTER targets the already reserved same instrument. The genuine independent financial prerequisite refuses POSITION_CONFLICT before reaching the new binding oracle.', 'no_production_guard_or_position_limit_change': True, 'raw_sha256': sha(RUN / 'run.log'), 'summary_sha256': sha(RUN / 'summary.json'), 'host_sha256': sha(HERE / 'focused211-host-result-v1.json'), 'inner_sha256': markers[0]['sha256'], 'bundle_sha256': sha(bundle_path), 'freeze_sha256': sha(freeze_path), 'actual968_memory2_hashonlyextra_candidate7_exact': True, 'helper_sha256': sha(Path(__file__)), 'acceptance': False}, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'raw_sha256': sha(RUN / 'run.log'), 'verdict': 'RED', 'passed': 52, 'failed': 1, 'collected': 176}))
