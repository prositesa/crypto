"""Parse/lint proposal DATA using the real project's logical filename context."""

import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

AREA = Path(__file__).parent
ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61")
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
prepared = json.loads((AREA / "PREPARED.json").read_bytes())
rows = []
for row in prepared["rows"]:
    name = row["path"]
    raw = (AREA / "source" / name).read_bytes()
    ast.parse(raw)
    checks = []
    for mode in ("check", "format"):
        command = [RUFF, mode, "--no-cache"]
        if mode == "format":
            command.append("--check")
        command.extend(["--stdin-filename", name, "-"])
        result = subprocess.run(command, cwd=ROOT, input=raw, capture_output=True,
                                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        stem = name.replace("/", "_") + "." + mode
        (AREA / (stem + ".stdout.txt")).write_bytes(result.stdout)
        (AREA / (stem + ".stderr.txt")).write_bytes(result.stderr)
        checks.append({"mode": mode, "exit": result.returncode,
                       "stdout": result.stdout.decode(), "stderr": result.stderr.decode()})
    rows.append({"path": name, "AST": "GREEN", "sha256": hashlib.sha256(raw).hexdigest(), "checks": checks})
report = {"status": "GREEN" if all(c["exit"] == 0 for row in rows for c in row["checks"]) else "RED",
          "context": "CACHE bytes, real project config + logical filename on stdin; not real-path/qualifying evidence",
          "earlier_absolute_shadow_path_check": "178 configuration-context errors; preserved as an invalid-context first attempt, no GREEN credit",
          "Mypy_real_path_runtime_Linux_native": "UNRUN", "rows": rows}
(AREA / "CACHE_STATIC.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"status": report["status"], "checks": [(r["path"], [(c["mode"], c["exit"], c["stdout"] if c["exit"] else None) for c in r["checks"]]) for r in rows]}))
