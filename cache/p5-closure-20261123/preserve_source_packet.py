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
if 'file' in value and 'files' not in value:
    # Observed one-file saved-join packet; retain the original manifest bytes.
    assert isinstance(value['file'], dict)
    value = {**value, 'files': [value['file']]}
if 'files' in value:
    rows = value['files']
    if isinstance(rows, list):
        # Observed E19 campaign schema: target/candidate/hash rows plus artifact rows.
        assert rows and all(isinstance(row, dict) and 'candidate' in row for row in rows)
        if all('sha256' in row for row in rows):
            source_rows = [{'path': row['candidate'], 'sha256': row['sha256']} for row in rows]
        else:
            # Observed native image-replay packet uses candidate_sha256 and evidence.
            assert all('candidate_sha256' in row and 'before_sha256' in row for row in rows)
            source_rows = [{'path': row['candidate'], 'sha256': row['candidate_sha256']} for row in rows]
            evidence = value['evidence']
            assert isinstance(evidence, list) and evidence
            assert all(isinstance(row, dict) and set(row) == {'path', 'sha256'} for row in evidence)
            source_rows += evidence
            for key in ('patch', 'inverse'):
                row = value[key]
                assert isinstance(row, dict) and {'path', 'sha256'} <= set(row)
                source_rows.append({'path': row['path'], 'sha256': row['sha256']})
        artifacts = value.get('artifacts', [])
        assert isinstance(artifacts, list)
        assert all(isinstance(row, dict) and set(row) == {'path', 'sha256'} for row in artifacts)
        source_rows += artifacts
        rows = {row['path']: row for row in source_rows}
        assert len(rows) == len(source_rows)
elif 'packet_files' in value:
    rows = value['packet_files']
elif 'files_to_adopt' in value:
    # Observed finite diagnostic schema: candidates plus confined artifact rows.
    candidates = value['files_to_adopt']
    artifacts = value['artifacts']
    assert isinstance(candidates, list) and candidates
    assert all(isinstance(row, dict) and {'target', 'candidate', 'sha256', 'before_sha256'} == set(row) for row in candidates)
    assert isinstance(artifacts, list) and artifacts
    assert all(isinstance(row, dict) and set(row) == {'path', 'sha256'} for row in artifacts)
    source_rows = [{'path': row['candidate'], 'sha256': row['sha256']} for row in candidates] + artifacts
    rows = {row['path']: row for row in source_rows}
    assert len(rows) == len(source_rows)
elif 'artifacts' in value:
    # Third observed packet schema: relative artifact names map directly to SHA.
    artifacts = value['artifacts']
    if isinstance(artifacts, dict):
        rows = {name: {'sha256': digest} for name, digest in artifacts.items()}
    else:
        # Observed outbox packet schema: a list of confined absolute path/hash rows.
        assert isinstance(artifacts, list) and artifacts
        assert all(isinstance(row, dict) and set(row) == {'path', 'sha256'} for row in artifacts)
        rows = {row['path']: row for row in artifacts}
        assert len(rows) == len(artifacts)
else:
    # Observed frozen ZIP manifest: relative names map to size and SHA rows.
    rows = value['members']
    if isinstance(rows, list):
        # Observed real-child ZIP schema: relative member path, byte count and hash.
        assert rows and all(isinstance(row, dict) and set(row) == {'path', 'sha256', 'bytes'} for row in rows)
        converted = {row['path']: {'sha256': row['sha256'], 'bytes': row['bytes']} for row in rows}
        assert len(converted) == len(rows)
        rows = converted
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
    if 'size' in row:
        assert type(row['size']) is int and row['size'] == len(data)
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
