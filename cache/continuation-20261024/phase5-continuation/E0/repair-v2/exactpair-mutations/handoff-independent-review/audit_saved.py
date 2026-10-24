"""Independent saved-artifact audit only; never imports or executes project code."""
import ast
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P5-E0-EXACTPAIR'
SOURCE = ARCHIVE / 'source'
checked = {}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def pin(ref):
    path = Path(ref['path'])
    digest = sha(path)
    assert digest == ref['sha256'], (str(path), digest, ref['sha256'])
    checked[str(path)] = digest
    return path


def refs(value):
    if isinstance(value, dict):
        if 'path' in value and 'sha256' in value and str(value['path']).startswith('C:'):
            pin(value)
        for item in value.values():
            refs(item)
    elif isinstance(value, list):
        for item in value:
            refs(item)


def xml_cases(path):
    cases = list(ET.parse(path).getroot().iter('testcase'))
    return {'cases': len(cases), 'errors': sum(len(c.findall('error')) for c in cases),
            'failures': sum(len(c.findall('failure')) for c in cases),
            'skipped': sum(len(c.findall('skipped')) for c in cases), 'missing': False}


def func(path, name):
    nodes = [n for n in ast.parse(Path(path).read_text(encoding='utf-8')).body
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    assert len(nodes) == 1
    return ast.dump(nodes[0], include_attributes=False)


def report(ref):
    return read(pin(ref))['steps']['pytest-B']['report']


final = read(BASE / 'final-verification.json')
author = read(BASE / 'author-runtime-review.json')
impact = read(BASE / 'functional-impact.json')
for name, expected in {
    'final-verification.json': 'bcad980a31241640f1a0cabd0a58f61b776588b86f83026b9907aefb452d7bc9',
    'author-runtime-review.json': 'f1cb43a944d6d79500d73daf84934cf01768f41ca7b0c5c0c0e7aeca1361208e',
    'functional-impact.json': 'aeece8cf8d5db39044262c5ec51675f4490c3fff0cb2994faefabe05c62c0d2a',
}.items():
    pin({'path': str(BASE / name), 'sha256': expected})
refs(final)
refs(author)
refs(impact)
manifest = read(ARCHIVE / 'manifest.json')
files = manifest['files']
assert manifest['head'] == final['source_head'] == 'e1b4e89e7473f73a7b13d713ff74c683528c0412'
assert len(files) == 1261
assert sha(ARCHIVE / 'source.zip') == manifest['archive_sha256'] == final['whole_archive_sha256']
assert all(sha(SOURCE / path) == digest for path, digest in files.items())
bundle = read(BASE / 'bundle/bundle.json')
assert bundle['source_files'] == files
for path, digest in bundle['harness_sha256'].items():
    assert sha(BASE / 'bundle' / path) == digest, path
catalogue = read(BASE / 'catalogue.json')
catalogue_rows = {r['id']: r for r in catalogue['mutations']}
assert len(catalogue_rows) == 5
rows = []
all_nodes = set()
total_failures = 0
for original in author['rows']:
    ident = original['id']
    proposal = catalogue_rows[ident]
    raw = original['raw_files']
    run = read(pin(raw['results.json']))
    host = read(pin(raw['host-result.json']))
    validation = read(pin(raw['host-validation.json']))
    assert run['completed_selected_rows'] and run['source_unchanged'] and run['private_fully_restored']
    assert run['private_postinstall_inventory'] == files
    assert run['source_head'] == manifest['head']
    assert run['bundle_sha256'] == sha(BASE / 'bundle/bundle.json')
    assert run['catalogue_sha256'] == sha(BASE / 'catalogue.json')
    assert run['selected_ids'] == [ident] and len(run['results']) == len(run['baselines']) == 1
    assert run['snapshot']['files'] == 1261 and run['snapshot']['skipped'] == 0
    assert all(p['exit'] == 0 and not p['unexpected_live_processes'] for p in run['preparation'])
    assert host['exit'] == 0 and not host['timed_out'] and host['error'] is None
    assert host['source_unchanged'] and host['source_files_after'] == files and host['inner'] == run
    assert validation['all_selected_restore_proofs_valid']
    mutation = run['results'][0]
    assert mutation['status'] == 'KILLED_CANDIDATE'
    assert mutation['byte_exact_restored'] and mutation['whole_private_inventory_restored']
    assert mutation['restored_recheck']['status'] == 'BASELINE_PASS'
    target = original['target']
    assert target == proposal['path'] and files[target] == original['original_sha256']
    assert mutation['mutant_sha256'] == original['mutant_sha256'] == proposal['candidate_mutant_sha256']
    before = (SOURCE / target).read_text(encoding='utf-8')
    application = proposal['application']
    assert application['kind'] == 'scoped_replace' and application['scope'] is None
    assert before.count(application['old']) == application['expected_matches'] == 1
    candidate = before.replace(application['old'], application['new'])
    assert hashlib.sha256(candidate.encode()).hexdigest() == original['mutant_sha256']
    assert sha(pin(original['backup'])) == files[target]
    native_stages = []
    nodes = original['collected_nodes']
    for stage_name, stage in original['stages'].items():
        proof = read(pin(stage['proof']))
        gate = read(pin(stage['gate']))
        assert xml_cases(pin(stage['xml'])) == stage['cases']
        assert proof['finished'] and proof['configured'] and proof['integrity_errors'] == []
        assert proof['platform'] == 'linux' and proof['machine'] == 'x86_64' and proof['version'] == '3.14.8'
        assert proof['cwd'] == '/work' and proof['executable'] == '/opt/venv/bin/python'
        assert proof['hash_seed'] == '1' and proof['utf8_mode'] == 1
        assert proof['bytecode_before_imports'] == proof['bytecode_after_tests'] == []
        assert proof['profile'] == {'database_is_none': True, 'deadline_is_none': True,
                                    'derandomize': True, 'max_examples': 500, 'name': 'gate'}
        assert proof['effective_test_settings'] == {}
        assert proof['collected_nodeids'] == nodes
        expected_digest = original['mutant_sha256'] if stage_name == 'mutant' else files[target]
        assert stage['target_sha256'] == expected_digest
        assert proof['source_target'] == {'kind': original['kind'], 'path': target, 'sha256': expected_digest}
        assert proof['target_before']['sha256'] == proof['target_after']['sha256'] == expected_digest
        expected_inventory = files.copy()
        expected_inventory[target] = expected_digest
        request_path = str(stage['proof']['path']).replace('.imports.json', '.request.json')
        request = read(request_path)
        assert request['expected_private_inventory'] == expected_inventory
        for origins_name in ('module_origins', 'module_origins_before'):
            for module, origin in proof[origins_name].items():
                assert origin['path'].startswith('/work/'), (ident, stage_name, module, origin)
                relative = origin['path'].removeprefix('/work/')
                assert origin['sha256'] == expected_inventory[relative]
        test_path = nodes[0].split('::')[0]
        assert any(o['path'] == '/work/' + test_path for o in proof['module_origins'].values())
        if original['kind'] == 'python_module':
            assert any(o['path'] == '/work/' + target and o['sha256'] == expected_digest
                       for o in proof['module_origins'].values())
        failures = proof['failures']
        assert len(failures) == stage['cases']['failures']
        assert stage['cases']['errors'] == stage['cases']['skipped'] == 0
        assert gate['deselected'] == 0 and not gate['skips']
        for failure in failures:
            assert stage_name == 'mutant' and failure['when'] == 'call'
            assert failure['actual_assertion'] is True and failure['exception_type'] == 'AssertionError'
            assert failure['nodeid'] in nodes
            assert any(failure['nodeid'] == p or failure['nodeid'].startswith(p + '[')
                       for p in proposal['primary_nodes'])
            assert 'AssertionError' in failure['longrepr']
        if stage_name != 'mutant':
            assert gate['outcomes'] == {'passed': len(nodes)} and proof['pytest_exit'] == 0
        else:
            assert proof['pytest_exit'] == 1 and len(failures) == (3 if ident.endswith('05') else 1)
        native_stages.append({'stage': stage_name, 'pid': proof['pid'], 'cases': stage['cases'],
                              'proof': stage['proof'], 'target_sha256': expected_digest,
                              'origin_count': len(proof['module_origins'])})
    assert len({s['pid'] for s in native_stages}) == 3
    recovery = read(next(v['path'] for k, v in raw.items() if k.endswith('.recovery.json')))
    assert recovery['restored'] and recovery['whole_inventory_restored']
    all_nodes.update(nodes)
    actual_failures = read(original['stages']['mutant']['proof']['path'])['failures']
    total_failures += len(actual_failures)
    rows.append({'id': ident, 'status': 'CAUSAL_NAMED_ASSERTION_KILL_REVIEWED',
                 'path': target, 'kind': original['kind'], 'stages': native_stages,
                 'causal_failures': [{'nodeid': f['nodeid'], 'exception_type': f['exception_type'],
                                     'when': f['when'], 'last_trace_line': f['longrepr'].splitlines()[-1]}
                                    for f in actual_failures],
                 'manual_cause': original['causal_review'], 'full_private_restore_files': 1261})

assert total_failures == 7 and len(all_nodes) == 8
# Read actual first/repair/recheck official reports without inventing old passing node IDs.
historical = report(impact['historical_first_native']['report'])
repair = report(impact['repair_delta']['report'])
exact_pair = report(impact['exact_pair_recheck']['report'])
assert historical['outcomes'] == {'failed': 7, 'passed': 321}
assert repair['outcomes'] == {'failed': 1, 'passed': 28}
assert exact_pair['outcomes'] == {'passed': 1} and not exact_pair['failures']
old_seven = {r['node'] for r in impact['original_seven']}
assert {r['id'] for r in historical['failures']} == old_seven
assert not old_seven & {r['id'] for r in repair['failures']}
assert old_seven <= set(impact['repair_delta']['nodes_by_saved_explicit_selection_and_literal_parameter_domains'])
assert repair['failures'][0]['id'] == impact['exact_pair_recheck']['node']
old_source = ROOT / '.cache/continuation-20261024/linux-archives/P5-E0-048CEF/source'
ast_proofs = []
for name in impact['AST_pinned_original_oracle_functions']:
    relative = 'tests/architecture/test_import_contracts.py'
    old_ast = func(old_source / relative, name)
    assert old_ast == func(SOURCE / relative, name)
    ast_proofs.append({'path': relative, 'function': name,
                       'ast_sha256': hashlib.sha256(old_ast.encode()).hexdigest(), 'unchanged': True})
union = final['restored_primary_union']
union_report = report(union['report'])
union_result = read(pin(union['result']))
assert union_report['outcomes'] == {'passed': 8} and not union_report['failures']
assert union_result['exit'] == 0 and union_result['source_unchanged']
# Independent post-audit archive source rehash, not a fresh runtime claim.
assert all(sha(SOURCE / path) == digest for path, digest in files.items())
receipt = {
    'status': 'CLOSED', 'issues': [], 'scope': 'Independent saved native E0 exact-five mutation/raw review only',
    'source_head': manifest['head'], 'source_files': 1261, 'manifest_sha256': sha(ARCHIVE / 'manifest.json'),
    'archive_sha256': manifest['archive_sha256'], 'bundle_sha256': sha(BASE / 'bundle/bundle.json'),
    'author_inputs_pinned': {name: sha(BASE / name) for name in
                             ('final-verification.json', 'author-runtime-review.json', 'functional-impact.json')},
    'rows': rows, 'totals': {'faults': 5, 'baseline_cases': 8, 'mutant_cases': 8,
                            'actual_call_assertion_failures': 7, 'restored_cases': 8,
                            'distinct_primary_nodes': 8, 'final_official_restored_union_passes': 8},
    'M05_precision': 'Three BaseException spellings fail; the independent bare except parameter remains PASS under this mutant.',
    'metadata_and_source_text': 'M02 is byte-pinned source-text scanning; M03/M04 are byte-pinned TOML with actual native fixture/linter assertions. No claim these targets were imported as Python modules.',
    'original_functional_failures': {'original_seven_now_PASS': sorted(old_seven),
                                      'assertion_AST_proofs': ast_proofs,
                                      'historical_321': 'Retained aggregate native result with existing source/AST qualification; no invented per-pass IDs, no fresh321 replay, no additive unique case total.',
                                      'repair_29': '28PASS/1 actual new exact-set failure retained; exact one repaired/rechecked PASS.',
                                      'exact_pair_repair': impact['exact_pair_recheck']},
    'harness': {'unchanged_bundle_files': bundle['harness_sha256'],
                'qualification_reused': 'Existing independently qualified strict H4 scratch-parent driver; no new execution or policy widening.'},
    'all_15_children': 'Native Linux3.14.8/x86_64, 3 distinct fresh child PIDs per row, identical gate500 settings/collection, zero setup/import/collection/XML errors or skips.',
    'restoration': 'Every native row full private1261 restored, backups match originals; native host source-after inventory equals manifest; independent full archive rehash before/after this audit exact.',
    'checked_evidence_files': checked,
    'new_executions': 0, 'new_H4_own_credit': 0, 'formal_E0_acceptance': False,
    'formal_Phase5_acceptance': False,
    'remaining': ['Full authoritative E0 final gate and integrated main prerequisites remain separate acceptance requirements.'],
    'SI6A': 'Frozen8 untouched; no tests/source/Git/native execution by this audit.'
}
destination = OUT / 'review.json'
assert not destination.exists(), destination
destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'path': str(destination), 'sha256': sha(destination),
                  'raw_file_pins_checked': len(checked), 'rows': len(rows), 'issues': []}))
