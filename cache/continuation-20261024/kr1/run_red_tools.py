"""Check only the two authorized repaired test files; preserve each tool's raw result."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess


ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-kr1-risk"
OUT = ROOT / ".cache/continuation-20261024/kr1/failed-only-repair"
FILES = ["tests/unit/risk/test_inputs.py", "tests/unit/risk/test_risk_math_properties.py"]
ENV = {**os.environ, "PYTHONPATH": os.pathsep.join((str(WT / "src"), str(WT))), "PYTHONDONTWRITEBYTECODE": "1"}
PYTHON = ROOT / ".venv/Scripts/python.exe"
RUFF = ROOT / ".venv/Scripts/ruff.exe"
COMMANDS = {
    "ruff": [str(RUFF), "check", *FILES],
    "format": [str(RUFF), "format", "--check", *FILES],
    "mypy": [str(PYTHON), "-B", "-m", "mypy", "--strict", *FILES],
}


def run(item: tuple[str, list[str]]) -> tuple[str, dict[str, object]]:
    name, command = item
    with (OUT / (name + "-final.log")).open("w", encoding="utf-8") as log:
        done = subprocess.run(command, cwd=WT, env=ENV, stdout=log, stderr=subprocess.STDOUT)
    return name, {"exit": done.returncode, "command": command, "log": str(OUT / (name + "-final.log"))}


with ThreadPoolExecutor(max_workers=3) as pool:
    result = dict(pool.map(run, COMMANDS.items()))
result["initial_tools"] = {"format": 0, "mypy": 0, "ruff": 1, "ruff_failure": "FBT003 test_inputs.py1047: exclude_if(False) positional literal; replaced equivalent checks with iteration over present values"}
(OUT / "tools.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result))
