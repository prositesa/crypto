"""Static verification only; no production/test imports or child execution."""
import ast
import hashlib
import json
from pathlib import Path

root = Path(__file__).absolute().parent
result = {"kind": "STATIC_ONLY_NOT_ACCEPTANCE", "files": {}, "controls": 55}
for path in sorted((root / "proposed").rglob("*.py")):
    data = path.read_bytes()
    tree = ast.parse(data.decode("utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize" and node.args and isinstance(node.args[0], ast.Constant):
            assert "request" not in {name.strip() for name in node.args[0].value.split(",")}
    result["files"][path.relative_to(root).as_posix()] = {"sha256": hashlib.sha256(data).hexdigest(), "ast": "PASS"}
pins = json.loads((root / "source-pins.json").read_text(encoding="utf-8"))
for name, pin in pins.items():
    source = root / "current-source" / name
    if not source.exists():
        source = root / "original" / name
    assert hashlib.sha256(source.read_bytes()).hexdigest() == pin
assert len(set(json.loads((root / "expected-controls.json").read_text(encoding="utf-8")))) == 55
(root / "static-evidence.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result, indent=2))
