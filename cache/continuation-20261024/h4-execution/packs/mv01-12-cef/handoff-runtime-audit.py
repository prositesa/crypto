"""Independent saved-artifact audit; stdlib only, no native execution."""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[5]
H4 = ROOT / '.cache/continuation-20261024/h4-execution'
RUN = H4 / 'runs/MV01-12-CEF'
ARCHIVE = H4.parent / 'linux-archives/P4-H4-041-BOUNDARY'

def sha(data): return hashlib.sha256(data).hexdigest()
def read(path): return json.loads(path.read_bytes())
def encoded(value): return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('ascii')
def named(node, primary): return any(node == name or node.startswith(name + '[') for name in primary)

manifest = read(ARCHIVE / 'manifest.json')
files = manifest['files']
assert len(files) == 1257
assert {name: sha((ARCHIVE / 'source' / name).read_bytes()) for name in files} == files
report = read(RUN / 'results.json')
host = read(RUN / 'host-result.json')
host_request = read(RUN / 'host-request.json')
launcher = read(H4 / 'launchers/MV01-12-CEF-result.json')
catalogue_path = Path(__file__).with_name('catalogue.json')
catalogue = read(catalogue_path)
rows = {row['id']: row for row in catalogue['mutations']}
assert len(rows) == 12 and len(report['baselines']) == 12 and len(report['results']) == 12
assert set(rows) == set(report['selected_ids']) == {row['id'] for row in report['results']}
assert sha(catalogue_path.read_bytes()) == report['catalogue_sha256']
assert host['inner'] == report
assert report['summary'] == {'INFRA': 2, 'KILLED_CANDIDATE': 10}
assert report['completed_selected_rows'] and report['source_unchanged'] and report['private_fully_restored']
assert files == report['private_postinstall_inventory'] == host_request['source_files_before'] == host['source_files_after']
assert host['error'] is None and not host['timed_out'] and host['source_unchanged']
assert not (RUN / 'active-mutation.json').exists()
pins = {}
phases = []
cases_union = set()
helpers = []

def check(phase, expected, expected_failures):
    proof = read(RUN / phase['import_proof'])
    assert proof == phase['proof']
    gate = read(RUN / phase['gate_report'])
    assert gate == phase['gate']
    assert not gate['skips']
    assert proof['configured'] and proof['finished'] and not proof['integrity_errors']
    assert proof['pytest_exit'] == phase['exit']
    assert not proof['bytecode_before_imports'] and not proof['bytecode_after_tests']
    assert not phase['unexpected_live_processes']
    assert proof['profile'] == {'database_is_none': True, 'deadline_is_none': True, 'derandomize': True, 'max_examples': 500, 'name': 'gate'}
    assert proof['version'] == '3.14.8' and proof['platform'] == 'linux' and proof['machine'] == 'x86_64'
    assert proof['cwd'] == '/work' and proof['executable'] == '/opt/venv/bin/python' and proof['hash_seed'] == '1' and proof['utf8_mode'] == 1
    xml = ET.parse(RUN / phase['junit_file'])
    cases = xml.findall('.//testcase')
    assert len(cases) == phase['junit']['cases']
    assert not xml.findall('.//error') and not xml.findall('.//skipped')
    assert len(xml.findall('.//failure')) == len(proof['failures']) == phase['junit']['failures'] == expected_failures
    assert all(failure['when'] == 'call' for failure in proof['failures'])
    child_path = RUN / (phase['import_proof'].removesuffix('.imports.json') + '.request.json')
    child = read(child_path)
    assert child['expected_private_inventory'] == expected and not child['removed_private_bytecode']
    for name, origin in proof['module_origins'].items():
        assert origin['path'].startswith('/work/')
        relative = origin['path'].removeprefix('/work/')
        assert expected[relative] == origin['sha256']
        if name in ['tests.architecture.rules.scope', 'tests.architecture.rules.scope_mv']:
            helpers.append({'pid': phase['pid'], 'module': name, **origin})
    assert proof['target_before'] == proof['target_after']
    target = proof['target_before']
    assert expected[target['path'].removeprefix('/work/')] == target['sha256']
    if target['kind'] == 'python_module':
        assert proof['module_origins'][target['module']]['path'] == target['path']
        assert proof['module_origins'][target['module']]['sha256'] == target['sha256']
    for path in [RUN / phase['import_proof'], child_path, RUN / phase['gate_report'], RUN / phase['junit_file'], RUN / phase['log']]:
        pins[str(path.relative_to(ROOT)).replace('\\', '/')] = sha(path.read_bytes())
    phases.append({'pid': phase['pid'], 'cases': len(cases), 'failures': expected_failures})
    cases_union.update(proof['collected_nodeids'])

for baseline in report['baselines'].values():
    assert baseline['status'] == 'BASELINE_PASS' and baseline['exit'] == 0
    check(baseline, files, 0)

