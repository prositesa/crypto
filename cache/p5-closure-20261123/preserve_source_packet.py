"""Preserve observed manifest schemas; validate the whole packet before writes."""
from pathlib import Path
import hashlib
import json
import re
import sys

assert len(sys.argv) == 4
manifest = Path(sys.argv[1]).resolve(strict=True)
expected = sys.argv[2]
destination = Path(sys.argv[3]).resolve(strict=True)
assert re.fullmatch('[a-f0-9]{64}', expected)
raw = manifest.read_bytes()
assert hashlib.sha256(raw).hexdigest() == expected
value = json.loads(raw)
if 'files' in value:
    rows = value['files']
else:
    # Third observed packet schema: relative artifact names map directly to SHA.
    artifacts = value['artifacts']
    assert isinstance(artifacts, dict)
    rows = {name: {'sha256': digest} for name, digest in artifacts.items()}
assert isinstance(rows, dict) and rows
pending = []
names = set()
for name, row in rows.items():
    if isinstance(row, str):
        # Observed files schema: absolute or relative source name maps to its SHA.
        row = {'sha256': row}
    assert isinstance(name, str) and isinstance(row, dict)
    assert re.fullmatch('[a-f0-9]{64}', row['sha256'])
    declared = Path(row['path']) if 'path' in row else manifest.parent / name
    assert not declared.is_symlink()
    source = declared.resolve(strict=True)
    relative = source.relative_to(manifest.parent)
    assert not source.is_symlink() and source.is_file()
    target = destination / relative
    target.resolve().relative_to(destination)
    assert relative not in names
    names.add(relative)
    data = source.read_bytes()
    assert hashlib.sha256(data).hexdigest() == row['sha256']
    if 'bytes' in row:
        assert type(row['bytes']) is int and row['bytes'] == len(data)
    assert not target.exists() or target.read_bytes() == data
    pending.append((target, data))
assert manifest.read_bytes() == raw
manifest_target = destination / manifest.name
assert not manifest_target.exists() or manifest_target.read_bytes() == raw
for target, data in pending:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    assert hashlib.sha256(target.read_bytes()).hexdigest() == hashlib.sha256(data).hexdigest()
manifest_target.write_bytes(raw)
print(json.dumps(dict(manifest_sha256=expected, verified_files=len(pending), destination=str(destination), all_files_validated_before_copy=True)))
