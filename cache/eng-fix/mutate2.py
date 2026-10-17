"""Scratch mutation harness, many files: each mutant names its file, its tests, the edit.

MUTANTS: list of (name, file, old, new, tests). Prints one line per mutant and always restores.
A pytest run that exceeds the timeout counts as KILLED (hang), and its process tree is killed.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
PYTHON = str(ROOT / ".venv/Scripts/python.exe")
TIMEOUT_S = 240


def main(spec_path: str) -> int:
    namespace: dict[str, object] = {}
    exec(Path(spec_path).read_text(encoding="utf-8"), namespace)  # noqa: S102
    survivors = 0
    for name, file, old, new, tests in namespace["MUTANTS"]:  # type: ignore[union-attr]
        target = ROOT / file
        original = target.read_bytes()
        text = original.decode("utf-8")
        if text.count(old) < 1:
            print(f"{name}: PATTERN NOT FOUND ({old[:60]!r})", flush=True)
            survivors += 1
            continue
        target.write_bytes(text.replace(old, new, 1).encode("utf-8"))
        try:
            try:
                done = subprocess.run(  # noqa: S603
                    [PYTHON, "-m", "pytest", *tests, "-x", "-q", "-p", "no:cacheprovider",
                     "--no-header", "--tb=no", "-rf"],
                    cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT_S, check=False,
                )
                out, code = done.stdout, done.returncode
            except subprocess.TimeoutExpired:
                out, code = "FAILED (hang, killed after timeout)", 1
        finally:
            target.write_bytes(original)
        if code == 0:
            print(f"{name}: SURVIVED", flush=True)
            survivors += 1
        else:
            failed = re.findall(r"^FAILED (\S+)", out, re.MULTILINE)
            first = failed[0] if failed else out.strip().splitlines()[-1][:120]
            print(f"{name}: KILLED by {first}", flush=True)
    print(f"survivors: {survivors}", flush=True)
    return survivors


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1]) == 0 else 1)
