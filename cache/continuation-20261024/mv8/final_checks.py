"""Focused final checks and immutable source pins for the MV8 review handoff."""

import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-mv8-public")
OUT = Path(__file__).resolve().parent
PYTHON = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe"
RUFF = "C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
SCOPES = ["src/trader/adapters/okx", "tests/unit/adapters/okx", "src/trader_domain/risk_inputs.py",
          "tests/architecture/rules/scope_mv.py", "tests/unit/boundary/test_scope_rule.py",
          "tests/unit/boundary/test_scope_mv_rule.py"]
files = sorted({path for scope in SCOPES for path in (
    list((ROOT / scope).glob("*.py")) if (ROOT / scope).is_dir() else [ROOT / scope])})
def pins():
    return {str(path.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in files}
env = os.environ.copy()
env["PYTHONPATH"] = f"{ROOT / 'src'};{ROOT}"
env["TEMP"] = env["TMP"] = str(OUT / "temp")
before = pins()
commands = [
    ("ruff", [RUFF, "check", *SCOPES, "--output-format", "concise"]),
    ("format", [RUFF, "format", "--check", *SCOPES]),
    ("mypy", [PYTHON, "-m", "mypy", *SCOPES, "--show-error-codes"]),
    ("binance-brackets-r7", [PYTHON, "-m", "pytest", "tests/unit/risk/test_inputs.py",
                             "tests/unit/risk/test_venue_inputs.py", "-k", "bracket or synthetic", "-q",
                             f"--junitxml={OUT / 'binance-brackets-r7.xml'}"]),
    ("scope-r7", [PYTHON, "-m", "pytest",
                   "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
                   "tests/architecture/test_tripwires.py::test_the_multi_venue_grants_name_a_file_that_exists_and_the_plan",
                   "tests/architecture/test_tripwires.py::test_the_multi_venue_build_adds_exactly_its_pinned_restricted_grants",
                   "-q", f"--junitxml={OUT / 'scope-r7.xml'}"]),
]
results = []
for name, command in commands:
    with (OUT / f"{name}.log").open("w", encoding="utf-8") as log:
        run = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                             timeout=120, check=False)
    output = (OUT / f"{name}.log").read_text(encoding="utf-8")
    print(name, run.returncode, output[-1800:])
    results.append({"name": name, "command": command, "returncode": run.returncode})
after = pins()
report = {"branch_root": str(ROOT), "pythonpath": env["PYTHONPATH"], "source_pins_before": before,
          "source_pins_after": after, "unchanged": before == after, "checks": results}
(OUT / "final-checks.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
assert before == after
assert all(row["returncode"] == 0 for row in results)
