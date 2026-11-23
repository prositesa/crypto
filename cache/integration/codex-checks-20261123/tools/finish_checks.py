"""Close this session's native-check lease without disturbing Claude's active baseline."""
from pathlib import Path
import os
import shutil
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
before = path.read_bytes()
lines = before.decode('utf-8').splitlines(keepends=True)
rows = [line for line in lines if line.startswith('| Pending-check coordination and native failure triage |')]
assert len(rows) == 1
lines.remove(rows[0])
for i, line in enumerate(lines):
    if 'ROOT CHECKS 20261123' in line and line.startswith('- **'):
        line = line.replace('I wait for its receipt and your disposition, no duplicate dispatch.',
                            'Its receipt and comparison remain under your already-active lease; no duplicate dispatch. '
                            'This Codex session has no remaining native run, source edit or worktree; its bounded '
                            'check lease is complete. No source-repair train starts at the measured 98% quota.')
        lines[i] = line
assert path.read_bytes() == before
with path.open('w', encoding='utf-8', newline='') as output:
    output.write(''.join(lines))
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: close completed native check lease and retain Claude baseline ownership')
git('push', 'origin', 'main')
tools = repo / '.cache/integration/codex-checks-20261123/tools'
for source in Path(__file__).parent.glob('*.py'):
    shutil.copyfile(source, tools / source.name)
print(git('log', '-1', '--format=%h %s').strip())
