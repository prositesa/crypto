"""Append-only actual ownership/IO controls over unchanged Root module."""
import argparse
import ast
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/root-tail-causal-v1"
PRIOR = C / ".cache/integration/p6-default-portal-ca-01a20b61/root-own-child-v1/source-guard.json"
HEAD = "e80a39c4dac128fe931f24aa7d48a6e44e204e1c"
TEST = "tests/unit/deploy/test_portal_tls.py"
MODULE = "deploy/router/portal_tls.py"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head != HEAD:
        raise RuntimeError("exact baseline source head required")
    def git(*args):
        return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout
    guard = json.loads(PRIOR.read_bytes())
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    if git("rev-parse", "HEAD").decode().strip() != HEAD or changed != set(guard["held_uncommitted_wip"]) | {TEST, "docs/HANDOFF.md"}:
        raise RuntimeError("exact causal-test delta/WIP paths required")
    if git("ls-files", "--others", "--exclude-standard", "-z"):
        raise RuntimeError("preserve untracked source")
    for path, digest in {MODULE: guard["source"][MODULE], **guard["held_uncommitted_wip"]}.items():
        if hashlib.sha256((W / path).read_bytes()).hexdigest() != digest:
            raise RuntimeError("pre-fix source or disjoint WIP changed: " + path)
    before = ast.parse(git("show", "HEAD:" + TEST))
    after = ast.parse((W / TEST).read_bytes())
    old = {node.name: ast.dump(node, include_attributes=False) for node in before.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    new = {node.name: ast.dump(node, include_attributes=False) for node in after.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    if any(new.get(name) != body for name, body in old.items()) or set(new) - set(old) != {
        "test_renewed_pair_retries_original_portal_reload_after_native_signal_uncertainty",
        "test_temporary_observation_uncertainty_cannot_replace_original_write_failure",
    }:
        raise RuntimeError("all original16 controls must remain AST exact")
    O.mkdir(exist_ok=True)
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
            raise RuntimeError("causal baseline static refused; no commit")
    (O / "source-guard.json").write_text(json.dumps({"before_head": HEAD,
        "source": {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in (MODULE, TEST)},
        "static2": results, "held_uncommitted_wip": guard["held_uncommitted_wip"],
        "module_changed": False, "original16_AST_held": True, "runtime": "UNRUN",
        "ordinary_UID1000_child_and_IO_DATA_only": True, "native_default": "OPEN"}, indent=2) + "\n", encoding="utf-8")
    print("Causal2 appended; original16 AST exact, actual module/WIP held, static2 GREEN")


if __name__ == "__main__":
    main()
