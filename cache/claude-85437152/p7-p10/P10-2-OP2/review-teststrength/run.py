"""Run pytest on a scratch tree: python run.py <tree> <basetemp-name> <pytest args...>."""

import os
import subprocess
import sys
from pathlib import Path

PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
SHIM = (
    "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/"
    "claude-85437152/mut/P4-23/shim"
)
BASE = "C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/p7-p10/pt/review-op2"


def main() -> int:
    tree, name, args = Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{tree / 'src'};{tree};{SHIM}"
    run = subprocess.run(
        [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={BASE}/{name}", *args],
        cwd=tree,
        env=env,
        check=False,
    )
    return run.returncode


if __name__ == "__main__":
    raise SystemExit(main())
