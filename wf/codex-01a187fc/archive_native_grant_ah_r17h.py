"""Archive a terminal original receipt and its actual pytest output; no tests."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import re
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
C = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1'
C = Path('\\\\?\\' + str(C.resolve()))
label = sys.argv[1]
heads = {name: 'cdae8ce6922270d5574cba0fad74aa0abee2676d' for name in ['DIAG-NATIVE-GRANT-AH-R17H-A']}
assert label in heads
N = C / label
sha = lambda b: hashlib.sha256(b).hexdigest()
start = json.loads((N / 'START.json').read_bytes())
outer = json.loads((N / 'OUTER_RESULT.json').read_bytes())
assert outer['included_RAW_and_all_metadata_before_after_exact']
assert start['head'] == outer['head'] == heads[label]
assert start['tree'] == '72d4eccb6f620494efead9e8d653fcf81939762c'
assert start['pregate_result_sha256'] == '1185fb7ee0da7d23f5b20b640ce69bc3b6005c317e5ac83caf39cc7544b18b7e'
assert start['command'][-2:] == ['tests/architecture', 'tests/hardening']
assert start['pregate_tool_sha256'] == '8c6ff00bde9f8059eaf5806725433d9d02d1cf862634bf95fce0b58686f111bc'
assert start['pregate_tool_path'] == str(R / '_wf/codex-01a187fc/pregate_public_source_safe_r3_candidate_20261114.py')
assert start['pregate_tool_kind'] == 'PUBLIC_SOURCE_SAFE_REVISION_FROM3DA9'
assert start['original_pregate_tool_sha256'] == '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
assert start['selector_packet_sha256'] == 'e6e5e15157fea6ec2eec6d93f54080ab1b40ce1b5f89089bd0b2db51fd6425c4'
assert start['required_architecture_status'] == 'MANDATORY_ARCHITECTURE_AND_HARDENING_EXPLICIT_DIRECTORY_SCOPE'
before = json.loads((N / 'BEFORE.json').read_bytes())
after = json.loads((N / 'AFTER.json').read_bytes())
assert before == after and len(before['files']) == before['git_metadata_count'] == 2591
assert before['physical_included_count'] == 2590
assert sum(row['physical_status'] == 'RAW_MATCHES_GIT_BLOB' for row in before['files'].values()) == 2590
assert before['files']['deploy/router/bootstrap.toml']['physical_status'] == 'UNREAD_UNQUALIFIED_NO_HASH_CREDIT'
F = Path(start['worktree'])
D = F / '.cache/linux-gate' / label
runs = list(D.glob('run-*/summary.json'))
assert len(runs) == 1
run = runs[0].parent
receipt_bytes = (D / 'receipt.json').read_bytes()
assert receipt_bytes == (R / '.cache/integration/receipts' / (label + '.json')).read_bytes()
receipt = json.loads(receipt_bytes)
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
for key in ['head', 'tree', 'status_porcelain', 'tracked_files', 'tracked_index_sha256']:
    assert receipt['before'][key] == receipt['after'][key]
assert receipt['before']['tracked_files'] == 2591 and receipt['before']['head'] == start['head']
assert receipt['before']['status_porcelain'] == []
raw = (run / 'pytest-A.log').read_bytes()
log = raw.decode('utf-8')
summary = json.loads(runs[0].read_bytes())
step = summary['steps']['pytest-A']
report = step['report']
# Wrapper/gate exit and pytest exit are distinct original result domains.
assert receipt['exit'] == outer['exit']
assert step['exit'] == report['exit_status']
assert all(type(value) is int for value in (receipt['exit'], outer['exit'], step['exit'], report['exit_status']))
assert receipt['exit'] in (0, 1) and step['exit'] in (0, 1, 2, 3, 4, 5)
assert summary['verdict'] in ('GREEN', 'RED')
assert (receipt['exit'] == 0) == (summary['verdict'] == 'GREEN')
assert receipt['exit'] != 0 or step['exit'] == 0
collection_only = (
    step['exit'] != 0 and type(report['outcomes']) is dict
    and set(report['outcomes']) == {'collect'}
    and type(report['outcomes']['collect']) is int and report['outcomes']['collect'] > 0
    and type(report['failures']) is list and bool(report['failures'])
    and all(type(failure) is dict and failure.get('kind') == 'collect' for failure in report['failures'])
)
exit_domains = {
    'outer_wrapper_exit': outer['exit'], 'original_receipt_exit': receipt['exit'],
    'original_pytest_step_exit': step['exit'], 'original_pytest_report_exit_status': report['exit_status'],
    'same_domain_equalities_checked': True, 'cross_domain_equality_required': False,
}
execution_classification = {
    'status': ('COLLECTION_IMPORT_ERROR_BEFORE_ANY_TEST_EXECUTED' if collection_only
               else 'TERMINAL_ORIGINAL_TEST_OR_GATE_REPORT'),
    'actual_test_execution_count': 0 if collection_only else None,
    'actual_outcomes': report['outcomes'], 'reported_deselected': report.get('deselected'),
    'reported_collected_count': report.get('collected'),
    'collection_count_status': 'PUBLISHED_REPORT_DOES_NOT_EXPOSE_COLLECTED_COUNT' if 'collected' not in report else 'ORIGINAL_REPORT_FIELD',
    'selected_directories': ['tests/architecture', 'tests/hardening'], 'planned_selected_cases': None,
    'planned_uncollected_cases': None,
    'planned_count_source': 'UNCONDITIONAL_TWO_MANDATORY_DIRECTORIES_NO_PLANNED_TESTCOUNT_INFERENCE',
    'selector_packet_sha256': start['selector_packet_sha256'],
    'actual_collection_error_ids': [failure['id'] for failure in report['failures']] if collection_only else [],
    'phase_limit': ('No test body or custody/first-calculation assertion ran.' if collection_only
                    else 'Only original report and observations establish the reached phase; planned count grants no execution credit.'),
}
assert summary['steps']['snapshot']['files'] == 2591
assert summary['steps']['snapshot']['skipped'] == 1
# Validate producer-owned labels from this exact frozen source, then use .label.
tree = ast.parse((F / 'scripts/linux_gate.py').read_text(encoding='utf-8'))
key = next(n.value.value for n in tree.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == 'LABEL_KEY')
assert key == 'trader.linux-gate'
fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_labels')
assert ast.unparse(fn.body[-1].value) == "((LABEL_KEY, '1'), (f'{LABEL_KEY}.label', label), (f'{LABEL_KEY}.step', step))"
command = ['docker', 'ps', '-a', '--filter', 'label=' + key + '.label=' + label, '--format', '{{.ID}}']
done = subprocess.run(command, cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True, capture_output=True, text=True, encoding='utf-8')
assert not done.stdout.strip()
pins = {}
for name, data in [('receipt.json', receipt_bytes), ('summary.json', runs[0].read_bytes()), ('pytest-A.log', raw)]:
    dest = N / ('ARCHIVED_' + name)
    assert not dest.exists()
    dest.write_bytes(data)
    pins[name] = {'sha256': sha(data), 'bytes': len(data)}
def gate_input_complete(row):
    if type(row) is not dict:
        return False
    evidence = row.get('evidence')
    return (
        row.get('complete') is True
        and all(type(row.get(name)) is str and len(row[name]) <= 96 for name in ('kind', 'state', 'status'))
        and type(row.get('reasons')) is list and len(row['reasons']) <= 16
        and all(type(reason) is str and len(reason) <= 96 for reason in row['reasons'])
        and type(evidence) is list and len(evidence) <= 16
        and all(type(pair) is list and len(pair) == 2
                and type(pair[0]) is str and len(pair[0]) <= 64
                and type(pair[1]) is int and -(1 << 63) <= pair[1] < 1 << 63
                for pair in evidence)
    )


def gate_payload_complete(payload):
    if type(payload) is not dict or payload.get('data_unknown') is not False:
        return False
    symbol, whole = payload.get('symbol'), payload.get('global')
    if type(symbol) is not dict or symbol.get('complete') is not True:
        return False
    if not (
        type(symbol.get('inputs')) is list and len(symbol['inputs']) <= 6
        and all(gate_input_complete(row) for row in symbol['inputs'])
        and type(payload.get('top_receipt_advanced')) is bool
        and type(payload.get('same_published_symbol')) is bool
        and type(payload.get('same_published_pass')) is bool
    ):
        return False
    if whole is None:
        return 'global' in payload
    if not (
        type(whole) is dict and whole.get('complete') is True
        and type(whole.get('inputs')) is list and len(whole['inputs']) == 6
        and all(gate_input_complete(row) for row in whole['inputs'])
        and type(whole.get('connections')) is list and len(whole['connections']) <= 8
    ):
        return False
    return all(
        type(row) is list and len(row) == 2 and type(row[0]) is str and len(row[0]) <= 96
        and gate_input_complete(row[1])
        for row in whole['connections']
    )


def original_gate_assertion_data(log, report):
    prefix = 'AssertionError: no fresh actual manual top and open gate: '
    expected = any(
        'no fresh actual manual top and open gate' in line
        for failure in report['failures'] for line in failure['lines']
    )
    payloads, errors = [], []
    for number, line in enumerate(log.splitlines(), 1):
        if line.startswith('E') and prefix in line:
            try:
                payloads.append(json.loads(line.split(prefix, 1)[1]))
            except json.JSONDecodeError as error:
                errors.append({'log_line': number, 'column': error.colno, 'position': error.pos})
    complete = not errors and len(payloads) == 1 and gate_payload_complete(payloads[0])
    return {
        'expected_wait_failure': expected, 'rows': payloads, 'parse_errors': errors,
        'present_and_complete': complete,
        'actual_unknown': (expected and not payloads) or any(type(row) is not dict or row.get('data_unknown') is not False for row in payloads),
        'scope': 'ORIGINAL_ASSERTION_STRING_JSON_DATA_NOT_AUTHORITY',
    }


gate_data = original_gate_assertion_data(log, report)
markers = {}
for line in log.splitlines():
    for marker in ['ORIGINAL_EVALUATE_FAULT', 'ORIGINAL_DECISION_STEP', 'ORIGINAL_PREPARATION_TIMELINE', 'ORIGINAL_RETURN_CAUSE']:
        if line.startswith(marker + ' '):
            markers.setdefault(marker, []).append(json.loads(line[len(marker) + 1:]))
if gate_data['rows']:
    markers['ORIGINAL_MANUAL_TOP_GATE_FAILURE'] = gate_data['rows']
result = {
    'at': datetime.now(timezone.utc).isoformat(), 'source_head': start['head'],
    'status': 'ACTUAL_TERMINAL_PYTEST_REPORT_AND_SOURCE_IDENTITY_HELD',
    'label': label, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING',
    'pregate_tool_sha256': start['pregate_tool_sha256'], 'pregate_tool_path': start['pregate_tool_path'],
    'pregate_tool_kind': start['pregate_tool_kind'], 'original_pregate_tool_sha256': start['original_pregate_tool_sha256'],
    'selector_packet_sha256': start['selector_packet_sha256'], 'required_architecture_status': start['required_architecture_status'],
    'outcomes': report['outcomes'], 'seconds': step['seconds'], 'pins': pins,
    'exit_domains': exit_domains, 'execution_classification': execution_classification,
    'source2591meta2590RAWexact': True, 'correct_producer_label_absent': True,
    'cleanup_probe': {'command': command, 'stdout': done.stdout, 'exit': done.returncode,
        'frozen_labels_function_AST_sha256': sha(ast.dump(fn, include_attributes=False).encode('utf-8'))},
    'actual_observations': markers, 'original_failures': report['failures'],
    'gate_failure_assertion_data': gate_data,
    'cause_limit': 'Only emitted original observations establish cause at their actual reached phase. No timeout/freshness relaxation, approval default, unexecuted oracle or whole-gate credit.',
    'phase5': 'OPEN',
}
dest = N / 'ROOT_ACTUAL_RESULT.json'
assert not dest.exists()
dest.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(dest), 'sha256': sha(dest.read_bytes()), 'outcomes': report['outcomes'], 'seconds': step['seconds'], 'observations': markers}, ensure_ascii=False))

# Raw log/summary/receipt and actual unknown facts are already preserved above.
if gate_data['expected_wait_failure']:
    assert gate_data['present_and_complete'], 'original bounded gate assertion JSON missing/incomplete; actual evidence preserved'
