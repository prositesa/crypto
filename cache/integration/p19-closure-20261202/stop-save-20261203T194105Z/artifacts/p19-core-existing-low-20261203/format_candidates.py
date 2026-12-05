"""Format released candidate copies through stdin; never write the source carrier."""

import subprocess
from pathlib import Path

STAGE = Path(__file__).resolve().parent
ROOT = Path("C:/Users/NSDAA/.codex/worktrees/phase19-core-existing-source/CRYPTO")
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"

for name in ("store.py", "writer_lock.py", "connection.py"):
    relative = "src/trader/store/" + name
    path = STAGE / "candidate" / relative
    content = path.read_bytes()
    result = subprocess.run(
        [RUFF, "check", "--no-cache", "--select", "I", "--fix", "--stdin-filename", relative, "-"],
        cwd=ROOT, input=content, capture_output=True, check=True,
    )
    result = subprocess.run(
        [RUFF, "format", "--no-cache", "--stdin-filename", relative, "-"],
        cwd=ROOT, input=result.stdout, capture_output=True, check=True,
    )
    path.write_bytes(result.stdout)
