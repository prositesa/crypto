"""Read terminal composite harness control evidence only; no driver/project execution."""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

BASE = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
H4 = BASE / 'h4-execution'
OUT = H4 / 'harness-composite-proposal'
RUN = H4 / 'runs/COMPOSITE-HARMLESS-VALIDATION'
BUNDLE = H4 / 'bundles/COMPOSITE-HARMLESS-VALIDATION'


def read(path):
    return json.loads(path.read_bytes())


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def sha(path):
    return digest(path.read_bytes())


def identity(targets):
    rows = sorted(({key: target[key] for key in ('path', 'base_sha256', 'mutant_sha256')} for target in targets), key=lambda target: target['path'])
    return digest((json.dumps(rows, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii'))


for name in ('results.json', 'host-result.json', 'host-validation.json'):
    assert (RUN / name).is_file(), 'Terminal artifact absent; no completion claim'
result_sha = sha(RUN / 'results.json')
r = read(RUN / 'results.json')
host = read(RUN / 'host-request.json')
host_result = read(RUN / 'host-result.json')
host_validation = read(RUN / 'host-validation.json')
bundle = read(BUNDLE / 'bundle.json')
pack = read(BUNDLE / 'catalogue.json')
manifest = read(BUNDLE / 'source-manifest.json')
files = manifest['files']
assert len(files) == 1257
assert r['source_head'] == manifest['head'] == pack['source_head'] == 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
assert r['schema'] == 'h4-composite-result-v1' and r['status'] == 'COMPLETED_NEEDS_PRIMARY_REVIEW'
assert r['summary'] == host_validation['summary'] == {'SURVIVED': 1}
assert r['completed_selected_rows'] and r['private_fully_restored'] and r['source_unchanged']
assert r['bundle_sha256'] == host['bundle_sha256'] == sha(BUNDLE / 'bundle.json')
assert r['catalogue_sha256'] == host['catalogue_sha256'] == sha(BUNDLE / 'catalogue.json') == sha(OUT / 'control-harmless-two-comments.json')
source_review = read(OUT / 'source-review.json')
assert sha(OUT / 'mv14-source-review.json') == '67bf3f645e2b71349ec7cdba9ee4caae2f127052a5a7a78e4da16aba3065be61'
assert all(sha(BUNDLE / name) == pin for name, pin in bundle['harness_sha256'].items())
assert all(bundle['harness_sha256'][name] == pin for name, pin in source_review['proposal_driver_pins'].items())
assert host_result['schema'] == 'h4-composite-host-result-v1'
assert host_result['inner'] == r and host_result['exit'] == 0 and not host_result['timed_out'] and host_result['error'] is None
assert host_result['source_unchanged'] and host_result['source_files_after'] == host['source_files_before'] == r['private_postinstall_inventory'] == files
assert r['snapshot']['files'] == 1257 and r['snapshot']['skipped'] == 0
assert r['locks'] == {name: files[name] for name in ('requirements.lock', 'requirements-dev.lock')}
for prep in r['preparation']:
    assert prep['exit'] == 0 and not prep['unexpected_live_processes']
    assert (RUN / prep['log']).is_file()
assert host['network'] == 'none' and host['pull'] == 'never'
assert host['actual_image']['Id'] == host['image_id'] and host['actual_image']['Os'] == 'linux' and host['actual_image']['Architecture'] == 'amd64'
assert host['per_test_timeout'] <= 300 and host['pack_timeout'] <= 7200
assert len(pack['mutations']) == len(r['results']) == len(r['baselines']) == 1
row, trial = pack['mutations'][0], r['results'][0]
assert trial['id'] == row['id'] and row['recheck_restored'] is True
assert trial['status'] == 'SURVIVED' and trial['application_complete'] is True
prepared = bundle['prepared_ready_rows'][row['id']]
assert trial['targets'] == prepared['targets']
assert trial['complete_payload_sha256'] == row['complete_payload_sha256'] == prepared['complete_payload_sha256'] == identity(trial['targets'])
assert len(trial['targets']) == 2 and len({target['path'] for target in trial['targets']}) == 2
assert trial['byte_exact_restored'] and trial['whole_private_inventory_restored']
assert trial['restored_recheck']['status'] == 'BASELINE_PASS'
assert len(trial['target_restores']) == 2
for target in trial['target_restores']:
    assert target['byte_exact_restored'] and target['restored_sha256'] == files[target['path']] == target['base_sha256']
assert len(r['final_target_restores']) == 2 and all(target['byte_exact_restored'] for target in r['final_target_restores'])
recovery_path = RUN / (trial['import_proof'].removesuffix('.imports.json') + '.recovery.json')
recovery = read(recovery_path)
assert recovery['schema'] == 'h4-composite-journal-v1' and recovery['restored'] and recovery['whole_inventory_restored']
assert recovery['complete_payload_sha256'] == trial['complete_payload_sha256'] and recovery['bundle_sha256'] == r['bundle_sha256']
assert len(recovery['targets']) == 2
backups = []
for target in recovery['targets']:
    assert sha(RUN / target['backup']) == target['base_sha256'] == files[target['path']]
    backups.append({'path': target['path'], 'backup': target['backup'], 'backup_sha256': sha(RUN / target['backup'])})
assert not (RUN / 'active-mutation.json').exists()

baseline = next(iter(r['baselines'].values()))
assert baseline['status'] == 'BASELINE_PASS'
phases = [('baseline', baseline, False), ('two-comment-mutant', trial, True), ('restored', trial['restored_recheck'], False)]
phase_reviews = []
pids = []
for label, phase, is_mutant in phases:
    paths = {key: RUN / phase[field] for key, field in [('log', 'log'), ('proof', 'import_proof'), ('gate', 'gate_report'), ('xml', 'junit_file')]}
    request_path = paths['proof'].with_name(paths['proof'].name.removesuffix('.imports.json') + '.request.json')
    request = read(request_path)
    proof, gate = read(paths['proof']), read(paths['gate'])
    assert proof == phase['proof'] and gate == phase['gate']
    assert phase['exit'] == proof['pytest_exit'] == gate['exit_status'] == 0
    assert phase['complete_target_proof_valid'] and not phase['unexpected_live_processes']
    assert proof['configured'] and proof['finished'] and not proof['integrity_errors'] and proof['failures'] == []
    assert proof['schema'] == 'h4-composite-child-proof-v1' and request['schema'] == 'h4-composite-child-request-v1'
    assert (proof['version'], proof['platform'], proof['machine'], proof['cwd']) == ('3.14.8', 'linux', 'x86_64', '/work')
    assert proof['hash_seed'] == '1' and proof['utf8_mode'] == 1 and not proof['ignore_environment']
    assert proof['profile'] == {'name': 'gate', 'max_examples': 500, 'derandomize': True, 'database_is_none': True, 'deadline_is_none': True}
    assert proof['profile'] == baseline['proof']['profile'] and proof['effective_test_settings'] == baseline['proof']['effective_test_settings']
    assert proof['bytecode_before_imports'] == proof['bytecode_after_tests'] == []
    assert proof['pid'] == phase['pid'] and proof['parent_pid'] != proof['pid']
    pids.append(proof['pid'])
    targets = request['source_targets']
    assert len(targets) == 2 and proof['source_targets'] == targets
    expected = dict(files)
    descriptors = []
    for target in targets:
        prepared_target = next(t for t in prepared['targets'] if t['path'] == target['path'])
        wanted = prepared_target['mutant_sha256'] if is_mutant else prepared_target['base_sha256']
        assert target['sha256'] == wanted and target['base_sha256'] == prepared_target['base_sha256']
        expected[target['path']] = wanted
        descriptors.append({'path': target['path'], 'base_sha256': target['base_sha256'], 'mutant_sha256': wanted})
    payload = identity(descriptors)
    assert request['complete_payload_sha256'] == proof['expected_complete_payload_sha256'] == payload
    assert request['expected_private_inventory'] == expected
    assert request['targets'] == sorted(row['tests']) == phase['command'][-len(row['tests']):]
    for key in ('targets_before', 'targets_after'):
        observed = proof[key]
        assert observed['complete_payload_sha256'] == payload and set(observed['targets']) == {t['path'] for t in targets}
        for target in targets:
            pin = observed['targets'][target['path']]
            assert pin['path'] == '/work/' + target['path'] and pin['sha256'] == target['sha256'] and pin['base_sha256'] == target['base_sha256'] and pin['kind'] == 'python_module'
            assert pin['module'] in proof['module_origins']
    for key in ('module_origins_before', 'module_origins'):
        for origin in proof[key].values():
            if 'path' in origin:
                assert origin['path'].startswith('/work/') and expected[origin['path'].removeprefix('/work/')] == origin['sha256']
            else:
                assert origin['namespace_paths'] and all(path.startswith('/work/') for path in origin['namespace_paths'])
    tree = ET.parse(paths['xml']).getroot()
    cases = list(tree.iter('testcase'))
    assert len(cases) == 1 and not any(c.findall('failure') or c.findall('error') or c.findall('skipped') for c in cases)
    nodes = [c.attrib['classname'].replace('.', '/') + '.py::' + c.attrib['name'] for c in cases]
    assert nodes == proof['collected_nodeids'] == baseline['proof']['collected_nodeids'] == row['primary_nodes']
    assert gate['outcomes'] == {'passed': 1} and gate['deselected'] == 0 and not gate['skips']
    paths['request'] = request_path
    phase_reviews.append({'phase': label, 'native_pid': proof['pid'], 'actual_cases_passed': 1, 'both_actual_private_imports_and_full1257_inventory_exact': True, 'complete_payload_sha256': payload, 'target_pins': proof['targets_after'], 'raw_artifacts_sha256': {path.name: sha(path) for path in paths.values()}})
assert len(pids) == len(set(pids)) == 3

wrong_dir = H4 / 'packs/composite-harmless-validation'
wrong = read(wrong_dir / 'wrong-second-pin-refusal.json')
wrong_log = wrong_dir / 'wrong-second-pin-prepare.log'
assert sha(wrong_log) == wrong['log_sha256'] == 'b2e4301048ed44fdebdfb73d7c7a8655281981fca72e6d7d1e4e81345126d106'
assert wrong['status'] == 'EXPECTED_PREPARE_REFUSAL_BEFORE_OUTPUT_OR_DOCKER' and wrong['exit'] == 1
assert wrong['output_created'] is False and wrong['native_tests_executed'] == wrong['H4_credit'] == 0
text = wrong_log.read_text(encoding='utf-8')
assert 'host.py", line 56, in prepare' in text and 'common.py", line 192, in validate_pack' in text
assert text.rstrip().endswith('ValueError: COMPOSITE-VALIDATION-HARMLESS-TWO-COMMENTS: wrong target source pin: src/trader_domain/risk_verify.py')
launcher_path = H4 / 'launchers/COMPOSITE-HARMLESS-VALIDATION-result.json'
launcher = read(launcher_path)
assert launcher['exit'] == 0 and launcher['summary'] == {'SURVIVED': 1}
assert sha(RUN / 'results.json') == result_sha
receipt = {'schema': 'h4-composite-harmless-independent-runtime-review-v1', 'status': 'CLOSED_HARMLESS_TWO_TARGET_NATIVE_SURVIVAL_RESTORED_AND_BAD_SECOND_PIN_REFUSAL', 'source_head': r['source_head'], 'source_files': 1257, 'bundle_sha256': r['bundle_sha256'], 'catalogue_sha256': r['catalogue_sha256'], 'counts': {'fresh_native_processes': 3, 'pristine_pass': 1, 'harmless_survived_pass': 1, 'restored_pass': 1, 'actual_fault_kills': 0, 'H4_credit': 0, 'wrong_pin_native_runs': 0, 'errors_collection_setup_skips': 0}, 'phases': phase_reviews, 'full_two_target_restoration': {'backup_pins': backups, 'recovery_sha256': sha(recovery_path), 'every_target_byte_exact_and_whole_private_inventory_restored': True, 'host_before_after_source1257_and_private_base_equal_manifest': True, 'native_source_private_fully_restored': True, 'active_journal_absent': True}, 'wrong_second_pin': {'raw_receipt_sha256': sha(wrong_dir / 'wrong-second-pin-refusal.json'), 'raw_log_sha256': sha(wrong_log), 'actual_refusal': text.rstrip().splitlines()[-1], 'trace_before_load_gate_output_creation_or_native_dispatch': True, 'native_credit': 0}, 'resources': {'image_id': host['image_id'], 'network': host['network'], 'per_test_timeout': host['per_test_timeout'], 'pack_timeout': host['pack_timeout'], 'locked_profile_500_unchanged': True}, 'evidence_sha256': {str(path): sha(path) for path in (RUN / 'results.json', RUN / 'host-request.json', RUN / 'host-result.json', RUN / 'host-validation.json', BUNDLE / 'bundle.json', BUNDLE / 'source-manifest.json', BUNDLE / 'catalogue.json', launcher_path, Path(__file__))}, 'acceptance_boundary': 'This validates the narrow composite harness controls. Parent may release original complete8 independently; no original composite mutation has been accepted by this harmless run. Full H4 and Phase4 remain open.', 'reviewer_project_imports_pytest_mutants_Docker_Git_source_edits': 0, 'full_H4_complete': False, 'phase_complete': False}
target = OUT / 'mv14-runtime-review.json'
assert not target.exists()
target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'receipt_sha256': sha(target), 'counts': receipt['counts']}))
