"""Read saved native evidence only; no project/harness imports or execution."""
from pathlib import Path
import ast
import hashlib
import json
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[5]
H4 = ROOT / '.cache/continuation-20261024/h4-execution'
RUN = H4 / 'runs/CREATE-SOURCE-HARMLESS-VALIDATION'
ARCHIVE = H4.parent / 'linux-archives/P4-H4-041-BOUNDARY'
OUT = Path(__file__).with_name('handoff-runtime-review.json')

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load(path):
    return json.loads(path.read_bytes())

def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii')

manifest = load(ARCHIVE / 'manifest.json')
files = manifest['files']
assert len(files) == 1257
assert {name: sha((ARCHIVE / 'source' / name).read_bytes()) for name in files} == files
report = load(RUN / 'results.json')
host = load(RUN / 'host-result.json')
request = load(RUN / 'host-request.json')
launcher = load(H4 / 'launchers/CREATE-SOURCE-HARMLESS-VALIDATION-result.json')
assert host['inner'] == report
assert report['summary'] == {'SURVIVED': 1}
assert report['purpose'] == 'harness-validation' and report['H4_credit'] == 0
assert report['completed_selected_rows'] and report['source_unchanged'] and report['private_fully_restored']
assert report['private_postinstall_inventory'] == request['source_files_before'] == host['source_files_after'] == files
assert host['exit'] == launcher['exit'] == 0 and not host['timed_out'] and host['error'] is None
assert not (RUN / 'active-mutation.json').exists()
assert not (ARCHIVE / 'source/src/trader_domain/scratch_mv0.py').exists()
catalogue = load(H4 / 'harness-create-proposal/control-harmless-comment.json')
row = catalogue['mutations'][0]
candidate = row['application']['new'].encode('utf-8')
candidate_sha = sha(candidate)
assert ast.parse(candidate).body == []
assert row['candidate_mutant_sha256'] == candidate_sha
trial = report['results'][0]
assert trial['id'] == row['id'] and trial['status'] == 'SURVIVED'
assert trial['mutant_sha256'] == candidate_sha
assert trial['base_absent'] and trial['base_absence_restored'] and trial['byte_exact_restored'] and trial['whole_private_inventory_restored']
assert len(report['baselines']) == 1
baseline = next(iter(report['baselines'].values()))
restored = trial['restored_recheck']
assert baseline['status'] == restored['status'] == 'BASELINE_PASS'
primary = row['primary_nodes']
assert primary == row['tests']
src_names = sorted(name for name in files if name.startswith('src/') and name.endswith('.py'))
assert len(src_names) == 304
phases = []
raw_pins = {}
for label, phase, created in [('baseline', baseline, False), ('harmless-created', trial, True), ('restored', restored, False)]:
    proof_path = RUN / phase['import_proof']
    proof = load(proof_path)
    assert proof == phase['proof']
    gate = load(RUN / phase['gate_report'])
    assert gate == phase['gate'] and gate['outcomes'] == {'passed': 1} and gate['exit_status'] == 0
    assert not gate['failures'] and not gate['skips']
    xml = ET.parse(RUN / phase['junit_file'])
    cases = xml.findall('.//testcase')
    assert len(cases) == 1 and not xml.findall('.//failure') and not xml.findall('.//error') and not xml.findall('.//skipped')
    assert proof['configured'] and proof['finished'] and proof['pytest_exit'] == phase['exit'] == 0
    assert not proof['failures'] and not proof['integrity_errors']
    assert not proof['bytecode_before_imports'] and not proof['bytecode_after_tests']
    assert proof['collected_nodeids'] == primary
    assert proof['profile'] == {'database_is_none': True, 'deadline_is_none': True, 'derandomize': True, 'max_examples': 500, 'name': 'gate'}
    assert proof['version'] == '3.14.8' and proof['platform'] == 'linux' and proof['machine'] == 'x86_64'
    assert proof['executable'] == '/opt/venv/bin/python' and proof['cwd'] == '/work'
    assert proof['hash_seed'] == '1' and proof['utf8_mode'] == 1
    assert not phase['unexpected_live_processes']
    target = proof['target_before']
    assert target == proof['target_after'] and target['import_claim'] is False
    assert target['sha256'] == (candidate_sha if created else None)
    if created:
        assert target['ast_sha256'] == sha(ast.dump(ast.parse(candidate), include_attributes=False).encode('utf-8'))
    else:
        assert target['base_absent']
    expected = dict(files)
    if created:
        expected[row['path']] = candidate_sha
    request_file = RUN / (phase['import_proof'].removesuffix('.imports.json') + '.request.json')
    child_request = load(request_file)
    assert child_request['expected_private_inventory'] == expected
    assert child_request['targets'] == primary and not child_request['removed_private_bytecode']
    expected_scan = sorted(name for name in expected if name.startswith('src/') and name.endswith('.py'))
    for key in ['source_scan_collection', 'source_scan_after']:
        scan = proof[key]
        assert scan['native_SRC_CODE_count'] == len(expected_scan)
        assert scan['native_SRC_CODE_sha256'] == sha(encoded(expected_scan))
        assert scan['created_path_in_native_SRC_CODE'] is created
        assert scan['native_scanner_primary'] == primary[0]
        assert scan['no_scratch_module_import_claim'] is True
        assert scan['sha256'] == files['tests/architecture/test_venue_static.py']
    for name, origin in proof['module_origins'].items():
        assert origin['path'].startswith('/work/')
        path = origin['path'].removeprefix('/work/')
        assert files[path] == origin['sha256']
        assert name != 'trader_domain.scratch_mv0'
    phases.append({'phase': label, 'pid': phase['pid'], 'cases': 1, 'passed': 1, 'native_SRC_CODE_count': len(expected_scan), 'native_SRC_CODE_sha256': sha(encoded(expected_scan)), 'created': created})
    for path in [proof_path, request_file, RUN / phase['gate_report'], RUN / phase['junit_file'], RUN / phase['log']]:
        raw_pins[str(path.relative_to(ROOT)).replace('\\', '/')] = sha(path.read_bytes())
