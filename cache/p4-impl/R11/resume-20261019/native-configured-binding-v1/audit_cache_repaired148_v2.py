"""Completed cache148 proof only; no source adoption, product imports or reruns."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
RUN = ROOT / '.cache/linux-gate/R11-CONFIGURED-BINDING-REPAIRED148/run-0001'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
hash_bytes = lambda b: hashlib.sha256(b).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()


def main():
    out = HERE / 'cache-repaired148-root-source-audit-v1.json'
    assert not out.exists()
    freeze_path, bundle_path = HERE / 'prototype-before-f3470df1.json', HERE / 'candidate-bundle-sourcev3-testv8-six.json'
    assert sha(freeze_path) == '6f1e1ca109c28af560babcecfdd7d5fd486711fffc6f62adac77d1e816a26afd'
    assert sha(bundle_path) == 'f7811893874c8fb8839be2c71d9754da98e4a18fbfd5f9cd0dfa26148e9f6d5e'
    freeze, bundle = json.loads(freeze_path.read_text()), json.loads(bundle_path.read_text())
    pins = freeze['pins']
    before = {p: sha(ROOT / p) for p in pins}
    memory_before = {p: sha(Path(p)) for p in freeze['shared_memory_pins']}
    assert len(pins) == 967 and before == pins and memory_before == freeze['shared_memory_pins']
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head']
    assert git('status', '--porcelain') == ''
    assert set(filter(None, subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0'))) == set(pins)
    assert len(bundle['paths']) == 6 and all(sha(Path(r['candidate'])) == r['candidate_sha256'] for r in bundle['paths'].values())
    summary = json.loads((RUN / 'summary.json').read_text())
    raw_path = RUN / 'run.log'
    raw = raw_path.read_text(encoding='utf-8')
    markers = [json.loads(line.removeprefix('CONFIGURED-BINDING-PROTOTYPE-RESULT ')) for line in raw.splitlines() if line.startswith('CONFIGURED-BINDING-PROTOTYPE-RESULT ')]
    linux_markers = [json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
    assert len(markers) == len(linux_markers) == 1
    inner, linux = markers[0]['receipt'], linux_markers[0]
    encoded = (json.dumps(inner, indent=2) + '\n').encode()
    assert hash_bytes(encoded) == markers[0]['receipt_sha256']
    host_path = HERE / 'overlay-host-repaired148-v3-result.json'
    start_path = HERE / 'overlay-host-repaired148-v3-start.json'
    host, start = json.loads(host_path.read_text()), json.loads(start_path.read_text())
    assert host['actual967_same2_exact_after'] and host['actual_head_origin_status_exact_after'] and not host['actual_source_edits']
    assert host['start_receipt_sha256'] == sha(start_path)
    assert start['host_helper_sha256'] == sha(HERE / 'run_overlay_host_repaired148_v3.py')
    assert start['inner_helper_sha256'] == sha(HERE / 'run_overlay_linux_repaired148_v3.py')
    assert start['image'] == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    assert start['network'] is False and start['actual967_same2_exact_before']
    argv = start['docker_argv_shape']
    assert argv[argv.index('--memory') + 1] == '4g'
    assert argv[argv.index('--network') + 1] == 'none'
    assert summary['head'] == freeze['head'] and summary['label'] == 'R11-CONFIGURED-BINDING-REPAIRED148'
    assert set(summary) == {'label', 'head', 'verdict', 'findings', *linux}
    assert all(summary[key] == value for key, value in linux.items())
    assert linux['python'] == '3.14.8' and linux['machine'] == 'x86_64'
    assert start['actual_freeze_sha256'] == sha(freeze_path)
    assert '148 passed in ' in raw
    assert set(linux['steps']) == {'snapshot', 'install', 'run'}
    assert linux['steps']['snapshot']['exit'] == linux['steps']['install']['exit'] == 0
    assert linux['steps']['snapshot']['skipped'] == 0 and linux['steps']['snapshot']['files'] >= 967
    expected_command = ['/opt/venv/bin/python', '-m', 'pytest', '-p', 'scripts.linux_gate', '--linux-gate-report', '/scratch/report-configured-prototype.json', '--basetemp=/scratch/basetemp', '--continue-on-collection-errors', '-o', 'verbosity_assertions=2', '-q', 'tests/unit/ctl/test_native_risk_policy_binding.py', 'tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_config_source.py', 'tests/unit/ctl/test_stage_a_wiring.py']
    assert inner['pytest_command'] == expected_command and inner['expected_cases'] == 148
    assert inner['actual_source_freeze_sha256'] == sha(freeze_path) and inner['candidate_bundle_sha256'] == sha(bundle_path)
    assert inner['base_source967_exact_before'] and inner['readonly_source967_exact_after'] and inner['work_overlay968_exact_after'] and inner['candidate_bytes_unchanged']
    assert inner['origin_probe'] == {'trader.risk.memory_store': '/work/src/trader/risk/memory_store.py', 'trader.risk.paper_config': '/work/src/trader/risk/paper_config.py', 'trader.admin.ctl.virtual_account': '/work/src/trader/admin/ctl/virtual_account.py'}
    assert inner['no_product_module_substitution_or_sys_path_injection']
    proofs = {
        'sourcev3-testv6-ast-proof.json': '26e46836ace6cf9ceef583c5f1f1f354b1b17086a84d64b1bb14618e630ab5f0',
        'fee-fixture-migration-proof-v4.json': '993c631b6909b46b19f8c006820d548755bee0e885398b959f7ebd729ed29de8',
        'test-v7-two-helper-controls-ast-proof.json': '62836a6ee7a7c554c856d31e311313300949e588c591ae9135b6c45dceafe9fa',
        'stagea-fixture-migration-v8-ast-proof.json': '8ecefde2f1561c57abd02e38115389b365417f4f920e4e467aa1596310e0080b',
        'sourcev3-testv7-peer-review-01a16039.json': 'cf4067b85af702a521ea4083762a858c48477092f0b9e1d9ff48e5477ea87847',
        'sourcev3-testv8-stagea-peer-review-01a16039.json': '0177032b2e76f41eafa810e793676201d5e1e838482d589e58249db36919eb0b',
        'static-v3/receipt.json': '34f5b5e0cc3d582c50847749970fc2bcba8df70f12f9d904a9339594b4cdd91e',
        'test-statics-v8/receipt.json': '9d539aa3fc83aa05b1c03b4e587eedefa4514315d2a2e030d70df7e83e414e68',
        'context-canonical-scale-RED-diagnosis-v1.json': 'c14a483e69b70d6bc6ca98d29a6561d11ca8aaf1aa6afeadf61b0dd47ab082da',
    }
    assert all(sha(HERE / p) == value for p, value in proofs.items())
    assert all(r['exit'] == 0 for r in json.loads((HERE / 'static-v3/receipt.json').read_text())['checks'])
    assert all(r['exit'] == 0 for r in json.loads((HERE / 'test-statics-v8/receipt.json').read_text())['checks'])
    after = {p: sha(ROOT / p) for p in pins}
    memory_after = {p: sha(Path(p)) for p in memory_before}
    assert before == after == pins and memory_before == memory_after == freeze['shared_memory_pins']
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head'] and git('status', '--porcelain') == ''
    report = inner['pytest_report']
    passed = summary['verdict'] == 'GREEN' and summary['findings'] == [] and host['exit'] == inner['pytest_exit'] == linux['steps']['run']['exit'] == 0 and report == {'exit_status': 0, 'outcomes': {'passed': 148}, 'deselected': 0, 'failures': [], 'skips': {}}
    extracted = HERE / 'cache-repaired148-inner-result-v1.json'
    assert not extracted.exists()
    extracted.write_bytes(encoded)
    result = {'schema': 'configured-native-binding-repaired-cache148-completed-source-raw-audit-v1', 'cache_sourcev3_testv8_ready_for_actual_review': passed, 'source_actual_adoption_claimed': False, 'candidate_bundle_sha256': sha(bundle_path), 'source967_same_existing_memory2_exact_before_after': True, 'head_origin_clean_exact': freeze['head'], 'work_overlay968_and_readonly_src967_exact_before_after': True, 'candidate6_unchanged': True, 'run': str(RUN), 'raw_pins': {'run.log': sha(raw_path), 'summary.json': sha(RUN / 'summary.json')}, 'inner_result_sha256': sha(extracted), 'host_result_sha256': sha(host_path), 'host_start_sha256': sha(start_path), 'runtime': {'python': linux['python'], 'machine': linux['machine'], 'max_rss_kib': linux['max_rss_kib'], 'seconds': linux['steps']['run']['seconds']}, 'pytest_command': expected_command, 'pytest_report': report, 'expected_counts': bundle['full_four_module_case_counts'], 'source_ast_statics_and_prior_peer_pins': proofs, 'all_prior_source_and_financial_assertions_retained': True, 'no_limit_or_ledger_or_memory_or_source_preimage_change': True, 'auditor_sha256': sha(Path(__file__)), 'image_evidence_boundary': 'Actual pinned immutableimageID in host ContainerSpec/createargv, verified originalrunner and rawPython/architecture; single-command summary has no image/run/container wrapper and no independent Dockerdaemon attestation is claimed.', 'audit_preparation_history': 'Preserved v1 helper KeyError(image) before any receipt writes; v2 matches actual flat single-command summary exactly; no candidate/test execution repeated.', 'scope': 'Cache-only isolated six-path prototype and four focused modules. Root+peer review and actual6 adoption/actual148/full authoritative gate remain separate. Historical whole12f GREEN is not transferred to this candidate.'}
    out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'cache148_pass': passed, 'actual967_same2_exact': True, 'pytest_report': report, 'actual_adoption_claimed': False}))


if __name__ == '__main__':
    main()

