"""Derive the qualifying scope only after the ordinary current-main merge."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

repo = Path('C:/Users/NSDAA/CRYPTO')
evidence = repo / '.cache/integration/pr213-20261123'
source = json.loads((evidence / 'final-source.json').read_text(encoding='utf-8'))
head, base = source['head'], source['main_parent']
frozen = Path(source['x86_worktree'])
tools = repo / '_wf/claude-85437152'
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args):
    return subprocess.run(['git', '-C', str(frozen), *args], check=True, env=env,
                          capture_output=True, text=True, encoding='utf-8').stdout.strip()
assert git('rev-parse', 'HEAD') == head
assert not git('status', '--porcelain')
assert git('rev-parse', 'origin/main') == base, 'main moved before qualification; integrate first'
git('merge-base', '--is-ancestor', base, head)
pre = subprocess.run([sys.executable, '-I', str(tools / 'pregate.py'), str(frozen), '--base', base],
                     capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
evidence.mkdir(parents=True, exist_ok=True)
(evidence / 'pregate.txt').write_text(pre.stdout + pre.stderr, encoding='utf-8')
print(pre.stdout[-5500:], flush=True)
assert pre.returncode == 0, 'pre-gate refused; do not dispatch tests'
required = json.loads(next(line[len('PREGATE-AFFECTED '):] for line in pre.stdout.splitlines()
                           if line.startswith('PREGATE-AFFECTED ')))
leg_a = json.loads(next(line[len('PREGATE-LEG-A '):] for line in pre.stdout.splitlines()
                        if line.startswith('PREGATE-LEG-A ')))
references = git('grep', '-l', 'linux_gate', 'HEAD', '--', 'tests').splitlines()
importers = [line.split(':', 1)[1] for line in references]
scope = list(required)
for path in importers:
    if not any(path == entry or path.startswith(entry.rstrip('/') + '/') for entry in scope):
        scope.append(path)
scope = sorted(scope)
plan = {'utc': datetime.now(timezone.utc).isoformat(), 'head': head,
        'tree': git('rev-parse', 'HEAD^{tree}'), 'main_parent': base,
        'pregate_affected': required, 'all_measured_script_references': importers,
        'scope': scope, 'leg_a': leg_a,
        'pregate_sha256': hashlib.sha256((tools / 'pregate.py').read_bytes()).hexdigest(),
        'receipt_wrapper_sha256': hashlib.sha256((tools / 'run_with_receipt.py').read_bytes()).hexdigest(),
        'x86_worktree': str(frozen),
        'native_worktree': source['native_worktree'],
        'x86_label': source['x86_label'], 'native_label': source['native_label'],
        'old_head_ed918e6a': 'NO PYTEST OR NATIVE DISPATCH; discarded preparation only'}
(evidence / 'plan.json').write_text(json.dumps(plan, indent=2), encoding='utf-8')
print('FINAL HEAD', head, 'scope paths', len(scope), 'leg A paths', len(leg_a), flush=True)
