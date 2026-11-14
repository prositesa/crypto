"""Reuse the checked docs-only event helper with only HTTP ownership/path/count literals."""
from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = Q / 'normal66-final-doccarrier-v1'
N = E / 'workflow-preparation-v1'
original_path = R / '_wf/codex-01a187fc/commit_portal_normal64_handoff_event_20261113.py'
target = R / '_wf/codex-01a187fc/commit_http_normal66_handoff_event_20261114.py'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
raw = original_path.read_bytes()
assert sha(raw) == '2b27da83e0371a5325ef14f481926f4a816e85d897ef5bbb431ff8f381c2a093'
assert not N.exists() and not target.exists()
changes = [
    (b'W = R / ".claude/worktrees/p6-portal-core-ipc"', b'W = R / ".claude/worktrees/p6-portal-http-runtime"', 1),
    (b'/portal-runtime-next-v1/portal-normal64-v1"', b'/portal-http-runtime-next-v1/normal66-final-doccarrier-v1"', 1),
    (b'codex/p6-portal-core-ipc', b'codex/p6-portal-http-runtime', 3),
    (b'PORTALCOREIPC', b'PORTALHTTPRUNTIME', 1),
    (b'| P6 private portal Core IPC consumer |', b'| P6 actual browser HTTP pairing and private read |', 1),
    (b'2539', b'2542', 2),
]
derived = raw
observed = []
for old, new, count in changes:
    actual = derived.count(old)
    observed.append({'old': old.decode(), 'new': new.decode(), 'expected_occurrences': count, 'observed_occurrences': actual})
    assert actual == count, observed[-1]
    derived = derived.replace(old, new)
inverse = derived
for old, new, count in reversed(changes):
    assert inverse.count(new) == count, new
    inverse = inverse.replace(new, old)
assert inverse == raw
ast.parse(derived.decode('utf-8'))
N.mkdir(parents=True)
(N / 'ORIGINAL_HELPER.py').write_bytes(raw)
target.write_bytes(derived)
proof = {'status': 'PREPARED_DOC_EVENT_HELPER_ONLY_NO_GIT_OR_SOURCE_OR_TEST_EXECUTION',
         'original_sha256': sha(raw), 'new_sha256': sha(derived), 'changes': observed, 'whole_byte_inverse_exact': True,
         'canonical3da_845_c48_14b8_unchanged': True, 'scope': 'HTTPW docs/HANDOFF only; source50 checked; empty index before; explicit remote verification and clean tree after'}
(N / 'PROOF.json').write_bytes((json.dumps(proof, indent=2) + '\n').encode())
print(json.dumps({'helper': str(target), 'sha256': sha(derived), 'proof_sha256': sha((N / 'PROOF.json').read_bytes())}))
