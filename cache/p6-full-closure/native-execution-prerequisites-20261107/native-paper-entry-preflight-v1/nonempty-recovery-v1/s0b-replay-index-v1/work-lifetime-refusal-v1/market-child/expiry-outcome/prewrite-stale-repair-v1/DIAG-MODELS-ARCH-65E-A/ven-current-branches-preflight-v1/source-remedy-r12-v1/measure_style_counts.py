"""Stricter measurement-only Ruff thresholds report before/after counts."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path


HERE = Path(__file__).parent
WORK = Path("//?/C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
targets = {
    "src/trader/sys/service/paper_financial_source.py": "NativePaperFinancialSource.__init__",
    "src/trader/sys/service/paper_plans.py": "NativePaperPlans.__init__",
    "src/trader/sys/service/paper_profiles.py": "native_usdm_paper_profile",
    "src/trader/sys/service/paper_recovery.py": "_joined_flat_census",
}


def function_line(raw, qualified):
    parts = qualified.split(".")
    body = ast.parse(raw.decode("utf-8")).body
    for part in parts:
        node = next(node for node in body if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == part)
        body = node.body
    return node.lineno


results = []
for logical, qualified in targets.items():
    for stage in ("original", "candidate"):
        raw = (HERE / stage / logical).read_bytes()
        argv = ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe", "-I", "-B", "-m", "ruff", "check", "--select", "C901,PLR0912,PLR0915", "--output-format", "json", "--config", str(WORK / "pyproject.toml"), "--config", "lint.mccabe.max-complexity=0", "--config", "lint.pylint.max-branches=0", "--config", "lint.pylint.max-statements=0", "--stdin-filename", logical, "-"]
        completed = subprocess.run(argv, input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=WORK, check=False)
        assert completed.returncode == 1, (logical, stage, completed.returncode, completed.stderr.decode("utf-8"))
        findings = json.loads(completed.stdout)
        line = function_line(raw, qualified)
        selected = [row for row in findings if row["location"]["row"] == line]
        results.append({"logical": logical, "function": qualified, "stage": stage, "sha256": hashlib.sha256(raw).hexdigest(), "argv": argv, "exit": completed.returncode, "purpose": "MEASUREMENT_ONLY_STRICTER_ZERO_THRESHOLDS_NOT_ACCEPTANCE", "target_findings": selected, "all_findings": findings, "stderr": completed.stderr.decode("utf-8")})
destination = HERE / "STYLE_COUNTS_BEFORE_AFTER.json"
destination.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(destination), "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(), "targets": [{"file": row["logical"], "function": row["function"], "stage": row["stage"], "counts": {finding["code"]: finding["message"] for finding in row["target_findings"]}} for row in results]}, ensure_ascii=True))
