from pathlib import Path
import json
import os
import shutil
import stat

root = Path('C:/Users/NSDAA/CRYPTO').resolve(strict=True)
container = root / 'pytest-of-NSDAA'
target = container / 'pytest-0'
assert target.resolve(strict=True) == root / 'pytest-of-NSDAA/pytest-0'
assert list(container.iterdir()) == [target]
assert len(list(target.iterdir())) == 15
assert all(path.name.startswith('test_') and path.is_dir() for path in target.iterdir())
rows = []
for parent, dirs, files in os.walk(target, followlinks=False, onerror=lambda error: (_ for _ in ()).throw(error)):
    for path in (Path(parent), *[Path(parent) / name for name in dirs + files]):
        info = path.lstat()
        assert path.resolve(strict=True).is_relative_to(target)
        assert not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400
    for name in files:
        path = Path(parent) / name
        rows.append({'path': path.relative_to(root).as_posix(), 'bytes': path.stat().st_size})
report = root / '.cache/p6-full-closure/cache-prune-planner-20261104/OWN-FIRST-FAILED-FIXTURES-CLEANUP.json'
assert not report.exists()
doc = {'state': 'OWN_HERMETIC_TEST_FIXTURES_ONLY', 'target': str(target), 'files': len(rows), 'bytes': sum(row['bytes'] for row in rows), 'paths': rows, 'reason': 'All15 isolated Git/ZIP DATA fixture directories were created by Root test61677 on2026-11-04 21:30 local; process completed15FAIL and source/first-failure evidence retained. No real project branch or user credential was used by fixtures.', 'deleted': False}
report.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')

def retry(function, path, _error):
    current = Path(path)
    assert current.resolve(strict=True).is_relative_to(target)
    assert not getattr(current.lstat(), 'st_file_attributes', 0) & 0x400
    current.chmod(stat.S_IWRITE | stat.S_IREAD)
    function(path)

assert target.resolve(strict=True).is_relative_to(root) and target.name == 'pytest-0'
shutil.rmtree(target, onexc=retry)
assert not target.exists()
container.rmdir()
doc.update(deleted=True)
report.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: doc[key] for key in ('state', 'files', 'bytes', 'deleted')}))
