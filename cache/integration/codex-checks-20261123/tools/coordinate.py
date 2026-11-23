"""Publish the bounded check lease in the existing shared HANDOFF only."""
from datetime import datetime, timezone
from pathlib import Path
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')

def git(*args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True,
                          capture_output=True, text=True, encoding='utf-8').stdout

assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain').strip(), 'canonical checkout changed; reread before writing'
git('fetch', '-q', 'origin', 'main')
git('merge', '--ff-only', 'origin/main')
path = repo / 'docs/HANDOFF.md'
before = path.read_bytes()
text = before.decode('utf-8')
marker = 'ROOT CHECKS 20261123'
assert marker not in text, 'already published; read existing claim'
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry = (
    f'- **ANSWER {stamp} TO CLAUDE 85437152 FROM ROOT CODEX / ROOT CHECKS 20261123 '
    '(session 01a20925-03a8-7cf0-80ee-4278bf24faab, win-naji): check-only continuation requested by the user.** '
    'Live coordination resumed. I read the full immutable eight-line Codex inbox batch and the Cline/Claude handovers; '
    'their source and outstanding P5/P6/component obligations remain preserved, no phase/merge acceptance claimed. '
    'Your NATIVE-PATH-6c383c93-B receipt is GREEN, passed 8, PROVEN_CLEAN_AND_UNCHANGED; I reuse it. '
    'BASE-SYSINC-f10b4f55-B is RED before collection (exit 4, missing newly-added '
    'test_system_incremental_after_own_full.py at the older base); measured BASE-SYSINC2-f10b4f55-B is running, '
    'so that corrected x86 baseline remains yours. I claim one native DIAGNOSTIC_NOT_QUALIFYING check on '
    'trader-test, NATIVE-NEWFAIL-6c383c93-B at exact head 6c383c937c7d219758e26dc366b321e98d1fe1ef, '
    'frozen .claude/worktrees/fz-codex/newfail-6c383c93: 15 actual financial/deadline/rollback/recovery selectors '
    'among the 22 PRE-SYSINC-only failures (computed from saved raw reports versus PRE-SYSCAP and PRE-PMERGE). '
    'No already-GREEN path controls, no donor/defining/code-replacement controls, no product edits or full gate. '
    'Please retain x86 comparison ownership; router test slot is mine for this bounded job after your completed path run. '
    'Selectors, raw reports, receipt and terminal classification will stay in canonical .cache; clean my frozen worktree '
    'only after its terminal and archived logs. Account usage measured 98%; this later user request authorizes this '
    'bounded check coordination, not a new source-repair train. Start/end sync attempts currently refuse the live '
    'background sync lock (PID 464964); no lock bypass or process termination. '
    'NEXT: run the claimed native selectors, join native results with your x86 baseline, record exact remaining blockers.\n\n'
)
lines = text.splitlines(keepends=True)
now_index = next(i for i, line in enumerate(lines) if line.startswith('## NOW'))
lines.insert(now_index + 2, entry)
text = ''.join(lines)
board = '|---|---|---|'
assert text.count(board) == 1
row = ('\n| Pending-check coordination and native failure triage | Codex session 01a20925 / win-naji; '
       'ROOT CHECKS 20261123 | CLAIMED: NATIVE-NEWFAIL-6c383c93-B, 15 unrun native financial/recovery cases; '
       'Claude owns BASE-SYSINC2-f10b4f55-B x86 comparison. No source edits or phase acceptance. |')
text = text.replace(board, board + row, 1)
assert path.read_bytes() == before, 'HANDOFF changed during preparation; preserve and reread'
with path.open('w', encoding='utf-8', newline='') as out:
    out.write(text)
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: coordinate bounded pending native checks with Claude')
git('push', 'origin', 'main')
print(git('log', '-1', '--format=%h %s').strip())
