"""Run only the released two-file static tools; no source/test imports or pytest."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
WT = ROOT / ".claude/worktrees/codex-p5-e1-vocabulary"
OUT = ROOT / ".cache/continuation-20261024/phase5-continuation/E1-user-events-implementation" / sys.argv[1]
FILES = ["src/trader_domain/user_events.py", "tests/unit/execution/test_user_events.py"]
PYTHON = ROOT / ".venv/Scripts/python.exe"
OUT.mkdir(parents=True, exist_ok=True)


def pins() -> dict[str, str]:
    return {p: hashlib.sha256((WT / p).read_bytes()).hexdigest() for p in FILES}


before = pins()
results = []
for tool, options in (
    ("format", ["ruff", "format", *FILES]),
    ("ruff", ["ruff", "check", "--fix", *FILES]),
    ("mypy", ["mypy", "--strict", "--cache-dir", str(OUT / "mypy-cache"), *FILES]),
):
    argv = [str(PYTHON), "-I", "-m", *options]
    done = subprocess.run(argv, cwd=WT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    log = OUT / f"{tool}.log"
    log.write_bytes(done.stdout)
    results.append({"tool": tool, "argv": argv, "returncode": done.returncode,
                    "raw": str(log), "sha256": hashlib.sha256(done.stdout).hexdigest()})
    print(json.dumps({"tool": tool, "returncode": done.returncode,
                      "output": done.stdout.decode("utf-8", errors="replace")}))
result = {"before": before, "after": pins(), "results": results,
          "tests": 0, "native": 0, "Git": 0,
          "status": "STATIC_PASS" if all(r["returncode"] == 0 for r in results) else "STATIC_REPAIR_REQUIRED"}
(OUT / "receipt.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
