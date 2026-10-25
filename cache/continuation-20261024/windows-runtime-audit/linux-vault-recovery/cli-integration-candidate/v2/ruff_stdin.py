"""Check only the two cache overlay inputs at their actual logical paths."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
BASE = Path(__file__).resolve().parent
OUT = BASE / "statics-stdin"
OUT.mkdir(exist_ok=True)
PATHS = (
    "src/trader/admin/vault/production.py",
    "tests/unit/vault/test_linux_cli.py",
)
records = []
issues = []
for logical in PATHS:
    source = BASE / "source" / logical
    original = source.read_bytes()
    text = original.decode("utf-8")
    prefix = [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-m", "ruff"]
    stages = []
    for name, arguments in (
        ("fix", ["check", "--no-cache", "--fix"]),
        ("format", ["format", "--no-cache"]),
    ):
        command = [*prefix, *arguments, "--stdin-filename", logical, "-"]
        run = subprocess.run(
            command, cwd=WT, input=text, capture_output=True, text=True, encoding="utf-8"
        )
        stdout = OUT / (logical.replace("/", "__") + f".{name}.stdout")
        stderr = OUT / (logical.replace("/", "__") + f".{name}.stderr")
        stdout.write_bytes(run.stdout.encode())
        stderr.write_bytes(run.stderr.encode())
        if run.stdout:
            ast.parse(run.stdout, filename=logical)
            text = run.stdout
        stages.append(
            {
                "name": name,
                "command": command,
                "exit_code": run.returncode,
                "stdout": str(stdout),
                "stdout_sha256": hashlib.sha256(stdout.read_bytes()).hexdigest(),
                "stderr": str(stderr),
                "stderr_sha256": hashlib.sha256(stderr.read_bytes()).hexdigest(),
            }
        )
    source.write_bytes(text.encode())
    command = [
        *prefix,
        "check",
        "--no-cache",
        "--output-format",
        "json",
        "--stdin-filename",
        logical,
        "-",
    ]
    run = subprocess.run(
        command, cwd=WT, input=text, capture_output=True, text=True, encoding="utf-8"
    )
    diagnostics = json.loads(run.stdout)
    final = OUT / (logical.replace("/", "__") + ".final.json")
    final.write_bytes(run.stdout.encode())
    issues.extend({"path": logical, **item} for item in diagnostics)
    records.append(
        {
            "path": logical,
            "before_sha256": hashlib.sha256(original).hexdigest(),
            "after_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "stages": stages,
            "final_check_exit": run.returncode,
            "final_diagnostics": str(final),
            "final_diagnostics_sha256": hashlib.sha256(final.read_bytes()).hexdigest(),
        }
    )
result = {
    "status": "GREEN" if not issues and all(row["final_check_exit"] == 0 for row in records) else "RED",
    "cwd": str(WT),
    "only_stdin_logical_paths": True,
    "records": records,
    "diagnostics": issues,
    "project_imports_typechecks_tests_native": 0,
}
receipt = OUT / "result.json"
receipt.write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps({"receipt": str(receipt), "status": result["status"], "diagnostics": issues}, indent=2))
