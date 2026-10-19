"""Final isolated checks for the same R10 two-file verifier alignment, no acceptance claim."""
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PYTHON = ROOT / ".venv/Scripts/python.exe"
FILES = ["src/trader_domain/risk_verify.py", "tests/unit/risk/test_verify_gates.py"]
WATCHED = FILES + ["src/trader_domain/risk_evaluate.py", "tests/unit/risk/family_support.py",
                   "tests/unit/risk/test_verify_independence.py", "tests/unit/risk/test_engine_family_gates.py"]


def hashes():
    return {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in WATCHED}


before = hashes()
checks = [
    ("ruff", ["-I", "-m", "ruff", "check", *FILES]),
    ("format", ["-I", "-m", "ruff", "format", "--check", *FILES]),
    ("mypy", ["-I", "-m", "mypy", *FILES]),
    ("pytest", ["-I", "-B", "-m", "pytest", "-q", "tests/unit/risk/test_verify_gates.py",
                 "tests/unit/risk/test_verify_independence.py",
                 "--junitxml=.cache/p4-impl/R10/resume-20261019/verifier-alignment-final.xml"]),
]
records = []
for label, args in checks:
    command = [str(PYTHON), *args]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
    output = result.stdout + result.stderr
    (HERE/f"verifier-alignment-final-{label}.txt").write_text(output, encoding="utf-8")
    records.append(dict(check=label, command=command, exit_code=result.returncode, output=output))
    print(label, result.returncode, output.strip())
    if result.returncode:
        break
after = hashes()
receipt = dict(scope="R10 focused two-file verifier alignment only; R10 incomplete", hashes_before=before,
               hashes_after=after, files_unchanged_during_checks=before==after, checks=records)
(HERE/"verifier-alignment-final.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
print(json.dumps(dict(hashes=after, files_unchanged=before==after), indent=2))
raise SystemExit(0 if before==after and len(records)==len(checks) and all(r["exit_code"]==0 for r in records) else 1)
