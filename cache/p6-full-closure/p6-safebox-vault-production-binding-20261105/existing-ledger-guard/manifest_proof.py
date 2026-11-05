"""Deterministic TW1 projection, not importing or executing frozen tests."""
import hashlib
import json
import subprocess
import tomllib
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).parent
rel = 'src/trader_safebox/data/MANIFEST.toml'
original = (root / rel).read_bytes()
saved = out / 'originals' / rel
saved.parent.mkdir(parents=True, exist_ok=True)
if saved.exists():
    assert saved.read_bytes() == original
else:
    saved.write_bytes(original)
sha = lambda data: hashlib.sha256(data).hexdigest()
parsed = tomllib.loads(original.decode('utf-8'))
old_rows = {row['path']: row for row in parsed['file']}
assert len(old_rows) == len(parsed['file'])
newline = b'\r\n' if b'\r\n' in original else b'\n'
new_test = 'tests/safebox/test_existing_state_startup.py'
assert new_test not in old_rows
entry = newline + newline.join([b'[[file]]', ('path = "' + new_test + '"').encode(), b'kind = "FILE"', ('sha256 = "' + sha((out / 'files' / new_test).read_bytes()) + '"').encode(), b''])
baseline = original + entry
remedy = original
for name in ['src/trader_safebox/ledger.py', 'src/trader_safebox/sbx.py']:
    assert old_rows[name]['kind'] == 'FILE'
    marker = ('path = "' + name + '"').encode()
    start = remedy.index(marker)
    end = remedy.find(b'[[', start)
    if end == -1:
        end = len(remedy)
    block = remedy[start:end]
    old_sha = old_rows[name]['sha256'].encode()
    assert block.count(old_sha) == 1
    replacement = sha((out / 'files' / name).read_bytes()).encode()
    remedy = remedy[:start] + block.replace(old_sha, replacement) + remedy[end:]
remedy += entry
target = out / 'files' / rel
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(remedy)
baseline_path = out / 'baseline-variant' / rel
baseline_path.parent.mkdir(parents=True, exist_ok=True)
baseline_path.write_bytes(baseline)
found = set()
skip = {'__pycache__', '.pytest_cache', '.mypy_cache', '.ruff_cache'}
for home in ['src/trader_safebox', 'tests/safebox', 'tests/invariants']:
    found.update(path.relative_to(root).as_posix() for path in (root / home).rglob('*') if path.is_file() and skip.isdisjoint(path.relative_to(root).parts) and path.suffix != '.pyc')
expected = (found | {'deps/locks/safebox.lock', new_test}) - {rel}
proof = {'claim': '7295f1cb8c97bc9baeb772b21cd27d6a5f07a37b confirmed published origin/main containment BEFORE manifest edit', 'original_sha256': sha(original), 'expected_files': len(expected), 'variants': {}}
for label, raw in [('baseline', baseline), ('remedy', remedy)]:
    document = tomllib.loads(raw.decode('utf-8'))
    rows = {row['path']: row for row in document['file']}
    assert len(rows) == len(document['file']) and set(rows) == expected
    wrong = {}
    for name, row in rows.items():
        path = out / 'files' / name
        data = path.read_bytes() if label == 'remedy' and path.exists() else (out / 'files' / new_test).read_bytes() if name == new_test else (root / name).read_bytes()
        if row['sha256'] != sha(data):
            wrong[name] = sha(data)
    assert not wrong, wrong
    for name, old in old_rows.items():
        candidate = dict(rows[name])
        if label == 'remedy' and name in {'src/trader_safebox/ledger.py', 'src/trader_safebox/sbx.py'}:
            candidate['sha256'] = old['sha256']
        assert candidate == old
    assert rows[new_test]['kind'] == 'FILE' and set(rows[new_test]) == {'path', 'kind', 'sha256'}
    for key in parsed:
        if key != 'file':
            assert parsed[key] == document[key]
    proof['variants'][label] = {'sha256': sha(raw), 'exact_set': True, 'all_SHA_exact': True, 'all_original_row_metadata_kinds_and_dependency_closure_preserved': True}
(out / 'TW1_MANIFEST_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
