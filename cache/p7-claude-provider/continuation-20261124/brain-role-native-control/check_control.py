"""CACHE-only static checks; no candidate/product module is imported or executed."""

from pathlib import Path
import ast
import json
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = ROOT / ".claude/worktrees/p6-version-01a20b61"
AREA = Path(__file__).parent
PATHS = (
    "scripts/linux_si9_root_control.py",
    "tests/unit/scaffold/test_linux_brain_cli_control.py",
)
checks = []
for logical in PATHS:
    path = AREA / "candidate" / logical
    result = subprocess.run(
        [str(ROOT / ".venv/Scripts/ruff.exe"), "format", "--stdin-filename", logical, "-"],
        input=path.read_bytes(), cwd=ROOT, capture_output=True,
    )
    assert result.returncode == 0, result.stderr.decode()
    path.write_bytes(result.stdout)
    ast.parse(result.stdout, filename=logical)
    result = subprocess.run(
        [str(ROOT / ".venv/Scripts/ruff.exe"), "check", "--stdin-filename", logical, "-", "--output-format", "concise"],
        input=result.stdout, cwd=ROOT, capture_output=True,
    )
    checks.append({"path": logical, "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
command = [str(ROOT / ".venv/Scripts/mypy.exe"), "--strict", "--cache-dir", str(AREA / "mypy-cache")]
command += ["--shadow-file", PATHS[0], str(AREA / "candidate" / PATHS[0])]
command += [PATHS[0], str(AREA / "candidate" / PATHS[1])]
result = subprocess.run(command, cwd=SOURCE, capture_output=True)
checks.append({"kind": "strict-mypy-shadow-original-logical-paths", "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
(AREA / "control-static-current.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
print(json.dumps(checks, indent=2))
