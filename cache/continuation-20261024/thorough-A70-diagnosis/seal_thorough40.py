"""Seal completed native37 plus the already-qualified R14 three; execute no tests."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
PREP = ROOT / 'thorough-A70-diagnosis'
ARCHIVE = ROOT / 'linux-archives/P4-CLOSE-97E'
OUT = ARCHIVE / 'P4-THOROUGH37'
HEAD = '97e636807182ccfc19058232b848c98509e4faf6'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


plan_path = PREP / 'shard-plan.json'
plan = read(plan_path)
manifest_path = ARCHIVE / 'manifest.json'
manifest = read(manifest_path)
result_path = OUT / 'result.json'
result = read(result_path)
assert manifest['head'] == result['head'] == HEAD
assert result['status'] == 'THOROUGH37_GREEN'
assert result['source_unchanged'] is True and result['source_files'] == 1279
assert result['workers'] == 1 and result['automatic_retries'] == 0
assert result['plan_sha256'] == sha(plan_path)
assert len(manifest['files']) == 1279
assert all(sha(ARCHIVE / 'source' / path) == pin for path, pin in manifest['files'].items())
assert len(result['completed']) == len(plan['nodes']) == len(set(plan['nodes'])) == 37
records = []
for index, (row, node) in enumerate(zip(result['completed'], plan['nodes'], strict=True), 1):
    assert row['index'] == index and row['node'] == node
    assert row['head'] == HEAD and row['exit'] == 0 and row['source_unchanged'] is True
    assert row['status'] == 'NATIVE_PROPERTY_10000_GREEN' and row['automatic_retries'] == 0
    summary_path = Path(row['native_summary'])
    assert sha(summary_path) == row['native_summary_sha256']
    summary = read(summary_path)
    assert summary['verdict'] == 'GREEN'
    assert summary['python'] == '3.14.8' and summary['machine'] == 'x86_64'
    assert summary['steps']['snapshot']['files'] == 1279 and summary['steps']['snapshot']['skipped'] == 0
    report = summary['steps']['pytest-B']['report']
    assert report == {'exit_status': 0, 'outcomes': {'passed': 1}, 'deselected': 0, 'failures': [], 'skips': {}}
    native_log = summary_path.parent / 'pytest-B.log'
    raw = native_log.read_text(encoding='utf-8')
    matches = re.findall(r'during generate phase.*?(\d+) passing, (\d+) failing, and (\d+) invalid test cases', raw, flags=re.S)
    assert len(matches) == 1
    counts = [int(value) for value in matches[0]]
    assert counts[:2] == [10000, 0]
    assert counts == row['statistics']['generate']
    assert 'Stopped because settings.max_examples=10000' in raw
    job = OUT / f'P{index:02}'
    assert sha(job / 'run.log') == row['log_sha256']
    records.append({
        'node': node, 'kind': 'ACTUAL_NATIVE_CURRENT_SOURCE', 'head': HEAD,
        'passing_examples': counts[0], 'failing_examples': counts[1], 'invalid_examples_not_counted_as_passes': counts[2],
        'max_examples_10000_stop': True, 'pytest_passed': 1, 'zero_failures_skips_errors_deselections': True,
        'job_result': str(job / 'result.json'), 'job_result_sha256': sha(job / 'result.json'),
        'job_selection_sha256': sha(job / 'selection.json'),
        'job_process_sha256': sha(job / 'process.json'),
        'job_raw_log_sha256': row['log_sha256'],
        'native_summary': str(summary_path), 'native_summary_sha256': sha(summary_path),
        'native_raw_log': str(native_log), 'native_raw_log_sha256': sha(native_log),
        'all_1279_source_pins_unchanged': True, 'automatic_retries': 0,
    })
diagnosis_path = PREP / 'diagnosis.json'
diagnosis = read(diagnosis_path)
qualified = next(value for value in diagnosis.values() if isinstance(value, dict)
                 and value.get('raw_sha256') == 'edd504ab0776840b6a7c86ff1ef65a5a3e75a95c05aa21837800873104aca4d5')
old_raw_path = Path(qualified['raw'])
old_result_path = Path(qualified['result'])
assert sha(old_raw_path) == qualified['raw_sha256']
assert sha(old_result_path) == qualified['result_sha256']
old_result = read(old_result_path)
assert old_result['exit'] == 0 and old_result['source_unchanged'] is True
assert old_result['counts_proven_10000_each'] is True
assert set(old_result['nodes']) == set(plan['excluded_terminal_R14_three'])
assert set(old_result['nodes']).isdisjoint(plan['nodes'])
old_raw = old_raw_path.read_text(encoding='utf-8')
assert re.findall(r'during generate phase.*?(\d+) passing, (\d+) failing, and (\d+) invalid test cases', old_raw, flags=re.S) == [('10000', '0', '0')] * 3
assert old_raw.count('Stopped because settings.max_examples=10000') == 3
for path, pin in qualified['shared_fixture_files_exact'].items():
    assert sha(ARCHIVE / 'source' / path) == pin
for node, proof in plan['excluded_terminal_R14_three'].items():
    assert proof['actual'] == [10000, 0, 0]
    assert proof['function_ast_exact_R14_A70_current'] is True
    stats = old_result['statistics'][node]
    assert stats['counts'] == [[10000, 0, 0]] and stats['max_examples_stop'] is True
    records.append({
        'node': node, 'kind': 'QUALIFIED_EXISTING_NATIVE_R14_NOT_REEXECUTED', 'head': old_result['head'],
        'passing_examples': 10000, 'failing_examples': 0, 'invalid_examples_not_counted_as_passes': 0,
        'max_examples_10000_stop': True, 'current_source_binding': proof,
        'qualification_scope': qualified['scope'], 'fixture_pins': qualified['shared_fixture_files_exact'],
        'actual_raw_log': str(old_raw_path), 'actual_raw_log_sha256': sha(old_raw_path),
        'actual_result': str(old_result_path), 'actual_result_sha256': sha(old_result_path),
        'qualification_receipt_sha256': sha(diagnosis_path), 'fresh_current_source_execution_claimed': False,
    })
assert len(records) == len({row['node'] for row in records}) == diagnosis['total_property_functions'] == 40
receipt = {
    'status': 'THOROUGH40_EVIDENCE_COMPLETE_SOURCE_BOUND', 'current_head': HEAD,
    'actual_new_native_properties': 37, 'qualified_existing_native_properties': 3,
    'distinct_properties': 40, 'actual_passing_examples_per_property': 10000,
    'passing_examples_across_distinct_properties': 400000,
    'new_current_source_passing_examples': 370000,
    'qualified_old_source_examples_not_reexecuted': 30000,
    'full_current_source_fresh40_run_claimed': False,
    'automatic_retries': 0, 'workers': 1, 'per_process_property_count': 1,
    'original_gate_timeout_seconds_unchanged': 7200,
    'manifest': str(manifest_path), 'manifest_sha256': sha(manifest_path),
    'all_1279_source_pins_rehashed_at_seal': True,
    'orchestrator_result': str(result_path), 'orchestrator_result_sha256': sha(result_path),
    'plan_sha256': sha(plan_path), 'qualification_receipt_sha256': sha(diagnosis_path),
    'properties': records,
    'old_A70_timeout_dots_not_given_10000_credit': True,
    'audit_parser_refinement': 'Two seal-only attempts stopped before writing a receipt because the audit regex omitted the literal word and in native statistics. Final grammar was checked against the actual P01 raw. Product runs/raws unchanged and no test rerun.',
    'full_phase_acceptance': False,
    'limitation': 'Thorough property evidence only. Final whole-gate pair, integration/publication and phase report acceptance are separately owned by ROOT.',
}
target = PREP / 'thorough40-final-evidence.json'
assert not target.exists()
target.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'receipt': str(target), 'sha256': sha(target),
                  'orchestrator_result_sha256': receipt['orchestrator_result_sha256'],
                  'actual37': 37, 'qualified3': 3, 'distinct40': 40, 'each_passing': 10000}))
