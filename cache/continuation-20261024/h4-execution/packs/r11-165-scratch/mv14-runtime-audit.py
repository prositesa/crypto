"""Audit saved R11-165 evidence incrementally; no project/driver imports or execution."""
import collections
import hashlib
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
H4 = ROOT / 'h4-execution'
OUT = H4 / 'packs/r11-165-scratch'
RUN = H4 / 'runs/R11-165-SCRATCH'
BUNDLE = H4 / 'bundles/R11-165-SCRATCH'
FINAL = sys.argv[1:] == ['final']


def read(p): return json.loads(p.read_bytes())
def digest(raw): return hashlib.sha256(raw).hexdigest()
def sha(p): return digest(p.read_bytes())
def objsha(obj): return digest((json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=True) + '\n').encode('ascii'))
def matches(actual, primary): return actual == primary or actual.startswith(primary + '[')


raw = (RUN / 'results.json').read_bytes()
r = json.loads(raw)
bundle, pack = read(BUNDLE / 'bundle.json'), read(BUNDLE / 'catalogue.json')
manifest = read(BUNDLE / 'source-manifest.json')
files = manifest['files']
host = read(RUN / 'host-request.json')
assert len(files) == 1257 and manifest['head'] == r['source_head'] == 'cef0f2a9ab1b2dae56a2bbc97db867409796cc79'
assert sha(BUNDLE / 'bundle.json') == r['bundle_sha256'] == host['bundle_sha256'] == '361c53321eeb98cfc0e1200af7219f84005cfc793678f12498786fa163095060'
assert sha(BUNDLE / 'catalogue.json') == r['catalogue_sha256'] == host['catalogue_sha256']
assert all(sha(BUNDLE / name) == pin for name, pin in bundle['harness_sha256'].items())
assert r['private_postinstall_inventory'] == host['source_files_before'] == files
assert r['snapshot']['files'] == 1257 and not r['snapshot']['skipped']
assert r['locks'] == {name: files[name] for name in ('requirements.lock', 'requirements-dev.lock')}
assert all(p['exit'] == 0 and not p['unexpected_live_processes'] for p in r['preparation'])
assert host['network'] == 'none' and host['pull'] == 'never'
assert host['actual_image']['Id'] == host['image_id'] and host['actual_image']['Os'] == 'linux' and host['actual_image']['Architecture'] == 'amd64'
assert host['per_test_timeout'] <= 300 and host['pack_timeout'] <= 7200
assert len(pack['mutations']) == 165 and len(r['baselines']) == 127
assert r['baseline_reuse']['reused_groups'] == 107 and r['baseline_reuse']['fresh_groups'] == 20
rows = {row['id']: row for row in pack['mutations']}
assert len(rows) == 165 and set(rows) == set(r['selected_ids'])
for row in rows.values():
    assert row['status'] == 'READY' and files[row['path']] == row['base_sha256']
    prepared = bundle['prepared_ready_rows'][row['id']]
    assert prepared['original_sha256'] == row['base_sha256'] and prepared['mutant_sha256'] == row['candidate_mutant_sha256']

seal_path = OUT / 'mv14-incremental-review.json'
if FINAL:
    assert seal_path.is_file()
    sealed = read(seal_path)
    assert sealed['bundle_sha256'] == r['bundle_sha256'] and sealed['catalogue_sha256'] == r['catalogue_sha256']
    for name, pin in sealed['sealed_raw_file_pins'].items(): assert sha(RUN / name) == pin
    for key, pin in sealed['baseline_object_pins'].items(): assert objsha(r['baselines'][key]) == pin
    for item, trial in zip(sealed['row_reviews'], r['results']): assert item['trial_object_sha256'] == objsha(trial) and item['id'] == trial['id']
    baseline_reviews = sealed['baseline_reviews']
    reviews = list(sealed['row_reviews'])
    pins = dict(sealed['sealed_raw_file_pins'])
    phases = list(sealed['phase_reviews'])
    start = len(reviews)
    selected_trials = r['results'][start:]
else:
    assert not seal_path.exists() and len(r['results']) >= 137
    baseline_reviews, reviews, phases, pins = {}, [], [], {}
    start = 0
    selected_trials = r['results'][:137]


