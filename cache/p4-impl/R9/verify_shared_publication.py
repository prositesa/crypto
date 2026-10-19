"""Compare only the existing shared memory/evidence with fetched GitHub state."""
import hashlib
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[3]
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
targets = {
    'claude-memory/MEMORY.md': memory / 'MEMORY.md',
    'claude-memory/project_ai-trader-desktop.md': memory / 'project_ai-trader-desktop.md',
    'router/manifest.json': root / '.cache/sync-router/manifest.json',
    'cache/p4-impl/R9/verification.json': root / '.cache/p4-impl/R9/verification.json',
    'cache/p4-impl/R9/mutation-equivalences.json': root / '.cache/p4-impl/R9/mutation-equivalences.json',
    'cache/p4-impl/R9/guard-mutation-equivalences.json': root / '.cache/p4-impl/R9/guard-mutation-equivalences.json',
    'cache/p4-impl/R9/acceptance-review.json': root / '.cache/p4-impl/R9/acceptance-review.json',
    'cache/p4-impl/R9/linux-mutation-review.json': root / '.cache/p4-impl/R9/linux-mutation-review.json',
    'cache/linux-gate/P4-R9/run-0002/summary.json': root / '.cache/linux-gate/P4-R9/run-0002/summary.json',
}
rows = []
for name, path in targets.items():
    result = subprocess.run(['git', 'show', 'origin/sync-state:' + name], cwd=root,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    local = path.read_bytes()
    rows.append({'path':name,'remote_exists':result.returncode == 0,
        'byte_identical':result.returncode == 0 and result.stdout == local,
        'local_sha256':hashlib.sha256(local).hexdigest(),
        'remote_sha256':hashlib.sha256(result.stdout).hexdigest() if result.returncode == 0 else None})
print(json.dumps(rows, indent=2))
