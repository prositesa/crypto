from pathlib import Path
import hashlib
import json

cache = Path('C:/Users/NSDAA/CRYPTO/.cache')
path = cache / 'p6-full-closure/old-type-cache-cleanup-20261104.json'
original = path.read_bytes()
doc = json.loads(original)
assert not doc['local_deleted']
backup = path.with_name('old-type-cache-plan-before-git-pins-20261104.json')
assert not backup.exists()
backup.write_bytes(original)
for group in doc['directories']:
    for row in group['files']:
        current = cache / row['path']
        info = current.stat()
        assert info.st_size == row['bytes'] and info.st_mtime_ns == row['mtime_ns']
        data = current.read_bytes()
        assert hashlib.sha256(data).hexdigest() == row['sha256']
        row['git_oid'] = hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()
assert path.read_bytes() == original
path.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'files': doc['files'], 'bytes': doc['bytes'], 'directories': len(doc['directories']), 'first_paths': [row['path'] for row in doc['directories'][:8]]}))
