"""Read saved R11 eleven-row evidence only; never import or execute project code."""
import ast
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

BASE = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
H4 = BASE / 'h4-execution'
OUT = H4 / 'packs/r11-singles-11-cef'
RUN = H4 / 'runs/R11-SINGLES-11-CEF'
BUNDLE = H4 / 'bundles/R11-SINGLES-11-CEF'
SOURCE = BASE / 'linux-archives/P4-H4-041-BOUNDARY/source'


def read(path):
    return json.loads(path.read_bytes())


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def sha(path):
    return digest(path.read_bytes())


def matches(actual, primary):
    return actual == primary or actual.startswith(primary + '[')


def source_node(path, qualified):
    raw = (SOURCE / path).read_bytes()
    assert digest(raw) == files[path]
    node = ast.parse(raw)
    for name in qualified.split('.'):
        found = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == name]
        assert len(found) == 1
        node = found[0]
    return raw, node


result_pin = sha(RUN / 'results.json')
r = read(RUN / 'results.json')
host_request = read(RUN / 'host-request.json')
host_result = read(RUN / 'host-result.json')
host_validation = read(RUN / 'host-validation.json')
launcher_path = H4 / 'launchers/R11-SINGLES-11-CEF-result.json'
launcher = read(launcher_path)
bundle = read(BUNDLE / 'bundle.json')
pack = read(BUNDLE / 'catalogue.json')
manifest = read(BUNDLE / 'source-manifest.json')
files = manifest['files']
assert len(files) == 1257
assert r['source_head'] == pack['source_head'] == manifest['head'] == 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
assert r['bundle_sha256'] == host_request['bundle_sha256'] == sha(BUNDLE / 'bundle.json') == '94971e8794ad6c42635b7ac236ddd31dfa3860065fa322e5fbc4cf78cb34f585'
assert r['catalogue_sha256'] == host_request['catalogue_sha256'] == sha(BUNDLE / 'catalogue.json') == sha(OUT / 'catalogue.json')
assert all(sha(BUNDLE / name) == pin for name, pin in bundle['harness_sha256'].items())
assert r['status'] == 'COMPLETED_NEEDS_PRIMARY_REVIEW'
assert r['summary'] == host_validation['summary'] == launcher['summary'] == {'INFRA': 1, 'KILLED_CANDIDATE': 10}
assert r['completed_selected_rows'] and r['private_fully_restored'] and r['source_unchanged']
assert host_result['inner'] == r and host_result['exit'] == 0 and not host_result['timed_out'] and host_result['error'] is None
assert host_result['source_unchanged'] and host_result['source_files_after'] == files
assert launcher['exit'] == 3  # Do not relabel the strict mixed-failure wrapper exit.
assert host_validation['all_selected_restore_proofs_valid']
assert host_request['source_files_before'] == r['private_postinstall_inventory'] == files
assert len(r['baselines']) == len(r['results']) == len(pack['mutations']) == 11
assert r['baseline_reuse']['fresh_groups'] == 11 and r['baseline_reuse']['reused_groups'] == 0
assert r['snapshot'] == {'directories': 132, 'files': 1257, 'skipped': 0}
assert r['locks'] == {name: files[name] for name in ('requirements.lock', 'requirements-dev.lock')}
for item in r['preparation']:
    assert item['exit'] == 0 and not item['unexpected_live_processes']
    assert (RUN / item['log']).is_file()
assert host_request['network'] == 'none' and host_request['pull'] == 'never'
assert host_request['actual_image']['Id'] == host_request['image_id']
assert host_request['actual_image']['Os'] == 'linux' and host_request['actual_image']['Architecture'] == 'amd64'
assert host_request['per_test_timeout'] <= 300 and host_request['pack_timeout'] <= 7200

rows = {row['id']: row for row in pack['mutations']}
trials = {trial['id']: trial for trial in r['results']}
assert set(rows) == set(trials) == set(r['selected_ids']) == set(host_request['selected_ids'])
phases = []
for key, baseline in r['baselines'].items():
    assert baseline['status'] == 'BASELINE_PASS'
    phases.append(('baseline-' + key, baseline, None))

