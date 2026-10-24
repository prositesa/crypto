"""Run only Ruff on cached text with actual worktree logical paths; never import it."""
import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = Path("C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO")
BASE = Path(__file__).resolve().parent
OUT = BASE / (sys.argv[1] if len(sys.argv) > 1 else "statics-stdin-r3")
OUT.mkdir(exist_ok=True)
rows = json.loads((BASE.parent / "cli-integration-proposal/proposal.json").read_bytes())["proposed_ROOT_cli_claim_exact_15_paths"]
if len(sys.argv) > 2:
    selected = set(sys.argv[2:])
    rows = [row for row in rows if row["path"] in selected]
    assert len(rows) == len(selected)
records = []
issues = []
for row in rows:
    logical = row["path"]
    source = BASE / "source" / logical
    text = source.read_text(encoding="utf-8")
    original_pin = hashlib.sha256(text.encode()).hexdigest()
    prefix = [str(ROOT / ".venv/Scripts/python.exe"), "-I", "-m", "ruff"]
    commands = [
        [*prefix, "check", "--no-cache", "--fix", "--stdin-filename", logical, "-"],
        [*prefix, "format", "--no-cache", "--stdin-filename", logical, "-"],
    ]
    stages = []
    for index, command in enumerate(commands):
        run = subprocess.run(command, cwd=WT, input=text, capture_output=True, text=True, encoding="utf-8")
        log = OUT / (logical.replace("/", "__") + f".stage{index}.log")
        log.write_text(run.stderr, encoding="utf-8")
        if run.stdout:
            ast.parse(run.stdout, filename=logical)
            text = run.stdout
        stages.append({"command": command, "exit_code": run.returncode, "stderr": str(log), "stderr_sha256": hashlib.sha256(log.read_bytes()).hexdigest()})
    source.write_bytes(text.encode())
    command = [*prefix, "check", "--no-cache", "--output-format", "json", "--stdin-filename", logical, "-"]
    run = subprocess.run(command, cwd=WT, input=text, capture_output=True, text=True, encoding="utf-8")
    diagnostics = json.loads(run.stdout)
    for diagnostic in diagnostics:
        issues.append({"path": logical, "code": diagnostic["code"], "line": diagnostic["location"]["row"], "message": diagnostic["message"]})
    (OUT / (logical.replace("/", "__") + ".final.json")).write_text(run.stdout, encoding="utf-8")
    records.append({"path": logical, "before_sha256": original_pin, "after_sha256": hashlib.sha256(text.encode()).hexdigest(), "stages": stages, "final_check_exit": run.returncode})
result = {"cwd": str(WT), "all_inputs_stdin_logical_paths": True, "records": records, "diagnostics": issues, "project_imports_typechecks_tests_native": 0}
path = OUT / "result.json"
path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(path), "files": len(records), "diagnostics": issues}, indent=2))
