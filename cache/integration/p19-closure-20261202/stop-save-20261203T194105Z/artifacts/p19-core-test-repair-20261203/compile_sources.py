"""Compile source and literal child text without importing or executing either."""

import ast
import hashlib
import json
from pathlib import Path


root = Path("C:/Users/NSDAA/.codex/worktrees/phase19-core-content-join/CRYPTO")
paths = (
    "tests/unit/store/test_existing_core_terminal_io.py",
    "tests/unit/store/test_existing_core_open.py",
    "tests/unit/service/test_existing_core_startup.py",
)
proof: dict[str, object] = {"mode": "STATIC_COMPILE_ONLY", "files": {}}
pins = {}
child_count = 0
for name in paths:
    payload = (root / name).read_bytes()
    tree = ast.parse(payload, filename=name)
    compile(tree, name, "exec")
    pins[name] = hashlib.sha256(payload).hexdigest()
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "_CHILD" for target in node.targets
        ):
            child = ast.literal_eval(node.value)
            assert isinstance(child, str)
            compile(child, "<existing-core-terminal-io>", "exec")
            proof["embedded_child_sha256"] = hashlib.sha256(child.encode("utf-8")).hexdigest()
            child_count += 1
assert child_count == 1
proof["files"] = pins
proof["source_files_compiled"] = len(paths)
proof["embedded_children_compiled"] = child_count
proof["product_imported_or_executed"] = False
Path(__file__).with_name("compile-proof.json").write_text(
    json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n"
)
print(json.dumps(proof, indent=2))
