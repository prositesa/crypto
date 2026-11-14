from pathlib import Path
import datetime
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/shared-memory-update-v4'
P = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/feedback_errors-become-rules.md')
assert not B.exists()
raw = P.read_bytes()
text = raw.decode('utf-8')
nl = '\r\n' if '\r\n' in text else '\n'
heading = '### Phase6 fixture source closure and VERSION history, 2026-11-14'
assert heading not in text
addition = '''

### Phase6 fixture source closure and VERSION history, 2026-11-14

Qualify the fixture's complete changed DATA against the actual declaring-source global bindings before the first healthy subject. A global role expectation may already be sealed at import, before the fixture patches it. A scoped test-only companion may adapt only the explicitly claimed known ROLE DATA entry from the validated original operation tuple, retaining function/raw/code/all other binding identities and nested restoration. It grants no pristine production closure or actual UID1001/1002/1003 acceptance. Keep native cohort proof separate. The HTTP original failure and repaired1+uncollected73 receipts remain source-specific; no synthetic combined74 receipt or original positive-ID log.

A VERSION consumption key identifies the original qualified transition instance, including its original accepted/retired/new-accepted witnesses. A global stable-pair key would suppress a legitimate later repeated transition after rollback. Clean same-install baselines map back to the same original witnesses and cannot mint another event. Any older unresolved same-provider lifetime remains HOLD; a nearer retired baseline cannot hide it. Semantic consume replay rejects a baseline already retired. Historical source parsing closes syntax/types/UID/hash/row ordering/caps without claiming current freshness or requiring old CLI text to match current compiled specs. These are source-review/design constraints; current implementation/review/runtime status belongs in HANDOFF.

Normalize CRLF only for parsing shared HANDOFF, preserve existing line endings and unrelated owners, and use fresh unique task text/CAS before edits. Inspect a targeted-delta JSON schema before treating it as the earlier full-contract schema. Preparation/parser refusals have no product result and remain saved before correction.

An original sync exit0 can still report skipped inputs and refused mass deletions. Record partial mirror status, preserve its safety filters, and verify selected public evidence by its named sync-state blob/hash before claiming it mirrored. Never use allow-deletions or break another lock merely to obtain a green synchronization label. Ordinary code/docs push verification is separate from ignored evidence and shared-memory mirroring.
'''
lines = text.replace('\r\n', '\n').splitlines()
ids = [i for i, line in enumerate(lines) if line.startswith('  modified: ')]
assert len(ids) == 1
lines[ids[0]] = '  modified: ' + datetime.datetime.now(datetime.timezone.utc).isoformat()
new = (nl.join(lines).rstrip() + addition.replace('\n', nl) + nl).encode('utf-8')
assert P.read_bytes() == raw
B.mkdir()
(B / 'BEFORE.md').write_bytes(raw)
P.write_bytes(new)
assert P.read_bytes() == new
(B / 'AFTER.md').write_bytes(new)
(B / 'RESULT.json').write_text(json.dumps({
    'existing_same_memory_path': str(P),
    'before_sha256': hashlib.sha256(raw).hexdigest(),
    'after_sha256': hashlib.sha256(new).hexdigest(),
    'same_project_mapping_only': True, 'no_transcripts_or_credentials_read_or_copied': True,
    'current_work_board': 'docs/HANDOFF.md', 'mirror_UNCONFIRMED': True,
}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('EXISTING_SHARED_LESSONS_UPDATED_IN_PLACE', hashlib.sha256(new).hexdigest())
