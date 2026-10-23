from pathlib import Path

p = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before = p.read_bytes()
note = '''

2026-10-24, Codex 01a16a93-42c6-70e2-b1fe-e906acd06b6e accepted Claude 85437152's stopped
handover. The SAME PR #4 branch is now checked out in the ORIGINAL C:/Users/NSDAA/CRYPTO;
the old .claude/worktrees/project-status-remaining-dd262f checkout is detached, preserved,
and must not be edited as an active lane. Its84 uncommitted source/test files were archived,
hashed and restored byte-exact into the canonical checkout. Evidence:
.cache/continuation-20261024/{recovery,restore,evidence-map}.json.

PR #4 remains OPEN/unmerged; title now explicitly says final verification pending.
Published source checkpoints: KR4 598201443, MV14c 1cdbe35b6, MV7/public-bracket provenance
14d760171; current handoff claim4c245aed. The previous full gate on26e5f6157 ended RED:
layout saw the old launcher's stray gate-run.log, and one loopback run had an extra public
reconnect. All1110 tracked snapshot files were independently matched to that commit;
original raw RED preserved in .cache/continuation-20261024/r11-original-final-red.
The failed-only Linux diagnostic passed2; this is not whole acceptance. Existing successful
work/mutation evidence was reused; no blanket redo. Current-source focused results and open
Linux/ARM debt are in HANDOFF. R12 check/architecture/public native composition and the
loopback diagnosis are continuing in claimed disjoint files. Read HANDOFF's newest Now first;
do not recreate completed adapters or claims, do not merge to main without the user.
'''
assert '2026-10-24, Codex 01a16a93-42c6-70e2-b1fe-e906acd06b6e accepted' not in before.decode('utf-8')
assert p.read_bytes() == before
p.write_bytes(before + note.encode('utf-8'))
print('Updated the existing shared PR memory note in place; no new memory store.')
