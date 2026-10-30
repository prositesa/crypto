"""Source identity and static selector preflight only; never imports or runs tests."""

import ast
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_4fe4177d-746-3"
OUT = ROOT / ".cache/p6-full-closure/runner-receiver-static"
PYTHON = ROOT / ".venv/Scripts/python.exe"
OWN = (
    "src/trader_harness/supervisor/invocation.py",
    "src/trader_harness/supervisor/attest_client.py",
    "src/trader_harness/supervisor/attest_output.py",
    "tests/unit/brain/test_invocation_session.py",
    "tests/unit/brain/test_attest_transport.py",
)
INPUTS = (
    "src/trader_domain/brain_wire.py", "src/trader_domain/brain_invocation.py",
    "src/trader_harness/supervisor/link.py", "src/trader_harness/supervisor/runner.py",
    "src/trader_harness/supervisor/attest_result.py", "src/trader_domain/brain_specs.py",
)
EXTRA = (
    "tests/unit/brain/test_attest_client.py", "tests/unit/brain/test_attest_output.py",
    "tests/unit/brain/test_attest_result.py", "tests/unit/brain/test_runner.py",
)


def hashes(names):
    return {name: hashlib.sha256((WORK / name).read_bytes()).hexdigest() for name in names}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    before = hashes((*OWN, *INPUTS, *EXTRA))
    selectors = {}
    for name in (*OWN, *EXTRA):
        data = (WORK / name).read_bytes()
        if name in OWN and b"\r" in data:
            raise ValueError("source must be UTF-8/LF: " + name)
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
        if name in OWN and "/test_" in name:
            selectors[name] = [name + "::" + node.name for node in tree.body
                               if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")]
    checks = []
    status = "STATIC_GREEN_NATIVE_UNRUN"
    commands = (
        ("ruff-check", [str(PYTHON), "-I", "-m", "ruff", "check", *OWN, *EXTRA]),
        ("ruff-format", [str(PYTHON), "-I", "-m", "ruff", "format", "--check", *OWN, *EXTRA]),
        ("mypy", [str(PYTHON), "-I", "-m", "mypy", "--follow-imports=silent", "--cache-dir",
                  str(ROOT / ".cache/p6-full-closure/runner-receiver-mypy"), *OWN, *EXTRA]),
        ("diff-check", ["git", "diff", "--check"]),
    )
    for name, command in commands:
        result = subprocess.run(command, cwd=WORK, capture_output=True, text=True, encoding="utf-8")
        log = OUT / (name + ".log")
        log.write_text(result.stdout + result.stderr, encoding="utf-8", newline="\n")
        checks.append({"name": name, "exit_code": result.returncode, "log": str(log)})
        if result.returncode:
            status = "STATIC_RED_NATIVE_UNRUN"
            break
    after = hashes((*OWN, *INPUTS, *EXTRA))
    if before != after:
        status = "SOURCE_CHANGED_UNQUALIFIED"
    receipt = {
        "schema": 1, "at_utc": datetime.now(UTC).isoformat(),
        "status": status, "source_base": "e9afb2d7c5c0c9d3ade3bd29793dc9923fb3dbb7",
        "worktree": str(WORK), "owned_files": hashes(OWN), "input_files": hashes(INPUTS),
        "unchanged_static_test_inputs": hashes(EXTRA), "identity_before_equals_after": before == after,
        "selectors": selectors, "checks": checks, "native_runs": 0,
        "provider_calls": 0, "git_mutations": 0,
        "remaining": [
            "ROOT source-bound focused native/realUID receiver/attestd integration",
            "ROOT SAFEBOX nullable nonattested episode seam must match these mirrors",
            "ROOT actual startup account/hello/clock producers and __main__ composition",
            "actual after-signin canary/ADVISOR producer absent; no fake producer added",
            "full P6 architecture/gates/integrated review/release/deploy acceptance OPEN",
        ],
    }
    (OUT / "qualified.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": status, "identity": before == after, "owned_files": len(OWN),
                      "checks": checks, "receipt": str(OUT / "qualified.json")}))
    return 0 if status == "STATIC_GREEN_NATIVE_UNRUN" else 1


if __name__ == "__main__":
    raise SystemExit(main())
