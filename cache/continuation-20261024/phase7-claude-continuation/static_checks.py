"""Bounded actual-worktree static checks; no pytest/native/provider execution."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import subprocess

workspace = Path("C:/Users/NSDAA/.codex/worktrees/p7-claude-provider/CRYPTO")
cache = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/phase7-claude-continuation")
files = ("src/trader_harness/providers/claude/__init__.py", "src/trader_harness/providers/claude/prep.py", "tests/unit/brain/test_prep_claude.py")
python = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
commands = {
    "ruff": [python, "-I", "-m", "ruff", "check", "--no-cache", *files],
    "format": [python, "-I", "-m", "ruff", "format", "--check", "--no-cache", *files],
    "mypy": [python, "-I", "-m", "mypy", "--strict", "--cache-dir", str(cache / "mypy-cache"), *files],
}
before = {name: hashlib.sha256((workspace / name).read_bytes()).hexdigest() for name in files}
def run(item):
    label, argv = item
    result = subprocess.run(argv, cwd=workspace, capture_output=True, text=True, encoding="utf-8", errors="strict", check=False)
    output = result.stdout + result.stderr
    log = cache / ("static-final-" + label + ".log")
    log.write_text(output, encoding="utf-8", newline="\n")
    return label, {"argv": argv, "cwd": str(workspace), "exit_code": result.returncode, "output_sha256": hashlib.sha256(log.read_bytes()).hexdigest()}
with ThreadPoolExecutor(max_workers=3) as pool:
    checks = dict(pool.map(run, commands.items()))
after = {name: hashlib.sha256((workspace / name).read_bytes()).hexdigest() for name in files}
assert before == after
report = {"format": 1, "source_sha256": after, "source_unchanged_by_checks": True, "checks": checks, "native_or_pytest_runs": 0, "status": "GREEN" if all(item["exit_code"] == 0 for item in checks.values()) else "RED"}
(cache / "static-final-result.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
print(json.dumps(report, indent=2))
for label in checks:
    print(label)
    print((cache / ("static-final-" + label + ".log")).read_text(encoding="utf-8"))
