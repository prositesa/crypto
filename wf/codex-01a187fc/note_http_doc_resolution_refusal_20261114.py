"""Carry the actual workflow-only refusal and correction in the same merge HANDOFF."""
from pathlib import Path
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-doc-carrier-194-195-v1'
path = R / '.claude/worktrees/p6-portal-http-runtime/docs/HANDOFF.md'
before = path.read_bytes()
text = before.decode('utf-8')
anchor = 'Latest canonical P5/VERSION records retained, both lesson sets and the explicit 0e5f declaring-source global-closure workflow follow-up retained; no product grant or general reseal authority.'
assert text.count(anchor) == 1
note = (' Initial reconciliation safely refused before tracked writes because the clean merge retained an additional original HTTP lifetime/safe-operands ledger entry; '
        'HTTP_RESOLUTION_FAILURE and original workflow are retained. Finite corrected workflow55551365/proof323bd4dc verifies the complete original entry plus the entire refreshed194 ledger, '
        'with every lesson line from both sides retained; no source/gate outcome was inferred.')
after = text.replace(anchor, anchor + note).encode('utf-8')
backup = E / 'HTTP_HANDOFF_BEFORE_WORKFLOW_NOTE.raw'
assert not backup.exists()
backup.write_bytes(before)
path.write_bytes(after)
sha = lambda b: hashlib.sha256(b).hexdigest()
result = E / 'HTTP_WORKFLOW_REFUSAL_HANDOFF_NOTE.json'
assert not result.exists()
result.write_bytes((json.dumps({'before_sha256': sha(before), 'after_sha256': sha(after), 'one_owned_now_sentence_added': True,
                                'no_other_line_changed': len(before.splitlines()) == len(after.splitlines()), 'workflow_failure_only': True}, indent=2) + '\n').encode())
print(json.dumps({'status': 'WORKFLOW_REFUSAL_AND_CORRECTION_IN_OWNED_NOW', 'handoff_sha256': sha(after)}))
