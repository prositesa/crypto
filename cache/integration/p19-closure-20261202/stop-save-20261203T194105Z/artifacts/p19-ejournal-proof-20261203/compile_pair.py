"""Compile the exact two-file EJ offer as text; never import or execute it."""

import ast
import hashlib
import json
from pathlib import Path


root = Path("C:/Users/NSDAA/.codex/worktrees/e4de/CRYPTO/.cache/p19-ejournal-e4de")
expected = {
    "src/trader/execution/ejournal.py":
        "f0e9fbe4225bb5683160659cfd2f819a14f2e58f8d50688c2f2990096bbd5900",
    "tests/unit/execution/test_ejournal.py":
        "fb905fce11e14592001e93c808d91d7275a8a9fa211f94f6edec3dbaf616e008",
}
proof: dict[str, object] = {
    "base": "958f6847f3c6cb059a8d7c045bdb1d857b21419c",
    "offer": "fa61e223b686724824447f76f87fee598af7cbcb",
    "mode": "STATIC_COMPILE_ONLY",
    "product_imported_or_executed": False,
}
pins = {}
children = []
for name, expected_sha in expected.items():
    payload = (root / name).read_bytes()
    digest = hashlib.sha256(payload).hexdigest()
    assert digest == expected_sha, (name, digest, expected_sha)
    tree = ast.parse(payload, filename=name)
    compile(tree, name, "exec")
    pins[name] = digest
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "_CHILD" for target in node.targets
        ):
            child = ast.literal_eval(node.value)
            assert isinstance(child, str)
            compile(child, "<ejournal-child>", "exec")
            children.append(hashlib.sha256(child.encode("utf-8")).hexdigest())
assert not children
proof["files"] = pins
proof["source_files_compiled"] = len(pins)
proof["embedded_children"] = children
Path(__file__).with_name("compile-proof.json").write_text(
    json.dumps(proof, indent=2) + "\n", encoding="utf-8", newline="\n"
)
print(json.dumps(proof, indent=2))
