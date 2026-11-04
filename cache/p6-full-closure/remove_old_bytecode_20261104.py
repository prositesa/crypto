from pathlib import Path
import datetime
import hashlib
import json
import stat
import sys
import time

root = Path('C:/Users/NSDAA/CRYPTO').resolve(strict=True)
cache = (root / '.cache').resolve(strict=True)
folder = cache / 'p6-full-closure'
report = folder / 'old-bytecode-cleanup-20261104.json'
cutoff = datetime.datetime(2026, 11, 4, tzinfo=datetime.timezone.utc).timestamp() * 1e9
allowed = {'continuation-20261024', 'p4-impl', 'review-p4'}

def check(path):
    relative = path.relative_to(cache)
    assert relative.parts[0] in allowed and '__pycache__' in relative.parts
    for part in (path, *path.parents):
        if part == cache:
            break
        info = part.lstat()
        assert not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400
    assert path.resolve(strict=True).is_relative_to(cache)
    info = path.lstat()
    assert stat.S_ISREG(info.st_mode) and path.suffix == '.pyc' and info.st_mtime_ns < cutoff
    return info

def save(doc):
    temporary = report.with_suffix('.tmp')
    temporary.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
    for attempt in range(40):
        try:
            temporary.replace(report)
            break
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.05)

if sys.argv[1] == 'plan':
    assert not report.exists()
    inventory = json.loads((folder / 'old-generated-cache-inventory-20261104.json').read_text(encoding='utf-8'))
    selected = []
    for group in inventory['directories']:
        if not group['classified'] or group['kind'] != '__pycache__':
            continue
        if not all(file['mtime_ns'] < cutoff for file in group['files']):
            continue
        for file in group['files']:
            path = cache / file['path']
            info = check(path)
            assert info.st_size == file['bytes'] and info.st_mtime_ns == file['mtime_ns']
            data = path.read_bytes()
            selected.append({**file, 'sha256': hashlib.sha256(data).hexdigest(), 'git_oid': hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()})
    doc = {'state': 'PLANNED_OLD_REGENERABLE_BYTECODE', 'files': len(selected), 'bytes': sum(row['bytes'] for row in selected), 'paths': selected, 'removed': [], 'local_deleted': False, 'scope': sorted(allowed), 'reason': 'Python-generated .pyc files only inside old __pycache__ directories; latest modified before 2026-11-04 UTC. No source, report, plan, ZIP, manifest or unique evidence selected.'}
    save(doc)
elif sys.argv[1] == 'apply':
    doc = json.loads(report.read_text(encoding='utf-8'))
    assert doc['state'] == 'PLANNED_OLD_REGENERABLE_BYTECODE' and not doc['local_deleted']
    removed = set(doc['removed'])
    for row in doc['paths']:
        path = cache / row['path']
        if row['path'] in removed:
            assert not path.exists()
            continue
        info = check(path)
        assert info.st_size == row['bytes'] and info.st_mtime_ns == row['mtime_ns']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row['sha256']
    for row in doc['paths']:
        if row['path'] in removed:
            continue
        path = cache / row['path']
        info = check(path)
        assert info.st_size == row['bytes'] and info.st_mtime_ns == row['mtime_ns']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row['sha256']
        path.unlink()
        doc['removed'].append(row['path'])
        save(doc)
    doc.update(state='REMOVED_OLD_REGENERABLE_BYTECODE', local_deleted=True)
    save(doc)
else:
    raise ValueError('plan or apply')
print(json.dumps({key: doc[key] for key in ('state', 'files', 'bytes', 'local_deleted')}))
