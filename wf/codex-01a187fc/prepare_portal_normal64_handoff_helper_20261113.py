"""Retarget only the existing docs-event helper to the explicitly leased Portal records."""
from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
source = R / '_wf/codex-01a187fc/commit_startup_pin_handoff_event_20261113.py'
target = R / '_wf/codex-01a187fc/commit_portal_normal64_handoff_event_20261113.py'
proofpath = R / '_wf/codex-01a187fc/portal_normal64_handoff_helper_derivation_20261113.json'
raw = source.read_bytes()
text = raw.decode('utf-8')
nl = '\r\n' if b'\r\n' in raw else '\n'
allowed_start = text.index('ALLOWED = {')
allowed_end = text.index('assert len(sys.argv)', allowed_start)
replacements = [
    ('p6-current-status-startup', 'p6-portal-core-ipc'),
    ('root-homes-pin-repair-v1', 'portal-runtime-next-v1/portal-normal64-v1'),
    (text[allowed_start:allowed_end], 'ALLOWED: set[str] = set()' + nl),
    ('CURRENTSTARTUP', 'PORTALCOREIPC'),
    ('| P6 genuine current-account STARTUP STATUS vertical |', '| P6 private portal Core IPC consumer |'),
    ('2513', '2539'),
]
current = text
counts = []
for old, new in replacements:
    count = current.count(old)
    assert count > 0
    counts.append(count)
    current = current.replace(old, new)
anchor = 'hf = W / "docs/HANDOFF.md"' + nl
check = 'assert not git("status-before", "status", "--porcelain").strip()' + nl
assert current.count(anchor) == 1
current = current.replace(anchor, check + anchor, 1)
anchor2 = 'parts = old.decode("utf-8").split("\\n\\n")' + nl
check2 = 'assert b"\\r" not in old  # Preserve unrelated Portal HANDOFF bytes/newlines.' + nl
assert current.count(anchor2) == 1
current = current.replace(anchor2, check2 + anchor2, 1)
compile(ast.parse(current), str(target), 'exec')
inverse = current.replace(check2 + anchor2, anchor2, 1).replace(check + anchor, anchor, 1)
for (old, new), count in reversed(list(zip(replacements, counts))):
    assert inverse.count(new) == count
    inverse = inverse.replace(new, old)
assert inverse.encode('utf-8') == raw and source.read_bytes() == raw
assert not target.exists() and not proofpath.exists()
target.write_bytes(current.encode('utf-8'))
sha = lambda data: hashlib.sha256(data).hexdigest()
proof = {'original_helper_sha256': sha(raw), 'derived_helper_sha256': sha(target.read_bytes()),
         'entire_inverse_exact': True, 'changes': 'Fixed Portal worktree/branch/Now/row/count/evidence destination; stage files restricted empty; pre-write empty-tree and LF checks. Same checked Git/log/CAS/commit/push/remote/sourcepin behavior.',
         'replacements': [{'old': old, 'new': new, 'count': count} for (old, new), count in zip(replacements, counts)],
         'gate_or_product_tools_changed': False}
proofpath.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'helper': str(target), 'helper_sha256': sha(target.read_bytes()), 'proof_sha256': sha(proofpath.read_bytes())}))
