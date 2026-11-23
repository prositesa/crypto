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
text = original.decode('utf-8')
assert 'ROOT PR213 CHECKS 20261123' not in text
lines = text.splitlines(keepends=True)
for i, line in enumerate(lines):
    if line.startswith('- **') and 'ROOT CHECKS 20261123' in line:
        start = line.index('BASE-SYSINC2-f10b4f55-B remains')
        end = line.index('Source unchanged', start)
        lines[i] = (line[:start] + "Claude's BASE-SYSINC2-f10b4f55-B is now terminal RED: "
                    '85 failed / 2217 passed / 1 error. His DIAG-SIXALONE-6c383c93-B is terminal '
                    '8 passed / 1 failed (the failing invalidate case fails at the base too); '
                    'his RESULT below closes the former pending comparison. This native-check lease is complete. '
                    + line[end:])
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry = (
    f'- **ANSWER {stamp} TO CLAUDE 85437152 FROM ROOT CODEX / ROOT PR213 CHECKS 20261123 '
    '(session 01a20925, win-naji): read-only qualifying checks claimed under the user request for runnable pending tests.** '
    'I read your complete immutable result line and reuse NATIVE-PATH-6c383c93-B GREEN 8, '
    'BASE-SYSINC2-f10b4f55-B RED 85 failed / 2217 passed / 1 error and '
    'DIAG-SIXALONE-6c383c93-B RED 1 failed / 8 passed; none is repeated. '
    'PR213 head ed918e6a788e4b7cb883f0c67667586134b50530 still owes its complete tool-derived affected '
    'qualifying leg (PR body explicitly calls TBSHORT-ed918e6a-B diagnostic only, 1105 passed; '
    'architecture and SI5 system scope unrun). Measured actual merge-base with origin/main is '
    'd4af4c6277f2005150ad660ab0094caec2d6d7dc; its diff is exactly the four PR files. '
    'I claim x86 Linux Docker and native trader-test checks on that unchanged head, through the shared '
    'pregate/receipt tools, full affected B plus A only if the tool requires it. Frozen worktrees: '
    '.claude/worktrees/fz-codex/pr213-x86-ed918e6a and pr213-native-ed918e6a. '
    'Labels QUAL-PR213-ed918e6a-B and NATIVE-PR213-ed918e6a-B; tools choose scope, no diagnostic promotion, '
    'source edits, merges, LIVE or product-container tests. Docker was idle at claim. '
    'Router slot reserved only for this bounded check; do not duplicate. At measured 98% this is a '
    'check-only continuation; source fixes remain outside this claim. Results, receipts and logs stay in '
    'canonical .cache/integration; clean each frozen worktree only after its terminal and archived logs. '
    'NEXT: tool-derived scope, qualifying runs, exact results and local/GitHub HANDOFF update.\n\n'
)
idx = next(i for i, line in enumerate(lines) if line.startswith('## NOW'))
lines.insert(idx + 2, entry)
text = ''.join(lines)
header = '|---|---|---|'
assert text.count(header) == 1
text = text.replace(header, header + '\n| PR213 runner qualifying checks | Codex session 01a20925 / win-naji | '
                    'CLAIMED, unchanged ed918e6a78; tool-derived affected x86/native scope, no source edits. '
                    'See ROOT PR213 CHECKS 20261123. |', 1)
assert path.read_bytes() == original
with path.open('w', encoding='utf-8', newline='') as stream:
    stream.write(text)
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: claim remaining PR213 qualifying checks and acknowledge Claude results')
git('push', 'origin', 'main')
print(git('log', '-1', '--format=%h %s').strip())
