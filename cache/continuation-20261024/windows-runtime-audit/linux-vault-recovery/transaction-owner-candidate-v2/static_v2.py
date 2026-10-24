"""Source-only Ruff checks; no project modules are imported or executed."""

import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
RUFF = ROOT / ".venv/Scripts/ruff.exe"
FILES = (
    "src/trader/admin/vault/filevault.py",
    "src/trader/admin/vault/errors.py",
    "tests/unit/vault/test_file_vault_io.py",
    "tests/unit/vault/test_vault_states.py",
)
out = HERE / "static-development"
out.mkdir(exist_ok=True)
results = []
for relative in FILES:
    file = HERE / "source" / relative
    raw = file.read_bytes()
    name = file.stem
    command = [str(RUFF), "format", "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", relative, "-"]
    formatted = subprocess.run(command, input=raw, capture_output=True, cwd=ROOT, check=False)
    (out / f"{name}-format.stderr").write_bytes(formatted.stderr)
    if formatted.returncode:
        raise SystemExit(f"Ruff format failed: {relative}")
    file.write_bytes(formatted.stdout)
    command = [str(RUFF), "check", "--config", str(ROOT / "pyproject.toml"), "--stdin-filename", relative, "-"]
    lint = subprocess.run(command, input=formatted.stdout, capture_output=True, cwd=ROOT, check=False)
    (out / f"{name}-lint.stdout").write_bytes(lint.stdout)
    (out / f"{name}-lint.stderr").write_bytes(lint.stderr)
    results.append({"path": relative, "format_exit": formatted.returncode, "lint_exit": lint.returncode, "sha256": hashlib.sha256(file.read_bytes()).hexdigest()})
(out / "run-1.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
print(json.dumps(results))
