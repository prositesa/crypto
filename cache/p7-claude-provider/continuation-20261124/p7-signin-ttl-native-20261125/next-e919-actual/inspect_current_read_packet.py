import ast
import hashlib
import json
from pathlib import Path

base = Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124')
packet = base / 'p7-e919-773-custody-20261125'
manifest_path = packet / 'MANIFEST.json'
manifest = json.loads(manifest_path.read_bytes())
assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == '7ea5152e505a7ff55ceec4c0c871ff80f52e53b590728daae2f290768540277a'
for name, digest in manifest['files'].items():
    assert hashlib.sha256((packet / name).read_bytes()).hexdigest() == digest
prior = base / 'p7-test2-ttl-disposition-samecheck-5327-20261125/native_readonly_probe.py'
current = packet / 'native_readonly_probe.py'
def normalized(path):
    tree = ast.parse(path.read_bytes())
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id in {'RUN', 'HEAD'}:
            node.value = ast.Constant(value=None)
    return ast.dump(tree, include_attributes=False)
assert normalized(prior) == normalized(current)
namespace = Path(manifest['namespace_source_path']).read_bytes()
assert hashlib.sha256(namespace).hexdigest() == manifest['namespace_source_sha256']
future = b'from __future__ import annotations\n'
body = current.read_bytes()
assert body.count(future) == 1
program = future + namespace + b'\n' + body.replace(future, b'', 1)
assert hashlib.sha256(program).hexdigest() == manifest['native_program_sha256']
assert len(program) == manifest['native_program_bytes'] <= 32000
assert manifest['run'].endswith('--role-77371db3c3972199d4e9775df026f5a7')
for old in (b'28065dcd', b'7376895', b'32238773'):
    assert old not in body and old not in (packet / 'capture_once.py').read_bytes()
result = {
    'manifest_path': str(manifest_path),
    'manifest_sha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
    'all_manifest_host_native_bytes_verified': True,
    'whole_native_AST_after_only_RUN_HEAD_normalization_equal_original': True,
    'assembled_program_sha256': hashlib.sha256(program).hexdigest(),
    'assembled_program_bytes': len(program),
    'original32000_limit_held': True,
    'actual_new_case_only_no_old280_literal_facts': True,
    'host_source_read_by_parent': True,
    'target_read_effect_or_next_native_authorized': False,
    'same_workflow_review_and_fresh_ROOT_ONE_pending': True,
}
out = Path(__file__).resolve().parent / 'CURRENT_READ_PACKET_PARENT.json'
assert not out.exists()
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'manifest': result['manifest_sha256']}))
