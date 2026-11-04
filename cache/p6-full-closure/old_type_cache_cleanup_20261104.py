from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time

root = Path('C:/Users/NSDAA/CRYPTO').resolve(strict=True)
cache = (root / '.cache').resolve(strict=True)
scopes = ('continuation-20261024', 'p4-impl', 'review-p4')
out = cache / 'p6-full-closure/old-type-cache-cleanup-20261104.json'
cutoff = 1793750400000000000  # 2026-11-04T00:00:00Z
pattern = re.compile(r'(?:\.?mypy(?:[-_].*)?|bootstrap-mypy|import-linter)\Z')

def checked(path):
    resolved = path.resolve(strict=True)
    assert resolved.is_relative_to(cache) and resolved != cache
    assert resolved.relative_to(cache).parts[0] in scopes
    for item in (path, *path.parents):
        if item == cache:
            break
        info = item.lstat()
        assert not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400
    return path.lstat()

def inventory(folder):
    rows = []
    for parent, dirs, files in os.walk(folder, followlinks=False, onerror=lambda error: (_ for _ in ()).throw(error)):
        checked(Path(parent))
        for name in dirs:
            assert stat.S_ISDIR(checked(Path(parent) / name).st_mode)
        for name in files:
            path = Path(parent) / name
            info = checked(path)
            assert stat.S_ISREG(info.st_mode)
            if path.suffix not in {'.json', '.db'} and name not in {'.gitignore', 'CACHEDIR.TAG'}:
                raise ValueError('Unclassified child preserved: ' + path.relative_to(cache).as_posix())
            if info.st_mtime_ns >= cutoff:
                raise ValueError('Recent cache preserved: ' + folder.relative_to(cache).as_posix())
            data = path.read_bytes()
            rows.append({'path': path.relative_to(cache).as_posix(), 'bytes': info.st_size, 'mtime_ns': info.st_mtime_ns, 'sha256': hashlib.sha256(data).hexdigest(), 'git_oid': hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()})
    return sorted(rows, key=lambda row: row['path'])

def save(doc):
    temporary = out.with_suffix('.tmp')
    temporary.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
    for attempt in range(40):
        try:
            temporary.replace(out)
            return
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.05)

if sys.argv[1] == 'plan':
    assert not out.exists()
    result = subprocess.run(['rg', '--files', '--hidden', *[str(cache / scope) for scope in scopes], '-g', 'CACHEDIR.TAG'], cwd=root, capture_output=True, text=True, encoding='utf-8', check=False)
    assert result.returncode in {0, 1}
    selected, kept = [], []
    for name in result.stdout.splitlines():
        tag = Path(name)
        folder = tag.parent
        if not pattern.fullmatch(folder.name):
            continue
        checked(tag)
        assert tag.stat().st_size <= 4096
        if b'Signature: 8a477f597d28d172789f06886806bc55' not in tag.read_bytes():
            kept.append(folder.relative_to(cache).as_posix())
            continue
        try:
            rows = inventory(folder)
        except ValueError as error:
            kept.append(str(error))
            continue
        selected.append({'path': folder.relative_to(cache).as_posix(), 'files': rows})
    doc = {'state': 'PLANNED_OLD_GENERATED_TYPE_CACHES', 'directories': selected, 'files': sum(len(row['files']) for row in selected), 'bytes': sum(file['bytes'] for row in selected for file in row['files']), 'unclassified_or_recent_KEPT': kept, 'removed': [], 'local_deleted': False, 'selection': 'Only old named mypy/import-linter directories with standard CACHEDIR.TAG signature and exclusively generated JSON/DB/marker entries; every path, type, size, mtime and hash inventoried; no source/report/plan/evidence selected.'}
    save(doc)
elif sys.argv[1] == 'apply':
    doc = json.loads(out.read_text(encoding='utf-8'))
    assert doc['state'] == 'PLANNED_OLD_GENERATED_TYPE_CACHES' and not doc['local_deleted']
    for row in doc['directories']:
        folder = cache / row['path']
        checked(folder)
        assert pattern.fullmatch(folder.name) and inventory(folder) == row['files']
    for row in doc['directories']:
        folder = cache / row['path']
        resolved = folder.resolve(strict=True)
        checked(folder)
        assert resolved.is_relative_to(cache) and resolved.relative_to(cache).parts[0] in scopes
        assert pattern.fullmatch(folder.name) and inventory(folder) == row['files']
        shutil.rmtree(resolved)
        assert not folder.exists()
        doc['removed'].append(row['path'])
        save(doc)
    doc.update(state='REMOVED_OLD_GENERATED_TYPE_CACHES', local_deleted=True)
    save(doc)
else:
    raise ValueError('plan or apply')
print(json.dumps({key: doc[key] for key in ('state', 'files', 'bytes', 'local_deleted')}))
print(json.dumps({'directories': len(doc['directories']), 'kept': len(doc['unclassified_or_recent_KEPT'])}))
