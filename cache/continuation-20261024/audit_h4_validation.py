from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET

cache = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
run = cache / 'h4-execution/runs/VALIDATION-0431127'
bundle = cache / 'h4-execution/bundles/VALIDATION-0431127'
manifest = json.loads((bundle / 'source-manifest.json').read_bytes())
outer = json.loads((run / 'host-result.json').read_bytes())
result = json.loads((run / 'results.json').read_bytes())
assert outer['source_unchanged'] and not outer['timed_out'] and outer['exit'] == 0
assert result == outer['inner']
assert result['source_head'] == manifest['head'] == '0431127aa1b6b7889d03898bb63f9b39ac77c50a'
assert result['purpose'] == 'harness-validation' and result['H4_credit'] == 0
assert result['private_fully_restored'] and result['source_unchanged'] and result['completed_selected_rows']
assert result['summary'] == {'KILLED_CANDIDATE': 1, 'SURVIVED': 1, 'INFRA': 1}
assert len(result['baselines']) == 1
baseline = next(iter(result['baselines'].values()))
assert baseline['status'] == 'BASELINE_PASS' and baseline['gate']['outcomes'] == {'passed': 6}
assert baseline['proof']['finished'] and not baseline['proof']['integrity_errors']
assert not baseline['proof']['failures'] and baseline['junit'] == {'missing': False, 'cases': 6, 'failures': 0, 'errors': 0, 'skipped': 0}
expected = {'HARNESS-VALIDATION-ASSERTION': 'KILLED_CANDIDATE',
            'HARNESS-VALIDATION-SURVIVOR': 'SURVIVED', 'HARNESS-VALIDATION-IMPORTERROR': 'INFRA'}
pids = [baseline['proof']['pid']]
trial_records = []
pins = {}
for row in result['results']:
    assert row['status'] == expected[row['id']]
    assert row['byte_exact_restored'] and row['whole_private_inventory_restored']
    proof_path = run / row['import_proof']
    proof = json.loads(proof_path.read_bytes())
    assert proof == row['proof']
    pids.append(proof['pid'])
    recovery = json.loads((run / (Path(row['log']).stem + '.recovery.json')).read_bytes())
    assert recovery['restored'] and recovery['whole_inventory_restored']
    assert recovery['original_sha256'] == manifest['files'][row['path']]
    assert recovery['mutant_sha256'] == row['mutant_sha256']
    if row['status'] != 'INFRA':
        assert proof['finished'] and proof['configured'] and not proof['integrity_errors']
        assert proof['profile'] == baseline['proof']['profile']
        assert proof['collected_nodeids'] == baseline['proof']['collected_nodeids']
        assert proof['effective_test_settings'] == baseline['proof']['effective_test_settings']
        assert proof['target_before']['sha256'] == proof['target_after']['sha256'] == row['mutant_sha256']
        for name, origin in proof['module_origins'].items():
            if 'path' not in origin:
                assert all(path.startswith('/work/') for path in origin['namespace_paths'])
                continue
            assert origin['path'].startswith('/work/')
            relative = origin['path'][6:]
            expected_pin = row['mutant_sha256'] if relative == row['path'] else manifest['files'][relative]
            assert origin['sha256'] == expected_pin, name
    if row['status'] == 'KILLED_CANDIDATE':
        assert row['exit'] == 1 and row['gate']['outcomes'] == {'failed': 4, 'passed': 2}
        assert len(proof['failures']) == 4
        assert all(failure['when'] == 'call' and failure['actual_assertion'] and failure['exception_type'] == 'AssertionError' for failure in proof['failures'])
        assert all('test_quote_age_boundaries_and_worse_last_price[' in failure['nodeid'] for failure in proof['failures'])
    elif row['status'] == 'SURVIVED':
        assert row['exit'] == 0 and row['gate']['outcomes'] == {'passed': 6} and proof['failures'] == []
    else:
        assert any('Target import failed:' in error and 'H4 harness intentional zero-credit import error' in error for error in proof['integrity_errors'])
        assert not proof['configured']
        assert 'H4 harness intentional zero-credit import error' in (run / row['log']).read_text(encoding='utf-8')
    trial_records.append({'id': row['id'], 'status': row['status'], 'exit': row['exit'],
                          'pid': proof['pid'], 'origins': len(proof.get('module_origins', {})),
                          'byte_exact_restored': True, 'whole_inventory_restored': True})
assert len(pids) == len(set(pids)) == 4
for path in run.iterdir():
    if path.is_file():
        pins[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
receipt = {'status': 'CLOSED_ROOT_BOUNDED_RUNTIME_VALIDATION', 'source_head': manifest['head'],
           'baseline_cases': 6, 'fresh_pytest_pids': pids, 'trials': trial_records,
           'summary': result['summary'], 'host_exit_expected': 3,
           'H4_credit': 0, 'phase_acceptance': False, 'artifact_sha256': pins,
           'acceptance': 'Root reviewed actual assertion trace, literal equivalent survivor, real import failure, native origins/profile and full exact restore. Independent peer review pending before campaigns.'}
out = cache / 'h4-execution/validation/root-runtime-review.json'
assert not out.exists()
out.write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: value for key, value in receipt.items() if key != 'artifact_sha256'}), flush=True)
