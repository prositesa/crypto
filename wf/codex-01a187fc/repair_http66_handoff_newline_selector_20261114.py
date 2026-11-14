"""Finite docs-helper repair for the measured retained leading LF, no source/gate change."""
from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = Q / 'normal66-final-doccarrier-v1'
N = E / 'workflow-newline-selector-repair-v1'
original = R / '_wf/codex-01a187fc/commit_http_normal66_handoff_event_20261114.py'
target = R / '_wf/codex-01a187fc/commit_http_normal66_handoff_event_v2_20261114.py'
SHA = lambda raw: hashlib.sha256(raw).hexdigest()
raw = original.read_bytes()
assert SHA(raw) == '680275f3b3140e28628fef202b6b16fe04f8515535e611e7629a2a299c24f89d'
assert not N.exists() and not target.exists()
changes = [
    (b'paragraph.startswith("ANSWER ") and "PORTALHTTPRUNTIME" in paragraph',
     b'paragraph.lstrip("\\n").startswith("ANSWER ") and "PORTALHTTPRUNTIME" in paragraph'),
    (b'parts[current[0]] = event["now"]',
     b'prefix = parts[current[0]][:len(parts[current[0]]) - len(parts[current[0]].lstrip("\\n"))]\nparts[current[0]] = prefix + event["now"]'),
]
candidate = raw
for old, new in changes:
    assert candidate.count(old) == 1
    candidate = candidate.replace(old, new)
inverse = candidate
for old, new in reversed(changes):
    assert inverse.count(new) == 1
    inverse = inverse.replace(new, old)
assert inverse == raw
ast.parse(candidate.decode())
hf = R / '.claude/worktrees/p6-portal-http-runtime/docs/HANDOFF.md'
text = hf.read_text(encoding='utf-8')
parts = text.split('\n\n')
hits = [p for p in parts if p.lstrip('\n').startswith('ANSWER ') and 'PORTALHTTPRUNTIME' in p]
assert len(hits) == 1 and hits[0].startswith('\nANSWER ') and 'CURRENT DOC-CARRIER JOIN;' in hits[0]
N.mkdir()
(N / 'ORIGINAL_HELPER.py').write_bytes(raw)
(N / 'HANDOFF_BEFORE.raw').write_bytes(hf.read_bytes())
target.write_bytes(candidate)
ep = R / '_wf/codex-01a187fc/http_final_normal66_a_dispatch_event_20261114.json'
eventraw = ep.read_bytes()
assert SHA(eventraw) == '8e4a29a0d7b160b422d7040ad7097a6457af9014525b9077eb563fe22813b7ee'
event = json.loads(eventraw)
event['evidence_leaf'] = 'leg-a-dispatch-commit-v2'
note = (' The original docs dispatch helper safely refused before tracked writes on the retained leading LF before the one actual owned Now; '
        'workflow-newline-selector-repair-v1 preserves original helper/HF/refusal and changes only the LF-aware paragraph selector while retaining exact whitespace. '
        'This supplies no product or gate result; source50/originalPG66 held.')
event['now'] += note
event['row'] = event['row'][:-2] + note + ' |'
new_event = R / '_wf/codex-01a187fc/http_final_normal66_a_dispatch_event_v2_20261114.json'
assert not new_event.exists()
new_event.write_bytes((json.dumps(event, indent=2, ensure_ascii=False) + '\n').encode())
proof = {'status': 'DOCS_HELPER_PRE_WRITE_REFUSAL_PRESERVED_FINITE_NEWLINE_REPAIR',
         'original_helper_sha256': SHA(raw), 'new_helper_sha256': SHA(candidate), 'whole_byte_inverse_exact': True,
         'literal_changes': [{'before': a.decode(), 'after': b.decode()} for a, b in changes],
         'actual_owned_now_matches_after_leading_LF_only': len(hits), 'retained_whitespace_prefix_bytes': 1,
         'failed_record_directory': 'leg-a-dispatch-commit-v1', 'tracked_source_changed': False,
         'canonical_gate_tools_or_flags_changed': False, 'old_event_sha256': SHA(eventraw), 'new_event_sha256': SHA(new_event.read_bytes())}
(N / 'PROOF.json').write_bytes((json.dumps(proof, indent=2) + '\n').encode())
print(json.dumps({'helper': str(target), 'helper_sha256': SHA(candidate), 'event': str(new_event), 'event_sha256': SHA(new_event.read_bytes()), 'proof_sha256': SHA((N / 'PROOF.json').read_bytes())}))
