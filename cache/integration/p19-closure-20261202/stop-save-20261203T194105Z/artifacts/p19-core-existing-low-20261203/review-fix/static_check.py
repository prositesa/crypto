"""Static checks of the bounded review child; no source-carrier writes/imports."""

import ast
import hashlib
import json
import subprocess
from pathlib import Path

STAGE = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-core-existing-source/CRYPTO")
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"

pins = []
for name in ("store.py", "writer_lock.py", "connection.py"):
    relative = "src/trader/store/" + name
    path = STAGE / relative
    data = path.read_bytes()
    if name in {"store.py", "connection.py"}:
        result = subprocess.run(
            [RUFF, "format", "--no-cache", "--stdin-filename", relative, "-"],
            cwd=ROOT, input=data, capture_output=True, check=True,
        )
        data = result.stdout
        path.write_bytes(data)
    tree = ast.parse(data, filename=relative)
    compile(tree, relative, "exec")
    result = subprocess.run(
        [RUFF, "check", "--no-cache", "--stdin-filename", relative, "-"],
        cwd=ROOT, input=data, capture_output=True,
    )
    print(name, result.returncode, result.stdout.decode(), result.stderr.decode())
    pins.append({"path": relative, "sha256": hashlib.sha256(data).hexdigest(), "ast": "PASS", "compile": "PASS", "ruff_exit": result.returncode})
(STAGE / "static-pins.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
if any(pin["ruff_exit"] for pin in pins):
    raise SystemExit(1)
