"""Apply contextual hooks derived from actual returned Kernel, retaining cleanup2."""
import ast
import difflib
import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/kernel-hooks-adopted-v1"
HEAD = "448f20fa5e757fdff798219c79291532ba7efe25"
EXPECTED = "1ba605c139714d0fdfb82b714f51a2d1c2a1072a941ad679491fa0433ae1f23d"
PATH = W / "deploy/router/supervisor.py"


def git(*args):
    return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout


def main():
    if git("rev-parse", "HEAD").decode().strip() != HEAD or hashlib.sha256(PATH.read_bytes()).hexdigest() != EXPECTED:
        raise RuntimeError("exact returned reviewed Kernel required")
    spec = importlib.util.spec_from_file_location("_owned_portal_hooks", C / "_wf/codex-01a20b61/prepare_portal_kernel_hooks.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("owned contextual transformation absent")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    before = PATH.read_text(encoding="utf-8")
    after = module.hooks(before)
    tree_before, tree_after = ast.parse(before), ast.parse(after)
    held = ("Child", "_spawn_secondary", "_close_spawn_owned", "_fork_exec", "_HelperGroup", "_rollback_spawn", "_private_read", "_child_exec")
    for name in held:
        left = next(node for node in tree_before.body if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name == name)
        right = next(node for node in tree_after.body if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name == name)
        if ast.dump(left, include_attributes=False) != ast.dump(right, include_attributes=False) or ast.get_source_segment(before, left) != ast.get_source_segment(after, right):
            raise RuntimeError("retain exact current native producer/ABI/source: " + name)
    patch = "".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="a/deploy/router/supervisor.py", tofile="b/deploy/router/supervisor.py"))
    O.mkdir(exist_ok=True)
    patch_path = O / "actual-contextual-hooks.patch"
    if patch_path.exists():
        raise RuntimeError("preserve previous contextual adoption")
    patch_path.write_text(patch, encoding="utf-8", newline="\n")
    git("apply", "--check", str(patch_path))
    git("apply", str(patch_path))
    if PATH.read_text(encoding="utf-8") != after:
        raise RuntimeError("exact contextual patch result required")
    (O / "adoption.json").write_text(json.dumps({"head": HEAD, "returned_kernel_sha256": EXPECTED,
        "held_native_source_segments": held, "patch_sha256": hashlib.sha256(patch_path.read_bytes()).hexdigest(),
        "after_sha256": hashlib.sha256(PATH.read_bytes()).hexdigest(), "status": "CONTEXTUAL_SOURCE_APPLIED_STATIC_RUNTIME_PENDING",
        "production_budgets": None, "native_default": "OPEN"}, indent=2) + "\n", encoding="utf-8")
    print("actual returned Kernel contextual hooks applied; all native cleanup2/ABI bytes held")


if __name__ == "__main__":
    main()
