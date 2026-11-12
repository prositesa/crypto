from pathlib import Path
from datetime import datetime, timezone
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-http-cleanup-676'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env, text=True, encoding='utf-8').strip()
assert git('branch', '--show-current') == 'codex/p5-http-cleanup-676'
assert git('rev-parse', 'HEAD') == 'e872efb497431c7f4799a969863b6d7f1c9c26ec'
assert not git('status', '--porcelain')
p = W / 'docs/HANDOFF.md'
old = p.read_text(encoding='utf-8')
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entry = f'\nANSWER {stamp} TO ROOT: Internal anyio_maintenance takes existing codex/p5-http-cleanup-676 e872 under main release8c355775f and explicit user ANYIO-4.16-20261112. Scope dependency-only4.15.1→4.16.0 with all unrelated versions/hashes held, existing HTTP failure controls and same-branch docs. Current source remains unchanged; wheel metadata/source/license/cooldown and constrained input preparation first. Existing scripts/lock.py resolve requires genuine Linux CPython3.14/glibc2.41 per native architecture; linux_gate lock is withdrawn/emulated and will NOT run. No invented resolution, product/venv patch, native job or adopted-lock mutation. Root owns current gate dispatch and SI9 .3 window. Actual1PASS1FAIL baseline899dcc and original PAPER causality UNKNOWN retained. Six-lock regeneration/verification and current gates remain OPEN.\n\n'
i=old.index('\n',old.index('## Now'))+1
new=old[:i]+entry+old[i:]
assert p.read_text(encoding='utf-8') == old
p.write_text(new,encoding='utf-8')
git('add','docs/HANDOFF.md')
git('commit','-m','docs: claim approved AnyIO maintenance on existing HTTP branch')
git('push','origin','codex/p5-http-cleanup-676')
print(git('rev-parse','HEAD'))
