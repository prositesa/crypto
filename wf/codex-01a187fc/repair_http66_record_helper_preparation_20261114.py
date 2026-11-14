"""Preserve the counted workflow refusal and use the measured three count literals."""
from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/final-doccarrier-run-control-v1'
oldpath = R / '_wf/codex-01a187fc/prepare_http_normal66_record_helper_20261114.py'
newpath = R / '_wf/codex-01a187fc/prepare_http_normal66_record_helper_v2_20261114.py'
raw = oldpath.read_bytes()
old = b"(b'2539', b'2542', 2),"
new = b"(b'2539', b'2542', 3),"
assert raw.count(old) == 1 and not newpath.exists()
candidate = raw.replace(old, new)
assert candidate.replace(new, old) == raw
ast.parse(candidate.decode())
backup = E / 'ORIGINAL_HELPER_PREPARATION_REFUSED.py'
assert not backup.exists()
backup.write_bytes(raw)
newpath.write_bytes(candidate)
sha = lambda b: hashlib.sha256(b).hexdigest()
result = E / 'HELPER_PREPARATION_SAFE_REFUSAL.json'
assert not result.exists()
result.write_bytes((json.dumps({'status': 'PRE_WRITE_WORKFLOW_ONLY_REFUSAL_PRESERVED_NO_PRODUCT_RESULT',
    'original_failure': 'Expected2 count2539 occurrences; actual checked original helper contains3 (inventory assertion, result metadata, printed metadata).',
    'no_target_helper_or_tracked_write_before_refusal': True,
    'original_preparation_sha256': sha(raw), 'corrected_preparation_sha256': sha(candidate), 'sole_changed_expected_occurrence': [2, 3],
    'entire_inverse_exact': True, 'canonical_gate_tools_changed': False}, indent=2) + '\n').encode())
print(json.dumps({'corrected_preparation': str(newpath), 'sha256': sha(candidate), 'refusal_record_sha256': sha(result.read_bytes())}))
