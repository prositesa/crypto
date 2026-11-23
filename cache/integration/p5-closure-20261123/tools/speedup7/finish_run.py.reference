"""Archive one terminal P5 run and remove only its verified owned frozen worktree."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

repo = Path('C:/Users/NSDAA/CRYPTO')
workspace = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO').resolve()
label = sys.argv[1]
assert label.startswith(('DIAG-P5-', 'PRE-P5-', 'P5-')) or label == 'NATIVE-SEL51B-6c383c93-B'
receipts = repo / '.cache/integration/receipts'
outer = json.loads((receipts / f'{label}.json').read_text(encoding='utf-8'))
assert outer['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
path = Path(outer['worktree']).resolve()
allowed = (path.parent == (workspace / '.cache').resolve() and path.name.startswith('p5-'))
if label == 'NATIVE-SEL51B-6c383c93-B':
    allowed = path == (repo / '.claude/worktrees/fz-claude/nat51-6c383c93').resolve()
assert allowed, 'worktree outside this task explicit owned paths'
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
def git(*args, cwd=repo, check=True):
    return subprocess.run(['git', '-C', str(cwd), *args], check=check, env=env,
                          capture_output=True, text=True, encoding='utf-8')
assert git('rev-parse', 'HEAD', cwd=path).stdout.strip() == outer['before']['head']
assert not git('status', '--porcelain', cwd=path).stdout.strip()
assert git('symbolic-ref', '-q', 'HEAD', cwd=path, check=False).returncode == 1
gitdir = Path(git('rev-parse', '--absolute-git-dir', cwd=path).stdout.strip())
assert not (gitdir / 'locked').exists()
assert not any((gitdir / 'receipt-runs').iterdir())
registered = [Path(line[9:]).resolve() for line in git('worktree', 'list', '--porcelain').stdout.splitlines()
              if line.startswith('worktree ')]
assert not any(other != path and path in other.parents for other in registered)
logs = path / '.cache/linux-gate'
files = sorted(item for item in logs.rglob('*') if item.is_file())
assert files
dest = repo / '.cache/integration/run-logs/p5-closure-20261123'
dest.mkdir(parents=True, exist_ok=True)
archive = dest / f'{label}.zip'
assert not archive.exists(), 'preserve existing archive and investigate duplicate cleanup'
with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as output:
    for item in files:
        output.write(item, item.relative_to(logs).as_posix())
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None
    assert all(saved.read(item.relative_to(logs).as_posix()) == item.read_bytes() for item in files)
evidence = repo / '.cache/integration/p5-closure-20261123'
summary = path / f'.cache/linux-gate/{label}/run-0001/summary.json'
if summary.exists():
    (evidence / f'{label}.summary.json').write_bytes(summary.read_bytes())
git('worktree', 'remove', '--force', str(path))
assert not path.exists()
result = {'utc': datetime.now(timezone.utc).isoformat(), 'label': label, 'head': outer['before']['head'],
          'archive': str(archive), 'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
          'files': len(files), 'worktree_removed': str(path), 'source_identity': outer['identity']}
(evidence / f'{label}.cleanup.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(label, 'terminal logs byte-verified, archived; owned frozen worktree removed')
