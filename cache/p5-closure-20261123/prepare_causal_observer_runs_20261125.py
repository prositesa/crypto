"""Complete each owned frozen preparation before starting the next one."""
from pathlib import Path
import subprocess
import sys

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
assert len(sys.argv) in (1, 2)
folder = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv) == 2 else root / '.cache/p5-causal-observer-runs-d62a92-20261125'
assert folder.parent == root / '.cache'
assert folder.name.startswith(('p5-causal-observer-runs-', 'p5-measured-cause-runs-', 'p5-codec-lineage-runs-', 'p5-detached-event-runs-', 'p5-protection-job-runs-', 'p5-setting-model-runs-', 'p5-dispatch-intake-runs-', 'p5-physical-observer-runs-', 'p5-query-capture-runs-', 'p5-checkpoint-own-full-runs-', 'p5-history-delivery-runs-', 'p5-query-evidence-runs-'))
workflow = root / '.cache/p5-closure-20261123/workflow_protection_cost_baseline.py'
suffixes = ('B', 'NB') if folder.name.startswith(('p5-protection-job-runs-', 'p5-physical-observer-runs-', 'p5-checkpoint-own-full-runs-')) else ('NEW4', 'B', 'NB')
if folder.name.startswith('p5-query-evidence-runs-'):
    suffixes = ('CODEC', 'NEW4', 'LIFE', 'B', 'NB')
for suffix in suffixes:
    command = [sys.executable, '-I', '-X', 'utf8', str(workflow), 'prepare', str(folder / (suffix + '.json'))]
    result = subprocess.run(command, check=False)
    print(f'PREPARE {suffix} exit={result.returncode}', flush=True)
    if result.returncode:
        raise SystemExit(result.returncode)
