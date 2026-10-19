"""Run INSIDE the runner container: the defect reproductions and the killer file, unmutated.

Usage: /opt/venv/bin/python -I /src/_wf/mutation/run_defects.py
Prints the whole pytest output of each file (both are review scratch copied into the COPY).
"""

import subprocess
import sys

VENV_PYTHON = "/opt/venv/bin/python"
ENV = {
    "PATH": "/opt/venv/bin:/usr/local/bin:/usr/bin:/bin",
    "HOME": "/home/tester",
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONUTF8": "1",
    "LANG": "C.UTF-8",
    "TZ": "UTC",
}


def main() -> int:
    for node in ("tests/unit/brain/test_review_defects.py", "tests/unit/brain/test_review_killers.py"):
        done = subprocess.run(
            [VENV_PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short",
             "--basetemp=/scratch/bt", "-rA", node],
            cwd="/work", env=ENV, capture_output=True, text=True, check=False,
        )  # fmt: skip
        print(f"===== {node} exit {done.returncode}", flush=True)
        print(done.stdout[-30000:], flush=True)
        print(done.stderr[-3000:], flush=True)
    print("DEFECTS-DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
