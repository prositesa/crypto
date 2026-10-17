"""Scratch (H7): run ctrlc_launcher.py in a NEW, hidden console and print what happened.

Usage: python -I ctrlc_run.py <outdir> <delay_s> <timeout_s> <program> [args...]
"""

import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
info = subprocess.STARTUPINFO()
info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
info.wShowWindow = 0  # SW_HIDE
launcher = subprocess.Popen(
    [sys.executable, "-I", str(here / "ctrlc_launcher.py"), *sys.argv[1:]],
    creationflags=subprocess.CREATE_NEW_CONSOLE,
    startupinfo=info,
)
launcher.wait(timeout=float(sys.argv[2]) + float(sys.argv[3]) + 120)
outdir = Path(sys.argv[1])
print("launcher exit", launcher.returncode)
for name in ("result.json", "stderr.txt"):
    path = outdir / name
    if path.exists():
        print(f"--- {name}")
        print(path.read_bytes().decode("ascii", "backslashreplace"))
