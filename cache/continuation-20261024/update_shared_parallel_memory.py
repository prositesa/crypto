from pathlib import Path

p=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=p.read_bytes()
note='''

2026-10-24, latest user override: parallel task BRANCHES, like Claude, explicitly requested.
AGENTS section3/readme-answers2026-10-24 supersede earlier single-checkout continuation only
for claimed isolated tasks. Original CRYPTO still owns coordination/cache/sync/shared memory.
Current canonical PR4 remains claude/project-status-remaining-dd262f; uncommitted R12 command
and preview work remains IN PLACE there. Temporary review copies are under original
.claude/worktrees/codex-{kr1-risk,mv8-public,kr5-book}, NOT a second memory or canonical project.
Branches codex/kr1-risk-recovery, codex/mv8-public-read, codex/kr5-book-sync are all published.
KR5 draft PR5 is open into main and depends on PR4, which the user merges first. No main merge.
KR5 focused174 Windows+174Linux B,3mutants killed, independent source review passed; full gate,
ARM and missing original46960raw messages remain OPEN. Public extraction b043d54b6 has47Linux
focused passes. KR1 saved partial is recovered and extended (915614ab6/68bdaa5a7);20mutants
killed,545additional tests; root found typed branch-alias escape in SET-1 and requested fix
BEFORE its full gate. MV8 has active implementation, own finite128tier capacity, focused
REST/WS tests and4mutation kills; final review/Linux pending. R12 actual native calibration
is still RED from fixture data/alignment, not accepted; original failures retained.
The2old cache/.git memo entries were archived/removed locally under sync lock; worktrees moved
intact out of mirrored cache. Normal sync then EXIT0, no guard/filter/history weakening,
no allow-deletions. Read newest HANDOFF Now before taking over; don't recreate successful work.
'''
assert '2026-10-24, latest user override: parallel task BRANCHES' not in before.decode('utf-8')
assert p.read_bytes()==before
p.write_bytes(before+note.encode('utf-8'))
print('Updated the existing shared PR memory in place with latest parallel-task state.')
