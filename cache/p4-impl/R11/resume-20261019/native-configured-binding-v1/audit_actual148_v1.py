"""Read completed actual focused148 and its immutable source receipts only."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
RUN = ROOT / '.cache/linux-gate/R11-CONFIGURED-BINDING-ACTUAL148/run-0001'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=ROOT).decode().strip()


def main():
    out = HERE / 'actual148-independent-completed-audit-v1.json'
    assert not out.exists()
    freeze_path, host_path = HERE / 'actual148-before-v1.json', HERE / 'actual148-host-v1-result.json'
    freeze, host = json.loads(freeze_path.read_text()), json.loads(host_path.read_text())
    adoption_path = HERE / 'actual-adoption-six-v1.json'
    adoption = json.loads(adoption_path.read_text())
    bundle_path = HERE / 'candidate-bundle-sourcev3-testv8-six.json'
    assert sha(bundle_path) == 'f7811893874c8fb8839be2c71d9754da98e4a18fbfd5f9cd0dfa26148e9f6d5e' == freeze['candidate_bundle_sha256'] == adoption['candidate_bundle_sha256']
    bundle = json.loads(bundle_path.read_text())
    assert host['freeze_sha256'] == sha(freeze_path) and freeze['adoption_receipt_sha256'] == sha(adoption_path)
    pins = freeze['pins']
    assert len(pins) == 968 and pins == adoption['actual_expected968_pins']
    before = {p: sha(ROOT / p) for p in pins}
    memory_before = {p: sha(Path(p)) for p in freeze['shared_memory_pins']}
    assert before == pins and memory_before == freeze['shared_memory_pins']
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head'] == freeze['origin'] == 'f3470df1cbd4f9262952412d39e29b145544aa6e'
    assert git('status', '--porcelain') == freeze['status']
    existing = {p for p, row in bundle['paths'].items() if row['actual_preimage_sha256'] is not None}
    new = set(bundle['paths']) - existing
    assert len(existing) == 5 and len(new) == 1
    assert set(git('diff', '--name-only').splitlines()) == existing and not git('diff', '--cached', '--name-only')
    assert set(git('ls-files', '--others', '--exclude-standard').splitlines()) == new
    tracked = set(filter(None, subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')))
    assert len(tracked) == 967 and tracked | new == set(pins)
    assert all(pins[p] == row['candidate_sha256'] == sha(Path(row['candidate'])) for p, row in bundle['paths'].items())
    prior = json.loads((HERE / 'prototype-before-f3470df1.json').read_text())
    assert set(prior['pins']) == tracked
    assert all(pins[p] == value for p, value in prior['pins'].items() if p not in bundle['paths'])
    summary = json.loads((RUN / 'summary.json').read_text())
    raw_path = RUN / 'pytest-B.log'
    raw = raw_path.read_text(encoding='utf-8')
    markers = [json.loads(line.removeprefix('LINUX-GATE-RESULT ')) for line in raw.splitlines() if line.startswith('LINUX-GATE-RESULT ')]
    assert len(markers) == 1
    linux = markers[0]
    assert set(summary) == {'label', 'head', 'verdict', 'findings', *linux}
    assert all(summary[key] == value for key, value in linux.items())
    assert summary['label'] == 'R11-CONFIGURED-BINDING-ACTUAL148' and summary['head'] == freeze['head']
    assert linux['python'] == '3.14.8' and linux['machine'] == 'x86_64'
    assert set(linux['steps']) == {'snapshot', 'install', 'pytest-B'}
    assert linux['steps']['snapshot']['exit'] == linux['steps']['install']['exit'] == 0
    assert linux['steps']['snapshot']['skipped'] == 0 and linux['steps']['snapshot']['files'] >= 968
    tests = ['tests/unit/ctl/test_native_risk_policy_binding.py', 'tests/unit/ctl/test_paper_fee_wiring.py', 'tests/unit/ctl/test_native_risk_config_source.py', 'tests/unit/ctl/test_stage_a_wiring.py']
    command = '===== pytest-B: /opt/venv/bin/python -m pytest -p scripts.linux_gate --linux-gate-report /scratch/report-pytest-B.json --basetemp=/scratch/basetemp --continue-on-collection-errors -o verbosity_assertions=2 -q ' + ' '.join(tests)
    assert [line for line in raw.splitlines() if line.startswith('===== pytest-B:')] == [command]
    host_command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'pytest', '--label', 'R11-CONFIGURED-BINDING-ACTUAL148', '--leg', 'B', '--', *tests]
    assert host['command'] == host_command and host['source968_exact_before_after'] and host['same_existing_memory2_exact_before_after'] and host['head_origin_status_unchanged']
    report = linux['steps']['pytest-B']['report']
    passed = summary['verdict'] == 'GREEN' and not summary['findings'] and host['exit'] == linux['steps']['pytest-B']['exit'] == 0 and report == {'exit_status': 0, 'outcomes': {'passed': 148}, 'deselected': 0, 'failures': [], 'skips': {}}
    assert '148 passed in ' in raw if passed else True
    cache_path = HERE / 'cache-repaired148-root-source-audit-v1.json'
    assert sha(cache_path) == 'a00e4e42b8a23f40fb690eabafcff0e577836655f79ea809390caa9ce0a25e5a'
    cache = json.loads(cache_path.read_text())
    assert cache['cache_sourcev3_testv8_ready_for_actual_review'] and not cache['source_actual_adoption_claimed']
    cache_peer_path = HERE / 'cache148-runtime-peer-review-01a16039.json'
    assert sha(cache_peer_path) == 'b718d4476a3eb3a778052fe603629d9a267716c0f39886ba3a66c094b9115291'
    image = json.loads(subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{json .Id}}', 'trader-linux-test:c4c2f8cdce5c'], cwd=ROOT))
    assert image == 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
    after = {p: sha(ROOT / p) for p in pins}
    memory_after = {p: sha(Path(p)) for p in memory_before}
    assert before == after == pins and memory_before == memory_after == freeze['shared_memory_pins']
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head'] and git('status', '--porcelain') == freeze['status']
    result = {'schema': 'same-r11-configured-native-binding-actual148-independent-completed-raw-source-audit-v1', 'reviewer': '/root/r11_feasibility', 'source968_and_same_existing_memory2_exact_before_after': True, 'exact5_modified_and1new_no_other_source_changes': True, 'other962_original_tracked_bytes_exact': True, 'source6_actual_matches_pinned_candidates': True, 'source_freeze_sha256': sha(freeze_path), 'adoption_receipt_sha256': sha(adoption_path), 'candidate_bundle_sha256': sha(bundle_path), 'head_origin': freeze['head'], 'status': freeze['status'], 'raw_pins': {'pytest-B.log': sha(raw_path), 'summary.json': sha(RUN / 'summary.json')}, 'host_receipt_sha256': sha(host_path), 'cache148_prior_audit_sha256': sha(cache_path), 'cache148_prior_peer_sha256': sha(cache_peer_path), 'normal_command': command, 'pytest_report': report, 'runtime': {'python': linux['python'], 'machine': linux['machine'], 'max_rss_kib': linux['max_rss_kib'], 'step_seconds': linux['steps']['pytest-B']['seconds']}, 'image_evidence_boundary': 'Normal frozen CLI uses unchanged locked image-key path; driver inspected immutableID before run and audit rechecked current acceptedtag ID. Single-command summary has no imageID; no independent daemon telemetry claimed.', 'image_id_current_accepted_tag': image, 'focused_acceptance_eligible': passed, 'actual148_pass': passed, 'whole_gate_or_full_R11_acceptance': False, 'scope': 'Read-only stdlib raw/JSON/hash and read-only Git/Docker image inspection. No test/product imports, source edits, rerun or ledger waiver. Actual6 focused only; clean committed full authoritative gate still required.'}
    out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'actual148_pass': passed, 'actual968_same2_exact': True, 'pytest_report': report, 'whole_gate_or_full_R11_acceptance': False}))


if __name__ == '__main__':
    main()
