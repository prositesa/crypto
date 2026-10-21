"""Audit two nonoverlapping terminal runs; preserve the first label/count mistake."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import re
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
sha_bytes = lambda data: hashlib.sha256(data).hexdigest()
git = lambda *args: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=ROOT).decode().strip()
FREEZE = HERE / 'prototype-before-d992815e-v1.json'
BUNDLE = HERE / 'candidate-bundle-v14-pinned.json'
assert sha(FREEZE) == '00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46'
assert sha(BUNDLE) == 'ec981488d6bb7ff50ea5fdb3fc718f8c5334a64ea8d1358793600cb2c82c3300'
freeze, bundle = json.loads(FREEZE.read_text()), json.loads(BUNDLE.read_text())


def actual_exact():
    assert len(freeze['pins']) == 968 and len(bundle['paths']) == 7
    assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
    assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
    assert all(sha(ROOT / p) == value for p, value in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())
    meta = runpy.run_path(str(HERE.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only_no_product_import')
    assert meta['inventory']() == set(freeze['pins']) | set(freeze['ignored_extra_file_pins_hash_only_no_config_content'])
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head']
    assert not git('status', '--porcelain')
    assert all(sha(Path(row['candidate'])) == row['candidate_sha256'] for row in bundle['paths'].values())


def one_run(name, label, count, metadata_count):
    run = ROOT / '.cache/linux-gate' / label / 'run-0001'
    raw_path, summary_path = run / 'run.log', run / 'summary.json'
    raw = raw_path.read_text(encoding='utf-8')
    summary = json.loads(summary_path.read_text())
    marker = 'GUARD-' + name.upper() + '-RESULT '
    inner_markers = [json.loads(line.removeprefix(marker)) for line in raw.splitlines() if line.startswith(marker)]
    linux_markers = [json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
    assert len(inner_markers) == len(linux_markers) == 1
    inner, linux = inner_markers[0]['receipt'], linux_markers[0]
    encoded = (json.dumps(inner, indent=2) + '\n').encode()
    assert sha_bytes(encoded) == inner_markers[0]['sha256']
    assert summary['label'] == label and summary['head'] == freeze['head']
    assert summary['verdict'] == 'GREEN' and summary['findings'] == []
    assert set(summary) == {'label', 'head', 'verdict', 'findings', *linux}
    assert all(summary[key] == value for key, value in linux.items())
    assert linux['python'] == '3.14.8' and linux['machine'] == 'x86_64'
    assert set(linux['steps']) == {'snapshot', 'install', 'run'}
    assert all(linux['steps'][step]['exit'] == 0 for step in linux['steps'])
    assert linux['steps']['snapshot']['files'] == 969 and linux['steps']['snapshot']['skipped'] == 0
    start_path, host_path = HERE / (name + '-host-start-v1.json'), HERE / (name + '-host-result-v1.json')
    start, host = json.loads(start_path.read_text()), json.loads(host_path.read_text())
    assert host['exit'] == inner['pytest_exit'] == 0
    assert host['actual968_same2_inventory969_exact_after']
    assert host['start_receipt_sha256'] == sha(start_path)
    assert start['actual968_same2_inventory969_exact_before'] and start['network'] is False
    assert start['host_helper_sha256'] == sha(HERE / ('run_' + name + '_host_v14.py'))
    assert start['inner_helper_sha256'] == sha(HERE / ('run_' + name + '_linux_v14.py'))
    assert start['freeze_sha256'] == sha(FREEZE) == inner['freeze_sha256']
    assert start['bundle_sha256'] == sha(BUNDLE) == inner['bundle_sha256']
    assert start['image'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    argv = start['normal_docker_argv']
    assert argv[argv.index('--memory') + 1] == '4g'
    assert argv[argv.index('--network') + 1] == 'none'
    assert all(inner['source_stable'].values()) and len(inner['source_stable']) == 4
    assert inner['normal_package_origins'] == {'trader.risk.memory_store': '/work/src/trader/risk/memory_store.py', 'trader.risk.paper_guard': '/work/src/trader/risk/paper_guard.py', 'trader.admin.ctl.virtual_account': '/work/src/trader/admin/ctl/virtual_account.py'}
    assert inner['expected_cases'] == metadata_count
    assert inner['pytest_report'] == {'exit_status': 0, 'outcomes': {'passed': count}, 'deselected': 0, 'failures': [], 'skips': {}}
    ids = re.findall(r'^(tests/\S+) PASSED$', raw, flags=re.MULTILINE)
    assert len(ids) == len(set(ids)) == count
    assert f'collected {count} items' in raw and f'{count} passed in ' in raw
    return {'label': label, 'actual_passed': count, 'original_expected_count_metadata_preserved': metadata_count, 'raw_sha256': sha(raw_path), 'summary_sha256': sha(summary_path), 'host_sha256': sha(host_path), 'start_sha256': sha(start_path), 'inner_sha256': sha_bytes(encoded), 'pytest_report': inner['pytest_report'], 'nodeids': ids, 'command': inner['pytest_command'], 'max_rss_kib': linux['max_rss_kib'], 'seconds': linux['steps']['run']['seconds']}


def main():
    out = HERE / 'cache-v14-union211-completed-audit-v1.json'
    assert not out.exists()
    actual_exact()
    first = one_run('focused211', 'R11-GUARD-BINDING-FOCUSED211', 176, 211)
    second = one_run('missing35', 'R11-GUARD-BINDING-MISSING35', 35, 35)
    assert not (set(first['nodeids']) & set(second['nodeids']))
    union = set(first['nodeids']) | set(second['nodeids'])
    assert len(union) == 211
    counts = Counter(node.split('::', 1)[0] for node in union)
    assert counts == {
        'tests/unit/ctl/test_native_guard_policy_binding.py': 56,
        'tests/unit/ctl/test_native_risk_policy_binding.py': 38,
        'tests/unit/ctl/test_paper_fee_wiring.py': 28,
        'tests/unit/ctl/test_stage_a_wiring.py': 47,
        'tests/unit/ctl/test_native_risk_config_source.py': 35,
        'tests/unit/ctl/test_paper_guard_wiring.py': 7,
    }
    proofs = {
        'candidate-v14-source-fixture-AST-proof-v1.json': '90ddeb4c4afe875e666f85dd49be9bffff7c7eda47defd6a2f08cb651ec0b797',
        'mypy-v14/receipt.json': 'a565c5fca6683d6768e985c9b80a136cf77194e9c1916996959ccd2c5ebdd75b',
        'statics-v14/receipt.json': '8e378ba1a76628e2940cf52c9da5eca7859f0beb1af43dc6fcfdcf5f69ce9362',
        'ruff-v12/receipt.json': 'edc4fd07296dc3892037ee5f52255d041e0d322e41807f3dd90440d06f95d079',
    }
    assert all(sha(HERE / p) == value for p, value in proofs.items())
    actual_exact()
    receipt = {'schema': 'native-guard-cache-v14-completed-union211-audit-v1', 'cache_union211_pass': True, 'all211_unique_nodeids': sorted(union), 'module_case_counts': dict(counts), 'first_label_metadata_mistake': 'Original first label/expected_cases211 preserved verbatim; actual first collected/passed176 only. Omitted native-risk-config35 ran once in a separate disjoint terminal run. No first176 rerun or retrospective raw rewrite.', 'runs': [first, second], 'bundle_sha256': sha(BUNDLE), 'freeze_sha256': sha(FREEZE), 'actual968_same_memory2_inventory969_hashonly_extra_exact_before_after': True, 'head_origin_clean': freeze['head'], 'proof_pins': proofs, 'adoption_or_whole_gate_acceptance': False, 'auditor_sha256': sha(Path(__file__))}
    out.write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'cache_union211_pass': True, 'module_case_counts': dict(counts), 'actual_adoption': False}))


if __name__ == '__main__':
    main()
