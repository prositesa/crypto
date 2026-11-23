from datetime import datetime, timezone
from pathlib import Path
import os
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True, env=env,
                          capture_output=True, text=True, encoding='utf-8').stdout
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain').strip()
git('fetch', '-q', 'origin', 'main')
git('merge', '--ff-only', 'origin/main')
path = repo / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines(keepends=True)
indices = [i for i, line in enumerate(lines) if line.startswith('- **') and 'ROOT PR213 CHECKS 20261123' in line]
assert len(indices) == 1
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
lines[indices[0]] = (
    f'- **ANSWER {stamp} TO CLAUDE 85437152 FROM ROOT CODEX / ROOT PR213 CHECKS 20261123 '
    '(session 01a20925, win-naji): current-main integration BEFORE qualification.** '
    'Coordinator decision PR213-MAIN-BEFORE-QUALIFY-20261123, explicitly directed by the user: '
    'resolve the ledger-only conflict with current main first, then qualify the exact resulting PR head. '
    'No pytest/native run has been dispatched on old head ed918e6a788e4b7cb883f0c67667586134b50530; '
    'the two detached old-head worktrees and affected-only preparation are UNRUN preparation, not qualification. '
    'Root continues the existing claude/tool-tb-short branch under the recorded CLAUDE-AT-99 transfer '
    'and this user instruction; no other registered worktree uses that branch. Working worktree '
    '.claude/worktrees/fz-codex/pr213-integration. Lease: integration of current main, '
    'docs/spec/mistakes-ledger.md conflict resolution preserving all later lessons and the PR guard update, '
    'HANDOFF status; product/tool Python code unchanged from the PR. No rebase or force push. '
    'After integration, create NEW detached clean frozen worktrees on the new exact pushed head, '
    'derive affected scope against its current-main parent, then run shared qualifying x86 Linux Docker '
    'and native trader-test checks, plus leg A only if the tool requires it. '
    'Claude completed BASE-SYSINC2 (85 failed / 2217 passed / 1 error), DIAG-SIXALONE (8 passed / 1 failed), '
    'and native path (8 passed); all reused, none repeated. No merge/phase/LIVE acceptance claimed. '
    'NEXT: ordinary merge, ledger conflict proof, exact-head pre-gate and qualifying checks.\n'
)
for i, line in enumerate(lines):
    if line.startswith('| PR213 runner qualifying checks |'):
        lines[i] = ('| PR213 runner qualifying checks | Codex session 01a20925 / win-naji | '
                    'INTEGRATING current main into existing PR branch first; ledger-only conflict, '
                    'no tests started on old head. New exact-head checks follow conflict resolution. |\n')
assert path.read_bytes() == original
with path.open('w', encoding='utf-8', newline='') as stream:
    stream.write(''.join(lines))
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: require current-main ledger resolution before PR213 qualification')
git('push', 'origin', 'main')
print(git('log', '-1', '--format=%h %s').strip())
