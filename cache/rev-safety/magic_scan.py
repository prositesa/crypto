import ast
from pathlib import Path

ROOT = Path(r"C:\Users\NSDAA\CRYPTO\src")
ALLOWED = {0, 1, -1}
hits = []
for path in sorted(ROOT.rglob("*.py")):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    # names assigned at module level with a constant RHS are "named constants"
    named = set()
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            for sub in ast.walk(node.value if node.value is not None else node):
                named.add(id(sub))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            if node.value in ALLOWED or id(node) in named:
                continue
            hits.append((path.relative_to(ROOT).as_posix(), node.lineno, node.value))
for h in hits:
    print(h)
print(len(hits), "numeric literals outside module-level constant definitions")