causes = {
    'C5-M02': 'Actual log order moved Stage A (and own-clock pin where applicable) before guard/bound: both current stage-a and own-clock literal ordering assertions failed at1128/1131.',
    'G4-ceiling-slippage': 'Pinned MARKET case uses family5bp below policy20bp. Native result became CALC_FAILURE, violating original valid-case assertion1686. This proves a behavioral regression; it does not claim an unsafe approval escaped the independent verifier.',
    'R11-DRYRUN-RESERVES': 'Original dry_run call changed the memory repository root before any later executable evaluation; identity assertion886 failed. Actual captured root contains committed reservation/cash-hold state; no fabricated trace or fixture mutation.',
    'C7-M09': 'Current recording verifier hook is still invoked, returnsFalse, but orTrue ignores it. Actual answer APPROVED_CLIPPED instead of REJECTED, caught at1406.',
    'C4-M06': 'Current registry/other tighter-M1 value assertions874 and contradictory-view CALC_FAILURE assertion1106 all fail. These are approved NEW current witnesses, not recovered old selectors or obsolete every-M1-from-view behavior.',
    'C4-M22': 'Both leverage1/2 valid current cases return CALC_FAILURE instead of RiskLimitSet, caught at943. No unsafe-approval claim or obsolete gross4/gross5 expectation.',
    'C4-M24': 'Current leverage1 valid tightened case returns CALC_FAILURE instead of RiskLimitSet, caught at943. The valid expected gross/net.60/.60 witness remains unchanged.',
    'C5-M06': 'Omitting held position keys drops actual XRP from asked candidate/held ports at643 and both whole-book markets assertions1754. Original held XRP fixture, working SOL and reserved ETH retained.',
    'RV-M08': 'Wrong expected stamp still raises CollectorUnavailable at the later fence, but actual depth/depth/depth/book-stage-a/pin reads happen again. Original no-additional-reads assertion1795 fails; not an unsafe-approval claim.',
    'C6-M19': 'Original valid default simulation wiring now returns REJECTED; assertion233 expects APPROVED or APPROVED_CLIPPED. Observed reasons exactly CALC_FAILURE, LIQUIDITY_UNKNOWN, INSTRUMENT_UNMAPPED. No claim identifies a single deciding listing field: this is the actual complete result after ignoring the injected source.',
    'H5A-M5': 'Actual LAB_ASSUMED_ARMED/PAPER resealed approval verifiesTrue and original behavior assertion1641 fails. Separate original AST-form lookup raises ValueError at1738. Strict raw INFRA stays unchanged pending narrow manual qualification; no generic exception-policy expansion.',
}
causal_reviews = []
for ident, trial in trials.items():
    row = rows[ident]
    raw, node = source_node(row['path'], row['application']['scope'])
    lines = raw.decode().splitlines(keepends=True)
    piece = ''.join(lines[node.lineno - 1:node.end_lineno])
    app = row['application']
    assert piece.count(app['old']) == 1
    candidate = ''.join(lines[:node.lineno - 1]) + piece.replace(app['old'], app['new'], 1) + ''.join(lines[node.end_lineno:])
    assert digest(candidate.encode()) == row['candidate_mutant_sha256'] == trial['mutant_sha256']
    assert digest(raw) == row['base_sha256'] == trial['base_sha256']
    assert trial['byte_exact_restored'] and trial['whole_private_inventory_restored']
    baseline = r['baselines'][trial['baseline']]
    assert sorted(trial['proof']['collected_nodeids']) == sorted(baseline['proof']['collected_nodeids'])
    assert trial['proof']['profile'] == baseline['proof']['profile']
    assert trial['proof']['effective_test_settings'] == baseline['proof']['effective_test_settings']
    failures = trial['proof']['failures']
    assert failures and all(f['when'] == 'call' for f in failures)
    assert all(any(matches(f['nodeid'], primary) for primary in row['primary_nodes']) for f in failures)
    assert all(not any(token in f['longrepr'] for token in ('ModuleNotFoundError', 'ImportError:', 'SyntaxError:', 'INTERNALERROR', 'Error collecting')) for f in failures)
    if ident == 'H4-R11-H5A-M5':
        assert trial['status'] == 'INFRA' and len(failures) == 2
        behavior = next(f for f in failures if f['exception_type'] == 'AssertionError')
        structural = next(f for f in failures if f['exception_type'] == 'ValueError')
        assert behavior['actual_assertion'] and '[LAB_ASSUMED_ARMED-False]' in behavior['nodeid']
        assert '>       assert verified is (kind is not _LAB)' in behavior['longrepr']
        assert not structural['actual_assertion'] and structural['message'] == 'list.index(x): x not in list'
    else:
        assert trial['status'] == 'KILLED_CANDIDATE'
        assert all(f['actual_assertion'] and f['exception_type'] == 'AssertionError' for f in failures)
    if ident == 'H4-R11-C6-M19':
        assert len(failures) == 1 and 'test_risk_engine_wiring.py:233: AssertionError' in failures[0]['longrepr']
        assert all(f"RiskCode.{name}" in failures[0]['message'] for name in ('CALC_FAILURE', 'LIQUIDITY_UNKNOWN', 'INSTRUMENT_UNMAPPED'))
    prefix = trial['import_proof'].removesuffix('.imports.json')
    recovery_path = RUN / (prefix + '.recovery.json')
    recovery = read(recovery_path)
    assert recovery['id'] == ident and recovery['path'] == row['path']
    assert recovery['restored'] and recovery['whole_inventory_restored']
    assert recovery['original_sha256'] == row['base_sha256'] and recovery['mutant_sha256'] == trial['mutant_sha256']
    assert sha(RUN / recovery['backup']) == row['base_sha256']
    evidence = [{'nodeid': f['nodeid'], 'when': f['when'], 'actual_assertion': f['actual_assertion'], 'exception_type': f['exception_type'], 'message_excerpt': f['message'][:600], 'full_message_sha256': digest(f['message'].encode()), 'longrepr_sha256': digest(f['longrepr'].encode()), 'native_source_location': f['longrepr'].splitlines()[-1]} for f in failures]
    causal_reviews.append({'id': ident, 'original_row_index': row['origin']['row_index'], 'raw_status_preserved': trial['status'], 'causal_review': causes[ident.removeprefix('H4-R11-')], 'actual_named_failures': evidence, 'candidate_sha256': trial['mutant_sha256'], 'source_lines': [node.lineno, node.end_lineno], 'recovery_sha256': sha(recovery_path), 'backup_sha256': sha(RUN / recovery['backup']), 'qualifies_current_strict_causal_review': ident != 'H4-R11-H5A-M5'})
    phases.append((ident, trial, row))
    if 'restored_recheck' in trial:
        restored = trial['restored_recheck']
        assert restored['status'] == 'BASELINE_PASS'
        assert restored['proof']['collected_nodeids'] == baseline['proof']['collected_nodeids']
        assert restored['proof']['effective_test_settings'] == baseline['proof']['effective_test_settings']
        phases.append((ident + '-restored', restored, row))

