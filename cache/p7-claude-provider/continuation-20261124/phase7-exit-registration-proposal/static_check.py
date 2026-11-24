"""Static AST/Ruff preparation, never imports/executes the prepared product code."""

import ast
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).parent
SOURCE = OUT / "source"
RUFF = ROOT / ".venv/Scripts/ruff.exe"
rows = []
for path in sorted(SOURCE.rglob("*.py")):
    relative = path.relative_to(SOURCE).as_posix()
    data = path.read_bytes()
    ast.parse(data)
    fixed = subprocess.run([str(RUFF), "check", "--stdin-filename", relative, "--fix", "-"], cwd=ROOT, input=data, capture_output=True)
    assert fixed.returncode in {0, 1}, fixed.stderr
    path.write_bytes(fixed.stdout)
    formatted = subprocess.run([str(RUFF), "format", "--stdin-filename", relative, "-"], cwd=ROOT, input=path.read_bytes(), capture_output=True, check=True)
    path.write_bytes(formatted.stdout)
    checked = subprocess.run([str(RUFF), "check", "--output-format", "concise", "--stdin-filename", relative, "-"], cwd=ROOT, input=path.read_bytes(), capture_output=True)
    rows.append({"path": relative, "ast": "PASS", "exit": checked.returncode, "stdout": checked.stdout.decode(), "stderr": checked.stderr.decode()})
(OUT / "static-result.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
print(json.dumps([{**row, "stdout": row["stdout"][:10000]} for row in rows if row["exit"]], indent=2))
