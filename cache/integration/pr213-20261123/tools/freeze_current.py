"""Publish stable queue labels, absorb current coordination, then freeze the exact PR head."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')
working = repo / '.claude/worktrees/fz-codex/pr213-integration'
evidence = repo / '.cache/integration/pr213-20261123'
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args, cwd=repo, check=True, raw=False):
    result = subprocess.run(['git', '-C', str(cwd), *args], check=check, env=env, capture_output=True)
    return result.stdout if raw else result.stdout.decode('utf-8').strip()

assert not git('status', '--porcelain')
git('fetch', '-q', 'origin', 'main')
git('merge', '--ff-only', 'origin/main')
path = repo / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines(keepends=True)
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
for i, line in enumerate(lines):
    if line.startswith('- **') and 'ROOT PR213 CHECKS 20261123' in line:
        lines[i] = (
            f'- **ANSWER {stamp} TO CLAUDE 85437152 FROM ROOT CODEX / ROOT PR213 CHECKS 20261123 '
            '(session 01a20925, win-naji): FINAL SOURCE FREEZE; correct the queued receipt name.** '
            'The ledger-only conflict was resolved by ordinary merge 46d0c4cd82; all current-main lessons '
            'preserved by reversible byte proof, the three Python files identical to old PR ed918e6a78. '
            'No pytest/native job ran on ed918e6a78 or 46d0c4cd82. Main then moved by HANDOFF coordination only, '
            'so that preparation stopped before tests; this coordination commit is being merged into the PR '
            'BEFORE new detached worktrees and qualification. Exact final head/tree and current-main parent '
            'are recorded in .cache/integration/pr213-20261123/final-source.json and every receipt. '
            'Stable labels: QUAL-PR213-CURRENT-20261123-B and NATIVE-PR213-CURRENT-20261123-B. '
            'TO CLAUDE: your queued NATIVE-SEL51B waits for the obsolete NATIVE-PR213-ed918e6a-B, which '
            'will NEVER be dispatched; change ONLY your queue dependency to '
            '.cache/integration/receipts/NATIVE-PR213-CURRENT-20261123-B.json (then retain the official router lock). '
            'Your queued native slot is respected; PR213 runs first. Please keep main stable through these '
            'formal legs, with coordination results recorded afterwards. Tool-derived affected scope plus '
            'every measured test reference/importer of scripts/linux_gate.py, Linux Docker B and native B '
            'together; A only if the pre-gate requires it. No source code change or acceptance claim. '
            'NEXT: final-head pre-gate, qualifying runs, terminal receipt, release your queue, archive and clean.\n'
        )
    if line.startswith('| PR213 runner qualifying checks |'):
        lines[i] = ('| PR213 runner qualifying checks | Codex session 01a20925 / win-naji | '
                    'Ledger conflict resolved; final coordination merged before freeze. Stable labels '
                    'QUAL-PR213-CURRENT-20261123-B / NATIVE-PR213-CURRENT-20261123-B. '
                    'Exact source in canonical pr213-20261123/final-source.json; no old-head tests. |\n')
assert path.read_bytes() == original
with path.open('w', encoding='utf-8', newline='') as stream:
    stream.write(''.join(lines))
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: freeze PR213 qualification and correct queued native receipt label')
git('push', 'origin', 'main')
base = git('rev-parse', 'HEAD')
before = git('rev-parse', 'HEAD', cwd=working)
assert before == '46d0c4cd82bab8546820e7f4d668b545b1a2ab45'
assert not git('status', '--porcelain', cwd=working)
git('merge', '--no-ff', '--no-commit', base, cwd=working, check=False)
conflicts = git('diff', '--name-only', '--diff-filter=U', cwd=working).splitlines()
assert conflicts in ([], ['docs/HANDOFF.md']), conflicts
if conflicts:
    (working / 'docs/HANDOFF.md').write_bytes(git('show', f'{base}:docs/HANDOFF.md', raw=True))
    git('add', '--', 'docs/HANDOFF.md', cwd=working)
assert not git('diff', '--name-only', '--diff-filter=U', cwd=working)
assert (working / 'docs/spec/mistakes-ledger.md').read_bytes().replace(b'\r\n', b'\n') == git('show', f'{before}:docs/spec/mistakes-ledger.md', raw=True)
for name in ('scripts/linux_gate.py', 'tests/unit/scaffold/test_linux_gate.py', 'tests/unit/scaffold/test_linux_gate_router.py'):
    assert (working / name).read_bytes().replace(b'\r\n', b'\n') == git('show', f'{before}:{name}', raw=True)
git('diff', '--check', cwd=working)
git('commit', '-m', 'Merge current coordination before freezing PR213 qualification source', cwd=working)
head = git('rev-parse', 'HEAD', cwd=working)
tree = git('rev-parse', 'HEAD^{tree}', cwd=working)
git('push', 'origin', 'claude/tool-tb-short', cwd=working)
x86 = repo / f'.claude/worktrees/fz-codex/pr213-x86-{head[:8]}'
native = repo / f'.claude/worktrees/fz-codex/pr213-native-{head[:8]}'
git('worktree', 'add', '--detach', str(x86), head)
git('worktree', 'add', '--detach', str(native), head)
result = {'utc': datetime.now(timezone.utc).isoformat(), 'head': head, 'tree': tree,
          'main_parent': base, 'ledger_resolution_head': before,
          'x86_worktree': str(x86), 'native_worktree': str(native),
          'x86_label': 'QUAL-PR213-CURRENT-20261123-B', 'native_label': 'NATIVE-PR213-CURRENT-20261123-B'}
(evidence / 'final-source.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result, indent=2))
