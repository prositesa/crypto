"""Freeze the first test-only default issuer boundary on claimed a4ab product bytes."""
import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/baseline-v1"
HEAD = "0f7d4bd26bf161cb1a6ee0edd52fca9d2780b87f"
TEST = "tests/unit/safebox/test_default_portal_ca.py"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head != HEAD:
        raise RuntimeError("exact baseline source required")
    def git(*args):
        return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout
    if git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("baseline HEAD moved")
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    unknown = set(git("ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")) - {""}
    if (changed | unknown) - {TEST, "docs/HANDOFF.md"}:
        raise RuntimeError("test-only baseline changed product or unleased path")
    O.mkdir(exist_ok=True)
    results = {}
    for name, command in (
        ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", TEST]),
        ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", TEST]),
        ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", TEST]),
    ):
        done = subprocess.run(command, cwd=W, capture_output=True, timeout=300)
        (O / (name + ".stdout.txt")).write_bytes(done.stdout)
        (O / (name + ".stderr.txt")).write_bytes(done.stderr)
        results[name] = done.returncode
        if done.returncode:
            print(done.stdout.decode(errors="replace"))
            raise RuntimeError("baseline proof refused; no commit")
    proof = {"before_head": HEAD, "product_unchanged": True, "test": TEST,
        "test_sha256": hashlib.sha256((W / TEST).read_bytes()).hexdigest(), "static": results,
        "runtime": "UNRUN", "windows_product_tests": 0}
    (O / "source-guard.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "TEST_ONLY_STATIC_GREEN_PRODUCT_HELD", "results": results}))


if __name__ == "__main__":
    main()
