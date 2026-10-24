"""Audit retained native evidence only. Never executes source, tests or mutations."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path('C:/Users/NSDAA/CRYPTO')
CACHE = ROOT / '.cache/continuation-20261024'
H4 = CACHE / 'h4-execution'
HERE = Path(__file__).parent
RUN = H4 / 'runs/KR12-14-0691'
BUNDLE = H4 / 'bundles/KR12-14-0691'

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path): return json.loads(path.read_text(encoding='utf-8'))
def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
def signature(row):
    return tuple(sorted((t['path'], t.get('candidate_mutant_sha256', t.get('mutant_sha256'))) for t in row.get('targets', [row])))

catalogue, bundle = read(HERE / 'catalogue.json'), read(BUNDLE / 'bundle.json')
raw_path = RUN / 'results.json'
raw = read(raw_path)
launcher_path = H4 / 'launchers/KR12-14-0691-result.json'
launcher = read(launcher_path)
source_review_path = HERE / 'mv14-source-review.json'
source_review = read(source_review_path)
assert sha(source_review_path) == '01e8262c29070164f9ee26add945c1469ca9ca700dd3015aa45d47719ce87716'
assert sha(BUNDLE / 'bundle.json') == source_review['sealed_bundle_sha256']
assert sha(HERE / 'catalogue.json') == source_review['catalogue_sha256']
assert launcher['exit'] == 0 and launcher['source_unchanged'] and launcher['private_fully_restored']
assert raw['status'] == 'COMPLETED_NEEDS_PRIMARY_REVIEW'
assert raw['source_unchanged'] and raw['private_fully_restored'] and raw['completed_selected_rows']
assert raw['summary'] == {'KILLED_CANDIDATE': 14} and len(raw['results']) == 14 and len(raw['baselines']) == 13
assert raw['snapshot']['files'] == 1260 and raw['snapshot']['skipped'] == 0
pins = bundle['source_files']
assert len(pins) == 1260
source = Path(bundle['source'])
assert all(sha(source / p) == h for p, h in pins.items())
assert all(raw['private_postinstall_inventory'][p] == h for p, h in pins.items())
assert raw['bundle_sha256'] == sha(BUNDLE / 'bundle.json')
assert raw['catalogue_sha256'] == sha(HERE / 'catalogue.json')

phase_records, pids = [], []
case_totals = Counter()
def matches(actual, primary): return actual == primary or actual.startswith(primary + '[')
def phase_check(item, target, expected_hash, phase, selected):
    proof_path = RUN / item['import_proof']
    proof = read(proof_path)
    assert proof == item['proof']
    assert proof['configured'] and proof['finished'] and not proof['integrity_errors']
    assert proof['platform'] == 'linux' and proof['machine'] == 'x86_64' and proof['version'].startswith('3.14.')
    assert proof['profile'] == {'database_is_none': True, 'deadline_is_none': True, 'derandomize': True, 'max_examples': 500, 'name': 'gate'}
    assert not item['unexpected_live_processes']
    assert proof['target_before']['path'] == proof['target_after']['path'] == '/work/' + target
    assert proof['target_before']['sha256'] == proof['target_after']['sha256'] == expected_hash
    assert proof['source_target']['path'] == target and proof['source_target']['sha256'] == expected_hash
    loaded_project = {}
    for name, origin in proof['module_origins'].items():
        path = origin['path']
        if not path.startswith('/work/'): continue
        rel = path.removeprefix('/work/')
        assert rel in pins, (name, rel)
        assert origin['sha256'] == (expected_hash if rel == target else pins[rel]), (name, phase)
        loaded_project[name] = origin
    actual_nodes = proof['collected_nodeids']
    assert actual_nodes and all(any(matches(n, p) for p in selected) for n in actual_nodes)
    xml_path = RUN / item['junit_file']
    tests = list(ET.parse(xml_path).getroot().iter('testcase'))
    counts = {'cases': len(tests), 'failures': sum(len(t.findall('failure')) for t in tests),
              'errors': sum(len(t.findall('error')) for t in tests), 'skipped': sum(len(t.findall('skipped')) for t in tests)}
    assert counts == {k: item['junit'][k] for k in counts}
    assert counts['errors'] == counts['skipped'] == 0
    assert counts['cases'] == len(actual_nodes)
    if phase == 'mutant':
        assert item['exit'] == proof['pytest_exit'] == 1
        failures = proof['failures']
        assert failures and len(failures) == counts['failures']
        for f in failures:
            assert f['when'] == 'call' and f['exception_type'] == 'AssertionError' and f['actual_assertion']
            assert any(matches(f['nodeid'], p) for p in selected)
            assert f['nodeid'].split('::')[0] in f['longrepr']
    else:
        assert item['status'] == 'BASELINE_PASS' and item['exit'] == proof['pytest_exit'] == 0
        assert counts['failures'] == 0 and not proof['failures']
    log_path = RUN / item['log']
    assert log_path.is_file() and log_path.stat().st_size > 0
    pids.append(item['pid'])
    case_totals.update({f'{phase}_cases': counts['cases'], f'{phase}_failures': counts['failures']})
    record = {'phase': phase, 'pid': item['pid'], 'seconds': item['seconds'], 'counts': counts,
              'proof_path': str(proof_path), 'proof_sha256': sha(proof_path), 'junit_sha256': sha(xml_path),
              'log_path': str(log_path), 'log_sha256': sha(log_path), 'target_sha256': expected_hash,
              'native_project_module_origins_verified': len(loaded_project), 'actual_collected_nodes': actual_nodes,
              'failure_signatures': [{**f, 'longrepr_sha256': hashlib.sha256(f['longrepr'].encode()).hexdigest()}
                                      for f in proof['failures']]}
    phase_records.append(record)
    return record

by_id = {m['id']: m for m in catalogue['mutations']}
baseline_targets = {}
for row in raw['results']:
    baseline_targets.setdefault(row['baseline'], by_id[row['id']])
baselines = {}
for key, item in raw['baselines'].items():
    spec = baseline_targets[key]
    baselines[key] = phase_check(item, spec['path'], spec['base_sha256'], 'baseline', spec['primary_nodes'])

rows = []
for item in raw['results']:
    spec = by_id[item['id']]
    assert item['status'] == 'KILLED_CANDIDATE' and item['byte_exact_restored'] and item['whole_private_inventory_restored']
    assert item['base_sha256'] == spec['base_sha256'] and item['mutant_sha256'] == spec['candidate_mutant_sha256']
    baseline = baselines[item['baseline']]
    trial = phase_check(item, spec['path'], spec['candidate_mutant_sha256'], 'mutant', spec['primary_nodes'])
    restored = phase_check(item['restored_recheck'], spec['path'], spec['base_sha256'], 'restored', spec['primary_nodes'])
    assert baseline['actual_collected_nodes'] == trial['actual_collected_nodes'] == restored['actual_collected_nodes']
    backup = RUN / 'backups' / (spec['base_sha256'] + '.bin')
    assert sha(backup) == spec['base_sha256']
    rows.append({'id': item['id'], 'status': 'ACTUAL_PRIMARY_CALL_ASSERTIONS_VERIFIED_ROOT_ACCEPTANCE_PENDING',
                 'path': spec['path'], 'base_sha256': spec['base_sha256'], 'mutant_sha256': spec['candidate_mutant_sha256'],
                 'baseline_key': item['baseline'], 'baseline': baseline, 'trial': trial, 'restored': restored,
                 'backup_path': str(backup), 'backup_sha256': sha(backup),
                 'source_oracle_reason': next(r['source_and_oracle_semantics'] for r in source_review['rows'] if r['id'] == item['id']),
                 'byte_exact_restored': True, 'whole_private_inventory_restored': True})
assert len(pids) == len(set(pids)) == 41
assert case_totals['baseline_cases'] == 39 and case_totals['mutant_cases'] == case_totals['restored_cases'] == 49
assert case_totals['mutant_failures'] == 32
ledger_path = H4 / 'acceptance/first991.json'
ledger = read(ledger_path)
assert sha(ledger_path) == catalogue['accepted_inventory']['sha256']
assert not {signature(r) for r in ledger['kill_table']} & {signature(r) for r in catalogue['mutations']}
assert len({signature(r) for r in catalogue['mutations']}) == 14

result = {
    'status': 'INDEPENDENT_NATIVE14_CAUSAL_REVIEW_CLOSED_STRICT14_ROOT_ACCEPTANCE_PENDING',
    'source_head': bundle['source_head'], 'source_manifest_sha256': bundle['source_manifest_sha256'],
    'bundle_sha256': sha(BUNDLE / 'bundle.json'), 'catalogue_sha256': sha(HERE / 'catalogue.json'),
    'raw_result_sha256': sha(raw_path), 'launcher_result_sha256': sha(launcher_path),
    'launcher_log_sha256': sha(H4 / 'launchers/KR12-14-0691.log'),
    'launcher': launcher, 'source_review_sha256': sha(source_review_path),
    'actual_counts': {'physical_mutants': 14, 'original_obligations': 14, 'fresh_GREEN_baseline_groups': 13,
                     'restored_GREEN_processes': 14, 'distinct_pytest_PIDs': 41, 'baseline_cases': 39,
                     'mutant_cases': 49, 'restored_cases': 49, 'total_case_executions': 137,
                     'actual_primary_call_AssertionErrors': 32, 'all_other_case_executions_passed': 105,
                     'errors': 0, 'skips': 0, 'own20_extra': 0, 'complete_payload_duplicates_first991': 0},
    'all1260_immutable_source_pins_independently_recomputed': True,
    'all1260_private_postinstall_source_entries_match': True,
    'private_final_evidence_scope': 'Completed strict native driver reports each full private inventory restored and final private_fully_restored. Four original backups are retained/hash verified. No claim of inspecting a destroyed private container afterward.',
    'K12_9_actual_decisive_trace': 'Both native prices reach the original reference_capital assertion after real driver CAS/publication:10736.842105... and9714.285714... versus10200. No schema/precision/import exception occurred.',
    'rows': rows,
    'raw_outcomes_preserved': True,
    'acceptance': 'No automatic acceptance or final Phase4/gate claim. Root may append exactly14 original obligations after reviewing this receipt; old source acceptance/rebind remains explicit.',
    'review_execution': {'tests': 0, 'project_imports': 0, 'mutants': 0, 'docker': 0, 'source_writes': 0},
}
out = HERE / 'mv14-runtime-review.json'
write(out, result)
print(json.dumps({'path': str(out), 'sha256': sha(out), 'mutants': len(rows), 'native_call_assertions': 32, 'cases': 137}))
