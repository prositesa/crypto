"""Restore the exact already-released public R3 server and enforce its private boundary."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json
import zipfile

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
area = canon / '.cache/integration/p5-continuity-20261124/p6-prerequisite-19/public-scope-correction'
area.mkdir(exist_ok=False)

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard = module('g', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
scope = module('scope', root / '.cache/p5-closure-20261123/public_scope_guard.py')
before = '30b9211b9bba0162f1fcb179df5a1dbf6ede08f6'
assert guard.git(root, 'rev-parse', 'HEAD') == before
assert not guard.git(root, 'status', '--porcelain')
path = 'src/trader/sys/service/server.py'
base = guard.runner(['git', '-C', str(root), 'show', '950fe93850eb3d9f0fc892f4267dcc178c6a78e7:' + path]).stdout
bad = (root / path).read_bytes()
(area / 'original-30b-server.py.txt').write_bytes(bad)
assert hashlib.sha256(base).hexdigest() == '8281cd990f350e08105e23fa6e879de133d087b7910c5901b37eb1a175984084'
try:
    scope.require_private_suffix(base, bad)
except ValueError as error:
    assert error.args == ('UNRELEASED_BRAIN_SUFFIX',)
    original_rejected = True
else:
    raise AssertionError('Original concrete scope violation was not refused')
delivery = canon / '.cache/integration/p6-core-trade-adapter-01a20b61/r3-delivery'
manifest = json.loads((delivery / 'MANIFEST.json').read_text(encoding='utf-8'))
with zipfile.ZipFile(delivery / 'core-public-trade-r3.zip') as archive:
    assert archive.testzip() is None
    approved = archive.read(path)
    review_bytes = archive.read('independent-review.json')
    review = json.loads(review_bytes)
assert hashlib.sha256(approved).hexdigest() == manifest['server_sha256'] == 'f50194f237cfd348a53f202ef786707b9041def2642abc506fef4acf98c5b30a'
assert hashlib.sha256(review_bytes).hexdigest() == 'e2652be9ff6a71a59f0b0f37ed13e458ba48525a68380788ab915694b82b1058'
assert review['findings'] == []
scope.require_private_suffix(base, approved)
assert b'brain_current_status' not in approved and b'CurrentStatusOwner' not in approved
ast.parse(approved, filename=path)
(root / path).write_bytes(approved)
assert guard.git(root, 'diff', '--name-only').splitlines() == [path]
proof = {
    'status': 'EXACT_REVIEWED_PUBLIC_R3_PRIVATE_950_SUFFIX_PRESERVED', 'before': before,
    'source_path': path, 'approved_sha256': hashlib.sha256(approved).hexdigest(),
    'root_private_base_sha256': hashlib.sha256(base).hexdigest(),
    'public_component_review': 'CLOSED0_SOURCE_ONLY e2652be9',
    'automated_scope_control': {'actual30b_before': 'REFUSED_UNRELEASED_BRAIN_SUFFIX', 'approved_r3_after': 'PASS'},
    'guard_builder': 'adopt_p6_bounded_19 now checks the same private boundary BEFORE any apply',
    'remaining': 'F4 public dependency closure still absent; no runtime/combined/source acceptance.',
    'phase_acceptance': False,
}
(area / 'scope-correction-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': proof['status'], 'remaining': proof['remaining']}))