def audit_phase(label, trial, target_path, target_hash, selectors, baseline=None):
    paths = {k: RUN / trial[v] for k, v in [('log', 'log'), ('proof', 'import_proof'), ('gate', 'gate_report'), ('xml', 'junit_file')]}
    request_path = paths['proof'].with_name(paths['proof'].name.removesuffix('.imports.json') + '.request.json')
    proof, gate, request = read(paths['proof']), read(paths['gate']), read(request_path)
    assert proof == trial['proof'] and gate == trial['gate']
    assert trial['exit'] == proof['pytest_exit'] == gate['exit_status'] and not trial['unexpected_live_processes']
    assert proof['configured'] and proof['finished'] and not proof['integrity_errors']
    assert (proof['version'], proof['platform'], proof['machine'], proof['cwd']) == ('3.14.8', 'linux', 'x86_64', '/work')
    assert proof['hash_seed'] == '1' and proof['utf8_mode'] == 1 and not proof['ignore_environment']
    assert proof['profile'] == {'name': 'gate', 'max_examples': 500, 'derandomize': True, 'database_is_none': True, 'deadline_is_none': True}
    assert proof['bytecode_before_imports'] == proof['bytecode_after_tests'] == []
    assert proof['pid'] == trial['pid']
    expected = dict(files)
    expected[target_path] = target_hash
    assert request['expected_private_inventory'] == expected
    assert request['target'] == proof['source_target']
    assert request['target']['path'] == target_path and request['target']['sha256'] == target_hash
    assert request['targets'] == selectors == trial['command'][-len(selectors):]
    for key in ('target_before', 'target_after'):
        assert proof[key]['path'] == '/work/' + target_path and proof[key]['sha256'] == target_hash and proof[key]['kind'] == 'python_module'
        assert proof[key]['module'] in proof['module_origins']
    for key in ('module_origins_before', 'module_origins'):
        for origin in proof[key].values():
            if 'path' in origin:
                assert origin['path'].startswith('/work/') and expected[origin['path'].removeprefix('/work/')] == origin['sha256']
            else: assert origin['namespace_paths'] and all(name.startswith('/work/') for name in origin['namespace_paths'])
    if baseline is not None:
        assert sorted(proof['collected_nodeids']) == sorted(baseline['proof']['collected_nodeids'])
        assert proof['profile'] == baseline['proof']['profile'] and proof['effective_test_settings'] == baseline['proof']['effective_test_settings']
    tree = ET.parse(paths['xml']).getroot()
    cases = list(tree.iter('testcase'))
    nodes = proof['collected_nodeids']
    assert len(cases) == len(nodes) == len(set(nodes)) == trial['junit']['cases']
    assert sorted(c.attrib['classname'].replace('.', '/') + '.py::' + c.attrib['name'] for c in cases) == sorted(nodes)
    assert not any(c.findall('error') or c.findall('skipped') for c in cases)
    failed = {c.attrib['classname'].replace('.', '/') + '.py::' + c.attrib['name']: c.find('failure') for c in cases if c.find('failure') is not None}
    assert set(failed) == {f['nodeid'] for f in proof['failures']}
    assert len(failed) == trial['junit']['failures']
    for f in proof['failures']: assert failed[f['nodeid']].text.strip() == f['longrepr'].strip()
    assert gate['deselected'] == 0 and not gate['skips']
    outcomes = {'passed': len(cases) - len(failed)} if len(cases) > len(failed) else {}
    if failed: outcomes['failed'] = len(failed)
    assert gate['outcomes'] == outcomes
    paths['request'] = request_path
    artifact_pins = {p.name: sha(p) for p in paths.values()}
    pins.update(artifact_pins)
    phase = {'phase': label, 'pid': proof['pid'], 'fresh_execution': not trial.get('reused', False), 'cases': len(cases), 'failures': len(failed), 'actual_call_assertions': sum(f['actual_assertion'] for f in proof['failures']), 'semantic_call_exceptions': sum(not f['actual_assertion'] for f in proof['failures']), 'raw_status': trial['status'], 'actual_module_origins': len(proof['module_origins']), 'source_target': proof['target_after'], 'effective_settings': proof['effective_test_settings'], 'artifact_sha256': artifact_pins}
    phases.append(phase)
    return phase


