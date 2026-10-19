"""Bind the new contract-test receipt to the same exact source bytes before/after."""
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
WATCHED = ("tests/unit/risk/test_r10_gate_contracts.py", "src/trader_domain/risk_evaluate.py",
           "src/trader_domain/risk_verify.py", "src/trader_domain/risk_inputs.py",
           "tests/unit/risk/family_support.py", "tests/unit/risk/engine_support.py")


def hashes():
    return {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in WATCHED}


before = hashes()
command = [str(ROOT/".venv/Scripts/python.exe"), "-I", "-B", "-m", "pytest", "-q",
           "tests/unit/risk/test_r10_gate_contracts.py",
           "--junitxml=.cache/p4-impl/R10/resume-20261019/gate-contracts-final.xml"]
result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120)
after = hashes()
receipt = dict(scope="R10 contract tests only; full R10/golden/persisted-context replay remain incomplete",
               command=command, exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr,
               hashes_before=before, hashes_after=after, unchanged_during_checks=before==after)
(HERE/"gate-contracts-final.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
print(json.dumps(receipt,indent=2))
raise SystemExit(0 if result.returncode==0 and before==after else 1)
