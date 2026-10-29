"""Run ruff format, ruff check and mypy --strict on the changed files (scratch helper)."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
files = [line for line in (ROOT / ".tmp-e11/changed.txt").read_text().splitlines() if line]
steps = {
    "format": [PY, "-m", "ruff", "format", *files],
    "check": [PY, "-m", "ruff", "check", *files],
    "mypy": [PY, "-m", "mypy", "--strict", *[f for f in files]],
}
only = sys.argv[1:] or list(steps)
code = 0
for name in only:
    done = subprocess.run(steps[name], cwd=ROOT, capture_output=True, text=True, check=False)
    out = (done.stdout + done.stderr).strip().splitlines()
    print(f"== {name} rc={done.returncode}")
    print("\n".join(out[-60:]))
    code |= done.returncode
raise SystemExit(code)
