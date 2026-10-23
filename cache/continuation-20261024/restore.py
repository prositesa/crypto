from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

root = Path('C:/Users/NSDAA/CRYPTO')
out = root / '.cache/continuation-20261024'
packet = json.loads((out / 'recovery.json').read_text(encoding='utf-8'))
source = Path(packet['source'])
assert subprocess.check_output(['git', 'branch', '--show-current'], cwd=root).decode().strip() == packet['branch']
tracked = set(subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', packet['head']], cwd=root).decode().splitlines())
for name, expected in packet['files'].items():
    assert hashlib.sha256((source / name).read_bytes()).hexdigest() == expected, name
    dest = root / name
    if name in tracked:
        before = subprocess.check_output(['git', 'show', f'{packet["head"]}:{name}'], cwd=root)
        # Git stores LF; Windows may have checked the same source out with CRLF.
        assert dest.read_bytes().replace(b'\r\n', b'\n') == before.replace(b'\r\n', b'\n'), name
    else:
        assert not dest.exists(), name
with zipfile.ZipFile(out / 'original-uncommitted-code.zip') as z:
    for name, expected in packet['files'].items():
        data = z.read(name)
        assert hashlib.sha256(data).hexdigest() == expected
        dest = root / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
assert all(hashlib.sha256((root / p).read_bytes()).hexdigest() == h for p, h in packet['files'].items())
packet['restored_to'] = str(root)
packet['restored_exact_files'] = len(packet['files'])
(out / 'restore.json').write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print(f'Restored {len(packet["files"])} files byte-exact into canonical checkout. Source untouched.')
