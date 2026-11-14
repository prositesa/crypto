"""Prepare the identical read-only observer for the separately owned B label."""
from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
source = R / '_wf/codex-01a187fc/observe_portal_normal64_live_20261113.py'
target = R / '_wf/codex-01a187fc/observe_portal_normal64_legB_live_20261113.py'
proofpath = R / '_wf/codex-01a187fc/portal_normal64_B_observer_derivation_20261113.json'
raw = source.read_bytes()
replacements = [
    (b"portal-runtime-next-v1/portal-normal64-v1'", b"portal-runtime-next-v1/portal-normal64-v1/leg-b-v1'"),
    (b"LABEL = 'PRE-P6-PORTAL-CORE64-A'", b"LABEL = 'PRE-P6-PORTAL-CORE64-B'"),
]
candidate = raw
for old, new in replacements:
    assert candidate.count(old) == 1
    candidate = candidate.replace(old, new, 1)
compile(ast.parse(candidate.decode('utf-8')), str(target), 'exec')
inverse = candidate
for old, new in reversed(replacements):
    assert inverse.count(new) == 1
    inverse = inverse.replace(new, old, 1)
assert inverse == raw and source.read_bytes() == raw
assert not target.exists() and not proofpath.exists()
target.write_bytes(candidate)
sha = lambda data: hashlib.sha256(data).hexdigest()
proof = {'original_observer_sha256': sha(raw), 'B_observer_sha256': sha(candidate), 'entire_inverse_exact': True,
         'changes': 'Only B evidence directory and exact owned B label; same read-only ps/metadata inspect/logs/resource observation, no process mutation.'}
proofpath.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
