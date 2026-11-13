from pathlib import Path
import datetime
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/shared-memory-update-v3'
P = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/feedback_errors-become-rules.md')
assert not E.exists()
before = P.read_bytes()
heading = '### Phase6 reply schemas and evidence boundaries, 2026-11-14'
assert heading not in before.decode('utf-8')
addition = ('\n\n' + heading + '\n\n'
    'Fixture bridges preserve the original disjoint output/refused schemas. Output SHA and terminal fields cannot be demanded or fabricated for a pre-start no-descriptor refusal. Delegate the original decoder/read_output/report consumer and retain unknown authentication/version. Assert authoritative enum identity, including its actual namespace, rather than invent a bare reason string. Failed cleanup or an exception before the real report leaves debt held.\n\n'
    'A sanitized public codec error cannot by itself prove a size guard was reached. Validate the genuine native message through the original adapter, measure its actual canonical payload, exercise the original inner cap, then independently assert the exact public sanitization and unchanged full rows. Preserve schema, payload, limit and other test oracles.\n\n'
    'Read the evidence producer\'s actual JSON schema before extracting selectors: a full catalogue of typed rows is different from a plain selector array. Identify HANDOFF summary bullets by unique task text, never a shared numerical count. Guard refusals must precede tracked writes and retain their evidence. When an original test report lacks positive node IDs, keep that field absent/false and label frozen-scope-minus-failed membership as derived evidence; do not invent an original pass-ID log. Current source, receipts and remaining work stay in the existing HANDOFF.\n')
E.mkdir()
(E / 'BEFORE.md').write_bytes(before)
after = (before.decode('utf-8').rstrip() + addition).encode('utf-8')
assert P.read_bytes() == before
P.write_bytes(after)
sha = lambda raw: hashlib.sha256(raw).hexdigest()
(E / 'RESULT.json').write_text(json.dumps({'utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'existing_note': str(P), 'before': sha(before), 'after': sha(after), 'same_path_updated_in_place': True, 'new_provider_memory': False, 'mirror': 'UNCONFIRMED_ORIGINAL_SYNC85499_LOCK_HELD'}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('EXISTING_SHARED_MEMORY_UPDATED', sha(after))