phase_reviews = []
pids = []
for label, trial, row in phases:
    paths = {key: RUN / trial[field] for key, field in [('log', 'log'), ('proof', 'import_proof'), ('gate', 'gate_report'), ('xml', 'junit_file')]}
    request_path = paths['proof'].with_name(paths['proof'].name.removesuffix('.imports.json') + '.request.json')
    request = read(request_path)
    proof, gate = read(paths['proof']), read(paths['gate'])
    assert proof == trial['proof'] and gate == trial['gate']
    mutant = row is not None and not label.endswith('-restored')
    assert trial['exit'] == proof['pytest_exit'] == gate['exit_status'] == (1 if mutant else 0)
    assert not trial['unexpected_live_processes'] and not proof['integrity_errors']
    assert proof['configured'] and proof['finished']
    assert (proof['version'], proof['platform'], proof['machine'], proof['cwd']) == ('3.14.8', 'linux', 'x86_64', '/work')
    assert proof['profile'] == {'name': 'gate', 'max_examples': 500, 'derandomize': True, 'database_is_none': True, 'deadline_is_none': True}
    assert proof['hash_seed'] == '1' and proof['utf8_mode'] == 1 and not proof['ignore_environment']
    assert proof['bytecode_before_imports'] == proof['bytecode_after_tests'] == []
    assert proof['pid'] == trial['pid'] and proof['parent_pid'] != proof['pid']
    pids.append(proof['pid'])
    target = request['target']
    target_hash = target['sha256']
    expected = dict(files)
    expected[target['path']] = target_hash
    assert request['expected_private_inventory'] == expected and proof['source_target'] == target
    assert target_hash == (row['candidate_mutant_sha256'] if mutant else files[target['path']])
    assert trial['command'][-len(request['targets']):] == request['targets']
    if row is not None:
        assert request['targets'] == sorted(row['tests'])
    for key in ('target_before', 'target_after'):
        assert proof[key]['sha256'] == target_hash
        assert proof[key]['path'] == '/work/' + target['path'] and proof[key]['kind'] == 'python_module'
        assert proof[key]['module'] in proof['module_origins']
    for key in ('module_origins_before', 'module_origins'):
        for origin in proof[key].values():
            if 'path' in origin:
                assert origin['path'].startswith('/work/')
                assert origin['sha256'] == expected[origin['path'].removeprefix('/work/')]
            else:
                assert origin['namespace_paths'] and all(name.startswith('/work/') for name in origin['namespace_paths'])
    tree = ET.parse(paths['xml']).getroot()
    cases = list(tree.iter('testcase'))
    nodes = proof['collected_nodeids']
    assert len(cases) == len(nodes) == len(set(nodes)) == trial['junit']['cases']
    assert sorted(c.attrib['classname'].replace('.', '/') + '.py::' + c.attrib['name'] for c in cases) == sorted(nodes)
    assert not any(c.findall('error') or c.findall('skipped') for c in cases)
    failed = {c.attrib['classname'].replace('.', '/') + '.py::' + c.attrib['name']: c.find('failure') for c in cases if c.find('failure') is not None}
    assert set(failed) == {f['nodeid'] for f in proof['failures']}
    assert len(failed) == trial['junit']['failures']
    for failure in proof['failures']:
        assert failed[failure['nodeid']].text.strip() == failure['longrepr'].strip()
    assert gate['deselected'] == 0 and not gate['skips']
    expected_outcomes = {'passed': len(cases) - len(failed)} if len(cases) > len(failed) else {}
    if failed:
        expected_outcomes['failed'] = len(failed)
    assert gate['outcomes'] == expected_outcomes
    paths['request'] = request_path
    phase_reviews.append({'phase': label, 'native_pid': proof['pid'], 'cases': len(cases), 'call_assertions': sum(f['actual_assertion'] for f in proof['failures']), 'call_semantic_exceptions': sum(not f['actual_assertion'] for f in proof['failures']), 'errors_collection_skips': 0, 'raw_status': trial['status'], 'native_origins': len(proof['module_origins']), 'profile': proof['profile'], 'effective_settings': proof['effective_test_settings'], 'full1257_request_inventory_and_actual_origins_match': True, 'raw_artifact_sha256': {p.name: sha(p) for p in paths.values()}})

