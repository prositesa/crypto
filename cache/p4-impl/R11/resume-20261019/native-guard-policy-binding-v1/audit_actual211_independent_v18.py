"""Prepared independent terminal actual211 audit. Never run tests or mutate sources."""
from pathlib import Path
import hashlib
import json
import runpy
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
RUN = ROOT / '.cache/linux-gate/R11-GUARD-BINDING-ACTUAL211/run-0001'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()


def main():
    out = HERE / 'actual211-independent-completed-audit-v18.json'
    assert not out.exists()
    before_path, host_path = HERE / 'actual211-before-v18.json', HERE / 'actual211-host-v18-result.json'
    freeze, host = json.loads(before_path.read_text()), json.loads(host_path.read_text())
    adoption_path, bundle_path = HERE / 'actual-adoption-seven-v18.json', HERE / 'candidate-bundle-v18-pinned.json'
    assert sha(adoption_path) == '3da46e9b931818c848b8f44e36c802bb7ec158b47181f7ba45fd203ba3e99c2b'
    adoption, bundle = json.loads(adoption_path.read_text()), json.loads(bundle_path.read_text())
    assert sha(bundle_path) == '4542605c6c5399f638c8f5d4dc8f15a47f9344a6dd24f45c8da039cee2299328' == freeze['bundle_sha256'] == adoption['bundle_sha256']
    assert freeze['adoption_sha256'] == sha(adoption_path) and host['freeze_sha256'] == sha(before_path)
    pins, memories, extras = freeze['pins'], freeze['shared_memory_pins'], freeze['ignored_extra_file_pins_hash_only_no_config_content']
    assert len(pins) == 969 and pins == adoption['actual_expected969_pins']
    assert memories == adoption['shared_memory_pins'] and len(memories) == 2
    assert extras == adoption['ignored_extra_file_pins_hash_only_no_config_content'] and len(extras) == 1
    before = {p: sha(ROOT / p) for p in pins}
    memory_before = {p: sha(Path(p)) for p in memories}
    assert before == pins and memory_before == memories
    assert all(sha(ROOT / p) == value for p, value in extras.items())
    inventory = runpy.run_path(str(HERE.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
    assert inventory() == set(pins) | set(extras) and len(inventory()) == freeze['expected_snapshot_inventory'] == 970
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head'] == freeze['origin'] == 'd992815e0e42584877b8340641d2de131c0c9d38'
    assert git('status', '--porcelain') == freeze['status']
    modified = {p for p, row in bundle['paths'].items() if row['actual_preimage_sha256'] is not None}
    added = set(bundle['paths']) - modified
    assert len(modified) == 6 and len(added) == 1
    assert set(git('diff', '--name-only').splitlines()) == modified
    assert not git('diff', '--cached', '--name-only')
    assert set(git('ls-files', '--others', '--exclude-standard').splitlines()) == added
    tracked = set(filter(None, subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')))
    assert len(tracked) == 968 and tracked | added == set(pins)
    assert all(pins[p] == row['candidate_sha256'] == sha(Path(row['candidate'])) for p, row in bundle['paths'].items())
    prior = json.loads((HERE / 'prototype-before-d992815e-v1.json').read_text())
    assert set(prior['pins']) == tracked
    assert all(pins[p] == value for p, value in prior['pins'].items() if p not in modified)
    summary_path, raw_path = RUN / 'summary.json', RUN / 'pytest-B.log'
    summary, raw = json.loads(summary_path.read_text()), raw_path.read_text(encoding='utf-8')
    markers = [json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
    assert len(markers) == 1
    linux = markers[0]
    assert set(summary) == {'label', 'head', 'verdict', 'findings', *linux}
    assert all(summary[key] == value for key, value in linux.items())
    assert summary['label'] == freeze['label'] == 'R11-GUARD-BINDING-ACTUAL211'
    assert summary['head'] == freeze['head']
    assert linux['python'] == '3.14.8' and linux['machine'] == 'x86_64'
    assert set(linux['steps']) == {'snapshot', 'install', 'pytest-B'}
    assert linux['steps']['snapshot']['exit'] == linux['steps']['install']['exit'] == 0
    assert linux['steps']['snapshot']['skipped'] == 0 and linux['steps']['snapshot']['files'] == 970
    tests = [
        'tests/unit/ctl/test_native_guard_policy_binding.py',
        'tests/unit/ctl/test_native_risk_policy_binding.py',
        'tests/unit/ctl/test_paper_fee_wiring.py',
        'tests/unit/ctl/test_native_risk_config_source.py',
        'tests/unit/ctl/test_stage_a_wiring.py',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_publication_after_guard_prepare_preserves_the_winner_and_refuses_rebase',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_market_only_publication_before_guard_cas_preserves_the_winner',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_actual_market_only_publication_after_activation_keeps_guard_current',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_current_financial_and_config_changes_fail_closed_without_erasing_history',
        'tests/unit/ctl/test_paper_guard_wiring.py::test_historical_duplicate_and_sticky_close_use_no_current_source_or_factory',
    ]
    command = '===== pytest-B: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-pytest-B.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q --tb=line ' + ' '.join(tests)
    assert [line for line in raw.splitlines() if line.startswith('===== pytest-B:')] == [command]
    expected_host_command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'pytest', '--label', freeze['label'], '--leg', 'B', '--', '--tb=line', *tests]
    assert host['command'] == expected_host_command
    assert all(host[name] for name in ('actual969_exact_before_after', 'same_existing_memory2_exact_before_after', 'snapshot_inventory970_exact_after', 'hash_only_ignored_extra_exact_after', 'head_origin_status_unchanged'))
    report = linux['steps']['pytest-B']['report']
    assert report == {'exit_status': 0, 'outcomes': {'passed': 211}, 'deselected': 0, 'failures': [], 'skips': {}}
    assert summary['verdict'] == 'GREEN' and not summary['findings']
    assert host['exit'] == linux['steps']['pytest-B']['exit'] == 0
    assert '211 passed in ' in raw
    cache_path = HERE / 'cache-v17-union211-completed-audit-v1.json'
    causal_path = HERE / 'cache-v17-oldsource-causal1-audit-v1.json'
    assert sha(cache_path) == 'ea4de7c50cd01594761e4830d11471589bbc966e68df2859bac2883dc9f538e2'
    assert sha(causal_path) == '6bcb3b4e7ef3b90c0688d86be185bbdcfcae6a4dbfd81580ad1ca10ba84c0d62'
    assert json.loads(cache_path.read_text())['cache_union211_pass']
    assert json.loads(causal_path.read_text())['expected_functional_oldsource_RED_confirmed']
    format_proof = HERE / 'candidate-v18-LF-only-full-AST-bytecode-proof-v1.json'
    assert sha(format_proof) == '4dc5c5a07299cce6ee0d2c6335e2f248e325b1b916b939d6b60d1331313db870'
    assert json.loads(format_proof.read_text())['runtime211_and_causal1_executed_v17_only']
    assert sha(HERE / 'statics-v18-final-five/receipt.json') == '71faa72b96365f3ddf182cfabf4258fb781f93400e6a14d526ba595dd2e5cf6a'
    statics_path = HERE / 'actual-statics-v18/receipt.json'
    assert sha(statics_path) == '38ae770f4d50d2cb0825bcd5af96f64ee3f0b809fb3330c5accc004025d35804'
    statics = json.loads(statics_path.read_text())
    assert statics['adoption_sha256'] == sha(adoption_path)
    assert statics['actual969_same2_and_hash_only_extra_exact_before_after']
    assert len(statics['checks']) == 3 and all(row['exit'] == 0 for row in statics['checks'])
    image = json.loads(subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{json .Id}}', 'trader-linux-test:c4c2f8cdce5c'], cwd=ROOT))
    assert image == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    assert before == {p: sha(ROOT / p) for p in pins}
    assert memory_before == {p: sha(Path(p)) for p in memories}
    assert inventory() == set(pins) | set(extras) and all(sha(ROOT / p) == value for p, value in extras.items())
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head']
    assert git('status', '--porcelain') == freeze['status']
    result = {'schema': 'same-r11-native-guard-actual211-independent-terminal-audit-v18', 'reviewer': '/root/r11_feasibility', 'actual211_pass': True, 'actual969_memory2_snapshot970_hashonly_extra_exact_before_after': True, 'actual7_exact_pinned_candidates_and_other962_original_files_exact': True, 'actual6modified_one_new_only': True, 'candidate_bundle_sha256': sha(bundle_path), 'source_freeze_sha256': sha(before_path), 'adoption_sha256': sha(adoption_path), 'head_origin': freeze['head'], 'status': freeze['status'], 'raw_pins': {'pytest-B.log': sha(raw_path), 'summary.json': sha(summary_path)}, 'host_receipt_sha256': sha(host_path), 'cache_union_audit_sha256': sha(cache_path), 'causal_expected_RED_audit_sha256': sha(causal_path), 'actual_statics_sha256': sha(statics_path), 'pytest_report': report, 'normal_command': command, 'runtime': {'python': linux['python'], 'machine': linux['machine'], 'max_rss_kib': linux['max_rss_kib'], 'seconds': linux['steps']['pytest-B']['seconds']}, 'image_id_current_accepted_tag': image, 'image_evidence_boundary': 'Normal frozen CLI, pinned unchanged tool/lock path; driver inspected immutable image before run and current accepted tag ID rechecked. No independent daemon attestation claimed.', 'whole_gate_or_full_R11_acceptance': False, 'scope': 'Focused actual211 only; source checkpoint/sync and authoritative whole24165 each leg remain required. No tests/product imports/source edits/reruns/clock or ledger waiver.', 'auditor_sha256': sha(Path(__file__))}
    out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'actual211_pass': True, 'whole_gate_or_full_R11_acceptance': False}))


if __name__ == '__main__':
    main()

