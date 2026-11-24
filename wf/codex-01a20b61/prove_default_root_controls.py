"""Exact Root-tail development checkpoint, not whole/default qualification."""
import argparse
import ast
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/root-tail-controls-v1"
HEAD = "389541a55e5ea6a84be4cac7b42615112f54f68b"
FILES = ("deploy/router/portal_tls.py", "tests/unit/deploy/test_portal_tls.py", "tests/unit/dash/test_server_inherited_tls.py")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head != HEAD:
        raise RuntimeError("exact owned Root-tail checkpoint required")
    def git(*args):
        return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout
    if git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("Root-tail source HEAD moved")
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    new = set(git("ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")) - {""}
    if (changed | new) - set(FILES) - {"docs/HANDOFF.md"}:
        raise RuntimeError("unleased or other-owner source changed")
    if hashlib.sha256((W / "deploy/router/supervisor.py").read_bytes()).hexdigest() != "da03a2552c1423131cc5c983b9c3965e68202e2d11a859edadaac2be51b1970d":
        raise RuntimeError("temporary Root-owned Kernel modified here")
    O.mkdir(exist_ok=True)
    result = {}
    for name, command in (
        ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", *FILES]),
        ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", *FILES]),
        ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", *FILES]),
    ):
        done = subprocess.run(command, cwd=W, capture_output=True, timeout=300)
        (O / (name + ".stdout.txt")).write_bytes(done.stdout)
        (O / (name + ".stderr.txt")).write_bytes(done.stderr)
        result[name] = done.returncode
        if done.returncode:
            print(done.stdout.decode(errors="replace"))
            raise RuntimeError("Root-tail static refused; do not commit or run")
    for path in FILES:
        ast.parse((W / path).read_bytes())
    proof = {"status": "ROOT_TAIL_PURE_CONTROLS_STATIC_READY_UNWIRED_DEFAULT_OPEN", "before_head": HEAD,
        "source": {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in FILES},
        "static3": result, "runtime": "UNRUN", "kernel_owner": "ROOT_TEMPORARILY", "Root_watch_build_hooks": "NOTYETCONNECTED",
        "production_budgets": "NONE", "native": "UNRUN", "phase_acceptance": "OPEN", "Windows_product_tests": 0}
    (O / "source-guard.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": proof["status"], "static": result}))


if __name__ == "__main__":
    main()
