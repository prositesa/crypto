"""Scratch mutation harness: apply one text edit, run the named tests, report, always restore.

Usage: python mutate.py <spec.py>  where spec.py defines FILE, TESTS (list of pytest args) and
MUTANTS (list of (name, old, new)). Prints one line per mutant: name, KILLED/SURVIVED, test id.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
PYTHON = str(ROOT / ".venv/Scripts/python.exe")


def main(spec_path: str) -> int:
    namespace: dict[str, object] = {}
    exec(Path(spec_path).read_text(encoding="utf-8"), namespace)  # noqa: S102
    target = ROOT / str(namespace["FILE"])
    tests = list(namespace["TESTS"])  # type: ignore[call-overload]
    original = target.read_text(encoding="utf-8")
    survived = 0
    try:
        for name, old, new in namespace["MUTANTS"]:  # type: ignore[union-attr]
            if old not in original:
                print(f"{name}: PATTERN NOT FOUND ({old[:50]!r})")
                survived += 1
                continue
            target.write_text(original.replace(old, new, 1), encoding="utf-8", newline="\n")
            try:
                done = subprocess.run(  # noqa: S603
                    [PYTHON, "-m", "pytest", *tests, "-x", "-q", "-p", "no:cacheprovider",
                     "--no-header", "--tb=no", "-rf"],
                    cwd=ROOT, capture_output=True, text=True, timeout=600, check=False,
                )
            finally:
                target.write_text(original, encoding="utf-8", newline="\n")
            output = done.stdout
            if done.returncode == 0:
                print(f"{name}: SURVIVED")
                survived += 1
            else:
                failed = re.findall(r"^FAILED (\S+)", output, re.MULTILINE)
                first = failed[0] if failed else output.strip().splitlines()[-1]
                print(f"{name}: KILLED by {first}")
    finally:
        target.write_text(original, encoding="utf-8", newline="\n")
    assert target.read_text(encoding="utf-8") == original
    print(f"survivors: {survived}")
    return survived


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1]) == 0 else 1)
