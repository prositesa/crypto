from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import types
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
W = ROOT / '.claude/worktrees/p6-private-vault-migration-source'
Q = ROOT / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1'
HEAD = '6a7b771bcb8ac91d0c642a925f8c6f17a7b59189'
LABEL = 'ROOT142-OBS-6a7b'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding='utf-8'))


def git(*args: str) -> str:
    return subprocess.check_output(['git', '-C', str(W), *args], encoding='utf-8').strip()


def code_objects(code: types.CodeType):
    yield code
    for item in code.co_consts:
        if isinstance(item, types.CodeType):
            yield from code_objects(item)


assert git('rev-parse', 'HEAD') == HEAD
assert not git('status', '--porcelain')
receipt_path = ROOT / '.cache/integration/receipts' / f'{LABEL}.json'
raw_path = W / '.cache/linux-gate' / LABEL / 'run-0001/pytest-A.log'
receipt = read_json(receipt_path)
assert isinstance(receipt, dict)
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['before']['head'] == receipt['after']['head'] == HEAD
assert receipt['exit'] == 1
raw = raw_path.read_text(encoding='utf-8')
prefix = 'ACCOUNT-SIGNOUT-PHASE-OBSERVATION '
lines = [line[len(prefix):] for line in raw.splitlines() if line.startswith(prefix)]
assert len(lines) == 1
observed = json.loads(lines[0])
assert observed['overflow_unknown'] is False
assert observed['phase_accepted'] is False
assert observed['diagnostic_only'] is True
assert '1 failed in 6.97s' in raw
source_map_path = Q / 'DIAGNOSTIC_FIXED_CODE_SOURCE_MAP_E11.json'
source_map = read_json(source_map_path)
assert isinstance(source_map, dict)
assert set(source_map) == set(observed['fixed_code_map'])
qualified = {}
for label, row in source_map.items():
    path = W / row['path']
    assert sha(path) == row['file_sha256']
    source = path.read_text(encoding='utf-8')
    nodes = [n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.lineno == row['first_line']]
    assert len(nodes) == 1
    node = nodes[0]
    assert hashlib.sha256(ast.dump(node, include_attributes=False).encode('utf-8')).hexdigest() == row['ast_sha256']
    compiled = list(code_objects(compile(source, row['path'], 'exec')))
    matches = [c for c in compiled if c.co_firstlineno == row['first_line'] and c.co_name == node.name]
    assert len(matches) == 1
    runtime = observed['fixed_code_map'][label]
    assert runtime['first_line'] == row['first_line']
    assert runtime['bytecode_sha256'] == hashlib.sha256(matches[0].co_code).hexdigest()
    qualified[label] = {**row, 'actual_native_bytecode_sha256': runtime['bytecode_sha256']}
events = observed['events']
exceptions = [event for event in events if event['event'] == 'exception']
expected = [
    {'event': 'exception', 'exception_class': 'RuntimeRefusedError', 'line': 67, 'phase': 'operation.need'},
    {'event': 'exception', 'exception_class': 'RuntimeRefusedError', 'line': 1191, 'phase': 'operation.prepare'},
    {'event': 'exception', 'exception_class': 'RuntimeRefusedError', 'line': 1065, 'phase': 'admin.action'},
    {'event': 'exception', 'exception_class': 'RuntimeRefusedError', 'line': 1204, 'phase': 'admin.handle'},
]
assert exceptions == expected
revoke = next(i for i, e in enumerate(events) if e['phase'] == 'runtime.revoke' and e['event'] == 'call')
prepare = next(i for i, e in enumerate(events) if e['phase'] == 'operation.prepare' and e['event'] == 'call')
assert revoke < prepare
between = events[revoke:prepare]
assert {'event': 'return', 'line': 2358, 'phase': 'runtime.set_state'} in between
assert not any(e['phase'] == 'operation.publish' for e in events)
containers = subprocess.check_output(['docker', 'ps', '--all', '--filter', f'label=trader.linux-gate.label={LABEL}', '--format', '{{.ID}} {{.Names}}'], encoding='utf-8').strip()
assert not containers
observation_path = Q / 'ACTUAL_OBSERVER_6A7B_NO_OVERFLOW_E11.json'
observation_path.write_text(json.dumps(observed, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
packet = {
    'status': 'TERMINAL_NATIVE_RED_ORIGINAL_FAILURE_PRESERVED_MEASURED_CAUSE',
    'utc': datetime.now(UTC).isoformat(),
    'label': LABEL,
    'source_head': HEAD,
    'identity': receipt['identity'],
    'native': {'machine': 'x86_64', 'python': '3.14.8', 'failed': 1, 'passed': 0, 'pytest_seconds': 6.97, 'own_label_containers': 0},
    'receipt': {'path': str(receipt_path), 'sha256': sha(receipt_path)},
    'raw': {'path': str(raw_path), 'sha256': sha(raw_path)},
    'observation': {'path': str(observation_path), 'sha256': sha(observation_path), 'events': len(events), 'cap': 512, 'overflow_unknown': False},
    'qualification': {'source_map_path': str(source_map_path), 'source_map_sha256': sha(source_map_path), 'all13_source_file_ast_and_actual_native_bytecode_maps_exact': True, 'fixed_codes': qualified},
    'actual_exception_events': exceptions,
    'measured_cause': {
        'classification': 'REAL_PRODUCT_ORDERING_CONFLICT_WITH_PENDING_STATUS',
        'human_append': 'brain_admin.py:1056 appends genuine HUMAN admin_entry.',
        'revoke': 'brain_admin.py:1064 calls actual revoke_account_controls; trace observes finish_signin and set_state return2358 before prepare.',
        'journal_mutation': 'runtime.py:2345-2357 appends actual ProviderStateRecord; return2358 excludes same-state early return2344.',
        'failing_predicate': 'brain_account_operation.py:1191 requires entries[-1] == the original HUMAN admin_entry; actual _need67 RuntimeRefusedError reaches prepare1191.',
        'public_refusal': 'brain_admin.py:1204/1208 catches actual RuntimeRefusedError; unchanged original test receives PENDING_OR_BROKEN instead of AdminActionStateV2.',
        'not_reached': ['operation.publish', 'new operation INTENT at prepare1260', 'physical signout/removal completion'],
        'observer_limits': 'No locals, exception instances/messages, payload bytes or journal row contents observed. Journal mutation identity is exact immutable source plus native phase/return/predicate trace, not a donated row.',
    },
    'preserved_history': ['ROOT142-FIXTURE5-3b4b: actual4PASS reused; original signout failure retained; observer512 overflow UNKNOWN.', 'original native78 73PASS/5FAIL and136385PASS reused; no replay.'],
    'next_step': 'Root review measured cause and release exact smallest product ordering remedy + genuine pending-status positive/negative controls before any source edit. Do not relax exact HUMAN lineage/tip validation, invent terminal completion or convert RED into acceptance.',
    'acceptance': {'diagnostic_only': True, 'source_remedy': 'NOT_AUTHORED', 'phase5': 'OPEN', 'phase6': 'OPEN'},
}
out = Q / 'TERMINAL_OBSERVER_6A7B_MEASURED_CAUSE_E11.json'
out.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'packet': str(out), 'sha256': sha(out), 'raw_sha256': sha(raw_path), 'receipt_sha256': sha(receipt_path), 'events': len(events), 'overflow': False, 'own_cid': 0}, indent=2))
