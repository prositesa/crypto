"""Remove only unused, clean preparations superseded before any test dispatch."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess

repo = Path('C:/Users/NSDAA/CRYPTO')
root = (repo / '.claude/worktrees/fz-codex').resolve()
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
expected = {
    'pr213-x86-ed918e6a': 'ed918e6a788e4b7cb883f0c67667586134b50530',
    'pr213-native-ed918e6a': 'ed918e6a788e4b7cb883f0c67667586134b50530',
    'pr213-x86-46d0c4cd': '46d0c4cd82bab8546820e7f4d668b545b1a2ab45',
    'pr213-native-46d0c4cd': '46d0c4cd82bab8546820e7f4d668b545b1a2ab45',
}
def git(*args, cwd=repo, check=True):
    return subprocess.run(['git', '-C', str(cwd), *args], check=check, env=env,
                          capture_output=True, text=True, encoding='utf-8')
registered = [Path(line[9:]).resolve() for line in git('worktree', 'list', '--porcelain').stdout.splitlines()
              if line.startswith('worktree ')]
removed = []
for name, head in expected.items():
    path = (root / name).resolve()
    assert path.parent == root and path.name == name
    if not path.exists():
        continue
    assert git('rev-parse', 'HEAD', cwd=path).stdout.strip() == head
    assert not git('status', '--porcelain', cwd=path).stdout.strip()
    assert git('symbolic-ref', '-q', 'HEAD', cwd=path, check=False).returncode == 1
    gitdir = Path(git('rev-parse', '--absolute-git-dir', cwd=path).stdout.strip())
    assert not (gitdir / 'locked').exists()
    markers = gitdir / 'receipt-runs'
    assert not markers.exists() or not any(markers.iterdir())
    assert not any(other != path and path in other.parents for other in registered)
    logs = path / '.cache/linux-gate'
    assert not logs.exists() or not any(logs.rglob('receipt.json')), 'a run exists; archive it separately'
    git('merge-base', '--is-ancestor', head, 'origin/claude/tool-tb-short')
    git('worktree', 'remove', '--force', str(path))
    assert not path.exists()
    removed.append({'path': str(path), 'head': head, 'status': 'UNRUN preparation; source preserved in PR ancestry'})
out = repo / '.cache/integration/pr213-20261123/unused-preparations-cleanup.json'
out.write_text(json.dumps({'utc': datetime.now(timezone.utc).isoformat(), 'removed': removed}, indent=2), encoding='utf-8')
print('Removed', len(removed), 'unused preparation worktrees; active native source untouched')