if not FINAL:
    index_path = H4 / 'harness-v3-proposal/reuse-r0-r11/baseline-reuse-index.json'
    assert sha(index_path) == '2ec8ebbbbd097e253c2f099e2d6712627d7d4eac67382b6d7a6b583ce65b26fc'
    assert sha(H4 / 'harness-v3-proposal/mv14-runtime-review.json') == 'f9a941b99a01d60f5cea44758ef92872027ea45e1f4a6023e599fe9a4b9a5c97'
    for key, baseline in r['baselines'].items():
        assert baseline['status'] == 'BASELINE_PASS' and baseline['exit'] == 0 and not baseline['proof']['failures']
        request = read(RUN / (baseline['import_proof'].removesuffix('.imports.json') + '.request.json'))
        target = request['target']
        phase = audit_phase('baseline-' + key, baseline, target['path'], files[target['path']], request['targets'])
        if baseline.get('reused'):
            assert baseline['fresh_execution'] is False
            origin = baseline['reuse_origin']
            assert origin['run_id'] == 'R11-165-CEF' and origin['index_sha256'] == sha(index_path)
            assert origin['prior_bundle_sha256'] == 'b4cad915343f595a0582b89aabef41f2de24c18f753d2f500b3dfaa745575e56'
            assert origin['prior_results_sha256'] == '6dcd1bb8710485a7fb3f81f30c755d6a68388b6d9791c784c119b17fe662df03'
            assert origin['prior_pid'] == baseline['pid']
            for field, pin in origin['artifact_sha256'].items():
                name = request['targets']  # Keep selector provenance in the current copied request.
                artifact_name = (baseline['import_proof'].removesuffix('.imports.json') + '.request.json') if field == 'request' else baseline[field]
                current = RUN / artifact_name
                previous = H4 / 'runs/R11-165-CEF' / artifact_name
                assert sha(current) == sha(previous) == pin
            phase['reuse_origin'] = origin
        baseline_reviews[key] = phase

for trial in selected_trials:
    row = rows[trial['id']]
    assert trial['path'] == row['path'] and trial['base_sha256'] == row['base_sha256'] and trial['mutant_sha256'] == row['candidate_mutant_sha256']
    assert trial['byte_exact_restored'] and trial['whole_private_inventory_restored']
    baseline = r['baselines'][trial['baseline']]
    audit_phase(trial['id'], trial, row['path'], row['candidate_mutant_sha256'], sorted(row['tests']), baseline)
    fs = trial['proof']['failures']
    assert fs and all(f['when'] == 'call' for f in fs)
    primary = [f for f in fs if any(matches(f['nodeid'], p) for p in row['primary_nodes'])]
    assert primary and all(not any(token in f['longrepr'] for token in ('ModuleNotFoundError', 'ImportError:', 'SyntaxError:', 'INTERNALERROR', 'Error collecting')) for f in fs)
    if trial['id'] == 'H4-R11-RV-M03':
        assert trial['status'] == 'INFRA' and len(fs) == 3
        assert sorted(f['exception_type'] for f in fs) == ['Failed', 'Failed', 'ValidationError']
        assert all(f['actual_assertion'] and f['message'] == 'DID NOT RAISE CollectorUnavailable' for f in fs if f['exception_type'] == 'Failed')
        semantic = next(f for f in fs if f['exception_type'] == 'ValidationError')
        assert not semantic['actual_assertion'] and 'the signing algorithm is not one the program uses on the venue' in semantic['message']
    else:
        assert trial['status'] == 'KILLED_CANDIDATE'
        assert all(f['actual_assertion'] and f['exception_type'] in ('AssertionError', 'Failed') for f in fs)
    recovery_path = RUN / (trial['import_proof'].removesuffix('.imports.json') + '.recovery.json')
    recovery = read(recovery_path)
    assert recovery['id'] == trial['id'] and recovery['path'] == row['path'] and recovery['bundle_sha256'] == r['bundle_sha256']
    assert recovery['restored'] and recovery['whole_inventory_restored']
    assert recovery['original_sha256'] == row['base_sha256'] and recovery['mutant_sha256'] == row['candidate_mutant_sha256']
    assert sha(RUN / recovery['backup']) == row['base_sha256']
    pins[recovery_path.name] = sha(recovery_path)
    pins[recovery['backup']] = sha(RUN / recovery['backup'])
    observed = [{'nodeid': f['nodeid'], 'when': f['when'], 'actual_assertion': f['actual_assertion'], 'exception_type': f['exception_type'], 'source_call_lines': [line.strip() for line in f['longrepr'].splitlines() if line.startswith('>')], 'message_excerpt': f['message'][:400], 'full_message_sha256': digest(f['message'].encode()), 'longrepr_sha256': digest(f['longrepr'].encode()), 'native_location': f['longrepr'].splitlines()[-1]} for f in fs]
    review = {'id': trial['id'], 'original_row_index': row['origin']['row_index'], 'description': row['description'], 'path': row['path'], 'mutant_sha256': trial['mutant_sha256'], 'raw_status': trial['status'], 'actual_named_failures': observed, 'primary_actual_failures': [f['nodeid'] for f in primary], 'baseline_group': trial['baseline'], 'trial_object_sha256': objsha(trial), 'byte_exact_and_whole_private_restored': True, 'strict_qualification': trial['status'] == 'KILLED_CANDIDATE', 'qualification_limit': 'Expected valid-result or exact refusal-code regressions count as contract detection; safe independent CALC_FAILURE is not an unsafe-approval claim. Named source assertions/refusal spies/DIDNOTRAISE are actual test failures, not import/setup credit.'}
    if trial['id'] == 'H4-R11-RV-M03': review['qualification_limit'] = 'Mixed semantic observation: two actual DIDNOTRAISE CollectorUnavailable on activation/operating venue cases plus authorization-case raw Pydantic ValidationError at inputs._inputs1315. Strict INFRA preserved pending root narrow manual policy; no generic ValidationError credit.'
    reviews.append(review)
    if 'restored_recheck' in trial:
        restored = trial['restored_recheck']
        assert restored['status'] == 'BASELINE_PASS'
        audit_phase(trial['id'] + '-restored', restored, row['path'], row['base_sha256'], sorted(row['tests']), baseline)

