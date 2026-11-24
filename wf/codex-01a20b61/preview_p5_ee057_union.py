"""Read-only current bounded-cohort merge preview; no checkout or index mutation."""
from pathlib import Path
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-phase-join-01a20b61'
P6 = '59016bd750c82c31467cf7a4bf73207fda908a67'
P5 = 'ee05750bfe1078b8bce462c4900438214456d9d4'
O = C / '.cache/integration/p6-phase-join-01a20b61/p5-ee057-union-preview-v1'

def git(*args):
    return subprocess.check_output(['git', '-C', str(R), *args])

if O.exists() or git('rev-parse', 'HEAD').decode().strip() != P6 or git('status', '--porcelain'):
    raise RuntimeError('Require unused evidence and unchanged clean bounded carrier')
before = git('ls-files', '-s')
O.mkdir(parents=True)
p = subprocess.run(['git', '-C', str(R), 'merge-tree', '--write-tree', '--name-only', '--no-messages', P5, P6], capture_output=True)
(O / 'merge-tree.stdout.txt').write_bytes(p.stdout)
(O / 'merge-tree.stderr.txt').write_bytes(p.stderr)
if p.returncode not in (0, 1):
    raise RuntimeError('Merge-tree error; preserve raw evidence')
lines = p.stdout.decode().splitlines()
tree = lines[0]
if len(tree) != 40 or any(c not in '0123456789abcdef' for c in tree):
    raise RuntimeError('Unexpected tree')
conflicts = sorted(set(filter(None, lines[1:])))
if git('ls-files', '-s') != before or git('rev-parse', 'HEAD').decode().strip() != P6 or git('status', '--porcelain'):
    raise RuntimeError('Checkout or index identity changed')
result = {
    'format': 'p5.p6.object-only-union-preview.v2', 'P5': P5, 'P6': P6,
    'merge_base': git('merge-base', P5, P6).decode().strip(), 'preview_tree': tree,
    'exit': p.returncode, 'conflict_paths': conflicts,
    'checkout_index_branches_unchanged': True, 'runtime_launched': False,
    'candidate_or_phase_acceptance': False,
    'limits': 'Current bounded590 source only; Source16 final watch, Graph8 and e367 are separate unjoined branches. P5 five-path transient-NONE repair is still active. This does not authorize overwriting active paths or final qualification.'
}
(O / 'RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'P5': P5, 'P6': P6, 'exit': p.returncode, 'conflicts': conflicts, 'sha256': hashlib.sha256((O / 'RESULT.json').read_bytes()).hexdigest()}))
