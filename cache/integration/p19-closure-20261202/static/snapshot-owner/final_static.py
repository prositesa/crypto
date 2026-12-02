"""Static-only receipts for the bounded original SQLite owner candidate."""

import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

root = Path("C:/Users/NSDAA/.codex/worktrees/phase19-snapshot-owner/CRYPTO")
out = Path(__file__).parent
paths = (
    "src/trader/store/connection.py", "src/trader/store/authorizer.py",
    "src/trader/store/writer_lock.py", "src/trader/store/snapshot_owner.py",
    "tests/unit/store/test_snapshot_owner.py",
)
checks = []
for label, args in (
    ("ruff", ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "check", "--no-cache", *paths]),
    ("ruff-format", ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe", "format", "--check", "--no-cache", *paths]),
    ("mypy", ["C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe", "--strict", "--follow-imports=silent", "--no-incremental", "--cache-dir", str(out / "mypy-cache"), *paths]),
    ("diff-check", ["git", "diff", "--check"]),
):
    result = subprocess.run(args, cwd=root, capture_output=True, text=True)
    checks.append({"label": label, "command": args, "exit_code": result.returncode,
                   "stdout": result.stdout, "stderr": result.stderr})
    (out / f"{label}.log").write_text(result.stdout + result.stderr, encoding="utf-8")
pins = []
for path in paths:
    data = (root / path).read_bytes()
    source = data.decode("utf-8")
    ast.parse(source, filename=path)
    compile(source, path, "exec")
    pins.append({"path": path, "sha256": hashlib.sha256(data).hexdigest(),
                 "ast": "PASS", "compile": "PASS"})
tree = ast.parse((root / paths[0]).read_text(encoding="utf-8"))
opens = [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Call)
         and isinstance(node.func, ast.Attribute) and node.func.attr == "connect"
         and isinstance(node.func.value, ast.Name) and node.func.value.id == "sqlite3"]
assert len(opens) == 2, opens
receipt = {"utc": datetime.now(timezone.utc).isoformat(), "root": str(root),
           "base_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
           "scope": list(paths), "pins": pins, "checks": checks,
           "sqlite_connect_sites": opens,
           "tests": "UNRUN: Windows static-only; no pytest, Linux, SSH, or sync invoked",
           "qualification": "UNQUALIFIED candidate; original retirement/build callbacks remain required"}
(out / "final-static.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt))
raise SystemExit(0 if all(row["exit_code"] == 0 for row in checks) else 1)
