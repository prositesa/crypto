"""Read candidate bytes through actual module filenames; no product imports."""

import json
import subprocess
from pathlib import Path

STAGE = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-core-existing-source/CRYPTO")
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
failed = False
for name in ("store.py", "writer_lock.py", "connection.py"):
    relative = "src/trader/store/" + name
    result = subprocess.run(
        [RUFF, "check", "--no-cache", "--output-format", "json", "--stdin-filename", relative, "-"],
        cwd=ROOT, input=(STAGE / "candidate" / relative).read_bytes(), capture_output=True,
    )
    if result.returncode:
        failed = True
        for issue in json.loads(result.stdout):
            print(name, issue["location"]["row"], issue["code"], issue["message"])
if failed:
    raise SystemExit(1)
print("Ruff3 PASS through stdin with original package context")
