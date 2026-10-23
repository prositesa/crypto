"""Pin a clean committed KR1 tree; every gate output belongs under source/.cache."""

import hashlib
import json
from pathlib import Path
import subprocess
import tarfile

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BRANCH = ROOT / '.claude/worktrees/codex-kr1-risk'
EVIDENCE = ROOT / '.cache/continuation-20261024/kr1'
HEAD = '5d09ebaba521e510c129a076eb8201296853ca1d'

def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=BRANCH,
                          check=True, text=True, capture_output=True).stdout.strip()

assert git('rev-parse', 'HEAD') == HEAD
assert not git('status', '--porcelain'), 'Archive only a clean branch.'
destination = EVIDENCE / ('gate-' + HEAD[:9])
destination.mkdir()
archive = destination / 'source.tar'
git('archive', '--format=tar', '--output=' + str(archive), HEAD)
source = destination / 'source'
source.mkdir()
with tarfile.open(archive) as handle:
    handle.extractall(source, filter='data')
assert not (source / '.git').exists()
assert not (source / 'gate-run.log').exists()
files = {
    path.relative_to(source).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
    for path in sorted(source.rglob('*')) if path.is_file()
}
tracked = git('ls-tree', '-r', '--name-only', HEAD).splitlines()
assert sorted(files) == sorted(tracked)
kr1_paths = git('diff', '--name-only', '37abf264b', '68bdaa5a7', '--', '*.py').splitlines()
kr1_pins = {path: files[path] for path in kr1_paths}
for path in kr1_paths:
    assert hashlib.sha256((BRANCH / path).read_bytes()).hexdigest() == files[path]
    # The merge must leave the reviewed KR1 files byte-identical to its preceding checkpoint.
    prior = subprocess.run(['git', '-c', 'core.fsmonitor=false', 'show', '68bdaa5a7:' + path],
                           cwd=BRANCH, check=True, capture_output=True).stdout
    assert hashlib.sha256(prior).hexdigest() == files[path]
manifest = {
    'commit': HEAD,
    'merged_pr4_commit': '8025cb995fd5da109425f8a49fedd76681cacad9',
    'archive': str(archive),
    'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
    'source': str(source),
    'tracked_file_count': len(files),
    'tracked_sha256': files,
    'kr1_python_sha256': kr1_pins,
    'kr1_files_unchanged_by_merge': True,
    'stdout': str(source / '.cache/kr1-gate-console.log'),
    'gate_logs': str(source / '.cache/linux-gate/KR1'),
    'git_directory': 'absent, by design; provenance is this external archive manifest',
    'gate_started': False,
}
(destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
(source / '.cache').mkdir()
print(json.dumps({key: value for key, value in manifest.items()
                  if key not in {'tracked_sha256', 'kr1_python_sha256'}}, indent=2))
