"""Development AST/data audit only. Never imports or executes candidate source/tests."""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = Path("C:/Users/NSDAA/CRYPTO")
BASE = "4c2399027f0b965601146b8a547e6bbeddbb40fd"


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def named(node: ast.AST) -> str:
    if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
        return node.name
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    if isinstance(node, ast.Assign):
        return ",".join(ast.unparse(target) for target in node.targets)
    return dump(node)


def is_composed(node: ast.AST) -> bool:
    return isinstance(node, ast.Name) and node.id == "BRAIN_COMPOSED_NATIVE_CASE"


class Inverse(ast.NodeTransformer):
    """Remove only the new finite case's AST, proving every original branch is held."""

    def visit_If(self, node: ast.If) -> ast.AST | list[ast.stmt] | None:
        if (
            isinstance(node.test, ast.BoolOp)
            and isinstance(node.test.op, ast.And)
            and isinstance(node.test.values[0], ast.Compare)
            and is_composed(node.test.values[0].comparators[0])
        ):
            assert not node.orelse
            return None
        if (
            isinstance(node.test, ast.Compare)
            and len(node.test.comparators) == 1
            and is_composed(node.test.comparators[0])
        ) or (isinstance(node.test, ast.Name) and node.test.id == "brain_composed"):
            return [self.visit(child) for child in node.orelse]
        return self.generic_visit(node)

    def visit_IfExp(self, node: ast.IfExp) -> ast.AST:
        if (
            isinstance(node.test, ast.Compare)
            and len(node.test.comparators) == 1
            and is_composed(node.test.comparators[0])
        ):
            return self.visit(node.orelse)
        return self.generic_visit(node)

    def visit_Set(self, node: ast.Set) -> ast.AST:
        node.elts = [self.visit(value) for value in node.elts if not is_composed(value)]
        return node

    def visit_Tuple(self, node: ast.Tuple) -> ast.AST:
        node.elts = [self.visit(value) for value in node.elts if not is_composed(value)]
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
        if node.name == "_InstalledRoleControl":
            node.body = [child for child in node.body if not (
                isinstance(child, ast.FunctionDef) and child.name == "run_brain_composed_fixture"
            )]
        return self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        if node.name == "retire":
            names = [arg.arg for arg in node.args.kwonlyargs]
            if "brain_composed" in names:
                index = names.index("brain_composed")
                node.args.kwonlyargs.pop(index)
                node.args.kw_defaults.pop(index)
        return self.generic_visit(node)


before_path = ROOT / "before/scripts/linux_gate.py"
after_path = ROOT / "source/scripts/linux_gate.py"
before = ast.parse(before_path.read_bytes())
after = ast.parse(after_path.read_bytes())
old = {named(node): node for node in before.body}
new = {named(node): node for node in after.body}
changed = [name for name, node in old.items() if dump(node) != dump(new[name])]
inverse = Inverse().visit(copy.deepcopy(after))
assert isinstance(inverse, ast.Module)
inverted = {named(node): node for node in inverse.body}
unmatched = [name for name, node in old.items() if dump(node) != dump(inverted[name])]
assert not unmatched, unmatched

constants = ast.parse((ROOT / "constants.py.txt").read_text(encoding="utf-8"))
wheels = ast.literal_eval(next(
    node.value for node in constants.body
    if isinstance(node, ast.AnnAssign) and named(node) == "_BRAIN_COMPOSED_WHEELS"
))
required_call = next(
    node.value for node in constants.body
    if isinstance(node, ast.AnnAssign) and named(node) == "_BRAIN_COMPOSED_REQUIRED_SOURCE"
)
assert isinstance(required_call, ast.Call)
required = ast.literal_eval(required_call.args[0])
tracked = set(subprocess.check_output(
    ["git", "ls-tree", "-r", "--name-only", BASE], cwd=REPO
).decode().splitlines())
assert required <= tracked
locks = b"\n".join(subprocess.check_output(
    ["git", "show", BASE + ":" + name], cwd=REPO
) for name in ("requirements.lock", "requirements-dev.lock", "deps/locks/safebox.lock"))
assert all(pin.encode() in locks for pin in wheels.values())

static = {}
for name in (
    "scripts/linux_gate.py", "tests/unit/scaffold/test_linux_gate_precondition.py",
    "tests/unit/scaffold/test_linux_gate_brain_composed.py",
):
    data = (ROOT / "source" / name).read_bytes()
    ast.parse(data)
    outcomes = {}
    for mode, flags in (("check", ["--output-format", "json"]), ("format", ["--check"])):
        result = subprocess.run(
            [str(REPO / ".venv/Scripts/ruff.exe"), mode, "--stdin-filename", name, *flags, "-"],
            input=data, capture_output=True, cwd=REPO,
        )
        assert result.returncode == 0, (name, mode, result.stdout.decode(), result.stderr.decode())
        outcomes[mode] = {"exit": result.returncode, "stdout": result.stdout.decode().strip()}
    static[name] = {"sha256": hashlib.sha256(data).hexdigest(), "ast": "PARSED", "ruff": outcomes}

result = {
    "format": "p7.b6.gate-cache.static-proof.v1", "base": BASE,
    "status": "DEVELOPMENT_STATIC_ONLY", "runtime_executed": False,
    "tracked_source_edited": False,
    "changed_existing_top_level_ast": changed,
    "new_top_level_ast": sorted(set(new) - set(old)),
    "inverse_original_ast": "ALL_ORIGINAL_TOP_LEVEL_AST_HELD",
    "source_closure_required": sorted(required), "source_closure_all_present_at_base": True,
    "wheel_count": len(wheels), "all_wheel_pins_present_in_original_locks": True,
    "static": static,
    "pending": [
        "actual owner contextual adoption with P6 scaffold candidate",
        "same integrated source/tool review",
        "official qualifying pre-gate/tool-selected B and required A",
        "original Linux causal controls and biting semantic mutants",
        "native two-case component on Phase7 target test2 only",
        "remaining B6 S01-S26/TS1-TS7 and phase closure",
    ],
}
(ROOT / "STATIC_PROOF.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"inverse": result["inverse_original_ast"], "files": len(static), "wheels": len(wheels)}))
