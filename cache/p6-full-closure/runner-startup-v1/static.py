import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_9d669769-6a3-9"
OUT = ROOT / ".cache/p6-full-closure/runner-startup-v1"
PY = ROOT / ".venv/Scripts/python.exe"
OWN = (
    "src/trader_harness/supervisor/startup.py", "src/trader_harness/supervisor/__main__.py",
    "src/trader_harness/supervisor/invocation.py", "deploy/router/brain_startup.py",
    "tests/unit/brain/test_runner_startup.py", "tests/unit/deploy/test_brain_startup.py",
)


def run(label, command, data=None):
    value = subprocess.run(command, cwd=WORK, input=data, capture_output=True, text=True, encoding="utf-8")
    (OUT / (label + ".log")).write_text(value.stdout + value.stderr, encoding="utf-8", newline="\n")
    return value


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if not (OUT / "initial-ruff.log").exists():
        run("initial-ruff", [str(PY), "-I", "-m", "ruff", "check", "--no-cache", *OWN])
    if "--format" in __import__("sys").argv:
        for name in OWN:
            before = (WORK / name).read_text(encoding="utf-8")
            result = run("format-" + Path(name).stem, [str(PY), "-I", "-m", "ruff", "format", "--no-cache", "--stdin-filename", name, "-"], before)
            if result.returncode:
                raise SystemExit(result.returncode)
            if ast.dump(ast.parse(before)) != ast.dump(ast.parse(result.stdout)):
                raise ValueError("formatter changed AST: " + name)
            (WORK / name).write_text(result.stdout, encoding="utf-8", newline="\n")
        raise SystemExit(0)
    result = run("ruff", [str(PY), "-I", "-m", "ruff", "check", "--no-cache", *OWN])
    print(result.stdout)
    if result.returncode:
        raise SystemExit(result.returncode)
    result = run("mypy", [str(PY), "-I", "-m", "mypy", "--strict", "--follow-imports=silent", "--cache-dir", str(OUT / "mypy-cache"), *OWN])
    print(result.stdout)
    raise SystemExit(result.returncode)


if __name__ == "__main__":
    main()
