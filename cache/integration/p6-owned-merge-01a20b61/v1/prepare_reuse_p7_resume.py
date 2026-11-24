"""Resume a byte-identical partial cache preparation at its exact equality oracle."""

from pathlib import Path


ROOT = Path("C:/Users/NSDAA/CRYPTO/.cache/integration/p6-owned-merge-01a20b61/v1")
original = (ROOT / "reuse_p7_native55_repairs.py").read_text(encoding="utf-8")
changes = [
    ('if OUT.exists():\n    raise RuntimeError("Preserve prior P7 adoption preparation")\n', 'if not OUT.is_dir():\n    raise RuntimeError("Expected the preserved partial P7 preparation")\n'),
    ('OUT.mkdir()\nrows = {}\n', 'rows = {}\n'),
    ('        target.write_bytes(content)\n', '        write_exact(target, content)\n'),
    ('    target.write_bytes(patch)\n', '    write_exact(target, patch)\n'),
    ('and len(node.comparators) == 1 and ast.unparse(node.comparators[0]) == "control.ROLE_REQUIRED_SOURCE"', 'and len(node.comparators) == 1 and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq) and ast.unparse(node.comparators[0]) == "control.ROLE_REQUIRED_SOURCE"'),
]
for old, new in changes:
    if original.count(old) != 1:
        raise RuntimeError("Expected exact preparation repair anchor")
    original = original.replace(old, new, 1)
helper = '''
def write_exact(target, content):
    if target.exists():
        if target.read_bytes() != content:
            raise RuntimeError("Partial cache content differs; preserve it")
    else:
        target.write_bytes(content)


'''
anchor = 'manifest = json.loads(manifest_path.read_text(encoding="utf-8"))\n'
if original.count(anchor) != 1:
    raise RuntimeError("Expected the original measured manifest read")
original = original.replace(anchor, helper + anchor, 1)
target = ROOT / "reuse_p7_native55_repairs_resume.py"
if target.exists():
    raise RuntimeError("Preserve previous resume program")
target.write_bytes(original.encode())
print(str(target))
