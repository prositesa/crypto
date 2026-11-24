"""Archive the retained Git input beside its checkout so existing sync excludes the copy."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import tempfile
import zipfile

canon = Path('C:/Users/NSDAA/CRYPTO')
path = canon / '.cache/integration/public-market-20261124/final-qualification-source.json'
original = path.read_bytes()
plan = json.loads(original)
source = Path(plan['source'])
archive = source.with_suffix('.zip')
assert source.resolve().is_relative_to(canon.resolve()) and not archive.exists()
spec = importlib.util.spec_from_file_location('receipt', canon / '_wf/claude-85437152/run_with_receipt.py')
assert spec and spec.loader
receipt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(receipt)
before = receipt.ident(source)
assert receipt.unchanged(plan['identity'], before)
names = subprocess.run(['git', '-C', str(source), 'ls-files', '-z'], check=True,
    capture_output=True, timeout=30).stdout.decode('utf-8').strip('\0').split('\0')
with tempfile.NamedTemporaryFile(prefix='public-input-', suffix='.zip.partial',
    dir=source.parent, delete=False) as stream:
    temporary = Path(stream.name)
    subprocess.run(['git', '-C', str(source), 'archive', '--format=zip', plan['head']],
                   stdout=stream, check=True, timeout=45)
    stream.flush()
    os.fsync(stream.fileno())
with zipfile.ZipFile(temporary) as saved:
    assert saved.testzip() is None
    members = {name for name in saved.namelist() if not name.endswith('/')}
    assert members == set(names)
    for name in members:
        relative = PurePosixPath(name)
        assert not relative.is_absolute() and '..' not in relative.parts
        actual = source / name
        assert actual.is_file() and not actual.is_symlink() and not actual.is_junction()
        assert saved.read(name) == actual.read_bytes(), name
assert receipt.unchanged(before, receipt.ident(source))
os.link(temporary, archive)  # Atomic create-if-absent; never replace another artifact.
temporary.unlink()
plan['input_archive'] = {'path': str(archive), 'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
    'files': len(names), 'grade': 'VERIFIED_PINNED_INPUT_NOT_QUALIFICATION'}
assert path.read_bytes() == original
path.write_text(json.dumps(plan, indent=2), encoding='utf-8')
print(json.dumps(plan['input_archive']), flush=True)
