"""Archive and remove only this session's terminal, detached PR213 run worktrees."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

repo = Path('C:/Users/NSDAA/CRYPTO')
root = (repo / '.claude/worktrees/fz-codex').resolve()
evidence = repo / '.cache/integration/pr213-20261123'
receipts = repo / '.cache/integration/receipts'
env = {**os.environ, 'GIT_OPTIONAL_LOCKS': '0'}
label = sys.argv[1]
assert label in {'MUT-PR213-NO-TB-20261123-B', 'QUAL-PR213-CURRENT-20261123-B',
                 'NATIVE-PR213-CURRENT-20261123-B'}
receipt = json.loads((receipts / f'{label}.json').read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
path = Path(receipt['worktree']).resolve()
assert path.parent == root and path.name.startswith('pr213-')

def git(*args, cwd=repo, check=True):
    return subprocess.run(['git', '-C', str(cwd), *args], check=check, env=env,
                          capture_output=True, text=True, encoding='utf-8')
assert path.exists()
assert git('rev-parse', 'HEAD', cwd=path).stdout.strip() == receipt['before']['head']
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
archive = repo / f'.cache/integration/run-logs/pr213-20261123/{label}.zip'
archive.parent.mkdir(parents=True, exist_ok=True)
assert not archive.exists()
with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as output:
    for item in files:
        output.write(item, item.relative_to(logs).as_posix())
with zipfile.ZipFile(archive) as saved:
    assert saved.testzip() is None
    assert all(saved.read(item.relative_to(logs).as_posix()) == item.read_bytes() for item in files)
summary = path / f'.cache/linux-gate/{label}/run-0001/summary.json'
if summary.exists():
    (evidence / f'{label}.summary.json').write_bytes(summary.read_bytes())
    if label.startswith('NATIVE-'):
        parsed = json.loads(summary.read_text(encoding='utf-8'))
        assert parsed['complete'] and parsed['router']['removed']
git('worktree', 'remove', '--force', str(path))
assert not path.exists()
record = {'utc': datetime.now(timezone.utc).isoformat(), 'label': label,
          'head': receipt['before']['head'], 'source_identity': receipt['identity'],
          'worktree_removed': str(path), 'archive': str(archive), 'files': len(files),
          'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest()}
(evidence / f'{label}.cleanup.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
print(label, 'logs verified and archived; own terminal worktree removed')
