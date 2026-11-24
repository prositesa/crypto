"""One consolidated actual397 causal batch; extraction is semantically reversible."""
import argparse
import ast
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-causal-01a20b61"
ACTIVE = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/final-causal-v1"
HEAD = "9ef8493e1199a7ff36f1dc9b321ef16a78e43a6d"
MODULE = "deploy/router/portal_tls.py"
TEST = "tests/unit/deploy/test_portal_tls.py"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head != HEAD or git(W, "rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("exact isolated baseline required")
    changed = set(git(W, "diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    if changed != {MODULE, TEST, "docs/HANDOFF.md"} or git(W, "ls-files", "--others", "--exclude-standard", "-z"):
        raise RuntimeError("exact baseline3 path scope required")
    original = ast.parse(git(W, "show", "397db6c04111f9da36177369eac4d40d23eb04b7:" + MODULE))
    inverse = ast.parse((W / MODULE).read_bytes())
    helper = next(node for node in inverse.body if isinstance(node, ast.FunctionDef) and node.name == "_pending_generation")
    inverse.body.remove(helper)
    worker = next(node for node in inverse.body if isinstance(node, ast.FunctionDef) and node.name == "worker")
    lifetime = next(node for node in worker.body if isinstance(node, ast.Try))
    positions = [index for index, node in enumerate(lifetime.body) if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "_pending_generation"]
    if len(positions) != 1:
        raise RuntimeError("exact one transaction extraction call required")
    lifetime.body[positions[0]:positions[0] + 1] = helper.body[:-1]
    if ast.dump(original, include_attributes=False) != ast.dump(inverse, include_attributes=False):
        raise RuntimeError("full module inverse AST/Root0 guard must remain exact397")
    old = {node.name: ast.dump(node, include_attributes=False) for node in ast.parse(git(W, "show", "HEAD:" + TEST)).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    new = {node.name: ast.dump(node, include_attributes=False) for node in ast.parse((W / TEST).read_bytes()).body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    if any(new.get(name) != value for name, value in old.items()) or set(new) - set(old) != {
        "test_native_directory_close_preserves_the_active_observation_primary", "OffsetClock",
        "test_refresh_consuming_the_job_budget_or_observing_stop_prevents_native_birth",
        "test_expired_retirement_keeps_the_actual_unreaped_group_without_new_cleanup_effects",
        "test_interrupted_owned_generation_is_recovered_from_durable_pending_intent",
        "test_unlisted_foreign_generation_stays_held_and_unchanged",
    }:
        raise RuntimeError("original19 test AST held; exact finite new controls required")
    active_head = git(ACTIVE, "rev-parse", "HEAD").decode().strip()
    if active_head != "448f20fa5e757fdff798219c79291532ba7efe25":
        raise RuntimeError("preserve active integration branch")
    active_paths = set(git(ACTIVE, "diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    expected_active = {MODULE, TEST, "deploy/router/supervisor.py", "deploy/router/supervisor_image.py", "deploy/router/Dockerfile", "scripts/deploy/build_image_context.py", "tests/unit/deploy/test_image_context.py"}
    if active_paths != expected_active:
        raise RuntimeError("preserve exact seven active WIP paths")
    held = {path: hashlib.sha256((ACTIVE / path).read_bytes()).hexdigest() for path in sorted(active_paths)}
    saved = O / "active-integration-WIP.json"
    if saved.exists() and json.loads(saved.read_bytes())["source"] != held:
        raise RuntimeError("active integration WIP changed during isolated baseline")
    saved.write_text(json.dumps({"head": active_head, "source": held}, indent=2) + "\n", encoding="utf-8")
    results = {}
    for name, argv in (
        ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", MODULE, TEST]),
        ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", MODULE, TEST]),
        ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", MODULE, TEST]),
    ):
        done = subprocess.run(argv, cwd=W, capture_output=True, timeout=300)
        (O / (name + ".stdout.txt")).write_bytes(done.stdout)
        (O / (name + ".stderr.txt")).write_bytes(done.stderr)
        results[name] = done.returncode
        if done.returncode:
            print(done.stdout.decode(errors="replace"))
            raise RuntimeError("final causal baseline static refused; no commit")
    (O / "source-guard.json").write_text(json.dumps({"before_head": HEAD,
        "source": {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in (MODULE, TEST)},
        "held_uncommitted_wip": {}, "active_integration_WIP": held, "static2": results,
        "complete_inverse_AST_exact397": True, "original19_AST_held": True,
        "Root_guard_unchanged": True, "runtime": "UNRUN", "native_default": "OPEN"}, indent=2) + "\n", encoding="utf-8")
    print("Exact397 inverse AST + old19 held; finite25 controls static2 GREEN; integration WIP retained")


if __name__ == "__main__":
    main()
