"""Development-only AST/tool audit. Never imports or executes candidate product/tests."""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = Path("C:/Users/NSDAA/CRYPTO")
FROZEN = ROOT.parent.parent / "b6-composed-acceptance"
FROZEN_SHA = "d833af9424d2fcff733771436a54714d7bbe8019546030241daa7491006793e6"
NAMES = ("scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate_brain_composed.py")


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def label(node: ast.AST) -> str:
    if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
        return node.name
    if isinstance(node, ast.AnnAssign):
        return ast.unparse(node.target)
    return dump(node)


class Inverse(ast.NodeTransformer):
    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        if node.name == "brain_composed_native_findings":
            kept = []
            for item in node.body:
                # New statements occur within the existing case loop, handled recursively.
                kept.append(item)
            node.body = kept
        return self.generic_visit(node)

    def visit_If(self, node: ast.If) -> ast.AST | None:
        if isinstance(node.test, ast.Call) and ast.unparse(node.test.func) == "_brain_composed_security_refused":
            assert not node.orelse
            return None
        return self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign) -> ast.AST | None:
        if len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "attacker":
            return None
        return self.generic_visit(node)

    def visit_Expr(self, node: ast.Expr) -> ast.AST | None:
        if isinstance(node.value, ast.Call) and ast.unparse(node.value.func) == "workers.add" and "attacker" in ast.unparse(node):
            return None
        return self.generic_visit(node)

    def visit_Set(self, node: ast.Set) -> ast.AST:
        node.elts = [self.visit(value) for value in node.elts if not (
            isinstance(value, ast.Constant) and value.value in {
                "security", "tests/unit/deploy/brain_security_controls.py"
            }
        )]
        return node

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        if ast.unparse(node.left) == "len(workers)" and "_BRAIN_COMPOSED_SECURITY_WORKER_COUNT" in ast.unparse(node):
            node.comparators[0] = ast.parse(
                "_BRAIN_COMPOSED_CASE_COUNT * _BRAIN_COMPOSED_WORKER_COUNT", mode="eval"
            ).body
        return self.generic_visit(node)

    def visit_Dict(self, node: ast.Dict) -> ast.AST:
        pairs = [(key, value) for key, value in zip(node.keys, node.values, strict=True) if not (
            isinstance(key, ast.Constant) and key.value == "security"
        )]
        node.keys = [key for key, _value in pairs]
        node.values = [value for _key, value in pairs]
        for index, key in enumerate(node.keys):
            if isinstance(key, ast.Constant) and key.value == "stdin_sha256" and ast.unparse(node.values[index]) == "hashlib.sha256(b'synthetic-stdin').hexdigest()":
                node.values[index] = ast.parse('"5" * 64', mode="eval").body
        return self.generic_visit(node)


def prepared_count(tree: ast.Module) -> int:
    total = 0
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith("test_"):
            continue
        count = 1
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call) or ast.unparse(decorator.func) != "pytest.mark.parametrize":
                continue
            values = decorator.args[1]
            assert isinstance(values, (ast.List, ast.Tuple))
            count *= len(values.elts)
            for keyword in decorator.keywords:
                if keyword.arg == "ids":
                    assert isinstance(keyword.value, ast.List) and len(keyword.value.elts) == len(values.elts)
        total += count
    return total


frozen_raw = (FROZEN / "MANIFEST.json").read_bytes()
assert sha(frozen_raw) == FROZEN_SHA
frozen = json.loads(frozen_raw)
frozen_rows = {row["path"]: row for row in frozen["source_paths"]}
proof = {}
checks = []
for name in NAMES:
    old_raw, new_raw = ((ROOT / folder / name).read_bytes() for folder in ("before", "source"))
    assert sha(old_raw) == frozen_rows[name]["after_sha256"]
    old, new = ast.parse(old_raw), ast.parse(new_raw)
    original = {label(node): node for node in old.body}
    candidate = {label(node): node for node in new.body}
    inverse = Inverse().visit(copy.deepcopy(new))
    assert isinstance(inverse, ast.Module)
    inverted = {label(node): node for node in inverse.body}
    changed = [key for key, node in original.items() if dump(node) != dump(candidate[key])]
    not_held = [key for key, node in original.items() if dump(node) != dump(inverted[key])]
    assert not not_held, (name, not_held)
    proof[name] = {
        "before_sha256": sha(old_raw), "after_sha256": sha(new_raw),
        "changed_existing_AST": changed,
        "new_AST": sorted(set(candidate) - set(original)),
        "inverse": "ALL_FROZEN_TOP_LEVEL_AST_HELD",
    }
    for command, flags in (("check", ["--output-format", "json"]), ("format", ["--check"])):
        arguments = [str(REPO / ".venv/Scripts/ruff.exe"), command, "--stdin-filename", name, *flags, "-"]
        result = subprocess.run(arguments, input=new_raw, capture_output=True, cwd=FROZEN / "shadow")
        checks.append({"tool": "ruff-" + command, "path": name, "command": arguments,
                       "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
old_tests = prepared_count(ast.parse((ROOT / "before" / NAMES[1]).read_bytes()))
new_tests = prepared_count(ast.parse((ROOT / "source" / NAMES[1]).read_bytes()))
assert (old_tests, new_tests) == (18, 84)
mypy = [str(REPO / ".venv/Scripts/mypy.exe"), "--config-file", "pyproject.toml", "--cache-dir", str(ROOT / "mypy-cache")]
for name in NAMES:
    mypy.extend(("--shadow-file", name, str(ROOT / "source" / name)))
mypy.extend(NAMES)
result = subprocess.run(mypy, capture_output=True, cwd=FROZEN / "shadow")
checks.append({"tool": "strict-mypy-shadow", "command": mypy, "exit": result.returncode,
               "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
assert all(row["exit"] == 0 for row in checks), checks
assert sha((FROZEN / "MANIFEST.json").read_bytes()) == FROZEN_SHA
report = {
    "format": "p7.b6.security-r2.gate-static.v1", "frozen_manifest_sha256": FROZEN_SHA,
    "development_static_only": True, "product_imports_or_tests_executed": False,
    "tracked_writes": False, "frozen_packet_modified": False,
    "source": proof, "checks": checks, "verdict": "GREEN",
    "prepared_tests": {"frozen": old_tests, "new": new_tests - old_tests, "total": new_tests},
    "qualification": None,
}
(ROOT / "STATIC_PROOF.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"verdict": "GREEN", "source_files": len(NAMES), "prepared_tests": new_tests,
                  "new_controls": new_tests - old_tests, "inverse": "ALL_FROZEN_AST_HELD"}))
