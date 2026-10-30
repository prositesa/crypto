"""Scoped static source identity and selector preflight; never imports/runs tests."""

import ast
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_2d4b76c0-7a4-1"
OUT = ROOT / ".cache/p6-full-closure/core-invocation-static"
PYTHON = ROOT / ".venv/Scripts/python.exe"
FILES = (
    "src/trader_domain/brain_invocation.py",
    "src/trader_domain/brain_wire.py",
    "src/trader_domain/brain_records.py",
    "src/trader/agent/brain/runtime.py",
    "src/trader/agent/brain/cycle.py",
    "src/trader/sys/service/brain.py",
    "tests/unit/brain/test_invocation_wire.py",
    "tests/unit/brain/test_invocation_runtime.py",
    "tests/unit/brain/record_builders.py",
    "tests/unit/brain/test_wire.py",
    "tests/unit/brain/test_records.py",
    "tests/unit/brain/test_record_v2.py",
)


def hashes():
    return {name: hashlib.sha256((WORK / name).read_bytes()).hexdigest() for name in FILES}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    before = hashes()
    selectors = {}
    for name in FILES:
        data = (WORK / name).read_bytes()
        if b"\r" in data:
            raise ValueError("source must remain LF: " + name)
        tree = ast.parse(data.decode("utf-8"), filename=name)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr != "parametrize" or not node.args:
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                names = [s.strip() for s in arg.value.split(",")]
            elif isinstance(arg, (ast.Tuple, ast.List)):
                names = [s.value for s in arg.elts if isinstance(s, ast.Constant)]
            else:
                continue
            if "request" in names:
                raise ValueError("reserved pytest name: " + name)
        if name.endswith(("test_invocation_wire.py", "test_invocation_runtime.py")):
            selectors[name] = [
                name + "::" + node.name
                for node in tree.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("test_")
            ]
    checks = []
    commands = (
        ("ruff-check", [str(PYTHON), "-I", "-m", "ruff", "check", *FILES]),
        ("ruff-format", [str(PYTHON), "-I", "-m", "ruff", "format", "--check", *FILES]),
        (
            "mypy",
            [str(PYTHON), "-I", "-m", "mypy", "--follow-imports=silent", "--cache-dir",
             str(ROOT / ".cache/p6-full-closure/core-invocation-mypy"), *FILES],
        ),
        ("diff-check", ["git", "diff", "--check"]),
    )
    status = "STATIC_GREEN_NATIVE_UNRUN"
    for label, command in commands:
        result = subprocess.run(command, cwd=WORK, capture_output=True, text=True, encoding="utf-8")
        log = OUT / (label + ".log")
        log.write_text(result.stdout + result.stderr, encoding="utf-8", newline="\n")
        checks.append({"name": label, "exit_code": result.returncode, "log": str(log)})
        if result.returncode:
            status = "STATIC_RED_NATIVE_UNRUN"
            break
    after = hashes()
    if before != after:
        status = "SOURCE_CHANGED_UNQUALIFIED"
    plans = (
        ".cache/brain-design/PLAN.md",
        ".cache/si-design/PLAN.md",
        ".cache/claude-85437152/p7-p10/P78-2-design/design.md",
        "docs/spec/RULES-PRECEDENCE.md",
    )
    receipt = {
        "schema": 1,
        "at_utc": datetime.now(UTC).isoformat(),
        "status": status,
        "source_base": "857bd3475b8523dd46f6bc78d92c7996408c7a30",
        "worktree": str(WORK),
        "files": after,
        "identity_before_equals_after": before == after,
        "selectors": selectors,
        "checks": checks,
        "plans": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in plans},
        "native_runs": 0,
        "provider_calls": 0,
        "git_mutations": 0,
        "remaining": [
            "ROOT native focused new/affected scope, integrated architecture/gates/review",
            "ROOT authenticated runner adapter and optional nonattested episode integration",
            "actual after-signin canary producer absent; no fabricated admin producer",
            "full P6 release/deploy/phase acceptance remains OPEN",
        ],
    }
    (OUT / "qualified.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": status, "identity": before == after, "source_files": len(after),
                      "checks": checks, "receipt": str(OUT / "qualified.json")}))
    return 0 if status == "STATIC_GREEN_NATIVE_UNRUN" else 1


if __name__ == "__main__":
    raise SystemExit(main())
