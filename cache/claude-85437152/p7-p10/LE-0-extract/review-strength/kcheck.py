"""Run pytest on a prepared scratch root. usage: kcheck.py <root> <basetemp> <pytest args...>"""

import os
import subprocess
import sys

SHIM = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f\.cache\claude-85437152\mut\P4-23\shim"
PYTHON = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"

root, base, *args = sys.argv[1:]
env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
env["PYTHONPATH"] = os.pathsep.join((os.path.join(root, "src"), root, SHIM))
env["PYTHONUTF8"] = "1"
env["HYPOTHESIS_PROFILE"] = "gate"
done = subprocess.run(
    [PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={base}", *args],
    cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", check=False,
)
print(done.stdout[-12000:])
print(done.stderr[-3000:])
print("exit", done.returncode)