assert len({p['pid'] for p in phases}) == 3
recovery_path = next(RUN.glob('row-*.recovery.json'))
recovery = load(recovery_path)
assert recovery['base_absent'] and recovery['original_sha256'] is None and recovery['restored'] and recovery['whole_inventory_restored']
assert recovery['bundle_sha256'] == report['bundle_sha256'] and recovery['mutant_sha256'] == candidate_sha
backup = RUN / recovery['backup']
assert load(backup) == {'path': row['path'], 'base_absent': True, 'source_head': manifest['head']}
for path in [ARCHIVE / 'manifest.json', RUN / 'results.json', RUN / 'host-result.json', RUN / 'host-request.json', H4 / 'launchers/CREATE-SOURCE-HARMLESS-VALIDATION-result.json', recovery_path, backup, H4 / 'harness-create-proposal/control-harmless-comment.json']:
    raw_pins[str(path.relative_to(ROOT)).replace('\\', '/')] = sha(path.read_bytes())
receipt = {
    'status': 'CLOSED_INDEPENDENT_NATIVE_CREATE_HARMLESS_CONTROL_REVIEW',
    'source_head': manifest['head'], 'source_files': 1257, 'source_manifest_sha256': sha((ARCHIVE / 'manifest.json').read_bytes()),
    'bundle_sha256': report['bundle_sha256'], 'catalogue_sha256': report['catalogue_sha256'],
    'result': '1 fresh baseline PASS + harmless comment SURVIVED + 1 fresh restored PASS',
    'phases': phases, 'test_executions': 3, 'distinct_test_nodes': 1, 'H4_mutation_credit': 0,
    'candidate_empty_module_AST_sha256': sha(ast.dump(ast.parse(candidate), include_attributes=False).encode('utf-8')),
    'source_and_private_full_inventory_exact': True, 'absence_backup_and_recovery_verified': True,
    'active_journal_absent': True, 'scratch_module_import_claim': False,
    'native_scanner_scope': 'Actual native SRC_CODE equals the full 304-file pristine Python src inventory; candidate adds exactly scratch_mv0.py (305), restored returns to identical 304 membership/hash. Scanner/test/helper module origins all match frozen /work files.',
    'limits': ['Harmless harness validation only; four real MV0 mutation spellings remain unexecuted by this run.', 'Source-only wrong-pin refusal is separate root evidence; this receipt makes no additional negative runtime claim.', 'No tests, imports, Docker or mutants executed by reviewer.'],
    'image_id': request['image_id'], 'locks': report['locks'], 'raw_sha256': raw_pins,
    'issues': []
}
OUT.write_bytes(encoded(receipt))
print(json.dumps({'status': receipt['status'], 'sha256': sha(OUT.read_bytes()), 'path': str(OUT)}))
