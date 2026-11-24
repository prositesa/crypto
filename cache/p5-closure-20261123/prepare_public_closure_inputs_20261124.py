"""Read exact released inputs and current/base bytes before contextual adoption."""
from pathlib import Path
import hashlib
import importlib.util
import json
import zipfile

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
worker = root / '.cache/p5-workers/public-closure'
canon = Path('C:/Users/NSDAA/CRYPTO')
delivery = canon / '.cache/integration/p6-phase-join-01a20b61/p5-public-closure-v3'
area = canon / '.cache/integration/p5-public-closure-20261124'
manifest = json.loads((delivery / 'MANIFEST.json').read_text(encoding='utf-8'))
assert hashlib.sha256((delivery / 'MANIFEST.json').read_bytes()).hexdigest() == 'b137f6974080648e5d147ae7e52e1ad863f8a4ccea3640a6a7920d1e251d0e20'
spec = importlib.util.spec_from_file_location('g', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
base = manifest['public_base_comparison_only']
incoming = manifest['source_head']
assert guard.git(worker, 'rev-parse', 'HEAD') == 'f18795715d37c6c7e41c5d64eb71ffd055b1c4d1'
assert not guard.git(worker, 'status', '--porcelain')
inputs = area / 'input-bytes'
inputs.mkdir(exist_ok=True)
rows = {}
with zipfile.ZipFile(delivery / 'PUBLIC-CLOSURE.zip') as archive:
    assert archive.testzip() is None
    for path, expected in manifest['files'].items():
        if path == 'tests/hardening/h3/test_write_paths.py':
            continue
        target = guard.runner(['git', '-C', str(worker), 'show', incoming + ':' + path]).stdout
        assert len(target) == expected['bytes'] and hashlib.sha256(target).hexdigest() == expected['sha256']
        assert archive.read('source/' + path) == target
        current_path = worker / path
        try:
            current = current_path.read_bytes()
        except FileNotFoundError:
            current = None
        base_listing = guard.git(worker, 'ls-tree', base, '--', path)
        original = None if not base_listing else guard.runner(['git', '-C', str(worker), 'show', base + ':' + path]).stdout
        original_sha = None if original is None else hashlib.sha256(original).hexdigest()
        assert original_sha == expected['base6b_sha256']
        if original is not None:
            assert archive.read('base6b/' + path) == original
        prefix = path.replace('/', '__')
        for suffix, data in (('current', current), ('base', original), ('incoming', target)):
            if data is not None:
                output = inputs / (prefix + '.' + suffix + '.txt')
                if output.exists():
                    assert output.read_bytes() == data, 'Preserve divergent input evidence'
                else:
                    output.write_bytes(data)
        action = ('already_equal' if current == target else 'simple_delta' if current == original else
                  'new_file' if current is None and original is None else 'contextual_three_way')
        rows[path] = {'action': action, 'base_sha256': original_sha,
                      'current_sha256': None if current is None else hashlib.sha256(current).hexdigest(),
                      'incoming_sha256': expected['sha256'], 'incoming_git_blob': expected['git_blob']}
for evidence in manifest['evidence'].values():
    path = Path(evidence['path'])
    assert hashlib.sha256(path.read_bytes()).hexdigest() == evidence['sha256']
(area / 'input-comparison.json').write_text(json.dumps({'base':base,'incoming':incoming,'rows':rows},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'actions':{kind:[p for p,row in rows.items() if row['action']==kind]
                                  for kind in sorted({row['action'] for row in rows.values()})}},indent=2))
