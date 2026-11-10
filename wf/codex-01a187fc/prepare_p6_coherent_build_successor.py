from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
Q = B / 'current-coherent-6a24'
old = B / 'si9b_build.py'
raw = old.read_bytes()
sha = lambda data: hashlib.sha256(data).hexdigest()
assert sha(raw) == '5909a127bc847e55d8b50a462c5e585d9f34ef96a1b3bed3a8393f9866c91d60'
pg = json.loads((Q / 'RESULT.json').read_bytes())
assert pg['exit'] == 0 and pg['source_all2512_RAW_before_after_exact']
assert pg['head'] == '6a24ad4ec53d908c5345bc4bbd90e0e052621267'
text = raw.decode('utf-8')
replacements = [
    ('HEAD = "8e96edfe40701ad4d4504073d46d5d563a830023"', 'HEAD = "6a24ad4ec53d908c5345bc4bbd90e0e052621267"'),
    ('UPLOAD = OUT_DIR / "si9b-upload" / "trader-vps-si9b-arm64.tar"', 'UPLOAD = OUT_DIR / "si9b-upload-6a24ad4e" / "trader-vps-si9b-arm64.tar"'),
    ('RECORD_DIR = CANON / ".cache" / "p6-full-closure" / "claude-si9-operating-inventory-20261109" / "route-b"', 'RECORD_DIR = CANON / ".cache" / "p6-full-closure" / "claude-si9-operating-inventory-20261109" / "route-b" / "current-coherent-6a24" / "image-build"'),
    ('"format": "claude.si9-route-b-image-build.v1",', '"format": "root.si9-route-b-coherent-image-build.v1",'),
    ('"run": 2,', '"run": 1,'),
    ('"run1": "UNQUALIFIED, see route-b/IMAGE_BUILD_RUN1_NOTE.txt",', '"historical_builder_run1": "Original8e attempt UNQUALIFIED; route-b/IMAGE_BUILD_RUN1_NOTE.txt retained unchanged",'),
]
for before, after in replacements:
    assert text.count(before) == 1, before
    text = text.replace(before, after, 1)
old_ast = ast.parse(raw.decode('utf-8'))
new_ast = ast.parse(text)
old_functions = {node.name: ast.dump(node, include_attributes=False) for node in old_ast.body if isinstance(node, ast.FunctionDef)}
new_functions = {node.name: ast.dump(node, include_attributes=False) for node in new_ast.body if isinstance(node, ast.FunctionDef)}
assert old_functions == new_functions
inverse = text
for before, after in reversed(replacements):
    assert inverse.count(after) == 1
    inverse = inverse.replace(after, before, 1)
assert inverse == raw.decode('utf-8')
N = Q / 'image-build'
assert not N.exists()
N.mkdir()
driver = N / 'si9b_build.py'
driver.write_text(text, encoding='utf-8', newline='\n')
proof = {
    'status': 'PREPARED_ONLY_NOT_EXECUTED_NOT_RELEASED_BUILD',
    'source_head': pg['head'],
    'old_driver_sha256': sha(raw),
    'successor_driver_sha256': sha(driver.read_bytes()),
    'all_existing_functions_AST_exact': True,
    'whole_text_inverse_exact': True,
    'only_changes': ['Exact current source HEAD', 'Unique upload directory; original transport basename held', 'Unique build record directory', 'Truthful current-attempt metadata; old attempt preserved historical'],
    'new_frozen_worktree': str(R / '.claude/worktrees/run-si9b-image-6a24ad4e'),
    'new_work': str(R / '.cache/claude-85437152/si9b-image-6a24ad4e'),
    'new_tar': str(R / '.cache/router/trader-vps-0.2.1-si9b-6a24ad4e-arm64.tar'),
    'new_upload': str(R / '.cache/router/si9b-upload-6a24ad4e/trader-vps-si9b-arm64.tar'),
    'execution_hold': 'Root requires actual current affected architecture/input checks before build, strict all-source physical boundary proof, original reviewed package-layer equality, before/after image/context/source identities. No PG/native/emulation override.',
    'not_done': ['No new context/build/image/tar/census/R8', 'No transport/RouterOS/device/operator ACK/role effects', 'No whole phase acceptance'],
}
(N / 'SUCCESSOR_PREPARATION.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
assert old.read_bytes() == raw
print(json.dumps({'status': proof['status'], 'driver_sha256': proof['successor_driver_sha256'], 'proof_sha256': sha((N / 'SUCCESSOR_PREPARATION.json').read_bytes()), 'function_count_unchanged': len(old_functions)}))
