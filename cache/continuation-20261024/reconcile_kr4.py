from pathlib import Path
import hashlib
import json

root = Path('C:/Users/NSDAA/CRYPTO')
plan = root / '.cache/kr-design/PLAN.md'
before = plan.read_bytes()
entry = '''
========================================================================
KR4 IMPLEMENTATION RECONCILIATION 2026-10-24 (Codex continuation of Claude 85437152)
========================================================================
This applies the existing user-approved KR AMENDMENT 2026-10-23 exact/identity-pinned
grant mechanism at KR4, where private field names occur solely for redaction. KR4 owns
exactly two SCOPE-STREAM findings in src/trader/adapters/base/transport/scrub.py:
literal 'original_challenge' and literal 'signed_challenge'. Both rows are in KR_GRANTS,
PINNED_KR_RESTRICTED and PINNED_KR_STREAM. The lead adopts those exact rows and the raw
tripwire's identity check now; no private subscription/signing/write authority is added.
Each row must match exactly one finding, and no other grant table may exempt a stream
finding. The corresponding standing assertions belong to tests/architecture/test_tripwires.py;
seeded adversaries belong to tests/unit/boundary/test_scope_kr_rule.py.

venue.kraken.ws_ping_s is a class C / NEVER configuration key, default 30, strict int
bounds 1..50, matching the already repaired StreamSettings protocol ping safety margin
below Kraken's 60 s requirement. KR9 must pass the configured value when composing its
future hub. A registered key alone does not claim KR9 wiring.

KR4 generalized StreamBudgetLedger's hourly implementation to _requests_in_window.
The existing MV5 M5-X5 comparator anchor and M5-X13 dispatch mutant therefore need
re-anchoring, preserving their original test intent. The original table/evidence remains
in the stopped linked checkout; the canonical SAME relative mutations.json is updated
in place, with old/new rows and hashes in continuation-20261024/mv5-reanchor.json.
Only those two changed-anchor probes are rerun; previous unaffected results are reused.
This reconciliation is implementation bookkeeping under the approved plan; acceptance
still requires current-source Linux evidence and the task's gates.
'''
assert 'KR4 IMPLEMENTATION RECONCILIATION 2026-10-24' not in before.decode('utf-8')
assert plan.read_bytes() == before
plan.write_bytes(before + entry.encode('utf-8'))
relative = '.cache/claude-85437152/mut/MV5/mutations.json'
oldpath = root / '.claude/worktrees/project-status-remaining-dd262f' / relative
target = root / relative
original = oldpath.read_bytes()
if target.exists():
    assert target.read_bytes() == original, 'Concurrent canonical mutation-table change'
rows = json.loads(original)
changes = []
source = (root / 'src/trader_domain/stream_seam.py').read_text(encoding='utf-8')
for row in rows:
    if row['id'] not in {'M5-X5', 'M5-X13'}:
        continue
    old = dict(row)
    if row['id'] == 'M5-X5':
        row['old'] = row['old'].replace('_NS_PER_HOUR', 'window_ns')
        row['new'] = row['new'].replace('_NS_PER_HOUR', 'window_ns')
    else:
        row['new'] = row['new'].replace('self._requests_per_hour()', 'self._requests_in_window(_NS_PER_HOUR)')
    assert source.count(row['old']) == 1, row['id']
    changes.append({'id': row['id'], 'before': old, 'after': dict(row)})
assert len(changes) == 2
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(rows, indent=2) + '\n', encoding='utf-8')
packet = {'original_path': str(oldpath), 'canonical_path': str(target),
          'original_sha256': hashlib.sha256(original).hexdigest(),
          'updated_sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
          'changes': changes, 'verification': 'PENDING changed-anchor probes only'}
(root / '.cache/continuation-20261024/mv5-reanchor.json').write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print('Plan reconciliation appended; two MV5 mutation anchors updated and originals retained.')
