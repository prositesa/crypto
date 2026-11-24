"""Guard actual first Source16 slice, retained cause archives and ordinary static6."""
import argparse
import ast
import hashlib
import json
import os
import subprocess
import tomllib
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/issuer-source-v1"
HEAD = "6824a0e059508d52209f015c060985e28ab3dfe0"
PYTHON = (
    "src/trader_safebox/gate/portal.py", "src/trader_safebox/vault/tls_ca.py",
    "src/trader_safebox/sbx.py", "src/trader_dash/server.py",
    "tests/unit/safebox/test_default_portal_ca.py", "tests/unit/dash/test_server_inherited_tls.py",
)
SOURCE = (*PYTHON, "src/trader_safebox/mail/data/templates.toml", "src/trader_safebox/data/MANIFEST.toml")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head != HEAD:
        raise RuntimeError("exact owned Source16 first slice required")
    def git(*args):
        return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout
    if git("rev-parse", "HEAD").decode().strip() != HEAD:
        raise RuntimeError("source HEAD moved")
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    unknown = set(git("ls-files", "--others", "--exclude-standard", "-z").decode().split("\0")) - {""}
    if (changed | unknown) - set(SOURCE) - {"docs/HANDOFF.md", "docs/spec/mistakes-ledger.md"}:
        raise RuntimeError("unleased/outside-first-slice input changed")
    native = ast.parse((W / PYTHON[-1]).read_bytes())
    names = [node.name for node in native.body if isinstance(node, ast.FunctionDef)]
    if "run_native_fd7_controls" not in names or any(name.startswith("test_") for name in names):
        raise RuntimeError("real Root/1002 controls must use the official native case, not x86pytest")
    archives = {
        "DIAG-P6-DEFAULT-TLS-B9B-B": "8e22d47655ee4fcc31ff5de99f2d448a2e9b45f6b7d61fd897904f2ef6469a2b",
        "DIAG-P6-DEFAULT-FD-682-B": "63d9d9a9f38f2f406a812ce6be822999900d6f51bfa8e8b699d1dac7c9405e17",
    }
    for label, digest in archives.items():
        if sha((C / ".cache/integration/run-logs/p6-default-portal-ca-01a20b61" / (label + ".zip")).read_bytes()) != digest:
            raise RuntimeError("preserve exact cause/harness archives")
    rows = tomllib.loads((W / SOURCE[-1]).read_text())["file"]
    for row in rows:
        name = row["path"]
        if Path(name).name.startswith("bootstrap") and name.endswith(".toml"):
            raise RuntimeError("protected configuration must not be read")
        if sha((W / name).read_bytes()) != row["sha256"]:
            raise RuntimeError("actual source manifest mismatch: " + name)
    if len(rows) != 342:
        raise RuntimeError("original manifest inventory changed")
    O.mkdir(exist_ok=True)
    results = {}
    for name, command in (
        ("ruff", [str(C / ".venv/Scripts/ruff.exe"), "check", *PYTHON]),
        ("format", [str(C / ".venv/Scripts/ruff.exe"), "format", "--check", *PYTHON]),
        ("mypy", [str(C / ".venv/Scripts/mypy.exe"), "--strict", *PYTHON]),
    ):
        done = subprocess.run(command, cwd=W, capture_output=True, timeout=300)
        results[name] = done.returncode
        (O / (name + ".stdout.txt")).write_bytes(done.stdout)
        (O / (name + ".stderr.txt")).write_bytes(done.stderr)
        if done.returncode:
            print(done.stdout.decode(errors="replace"))
            raise RuntimeError("actual source static refused; no commit")
    files = {path: sha((W / path).read_bytes()) for path in SOURCE}
    proof = {"status": "FIRST_SOURCE16_SLICE_STATIC_READY_REVIEW_AND_LINUX_OPEN", "before_head": HEAD,
        "files": files, "static6": results, "manifest_rows_exact": len(rows), "archives": archives,
        "native_helper_api": "tests.unit.dash.test_server_inherited_tls.run_native_fd7_controls",
        "native_case_required": True, "ordinary_native_results": 0, "FD682_classification": "INFRA_UID1000_NOT_PRODUCT_CAUSE",
        "native_Root_and_default_qualification": "UNRUN_OPEN", "Root_owner_watch_tail": "OPEN_SOURCE16",
        "phase_acceptance": "OPEN", "Windows_product_tests": 0}
    (O / "source-guard.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": proof["status"], "source_guard_sha256": sha((O / "source-guard.json").read_bytes()), "static": results, "files": len(files)}))


if __name__ == "__main__":
    main()
