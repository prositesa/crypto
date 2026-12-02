"""Static-only checks for the two newly owned DATA codec paths."""

import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

root = Path("C:/Users/NSDAA/.codex/worktrees/phase19-recovery-record/CRYPTO")
out = Path(__file__).parent
paths = ("src/trader/sys/power/recovery_record.py", "tests/unit/sys/power/test_recovery_record.py")
ruff = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
for path in paths:
    file = root / path
    data = file.read_bytes()
    formatted = subprocess.run(
        [ruff, "format", "--no-cache", "--stdin-filename", path, "-"],
        cwd=root, input=data, capture_output=True, check=True,
    ).stdout
    ast.parse(formatted.decode("utf-8"), filename=path)
    compile(formatted.decode("utf-8"), path, "exec")
    if formatted != data:
        file.write_bytes(formatted)
checks = []
for label, args in (
    ("ruff", [ruff, "check", "--no-cache", *paths]),
    ("ruff-format", [ruff, "format", "--check", "--no-cache", *paths]),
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
receipt = {"utc": datetime.now(timezone.utc).isoformat(), "root": str(root),
           "base_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
           "scope": list(paths), "pins": pins, "checks": checks,
           "format_note": "Ruff atomic replacement returned EACCESS for the new test (Archive only); editor applied Ruff stdin formatting bytes only to its two authorized paths, after AST/compile. No permissions or guards changed.",
           "tests": "UNRUN: Windows static-only; no pytest, Linux, SSH, or sync invoked",
           "qualification": "DATA codec only; no native producer, FULL/outbox association, or readiness supplied"}
(out / "static.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt))
raise SystemExit(0 if all(row["exit_code"] == 0 for row in checks) else 1)
