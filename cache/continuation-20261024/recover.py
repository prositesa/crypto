from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

root = Path('C:/Users/NSDAA/CRYPTO')
source = root / '.claude/worktrees/project-status-remaining-dd262f'
out = root / '.cache/continuation-20261024'

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', '-C', str(source), *args])

tracked = git('diff', '--name-only', '-z').decode().strip('\0').split('\0')
new = git('ls-files', '--others', '--exclude-standard', '-z', '--', 'src', 'tests').decode().strip('\0').split('\0')
paths = sorted(set(p for p in tracked + new if p))
assert paths and all(p.startswith(('src/', 'tests/')) for p in paths), paths
manifest = {p: hashlib.sha256((source / p).read_bytes()).hexdigest() for p in paths}
packet = {'source': str(source), 'branch': git('branch', '--show-current').decode().strip(),
          'head': git('rev-parse', 'HEAD').decode().strip(), 'files': manifest,
          'untracked_pytest_directory': 'preserved in original location; not transferred or deleted'}
assert packet['branch'] == 'claude/project-status-remaining-dd262f'
archive = out / 'original-uncommitted-code.zip'
assert not archive.exists(), 'Recovery archive already exists; do not overwrite'
with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
    for name in paths:
        z.writestr(name, (source / name).read_bytes())
with zipfile.ZipFile(archive) as z:
    assert set(z.namelist()) == set(paths)
    assert all(hashlib.sha256(z.read(p)).hexdigest() == h for p, h in manifest.items())
(out / 'original-tracked.patch').write_bytes(git('diff', '--binary', 'HEAD'))
(out / 'original-status.txt').write_bytes(git('status', '--short', '--branch'))
packet['archive_sha256'] = hashlib.sha256(archive.read_bytes()).hexdigest()
(out / 'recovery.json').write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
assert all(hashlib.sha256((source / p).read_bytes()).hexdigest() == h for p, h in manifest.items())
print(f'Verified recovery archive: {len(paths)} code/test files, {packet["head"]}')
