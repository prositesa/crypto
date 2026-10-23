from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
path = root / 'docs/HANDOFF.md'
data = path.read_bytes()
text = data.decode('utf-8')
anchor = '## Now (2026-10-22; Claude 85437152 continues the SAME R11 claim; earlier context preserved below)'
entry = '''
- 2026-10-24, Codex 01a16a93-42c6-70e2-b1fe-e906acd06b6e on win-naji: ACCEPTED Claude
  85437152's explicit handover of the SAME R11 / MV / KR work on PR #4
  (claude/project-status-remaining-dd262f). Startup sync EXIT0 on main 7e13b31e8;
  router reachable/drift 5; 5394 local cache deletions REFUSED and left intact.
  Open PR #4 verified. Latest Claude assistant messages agree with branch HANDOFF.
  Kimi's FV/fact-verification claim remains separate. No completed checks are rerun.
  NEXT: preserve all uncommitted branch-tree changes with hashes and a recovery patch,
  transfer the stopped branch continuation into this original CRYPTO checkout,
  inspect the existing final P4-R11 gate verdict and finish only the missing reviews/fixes
  for MV7, KR4 and MV14c. This is a takeover pointer, not R11 acceptance.

'''
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
for task in ('P4 chunk B (R8-R14', 'MV and KR continuation (MV2'):
    rows = [line for line in text.splitlines() if line.startswith('| ' + task)]
    assert len(rows) == 1
    old = rows[0]
    cells = old.split('|')
    cells[2] = ' win-naji; Codex 01a16a93-42c6-70e2-b1fe-e906acd06b6e, successor to stopped Claude 85437152 (explicit handover 23:55) '
    cells[3] = ' ACTIVE SAME on PR #4; startup sync/PR/cross-memory checked; recovery + canonical continuation, final gate evidence then missing reviews/fixes; see Now '
    text = text.replace(old, '|'.join(cells), 1)
assert path.read_bytes() == data
path.write_bytes(text.encode('utf-8'))
print('Updated existing HANDOFF claim; other rows preserved.')
