"""Apply Ruff's checked stdout to the five exclusively owned source files."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

root = Path("C:/Users/NSDAA/.codex/worktrees/phase19-snapshot-owner/CRYPTO")
ruff = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
paths = (
    "src/trader/store/connection.py", "src/trader/store/authorizer.py",
    "src/trader/store/writer_lock.py", "src/trader/store/snapshot_owner.py",
    "tests/unit/store/test_snapshot_owner.py",
)
rows = []
for path in paths:
    file = root / path
    original = file.read_bytes()
    fixed = subprocess.run(
        [ruff, "check", "--fix", "--no-cache", "--stdin-filename", path, "-"],
        cwd=root, input=original, capture_output=True,
    )
    formatted = subprocess.run(
        [ruff, "format", "--no-cache", "--stdin-filename", path, "-"],
        cwd=root, input=fixed.stdout, capture_output=True, check=True,
    )
    source = formatted.stdout.decode("utf-8")
    ast.parse(source, filename=path)
    compile(source, path, "exec")
    file.write_bytes(formatted.stdout)
    checked = subprocess.run([ruff, "check", "--no-cache", path], cwd=root, capture_output=True)
    rows.append({"path": path, "before_sha256": hashlib.sha256(original).hexdigest(),
                 "sha256": hashlib.sha256(formatted.stdout).hexdigest(),
                 "ruff": checked.returncode,
                 "stdout": checked.stdout.decode("utf-8", errors="replace"),
                 "stderr": checked.stderr.decode("utf-8", errors="replace")})
Path(__file__).with_name("format-check.json").write_text(
    json.dumps({"note": "Ruff's direct atomic file replacement reported EACCESS; files have Archive only. Checked Ruff stdout applied in place by the authorized source editor; no permission or guard changed.",
                "rows": rows}, indent=2) + "\n", encoding="utf-8"
)
for row in rows:
    print(json.dumps(row))
