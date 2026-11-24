"""Test-only Linux FD DATA baseline static proof, never a Windows product test."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/fd-baseline-v1"
HEAD = "b9b2a0ff74fefb442def8bc0fc5379be82e6f605"
TEST = "tests/unit/dash/test_server_inherited_tls.py"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head != HEAD:
        raise RuntimeError("exact test-only FD baseline required")
    def git(*args):
        return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    unknown = set(git("ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")) - {""}
    if git("rev-parse", "HEAD").decode().strip() != HEAD or (changed | unknown) - {TEST, "docs/HANDOFF.md"}:
        raise RuntimeError("product or unleased input moved")
    O.mkdir(exist_ok=True)
    results = {}
    for name, command in (
        ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", TEST]),
        ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", TEST]),
        ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", TEST]),
    ):
        done = subprocess.run(command, cwd=W, capture_output=True, timeout=300)
        results[name] = done.returncode
        (O / (name + ".stdout.txt")).write_bytes(done.stdout)
        (O / (name + ".stderr.txt")).write_bytes(done.stderr)
        if done.returncode:
            print(done.stdout.decode(errors="replace"))
            raise RuntimeError("FD baseline proof failed, no commit")
    (O / "source-guard.json").write_text(json.dumps({"before_head": HEAD, "product_unchanged": True,
        "test": TEST, "test_sha256": hashlib.sha256((W / TEST).read_bytes()).hexdigest(),
        "static": results, "Windows_product_tests": 0, "Linux_runtime": "UNRUN"}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "FD_TEST_ONLY_STATIC_GREEN", "results": results}))


if __name__ == "__main__":
    main()
