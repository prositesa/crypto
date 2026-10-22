"""Run source-only Ruff stdin checks; never import candidate/project modules."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
RUN = HERE / "statics-run0001"
RUN.mkdir(exist_ok=False)
records = []
for number, logical in enumerate(("tests/architecture/rules/scope.py", "tests/unit/boundary/test_scope_rule.py")):
    source = (HERE / "candidate" / logical).read_bytes()
    for mode in ("check", "format"):
        command = [str(ROOT / ".venv/Scripts/ruff.exe"), mode, "--no-cache", "--stdin-filename", logical]
        if mode == "format":
            command.append("--check")
        command.append("-")
        result = subprocess.run(command, input=source, capture_output=True, check=False)
        stem = f"{number}-{mode}"
        for name, raw in (("stdout", result.stdout), ("stderr", result.stderr)):
            (RUN / f"{stem}.{name}.txt").write_bytes(raw)
        records.append({"command": command, "input_path": logical, "input_sha256": hashlib.sha256(source).hexdigest(), "exit_code": result.returncode, "stdout_sha256": hashlib.sha256(result.stdout).hexdigest(), "stderr_sha256": hashlib.sha256(result.stderr).hexdigest()})
(RUN / "receipt.json").write_bytes((json.dumps({"checks": records, "project_imports": 0, "runtime_or_collection": False, "prior_unavailable_tool_attempt": {"command": ["C:/Python314/python.exe", "-I", "-m", "ruff", "check", "candidate2"], "exit_code": 1, "observed_tool_text": "C:\\Python314\\python.exe: No module named ruff", "not_a_source_check": True, "raw_not_claimed": True}}, indent=2) + "\n").encode())
print(json.dumps({"checks": [{"path": row["input_path"], "mode": row["command"][1], "exit_code": row["exit_code"]} for row in records]}))
