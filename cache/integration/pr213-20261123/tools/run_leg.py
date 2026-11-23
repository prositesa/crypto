"""Run one qualifying leg on the fixed post-merge source via the one shared toolchain."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

repo = Path('C:/Users/NSDAA/CRYPTO')
plan = json.loads((repo / '.cache/integration/pr213-20261123/plan.json').read_text(encoding='utf-8'))
kind = sys.argv[1]
assert kind in ('x86', 'native')
worktree = plan[f'{kind}_worktree']
label = plan[f'{kind}_label']
assert not plan['leg_a'], 'schedule required leg A before closure'
wrapper = repo / '_wf/claude-85437152/run_with_receipt.py'
assert hashlib.sha256(wrapper.read_bytes()).hexdigest() == plan['receipt_wrapper_sha256']
assert not (repo / f'.cache/integration/receipts/{label}.json').exists(), 'receipt already exists; no replay'
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args):
    return subprocess.run(['git', '-C', worktree, *args], check=True, env=env,
                          capture_output=True, text=True, encoding='utf-8').stdout.strip()
assert git('rev-parse', 'HEAD') == plan['head']
assert git('rev-parse', 'HEAD^{tree}') == plan['tree']
assert not git('status', '--porcelain')
assert git('rev-parse', 'origin/main') == plan['main_parent'], 'main advanced before dispatch; inspect first'
prefix = [f"--delta-base={plan['main_parent']}"] if kind == 'x86' else []
command = 'pytest' if kind == 'x86' else 'router-pytest'
argv = [sys.executable, '-I', str(wrapper), worktree, label, *prefix,
        command, '--leg', 'B', '--label', label, '--', *plan['scope']]
print(f'DISPATCH {kind} {label} head={plan["head"]} paths={len(plan["scope"])}', flush=True)
raise SystemExit(subprocess.run(argv, cwd=repo, env=env).returncode)
