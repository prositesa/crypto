from pathlib import Path
import json
import os
import stat

root = Path('C:/Users/NSDAA/CRYPTO').resolve(strict=True)
cache = (root / '.cache').resolve(strict=True)
scopes = ('continuation-20261024', 'p4-impl', 'review-p4')
names = {'.mypy_cache', '.ruff_cache', '.pytest_cache', '__pycache__'}
protected = {'.git', '.ssh', 'sshkeys', 'credentials', 'secrets', 'vault'}
found = []

def check(path):
    actual = path.resolve(strict=True)
    info = path.lstat()
    if not actual.is_relative_to(cache) or actual == cache:
        raise ValueError('Outside canonical project cache')
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
        raise ValueError('Linked/reparse cache path: ' + str(path))
    return info

def error(exc):
    raise exc

for scope in scopes:
    start = cache / scope
    check(start)
    for parent, dirs, files in os.walk(start, followlinks=False, onerror=error):
        check(Path(parent))
        for name in list(dirs):
            child = Path(parent) / name
            check(child)
            if name.casefold() in protected:
                dirs.remove(name)
            elif name in names:
                entries = []
                valid = True
                for inner, children, bodies in os.walk(child, followlinks=False, onerror=error):
                    check(Path(inner))
                    for part in children:
                        check(Path(inner) / part)
                    for body in bodies:
                        path = Path(inner) / body
                        info = check(path)
                        allowed = (name == '__pycache__' and path.suffix == '.pyc') or (
                            name == '.mypy_cache' and (path.suffix in {'.db', '.json'} or body in {'.gitignore', 'CACHEDIR.TAG'})
                        ) or (name in {'.ruff_cache', '.pytest_cache'} and body in {'.gitignore', 'CACHEDIR.TAG', 'README.md', 'nodeids', 'lastfailed', 'stepwise'})
                        if not allowed or not stat.S_ISREG(info.st_mode):
                            valid = False
                        entries.append({'path': path.relative_to(cache).as_posix(), 'bytes': info.st_size, 'mtime_ns': info.st_mtime_ns})
                found.append({'path': child.relative_to(cache).as_posix(), 'kind': name, 'classified': valid, 'files': entries})
                dirs.remove(name)
doc = {'state': 'INVENTORY_ONLY_NO_DELETION', 'scopes': scopes, 'directories': found}
out = cache / 'p6-full-closure/old-generated-cache-inventory-20261104.json'
out.write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
valid = [row for row in found if row['classified']]
print(json.dumps({'directories': len(found), 'classified': len(valid), 'files': sum(len(row['files']) for row in valid), 'bytes': sum(file['bytes'] for row in valid for file in row['files']), 'by_kind': {kind: sum(len(row['files']) for row in valid if row['kind'] == kind) for kind in sorted(names)}}))
