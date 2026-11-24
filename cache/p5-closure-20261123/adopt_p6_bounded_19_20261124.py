"""Apply only the exact released prerequisite patch, keeping unrelated P6 source out."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon / '.cache/integration/p5-continuity-20261124/p6-prerequisite-19'
manifest_path = canon / '.cache/integration/p6-phase-join-01a20b61/p5-current-boundaries-v2/SOURCE-BOUNDARIES.json'
delivery = json.loads(manifest_path.read_text(encoding='utf-8'))
assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == '8e43a0e40b86faa54ddb7377655d63337ec6b924e970cc6c4082c422a5e231de'
paths = sorted(delivery['bounded_ready_source_paths'])
spec = importlib.util.spec_from_file_location('g', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
before = '950fe93850eb3d9f0fc892f4267dcc178c6a78e7'
base = 'ee05750bfe1078b8bce462c4900438214456d9d4'
incoming = '59016bd750c82c31467cf7a4bf73207fda908a67'
assert delivery['source_head'] == incoming and len(paths) == 19
assert guard.git(root, 'rev-parse', 'HEAD') == before
assert not guard.git(root, 'status', '--porcelain')
assert not guard.git(root, 'diff', base, before, '--', *paths)
assert all(p.startswith(('src/', 'tests/')) and '..' not in Path(p).parts for p in paths)
scope_spec = importlib.util.spec_from_file_location('scope_guard', root / '.cache/p5-closure-20261123/public_scope_guard.py')
scope_guard = importlib.util.module_from_spec(scope_spec)
scope_spec.loader.exec_module(scope_guard)
server_path = 'src/trader/sys/service/server.py'
incoming_server = guard.runner(['git', '-C', str(root), 'show', incoming + ':' + server_path]).stdout
scope_guard.require_private_suffix((root / server_path).read_bytes(), incoming_server)
area.mkdir(parents=True, exist_ok=False)
patch = guard.runner(['git', '-C', str(root), 'diff', '--full-index', '--binary', base, incoming, '--', *paths]).stdout
assert patch and patch.count(b'diff --git ') == 19
patch_path = area / 'released-19.full-index.patch'
patch_path.write_bytes(patch)
(area / 'before.json').write_text(json.dumps({
    'head': before, 'base': base, 'incoming': incoming,
    'owner_manifest_sha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
    'patch_sha256': hashlib.sha256(patch).hexdigest(), 'paths': paths,
    'excluded': 'Every other P6 path, including Gate/helper/Kernel/activeSource17/IMAGE/watch.',
}, indent=2) + '\n', encoding='utf-8')
guard.runner(['git', '-C', str(root), 'apply', '--check', str(patch_path)])
guard.runner(['git', '-C', str(root), 'apply', '--index', str(patch_path)])
assert set(guard.git(root, 'diff', '--cached', '--name-only').splitlines()) == set(paths)
assert not guard.git(root, 'diff', '--name-only')
proof = {}
for path, expected in delivery['bounded_ready_source_paths'].items():
    raw = (root / path).read_bytes()
    assert len(raw) == expected['bytes'] and hashlib.sha256(raw).hexdigest() == expected['sha256']
    blob = guard.git(root, 'rev-parse', ':' + path)
    assert blob == expected['git_blob']
    if path.endswith('.py'):
        ast.parse(raw, filename=path)
    proof[path] = {'git_blob': blob, 'sha256': expected['sha256'], 'bytes': len(raw)}
guard.runner(['git', '-C', str(root), 'diff', '--cached', '--check'])
(area / 'adopted-source-proof.json').write_text(json.dumps({
    'status': 'EXACT_19_OWNER_RELEASED_BYTES_STAGED_ONLY', 'before': before, 'incoming': incoming,
    'paths': proof, 'all_other_paths_unchanged': True, 'syntax': 'AST_GREEN18_PYTHON',
    'runtime': 'UNRUN', 'full_static': 'PENDING', 'combined_review': 'PENDING', 'phase_acceptance': False,
}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': 'EXACT19_STAGED', 'runtime': False, 'phase_acceptance': False}))
