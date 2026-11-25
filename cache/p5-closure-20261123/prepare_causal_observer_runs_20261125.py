"""Complete each owned frozen preparation before starting the next one."""
from pathlib import Path
import subprocess
import sys

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
folder = root / '.cache/p5-causal-observer-runs-d62a92-20261125'
workflow = root / '.cache/p5-closure-20261123/workflow_protection_cost_baseline.py'
for suffix in ('NEW4', 'B', 'NB'):
    command = [sys.executable, '-I', '-X', 'utf8', str(workflow), 'prepare', str(folder / (suffix + '.json'))]
    result = subprocess.run(command, check=False)
    print(f'PREPARE {suffix} exit={result.returncode}', flush=True)
    if result.returncode:
        raise SystemExit(result.returncode)
