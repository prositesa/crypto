"""Preserve source-bound passing scopes without inventing absent positive node-ID data."""
from pathlib import Path
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'root-remaining235-v1'
N = E / 'DIAG-P6-STARTUP-REMAINING235-A'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
actualpath = N / 'ROOT_ACTUAL_RESULT.json'
assert sha(actualpath.read_bytes()) == '9f1f8f2db4d3e99d317829d35dda5d7306b2ec13cc08ca7167a569a3056be2a5'
actual = json.loads(actualpath.read_bytes())
assert actual['outcomes'] == {'failed': 3, 'passed': 232} and actual['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert actual['skips'] == {} and actual['deselected'] == 0
summarypath = N / 'actual-results/summary.json'
assert sha(summarypath.read_bytes()) == actual['actual_artifacts']['summary.json']['sha256']
summary = json.loads(summarypath.read_bytes())
report = summary['steps']['pytest-A']['report']
assert report['outcomes'] == actual['outcomes'] and not {'passed_ids', 'nodeids'} & report.keys()
before = json.loads((N / 'BEFORE.json').read_bytes())
after = json.loads((N / 'AFTER.json').read_bytes())
assert before == after and before['head'] == actual['head']
all_rows = json.loads((E / 'ALL_NEW250_AST.json').read_bytes())
selected = json.loads((E / 'SELECTORS.json').read_bytes())
selected_set = set(selected)
rows = [row for row in all_rows if row['selector'] in selected_set]
assert len(rows) == len(selected_set) == 65 and sum(row['literal_cases'] for row in rows) == 235
failed_ids = [row['id'] for row in actual['failures']]
failed_functions = {nodeid.split('[', 1)[0] for nodeid in failed_ids}
failed_rows = [row for row in rows if row['selector'] in failed_functions]
assert len(failed_functions) == len(failed_rows) == 2
assert sum(row['literal_cases'] for row in failed_rows) == len(failed_ids) == 3
for row in failed_rows:
    assert sum(nodeid.split('[', 1)[0] == row['selector'] for nodeid in failed_ids) == row['literal_cases']
passing_rows = [row for row in rows if row['selector'] not in failed_functions]
assert len(passing_rows) == 63 and sum(row['literal_cases'] for row in passing_rows) == 232
start = json.loads((N / 'START.json').read_bytes())
frozen = Path(start['worktree'])
assert frozen.is_relative_to(R / '.claude/worktrees')
for row in rows:
    name = row['selector'].split('::')[0]
    assert name != 'deploy/router/bootstrap.toml'
    assert sha((frozen / name).read_bytes()) == before['files'][name]['sha256'] == row['source_sha256']
result = {'head': actual['head'], 'tree': actual['tree'], 'actual_result_sha256': sha(actualpath.read_bytes()),
          'raw_sha256': actual['actual_artifacts']['pytest-A.log']['sha256'],
          'actual_report_keys': sorted(report), 'actual_outcomes': actual['outcomes'],
          'actual_failed_nodeids': failed_ids, 'individual_actual_positive_nodeids_available': False,
          'individual_actual_positive_nodeids': None,
          'source_bound_passing_function_count': len(passing_rows), 'source_bound_passing_case_count': sum(row['literal_cases'] for row in passing_rows),
          'source_bound_passing_scopes': passing_rows,
          'derivation': 'The complete observed run has 235 executed cases, no collection/setup errors/skips/deselection, and exactly3 failed nodeIDs covering every literal case of2 selected functions. The other63 whole selected functions account for all232 passes. Their frozen AST/cardinality/source hashes are preserved; this is source-bound scope membership, not a fabricated original positive nodeID log.',
          'original_recorder_source_sha256': before['files']['scripts/linux_gate.py']['sha256'],
          'no_additional_test_collection_runtime_Docker_or_source_effect': True,
          'scope': 'EXISTING_ACTUAL_RESULT_AND_FROZEN_SOURCE_MEMBERSHIP_ONLY_NO_NEW_TEST_RESULT_OR_PHASE_ACCEPTANCE'}
path = E / 'PASSING232_SCOPE_MEMBERSHIP.json'
assert not path.exists()
path.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'membership_sha256': sha(path.read_bytes()), 'passing_functions': len(passing_rows), 'passing_cases': sum(row['literal_cases'] for row in passing_rows), 'actual_positive_nodeids_available': False, 'failed_nodeids': failed_ids}))
