"""Run one pytest node on Windows under a hard wall-clock limit; print the verdict.

usage: one_test.py <root> <basetemp> <seconds> <node>
"""

import os
import subprocess
import sys
from pathlib import Path

PY = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
SHIM = (
    "C:/Users/NSDAA/CRYPTO/.claude/worktrees/project-status-remaining-dd262f/.cache/"
    "claude-85437152/mut/P4-23/shim"
)


def main() -> int:
    root, basetemp, seconds, node = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3]), sys.argv[4]
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{root / 'src'};{root};{SHIM}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TMP"] = env["TEMP"] = f"{basetemp}-tmp"
    Path(f"{basetemp}-tmp").mkdir(parents=True, exist_ok=True)
    cmd = [PY, "-m", "pytest", "-q", "-rf", "-p", "no:cacheprovider", f"--basetemp={basetemp}", node]
    proc = subprocess.Popen(cmd, cwd=root, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace")
    try:
        out, _ = proc.communicate(timeout=seconds)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
        print(f"HUNG: no result after {seconds:.0f} s (killed)")
        print("\n".join(line for line in out.splitlines() if "Timeout" in line or "test_" in line)[:1500])
        return 2
    print(f"exit {proc.returncode}")
    print("\n".join(out.splitlines()[-5:]))
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
