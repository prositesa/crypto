"""Ordinary P5 working-carrier integration, preserving conflicting stages."""
from pathlib import Path
import importlib.util
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
area = Path('C:/Users/NSDAA/CRYPTO/.cache/integration/p5-continuity-20261124/core-typed-union')
spec = importlib.util.spec_from_file_location('g', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
before = '3a85bf7560f865c2abaf3fb5af1becf111519077'
incoming = 'c8f4aef259ce1c7d3cbb881007204fe839b36f25'
assert guard.git(root, 'rev-parse', 'HEAD') == before
assert not guard.git(root, 'status', '--porcelain')
assert not guard.git(root, 'diff', '1b6f8efa639002eb262e15287c3481e97032db7b', incoming, '--', 'src', 'tests')
area.mkdir(parents=True, exist_ok=False)
result = guard.runner(['git', '-C', str(root), 'merge', '--no-ff', '--no-commit', incoming], check=False)
(area / 'merge.stdout.txt').write_bytes(result.stdout)
(area / 'merge.stderr.txt').write_bytes(result.stderr)
conflicts = guard.git(root, 'diff', '--name-only', '--diff-filter=U').splitlines()
for path in conflicts:
    for stage in (1, 2, 3):
        data = guard.runner(['git', '-C', str(root), 'show', f':{stage}:{path}']).stdout
        (area / f'{Path(path).name}.stage{stage}').write_bytes(data)
assert result.returncode in (0, 1)
assert set(conflicts) <= {'docs/spec/mistakes-ledger.md', 'docs/HANDOFF.md'}, conflicts
(area / 'merge-state.json').write_text(json.dumps({
    'before': before, 'incoming': incoming, 'exit': result.returncode,
    'conflicts': conflicts, 'source_acceptance': False, 'phase_acceptance': False,
}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'exit': result.returncode, 'conflicts': conflicts}))