assert len(pids) == len(set(pids)) == 24
assert not (RUN / 'active-mutation.json').exists()
assert sha(RUN / 'results.json') == result_pin
for item in r['results']:
    assert item['byte_exact_restored'] and item['whole_private_inventory_restored']
counts = {'native_trials': 11, 'fresh_native_processes': len(phases), 'fresh_baseline_groups': 11, 'fresh_baseline_pass_cases': sum(p['cases'] for p in phase_reviews if p['phase'].startswith('baseline-')), 'mutant_case_executions': sum(p['cases'] for p in phase_reviews if not p['phase'].startswith('baseline-') and not p['phase'].endswith('-restored')), 'restored_pass_cases': sum(p['cases'] for p in phase_reviews if p['phase'].endswith('-restored')), 'strict_actual_assertion_kills': 10, 'mixed_H5A_raw_INFRA': 1, 'survivors': 0, 'actual_call_assertion_failures': sum(p['call_assertions'] for p in phase_reviews), 'actual_call_semantic_exceptions': 1, 'import_collection_setup_errors_or_skips': 0}
receipt = {'schema': 'h4-r11-eleven-single-independent-runtime-review-v1', 'status': 'CLOSED_TEN_STRICT_CAUSAL_KILLS_ONE_MIXED_H5A_OBSERVATION_RAW_PRESERVED', 'source_head': r['source_head'], 'source_files': 1257, 'bundle_sha256': r['bundle_sha256'], 'catalogue_sha256': r['catalogue_sha256'], 'counts': counts, 'causal_reviews': causal_reviews, 'phases': phase_reviews, 'restoration': {'all1257_host_before_after_and_native_private_base_exact': True, 'all11_target_backups_and_recoveries_exact': True, 'native_full_source_private_restored': True, 'active_journal_absent': True}, 'outcomes': {'native_container_exit': 0, 'strict_wrapper_exit': 3, 'raw_summary': r['summary'], 'H5A_policy': 'Actual behavioral AssertionError plus raw structural ValueError; preserve INFRA pending root narrow manual qualification. No general semantic-exception approval.', 'C6_M19': 'Actual original witness fails with exact reason tuple CALC_FAILURE, LIQUIDITY_UNKNOWN, INSTRUMENT_UNMAPPED; no invented deciding field, no new witness required to establish this observed detection.'}, 'resources': {'image_id': host_request['image_id'], 'network': host_request['network'], 'per_test_timeout': host_request['per_test_timeout'], 'pack_timeout': host_request['pack_timeout'], 'profile_500_unchanged': True}, 'evidence_sha256': {str(p): sha(p) for p in (RUN / 'results.json', RUN / 'host-request.json', RUN / 'host-result.json', RUN / 'host-validation.json', BUNDLE / 'bundle.json', BUNDLE / 'source-manifest.json', BUNDLE / 'catalogue.json', launcher_path, Path(__file__))}, 'acceptance_boundary': 'Root decides exact bounded acceptance and global complete-payload deduplication; this receipt does not relabel H5A INFRA, donate historical credit, or declare full H4/Phase4 complete.', 'reviewer_project_imports_pytest_mutants_Docker_Git_source_edits': 0, 'full_H4_complete': False, 'phase_complete': False}
target = OUT / 'mv14-runtime-review.json'
assert not target.exists()
target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'counts': counts, 'receipt_sha256': sha(target)}))
