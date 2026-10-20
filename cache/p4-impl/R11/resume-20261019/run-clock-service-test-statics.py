"""Owned NEW test syntax/history and static checks only; never import product code."""

import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone

REPO = Path(__file__).resolve().parents[4]
CACHE = Path(__file__).resolve().parent
TEST = "tests/unit/ctl/test_clock_service.py"
WATCH = [TEST, "src/trader_domain/clock_service.py", "src/trader/admin/ctl/clock_service.py"]
PYTHON = REPO / ".venv/Scripts/python.exe"

def pins():
    return {p: {"sha256": hashlib.sha256((REPO / p).read_bytes()).hexdigest(),
                "bytes": (REPO / p).stat().st_size} for p in WATCH}

phase = sys.argv[1]
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
prefix = CACHE / f"clock-service-test-statics-{phase}-{stamp}"
before = pins()
raw = (REPO / TEST).read_bytes()
tree = ast.parse(raw, filename=TEST)
history = prefix.with_suffix(".candidate.py")
with history.open("xb") as handle:
    handle.write(raw)
receipt = {"status": "STATIC_ONLY_NO_TEST_OR_PRODUCT_IMPORT", "phase": phase,
           "before": before, "history": str(history.relative_to(REPO)),
           "module_functions": [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))],
           "runs": []}
record = prefix.with_suffix(".json")
if phase != "syntax":
    if phase == "repair":
        commands = [[str(PYTHON), "-I", "-m", "ruff", "check", "--fix", TEST],
                    [str(PYTHON), "-I", "-m", "ruff", "format", TEST]]
    elif phase == "format":
        commands = [[str(PYTHON), "-I", "-m", "ruff", "format", TEST]]
    else:
        commands = [
            [str(PYTHON), "-I", "-m", "ruff", "check", TEST],
            [str(PYTHON), "-I", "-m", "ruff", "format", "--check", TEST],
            [str(PYTHON), "-I", "-m", "mypy", "--strict", "--no-incremental",
             *(["--follow-imports=silent"] if phase == "final" else []), TEST],
        ]
    for index, argv in enumerate(commands):
        try:
            result = subprocess.run(argv, cwd=REPO, capture_output=True, timeout=180)
            stdout, stderr, code = result.stdout, result.stderr, result.returncode
            infra = None
        except subprocess.TimeoutExpired as exc:
            stdout, stderr, code = exc.stdout or b"", exc.stderr or b"", None
            infra = "TIMEOUT_180S"
        out, err = Path(f"{prefix}-{index}.stdout.txt"), Path(f"{prefix}-{index}.stderr.txt")
        for path, data in ((out, stdout), (err, stderr)):
            with path.open("xb") as handle:
                handle.write(data)
        receipt["runs"].append({"argv": argv, "exit": code, "infra": infra,
                                "stdout_path": str(out.relative_to(REPO)),
                                "stderr_path": str(err.relative_to(REPO)),
                                "stdout": stdout.decode("utf8", "replace"),
                                "stderr": stderr.decode("utf8", "replace")})
receipt["after"] = pins()
receipt["unchanged"] = receipt["before"] == receipt["after"]
receipt["all_static_pass"] = bool(receipt["runs"]) and all(r["exit"] == 0 for r in receipt["runs"])
with record.open("xb") as handle:
    handle.write((json.dumps(receipt, indent=2) + "\n").encode())
print(json.dumps({"receipt": str(record.relative_to(REPO)), "test": receipt["after"][TEST],
                  "all_static_pass": receipt["all_static_pass"],
                  "runs": [{"exit": r["exit"], "stdout": r["stdout"], "stderr": r["stderr"]} for r in receipt["runs"]]}))
