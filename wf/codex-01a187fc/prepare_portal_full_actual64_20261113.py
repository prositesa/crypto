from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'portal-runtime-next-v1/formal64-preparation-v1'
assert not E.exists()
source = R / '_wf/codex-01a187fc/run_startup_full_actual54_20261113.py'
raw = source.read_bytes()
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert sha(raw) == '3838264024967dda116f0e226f15f1b69f2e4249f3f6ecc47bf1b80df29c82a1'
old = b"assert mode == 'pytest' and selectors == pg['actual_affected_paths'] and len(selectors) == 54"
new = old.replace(b'== 54', b'== 64')
assert raw.count(old) == 1
candidate = raw.replace(old, new, 1)
assert candidate.replace(new, old, 1) == raw
target = R / '_wf/codex-01a187fc/run_portal_full_actual64_20261113.py'
assert not target.exists()
compile(ast.parse(candidate.decode('utf-8')), str(target), 'exec')
pgp = B / 'portal-runtime-next-v1/cap1-pregate-v1/RESULT.json'
pg = json.loads(pgp.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert len(pg['actual_affected_paths']) == 64
assert len(set(pg['actual_affected_paths'])) == 64
cap = B / 'portal-runtime-next-v1/cap1-actual-v1/DIAG-P6-PORTAL-CAP1-A/ROOT_ACTUAL_RESULT.json'
assert sha(cap.read_bytes()) == 'a0ba5e1b0d59941183e3c678e0d88fb4c8a2f717f417f66983ec44927c18d9fe'
assert json.loads(cap.read_bytes())['outcomes'] == {'passed': 1}
target.write_bytes(candidate)
E.mkdir()
(E / 'SELECTORS.json').write_text(json.dumps(pg['actual_affected_paths'], indent=2) + '\n', encoding='utf-8', newline='\n')
(E / 'PREPARATION.json').write_text(json.dumps({'source_Root_adapter': sha(raw), 'new_Root_adapter': sha(candidate), 'sole_change': 'actual observed complete64 vs previous54 equality guard', 'whole_byte_inverse_exact': True, 'canonical3da_and845_unchanged': True, 'no_diagnostic_base_delta_scope_override': True, 'head': pg['head'], 'tree': pg['tree'], 'count': pg['git_metadata_count'], 'actual_affected_count': 64, 'full_exact_PG_selector_array': True, 'cap1_actual_PASS': sha(cap.read_bytes()), 'release': 'PREPARATION_ONLY_DO_NOT_DISPATCH_BEFORE_CURRENT54_TERMINAL_AND_SHARED_INPUT_FAILURE_DISPOSITION', 'not_phase_acceptance': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('PORTAL_FULL64_PREPARED_NOT_DISPATCHED', sha(candidate), sha((E / 'PREPARATION.json').read_bytes()))
