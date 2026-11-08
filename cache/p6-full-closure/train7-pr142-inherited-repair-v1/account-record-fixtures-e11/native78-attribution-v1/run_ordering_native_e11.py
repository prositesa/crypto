"""Prepared official bounded command; invoke only after Root's coordinated slot release."""

import hashlib
import json
import subprocess
from pathlib import Path

r = Path('C:/Users/NSDAA/CRYPTO')
w = r / '.claude/worktrees/p6-private-vault-migration-source'
q = r / '.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1'
head = 'c7dcde111b50107ad165f474618c384b33471b14'
label = 'ROOT142-ORDERING-c7dc'
scope_path = q / 'ORDERING_REMEDY_NATIVE_SCOPE_PROPOSAL_E11.json'
assert hashlib.sha256(scope_path.read_bytes()).hexdigest() == '80691a573c678735e52dff42c90d336d5a29767396b9dc06e38b195fbd5e891f'
scope = json.loads(scope_path.read_text(encoding='utf-8'))
assert scope['head'] == head
assert subprocess.check_output(['git', '-C', str(w), 'rev-parse', 'HEAD'], encoding='utf-8').strip() == head
assert not subprocess.check_output(['git', '-C', str(w), 'status', '--porcelain'], encoding='utf-8').strip()
pg_path = q / 'PG_ORDERING_c7dc_RECEIPT.json'
pg = json.loads(pg_path.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert pg['before']['head'] == pg['after']['head'] == head
assert hashlib.sha256((r / '_wf/claude-85437152/pregate.py').read_bytes()).hexdigest() == pg['after']['tool_sha256']
for relative, digest in pg['after']['plans'].items():
    assert hashlib.sha256((r / relative).read_bytes()).hexdigest() == digest
for relative, row in scope['selector_manifest'].items():
    assert hashlib.sha256((w / relative).read_bytes()).hexdigest() == row['sha256']
subprocess.run(['C:/Python314/python.exe', '-I', '-X', 'utf8', str(q / 'prove_ordering_remedy_e11.py')], check=True)
assert not (r / '.cache/integration/receipts' / f'{label}.json').exists(), 'Never overwrite a previous receipt or replay this label.'
command = ['C:/Python314/python.exe', '-I', str(r / '_wf/claude-85437152/run_with_receipt.py'), str(w), label, 'pytest', '--leg', 'A', '--label', label, '--', '-x', *scope['selectors']]
(q / 'ORDERING_NATIVE_DISPATCH_E11.json').write_text(json.dumps({'status': 'DISPATCHED_ONLY_AFTER_ROOT_SLOT_RELEASE', 'head': head, 'label': label, 'command': command, 'literal_functions': 22, 'all_owner_affected_command': pg['printed_affected_command'], 'pg_receipt_sha256': hashlib.sha256(pg_path.read_bytes()).hexdigest(), 'scope_sha256': hashlib.sha256(scope_path.read_bytes()).hexdigest(), 'whole_acceptance': False}, indent=2) + '\n', encoding='utf-8')
raise SystemExit(subprocess.run(command, cwd=r).returncode)
