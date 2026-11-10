from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
P = B / 'current-coherent-6a24/postserve-repair/r2'
old = B / 'si9b_build.py'
raw = old.read_bytes()
sha = lambda value: hashlib.sha256(value).hexdigest()
assert sha(raw) == '5909a127bc847e55d8b50a462c5e585d9f34ef96a1b3bed3a8393f9866c91d60'
pg = json.loads((P / 'current-pregate/RESULT.json').read_bytes())
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
assert pg['head'] == 'c4cfe1240b2c5b312c74fb33971c76d1290e5776'
text = raw.decode('utf-8')
replacements = [
 ('HEAD = "8e96edfe40701ad4d4504073d46d5d563a830023"', 'HEAD = "c4cfe1240b2c5b312c74fb33971c76d1290e5776"'),
 ('UPLOAD = OUT_DIR / "si9b-upload" / "trader-vps-si9b-arm64.tar"', 'UPLOAD = OUT_DIR / "si9b-upload-c4cfe124" / "trader-vps-si9b-arm64.tar"'),
 ('RECORD_DIR = CANON / ".cache" / "p6-full-closure" / "claude-si9-operating-inventory-20261109" / "route-b"', 'RECORD_DIR = CANON / ".cache" / "p6-full-closure" / "claude-si9-operating-inventory-20261109" / "route-b" / "current-coherent-6a24" / "postserve-repair" / "r2" / "image-build"'),
 ('"format": "claude.si9-route-b-image-build.v1",', '"format": "root.si9-route-b-current-c4-image-build.v1",'),
 ('"run": 2,', '"run": 1,'),
 ('"run1": "UNQUALIFIED, see route-b/IMAGE_BUILD_RUN1_NOTE.txt",', '"historical_builder_run1": "Original8e attempt UNQUALIFIED; route-b/IMAGE_BUILD_RUN1_NOTE.txt retained unchanged",'),
]
for before, after in replacements:
    assert text.count(before) == 1
    text = text.replace(before, after, 1)
def functions(value):
    return {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(value).body if isinstance(node, ast.FunctionDef)}
assert functions(raw.decode('utf-8')) == functions(text)
inverse = text
for before, after in reversed(replacements):
    assert inverse.count(after) == 1
    inverse = inverse.replace(after, before, 1)
assert inverse == raw.decode('utf-8')
N = P / 'image-build'
assert not N.exists()
N.mkdir()
driver = N / 'si9b_build.py'
driver.write_text(text, encoding='utf-8', newline='\n')
proof = {'status': 'PREPARED_ONLY_NOT_EXECUTED_NOT_RELEASED', 'head': pg['head'], 'tree': pg['tree'], 'old_driver_sha256': sha(raw), 'new_driver_sha256': sha(driver.read_bytes()), 'whole_text_inverse_exact': True, 'all6functions_AST_exact': len(functions(text)) == 6, 'changes': ['Exact current HEAD', 'Unique current upload and record directories', 'Truthful current attempt metadata'], 'old52a_tar_and_unused6a24_driver_preserved': True, 'hold': 'Actual bounded current failed/input controls must succeed first. BUILD ONLY, no emulated test/product import, no transport or router act. Current all2512RAW before/after required, same reviewed606 package layer and locked retained4wheels. Output requires corrected S1 static census, finite native/table/KIT rebind; no phase credit.'}
assert proof['all6functions_AST_exact']
(N / 'SUCCESSOR_PREPARATION.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
