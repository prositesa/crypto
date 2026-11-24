"""Static source analysis only; no candidate module imports or product tests."""
from pathlib import Path
import ast
import json
import os
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO")
SOURCE = ROOT / ".claude/worktrees/p6-version-01a20b61"
AREA = Path(__file__).parent
PATHS = ("deploy/router/safebox_web.py", "tests/unit/deploy/test_safebox_web.py")
checks = []
for logical in PATHS:
    path = AREA / "candidate" / logical
    tool = str(ROOT / ".venv/Scripts/ruff.exe")
    result = subprocess.run([tool, "check", "--fix", "--stdin-filename", logical, "-"], input=path.read_bytes(), cwd=SOURCE, capture_output=True)
    path.write_bytes(result.stdout)
    result = subprocess.run([tool, "format", "--stdin-filename", logical, "-"], input=path.read_bytes(), cwd=SOURCE, capture_output=True)
    assert result.returncode == 0, result.stderr
    path.write_bytes(result.stdout)
    ast.parse(result.stdout, filename=logical)
    result = subprocess.run([tool, "check", "--stdin-filename", logical, "-", "--output-format", "concise"], input=result.stdout, cwd=SOURCE, capture_output=True)
    checks.append({"path": logical, "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
command = [str(ROOT / ".venv/Scripts/mypy.exe"), "--strict", "--no-incremental", "--namespace-packages", "--explicit-package-bases", "--cache-dir", str(AREA / "web-mypy-cache"), *(str(AREA / "candidate" / path) for path in PATHS)]
result = subprocess.run(command, cwd=SOURCE, env=dict(os.environ, MYPYPATH=str(AREA / "candidate") + os.pathsep + str(SOURCE)), capture_output=True)
checks.append({"kind": "strict-mypy-new-namespace-files", "exit": result.returncode, "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
(AREA / "WEB_STATIC_CURRENT.json").write_text(json.dumps(checks, indent=2) + "\n", encoding="utf-8")
print(json.dumps(checks, indent=2))
