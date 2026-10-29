"""Run mypy --strict on files inside a prepared scratch root. usage: mcheck.py <root> <files...>"""

import os
import subprocess
import sys

SHIM = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f\.cache\claude-85437152\mut\P4-23\shim"
MYPY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\mypy.exe"

root, *files = sys.argv[1:]
env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
env["PYTHONPATH"] = os.pathsep.join((os.path.join(root, "src"), root, SHIM))
done = subprocess.run(
    [MYPY, "--strict", "--cache-dir", os.path.join(root, ".mypy_cache"), *files],
    cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", check=False,
)
print(done.stdout[-8000:])
print(done.stderr[-2000:])
print("exit", done.returncode)
