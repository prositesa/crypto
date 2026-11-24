"""Hold unchanged source/control bodies around the measured two-boundary repair."""
import argparse
import ast
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

C = Path("C:/Users/NSDAA/CRYPTO")
W = C / ".claude/worktrees/p6-default-portal-ca-01a20b61"
O = C / ".cache/integration/p6-default-portal-ca-01a20b61/root-tail-repair-v1"
PRIOR = C / ".cache/integration/p6-default-portal-ca-01a20b61/root-tail-causal-v1/source-guard.json"
HEAD = "97802aa32b0adcc22c760d80273ddc2a92f97ef8"
MODULE = "deploy/router/portal_tls.py"
TEST = "tests/unit/deploy/test_portal_tls.py"
RED_SHA = "7add30b3db4d9b823428f51d00c5c2e4014b77bff374cd98c25aca99d07fbd23"


def normalized(raw):
    tree = ast.parse(raw)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "_publish":
            node.body = []
        if isinstance(node, ast.ClassDef) and node.name == "Owner":
            for method in node.body:
                if isinstance(method, ast.FunctionDef) and method.name == "_refresh":
                    method.body = []
    return ast.dump(tree, include_attributes=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    if args.repo.resolve() != W.resolve() or args.head != HEAD:
        raise RuntimeError("exact measured repair head required")
    def git(*args):
        return subprocess.run(["git", "-C", str(W), *args], check=True, capture_output=True).stdout
    prior = json.loads(PRIOR.read_bytes())
    changed = set(git("diff", "HEAD", "--name-only", "-z").decode().split("\0")) - {""}
    owned = {MODULE, TEST, "docs/HANDOFF.md", "docs/spec/lessons.md"}
    if git("rev-parse", "HEAD").decode().strip() != HEAD or changed != set(prior["held_uncommitted_wip"]) | owned:
        raise RuntimeError("exact owned repair/WIP path set required")
    if git("ls-files", "--others", "--exclude-standard", "-z"):
        raise RuntimeError("preserve untracked input")
    for path, digest in prior["held_uncommitted_wip"].items():
        if hashlib.sha256((W / path).read_bytes()).hexdigest() != digest:
            raise RuntimeError("retain disjoint WIP: " + path)
    if normalized(git("show", "HEAD:" + MODULE)) != normalized((W / MODULE).read_bytes()):
        raise RuntimeError("only measured publish/reload methods may change")
    before = ast.parse(git("show", "HEAD:" + TEST))
    after = ast.parse((W / TEST).read_bytes())
    old = {node.name: ast.dump(node, include_attributes=False) for node in before.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    new = {node.name: ast.dump(node, include_attributes=False) for node in after.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    if any(new.get(name) != body for name, body in old.items()) or set(new) - set(old) != {"test_opened_temporary_fd_is_retired_when_first_native_fstat_fails"}:
        raise RuntimeError("original18 controls must remain exact")
    archive = C / ".cache/integration/run-logs/p6-default-portal-ca-01a20b61/DIAG-P6-PORTAL-TAIL-978-B.zip"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != RED_SHA:
        raise RuntimeError("retain first RED archive")
    with zipfile.ZipFile(archive) as saved:
        if saved.testzip() is not None:
            raise RuntimeError("first RED CRC refused")
        report = json.loads(saved.read("linux-gate/run-0001/summary.json"))["steps"]["pytest-B"]["report"]
        if report["outcomes"] != {"failed": 2, "passed": 16}:
            raise RuntimeError("first causal result changed")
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
            raise RuntimeError("repair static refused; no commit")
    (O / "source-guard.json").write_text(json.dumps({"before_head": HEAD,
        "source": {path: hashlib.sha256((W / path).read_bytes()).hexdigest() for path in (MODULE, TEST)},
        "static2": results, "held_uncommitted_wip": prior["held_uncommitted_wip"],
        "original18_AST_held": True, "module_delta": ["_publish", "Owner._refresh"],
        "baseline_RED_archive_sha256": RED_SHA, "runtime": "UNRUN", "native_default": "OPEN"}, indent=2) + "\n", encoding="utf-8")
    print("Measured2 boundary repair/static2 GREEN; original18 held + fstat retirement control")


if __name__ == "__main__":
    main()