manual = {
 'H4-MV0-M0-1': 'Native VEN-1 detects unguarded _host_of; three unsupported venue host calls also DID NOT RAISE ValueError.',
 'H4-MV0-M0-2': 'Native inverse-table and OKX->OKX account identity assertions fail on mutated OKX->BINANCE mapping.',
 'H4-MV0-M0-3': 'Five Fraction notional oracles and fixed BTC K6 literal fail when contract value is omitted.',
 'H4-MV0-M0-4': 'Native USD-M with an OKX contract_value incorrectly passes: DID NOT RAISE ValidationError.',
 'H4-MV0-M0-5': 'Actual imported native scope helper omits two Bybit URL findings; both named SCOPE-URL assertions fail.',
 'H4-MV0-M0-6': 'Actual imported native scope helper allows write paths: two SCOPE-STREAM assertions and exact read-table assertion fail.',
 'H4-MV0-M0-7': 'Native pyproject contract-set oracle reports removed AR-MV-INDEP. No import/compile failure used.',
 'H4-MV1-M1-1': 'Valid same-symbol distinct-venue RiskInputs constructor raises pydantic ValidationError: an instrument repeats. Call phase, not setup/import. Strict INFRA preserved; manual semantic acceptance required.',
 'H4-MV1-M1-2': 'Valid OKX intent authority reference-symbol positive assertion becomes False.',
 'H4-MV1-M1-3': 'Fixed golden ID and three-segment ID uniqueness assertions both fail.',
 'H4-MV1-M1-4': 'Native missing-rule negative intentionally removes OKX row; mutated direct subscript raises KeyError instead of documented ValidationError/no instrument rule. Call phase only; strict INFRA preserved.',
 'H4-MV1-M1-5': 'Duplicate account/venue facts are admitted: DID NOT RAISE ValidationError. Trace does not prove later loop iterations reached.'
}
audited = []
for trial in report['results']:
    row = rows[trial['id']]
    expected = dict(files)
    assert trial['base_sha256'] == files[row['path']] == row['base_sha256']
    expected[row['path']] = trial['mutant_sha256']
    check(trial, expected, trial['junit']['failures'])
    baseline = report['baselines'][trial['baseline']]
    assert baseline['proof']['collected_nodeids'] == trial['proof']['collected_nodeids']
    assert baseline['proof']['effective_test_settings'] == trial['proof']['effective_test_settings']
    failures = trial['proof']['failures']
    assert failures and any(named(f['nodeid'], row['primary_nodes']) for f in failures)
    assert all(named(f['nodeid'], row['primary_nodes']) for f in failures)
    if trial['status'] == 'KILLED_CANDIDATE':
        assert all(f['actual_assertion'] and f['exception_type'] in ['AssertionError', 'Failed'] for f in failures)
    else:
        assert trial['id'] in ['H4-MV1-M1-1', 'H4-MV1-M1-4']
        assert all(not f['actual_assertion'] for f in failures)
    assert trial['byte_exact_restored'] and trial['whole_private_inventory_restored']
    restored = trial['restored_recheck']
    assert restored['status'] == 'BASELINE_PASS' and restored['exit'] == 0
    check(restored, files, 0)
    assert restored['proof']['collected_nodeids'] == baseline['proof']['collected_nodeids']
    assert restored['proof']['effective_test_settings'] == baseline['proof']['effective_test_settings']
    audited.append({'id': trial['id'], 'raw_status': trial['status'], 'cause': manual[trial['id']], 'primary_failures': [{k:f[k] for k in ['nodeid', 'when', 'exception_type', 'actual_assertion', 'message']} for f in failures]})
assert len({p['pid'] for p in phases}) == len(phases) == 36
for path in [ARCHIVE / 'manifest.json', RUN / 'results.json', RUN / 'host-result.json', RUN / 'host-request.json', H4 / 'launchers/MV01-12-CEF-result.json', catalogue_path]:
    pins[str(path.relative_to(ROOT)).replace('\\', '/')] = sha(path.read_bytes())
out = {'status': 'CLOSED_INDEPENDENT_MV01_12_NATIVE_RAW_REVIEW_10_STRICT_2_SEMANTIC_HOLDS', 'issues': [],
       'source_head': manifest['head'], 'source_files': 1257, 'bundle_sha256': report['bundle_sha256'], 'catalogue_sha256': report['catalogue_sha256'],
       'raw_summary': report['summary'], 'baseline_groups_green': 12, 'fresh_native_processes': 36,
       'distinct_case_ids': len(cases_union), 'test_executions': sum(p['cases'] for p in phases), 'call_failures': sum(p['failures'] for p in phases),
       'xml_errors': 0, 'skips': 0, 'source_and_private_full_inventory_restored': True,
       'named_primary_causes': audited, 'actual_scope_helper_origins': helpers,
       'limits': ['Strict raw classifications retained. Two call-semantic failures need explicit root per-row acceptance; no automatic or arbitrary exception credit.', 'Four absent-file MV0 M0-8 spellings are outside these 12 rows.', 'No tests, imports, Docker, mutants or source changes by independent reviewer.', 'No claim that M1-5 duplicate loop completed all later controls after its first failure.'],
       'raw_sha256': pins}
path = Path(__file__).with_name('handoff-runtime-review.json')
path.write_bytes(encoded(out))
print(json.dumps({'status': out['status'], 'sha256': sha(path.read_bytes()), 'test_executions': out['test_executions'], 'distinct_case_ids': len(cases_union)}))
