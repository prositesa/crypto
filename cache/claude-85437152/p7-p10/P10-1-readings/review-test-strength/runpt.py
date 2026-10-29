"""Run pytest on the scratch copy with the house PYTHONPATH. Usage: runpt.py <basetemp-tag> <pytest args...>"""

import os
import subprocess
import sys
import time

ROOT = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\wf_2d4b76c0-7a4-6\.cache\rv-p10r"
SCR = os.path.join(ROOT, "tree")
SHIM = r"C:\Users\NSDAA\CRYPTO\.claude\worktrees\project-status-remaining-dd262f\.cache\claude-85437152\mut\P4-23\shim"
PY = r"C:\Users\NSDAA\CRYPTO\.venv\Scripts\python.exe"
BT = os.path.join(ROOT, "pt")


def run(tag: str, args: list[str], timeout: int = 1200, tree: str = SCR) -> tuple[int, str, float]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([os.path.join(tree, "src"), tree, SHIM])
    env.pop("PYTHONHOME", None)
    tmp = os.path.join(BT, "_tmp")
    os.makedirs(tmp, exist_ok=True)
    env["TMP"] = env["TEMP"] = env["TMPDIR"] = tmp
    cmd = [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={BT}\\{tag}", *args]
    t0 = time.monotonic()
    proc = subprocess.run(cmd, cwd=tree, env=env, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout + proc.stderr, time.monotonic() - t0


if __name__ == "__main__":
    rc, out, dt = run(sys.argv[1], sys.argv[2:])
    lines = out.strip().splitlines()
    print("\n".join(lines[-25:]))
    print(f"rc={rc} wall={dt:.1f}s")