fresh = [phase for phase in phases if phase['fresh_execution']]
assert len({p['pid'] for p in fresh}) == len(fresh)
summary = dict(collections.Counter(item['raw_status'] for item in reviews))
receipt = {'schema': 'h4-r11-165-independent-incremental-runtime-review-v1', 'status': 'FROZEN_COMPLETED_PREFIX_NOT_TERMINAL_NO_ACCEPTANCE', 'source_head': r['source_head'], 'source_files': 1257, 'bundle_sha256': r['bundle_sha256'], 'catalogue_sha256': r['catalogue_sha256'], 'result_snapshot_sha256': digest(raw), 'completed_prefix_rows': len(reviews), 'observed_completed_rows_in_snapshot': len(r['results']), 'raw_prefix_summary': summary, 'baseline_counts': {'total_GREEN_groups': 127, 'reused_not_new_native_execution': 107, 'fresh_GREEN_groups': 20, 'prior_unknown_host_exit_preserved_in_pinned_reuse_attestation': True}, 'baseline_object_pins': {key: objsha(value) for key, value in r['baselines'].items()}, 'baseline_reviews': baseline_reviews, 'row_reviews': reviews, 'phase_reviews': phases, 'sealed_raw_file_pins': pins, 'new_fresh_native_processes_audited': len(fresh), 'native_source_private_global_restore': 'PENDING_TERMINAL' if not FINAL else True, 'raw_semantic_mixed_case': 'RV-M03 remains INFRA; actual two DIDNOTRAISE plus related Pydantic ValidationError. No policy widening or old credit donation.', 'acceptance_credit': 0, 'full_H4_complete': False, 'phase_complete': False, 'reviewer_project_imports_pytest_mutants_Docker_Git_source_edits': 0}
if FINAL:
    assert len(reviews) == len(r['results']) == 165 and r['status'] == 'COMPLETED_NEEDS_PRIMARY_REVIEW'
    assert r['completed_selected_rows'] and r['private_fully_restored'] and r['source_unchanged']
    hr = read(RUN / 'host-result.json')
    assert hr['inner'] == r and hr['exit'] == 0 and not hr['timed_out'] and hr['error'] is None
    assert hr['source_files_after'] == files and hr['source_unchanged']
    assert not (RUN / 'active-mutation.json').exists()
    launcher_path = H4 / 'launchers/R11-165-SCRATCH-result.json'
    launcher = read(launcher_path)
    assert launcher['summary'] == r['summary'] == summary and launcher['exit'] == 3
    receipt.update(status='CLOSED_ALL165_RAW_CAUSAL_REVIEW_FINAL_RESTORE_PRESERVED', prior_incremental_receipt_sha256=sha(seal_path), newly_audited_after_prefix=165-start, native_source_private_global_restore=True, terminal_host_container_exit=0, terminal_strict_wrapper_exit=3, terminal_source_files_after_manifest_exact=True, unique_payloads_within_pack=len({(item['path'], item['mutant_sha256']) for item in reviews}), native_mutant_case_executions=sum(p['cases'] for p in phases if not p['phase'].startswith('baseline-') and not p['phase'].endswith('-restored')), terminal_evidence_sha256={str(p): sha(p) for p in (RUN/'results.json',RUN/'host-result.json',RUN/'host-validation.json',launcher_path)})
    assert sha(RUN / 'results.json') == digest(raw)
    target = OUT / 'mv14-runtime-review.json'
else: target = seal_path
assert not target.exists()
target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'path': str(target), 'sha256': sha(target), 'status': receipt['status'], 'reviewed_rows': len(reviews), 'summary': summary, 'fresh_processes': len(fresh), 'credit': 0}))
