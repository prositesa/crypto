"""Expected functional old-source RED stays RED; no collection/attribute-failure proxy."""
from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
RUN = ROOT / '.cache/linux-gate/R11-GUARD-BINDING-ORIGINALSOURCE-CAUSAL1/run-0001'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()


def main():
    freeze_path, bundle_path = HERE / 'prototype-before-d992815e-v1.json', HERE / 'candidate-bundle-v17-pinned.json'
    assert sha(freeze_path) == '00fa6a2f817240963ad1b19de03a869ae86045c70e401fdee78ef912bd163b46'
    assert sha(bundle_path) == 'f59573c704d0dac867328f6831a02fc950fdb45276519e1c7d1f7b2e0d6205b8'
    freeze, bundle = json.loads(freeze_path.read_text()), json.loads(bundle_path.read_text())
    assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
    assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
    assert all(sha(ROOT / p) == value for p, value in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())
    assert all(sha(Path(row['candidate'])) == row['candidate_sha256'] for row in bundle['paths'].values())
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head']
    assert not git('status', '--porcelain')
    meta = runpy.run_path(str(HERE.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')
    assert meta['inventory']() == set(freeze['pins']) | set(freeze['ignored_extra_file_pins_hash_only_no_config_content'])
    raw_path = RUN / 'run.log'
    raw = raw_path.read_text(encoding='utf-8')
    prefix = 'GUARD-CAUSAL1-RESULT '
    markers = [json.loads(line.removeprefix(prefix)) for line in raw.splitlines() if line.startswith(prefix)]
    linux_markers = [json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
    assert len(markers) == len(linux_markers) == 1
    inner, linux = markers[0]['receipt'], linux_markers[0]
    assert hashlib.sha256((json.dumps(inner, indent=2) + '\n').encode()).hexdigest() == markers[0]['sha256']
    summary = json.loads((RUN / 'summary.json').read_text())
    assert summary['verdict'] == 'RED' and summary['label'] == RUN.parent.name
    assert summary['head'] == freeze['head'] and inner['pytest_exit'] == 1
    assert linux['python'] == '3.14.8' and linux['machine'] == 'x86_64'
    assert linux['steps']['snapshot']['exit'] == linux['steps']['install']['exit'] == 0
    assert linux['steps']['run']['exit'] == 1 and linux['steps']['snapshot']['files'] == 969
    assert linux['steps']['snapshot']['skipped'] == 0
    assert 'collected 1 item' in raw and '1 failed in ' in raw
    report = inner['pytest_report']
    assert report['exit_status'] == 1 and report['outcomes'] == {'failed': 1}
    assert report['deselected'] == 0 and report['skips'] == {} and len(report['failures']) == 1
    failure = report['failures'][0]
    nodeid = 'tests/unit/ctl/test_native_guard_policy_binding.py::test_valid_math_cannot_donate_a_different_guard_operand[headroom-PAPER]'
    assert failure['id'] == nodeid and failure['kind'] == 'failed'
    assert 'DID NOT RAISE' in '\n'.join(failure['lines'])
    assert 'InvalidCommit' in '\n'.join(failure['lines'])
    assert 'AttributeError' not in '\n'.join(failure['lines'])
    assert 'POSITION_CONFLICT' not in '\n'.join(failure['lines'])
    assert all(inner['source_stable'].values()) and inner['expected_cases'] == 1
    assert inner['freeze_sha256'] == sha(freeze_path) and inner['bundle_sha256'] == sha(bundle_path)
    assert inner['pytest_command'][-1] == nodeid
    start_path, host_path = HERE / 'causal1-host-start-v1.json', HERE / 'causal1-host-result-v1.json'
    start, host = json.loads(start_path.read_text()), json.loads(host_path.read_text())
    assert host['exit'] == 1 and host['actual968_same2_inventory969_exact_after']
    assert host['start_receipt_sha256'] == sha(start_path)
    assert start['host_helper_sha256'] == sha(HERE / 'run_causal1_host_v17.py')
    assert start['inner_helper_sha256'] == sha(HERE / 'run_causal1_linux_v17.py')
    assert start['network'] is False and start['actual968_same2_inventory969_exact_before']
    argv = start['normal_docker_argv']
    assert argv[argv.index('--memory') + 1] == '4g' and argv[argv.index('--network') + 1] == 'none'
    assert start['image'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    helper_text = (HERE / 'run_causal1_linux_v17.py').read_text()
    assert "if name.startswith('src/'):\n            continue" in helper_text
    proof = json.loads((HERE / 'cache-v17-union211-completed-audit-v1.json').read_text())
    assert proof['cache_union211_pass'] and nodeid in proof['all211_unique_nodeids']
    out = HERE / 'cache-v17-oldsource-causal1-audit-v1.json'
    assert not out.exists()
    out.write_text(json.dumps({'schema': 'native-guard-original-source-functional-causal1-audit-v17', 'expected_functional_oldsource_RED_confirmed': True, 'verdict_remains': 'RED', 'bundle_sha256': sha(bundle_path), 'freeze_sha256': sha(freeze_path), 'original_source3_untouched_normal_imports_final_migrated_tests4_only': True, 'same_final_verified_case_passes_new_source_and_fails_oldsource_refusal': nodeid, 'financial_prerequisite': 'Unmodified selected test calls _approved: actual normal native factory and actual configured method derive/evaluate, approval non-null, independent verify_approval true before entering the failed pytest.raises(InvalidCommit).', 'financial_clock_entry_scope': 'The declared synthetic prepared-decision fixture does not claim current native temporal/ENTRY authority.', 'pytest_report': report, 'raw_sha256': sha(raw_path), 'summary_sha256': sha(RUN / 'summary.json'), 'host_sha256': sha(host_path), 'inner_sha256': markers[0]['sha256'], 'actual968_memory2_hashonly_extra_exact': True, 'adoption_or_whole_gate_acceptance': False, 'helper_sha256': sha(Path(__file__))}, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'expected_functional_oldsource_RED_confirmed': True, 'verdict_remains': 'RED', 'failure': failure}))


if __name__ == '__main__':
    main()
