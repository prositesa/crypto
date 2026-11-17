from pathlib import Path
import ast
import hashlib
import json

P = Path(__file__).parent
tree = ast.parse((P / "DISPATCHER.py").read_text(encoding="utf-8"))
pins = next(ast.literal_eval(node.value) for node in tree.body
            if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "ORIGINAL" for target in node.targets))
source = Path("C:/Users/NSDAA/CRYPTO/_wf/claude-85437152")
rows = {}
for name, expected in pins.items():
    original = (source / name).read_bytes()
    assert hashlib.sha256(original).hexdigest() == expected
    destination = P / name
    if destination.exists():
        assert destination.read_bytes() == original
    else:
        destination.write_bytes(original)
    assert (source / name).read_bytes() == original
    rows[name] = {"sha256": expected, "bytes": len(original), "original_unchanged": True}
(P / "FIXED_TOOLS.json").write_bytes((json.dumps(rows, indent=2) + "\n").encode("utf-8"))
print(json.dumps(rows))
