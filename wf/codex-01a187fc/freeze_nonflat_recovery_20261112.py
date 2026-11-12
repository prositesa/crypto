from __future__ import annotations

import ast
import hashlib
import json
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
r = pathlib.Path("C:/Users/NSDAA/CRYPTO")
w = r / ".claude/worktrees/p5-paper-nonflat-recovery"
n = r / ".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/nonflat-recovery-v1"
base = "04e44aca2cf5d8800bfcb067523dabd0cea14058"
source = "src/trader/sys/service/paper_recovery.py"
test = "tests/unit/service/test_native_paper_nonflat_recovery.py"


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=w)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


old = ast.parse(git("show", base + ":" + source).decode("utf-8"))
new = ast.parse((w / source).read_text(encoding="utf-8"))
old_functions = {
    x.name: x for x in old.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef))
}
new_functions = {
    x.name: x for x in new.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef))
}
joined = new_functions["_joined_flat_census"]
kept = []
removed = 0
replaced = 0
for node in joined.body:
    if (
        isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "has_filled_history"
    ):
        removed += 1
        continue
    if (
        isinstance(node, ast.If)
        and isinstance(node.test, ast.Name)
        and node.test.id == "has_filled_history"
    ):
        assert len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If)
        node = node.orelse[0]
        replaced += 1
    kept.append(node)
assert (removed, replaced) == (1, 1)
joined.body = kept
for name, original in old_functions.items():
    assert ast.dump(original) == ast.dump(new_functions[name]), name

held = {}
for path in (
    "src/trader/risk/paper_prepared.py",
    "tests/unit/service/test_native_paper_operating_recovery.py",
):
    original = git("show", base + ":" + path)
    actual = (w / path).read_text(encoding="utf-8").encode("utf-8")
    assert original == actual, path
    held[path] = digest(actual)

tree = ast.parse((w / test).read_text(encoding="utf-8"))
selectors = [
    test + "::" + x.name
    for x in tree.body
    if isinstance(x, ast.FunctionDef) and x.name.startswith("test_")
]
assert len(selectors) == 7
assert selectors == json.loads((n / "new_selectors.json").read_text(encoding="utf-8"))
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "parametrize":
        assert node.args and isinstance(node.args[0], ast.Constant)
        assert "request" not in [part.strip() for part in node.args[0].value.split(",")]

paths = [source, test, "AGENTS.md", "docs/spec/mistakes-ledger.md", "docs/HANDOFF.md"]
packet = n / "frozen-source-v2"
packet.mkdir(exist_ok=False)
files = {}
for path in paths:
    data = (w / path).read_bytes()
    dest = packet / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    files[path] = {
        "raw_sha256": digest(data),
        "git_normalized_sha256": digest(data.replace(b"\r\n", b"\n")),
    }
proof = {
    "status": "SOURCE_IMPLEMENTED_SUPPLIER_INTEGRATION_UNQUALIFIED",
    "base": base,
    "claim": git("rev-parse", "HEAD").decode().strip(),
    "files": files,
    "original_functions_ast_inverse_exact": sorted(old_functions),
    "new_functions": sorted(set(new_functions) - set(old_functions)),
    "held_inputs": held,
    "selectors": selectors,
    "cases": 16,
    "runtime": "UNRUN",
    "statics": "compile/Ruff/format PASS; Mypy INCOMPLETE only two absent authentic supplier imports",
    "integration_v2_sha256": digest((n / "claude-integration-v2/integration.patch").read_bytes()),
    "native_nonflat_reopen": "PENDING genuine producer plus Claude receiver completion integration; no fabricated fixture",
    "protected_git_metadata_only": git("rev-parse", base + ":deploy/router/bootstrap.toml").decode().strip(),
}
out = json.dumps(proof, indent=2, sort_keys=True).encode() + b"\n"
(packet / "PROOF.json").write_bytes(out)
print(json.dumps({"proof": str(packet / "PROOF.json"), "sha256": digest(out), "source": files[source], "test": files[test]}))
