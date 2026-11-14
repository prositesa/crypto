"""Canonical Ruff only on current cache candidates; preserve every preparation."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path


HERE = Path(__file__).parent
WORK = Path("//?/C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
PYTHON = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
rows = []
failures = []
label = sys.argv[1] if len(sys.argv) > 1 else "CONTROLS_STATIC1"
for path in sorted((HERE / "candidate/tests").rglob("*.py")):
    logical = path.relative_to(HERE / "candidate").as_posix()
    raw = path.read_bytes()
    archive = HERE / ("raw-before-" + label.lower()) / logical
    archive.parent.mkdir(parents=True, exist_ok=True)
    assert not archive.exists()
    archive.write_bytes(raw)
    for action, arguments, mutate in (("imports", ["check", "--select", "I", "--fix", "--output-format", "json"], True), ("format", ["format"], True), ("check", ["check", "--output-format", "json"], False), ("format_check", ["format", "--check"], False)):
        argv = [PYTHON, "-I", "-B", "-m", "ruff", *arguments, "--config", str(WORK / "pyproject.toml"), "--stdin-filename", logical, "-"]
        result = subprocess.run(argv, input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=WORK, check=False)
        row = {"logical": logical, "action": action, "argv": argv, "exit": result.returncode, "input_sha256": hashlib.sha256(raw).hexdigest(), "stderr": result.stderr.decode("utf-8")}
        if mutate:
            row["output_sha256"] = hashlib.sha256(result.stdout).hexdigest()
            if result.returncode:
                row["stdout"] = result.stdout.decode("utf-8")
            else:
                raw = result.stdout
                path.write_bytes(raw)
        else:
            row["stdout"] = result.stdout.decode("utf-8")
        rows.append(row)
        (HERE / (label + ".json")).write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if result.returncode:
            failures.append({"logical": logical, "action": action, "exit": result.returncode, "findings": json.loads(result.stdout) if action == "check" and result.stdout else result.stdout.decode("utf-8")})
            if mutate:
                break
print(json.dumps({"control_files": len(list((HERE / "candidate/tests").rglob("*.py"))), "failures": failures, "runtime": "UNRUN"}, ensure_ascii=True))
raise SystemExit(int(bool(failures)))
