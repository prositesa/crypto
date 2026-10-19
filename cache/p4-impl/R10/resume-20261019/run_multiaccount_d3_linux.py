"""Pinned focused Linux check of the final genuine two-account D2 contract file."""
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

repo = Path(__file__).resolve().parents[4]
evidence = Path(__file__).resolve().parent
expected = {
    "tests/unit/risk/test_r10_gate_contracts.py": "918a358e4834947718aa7dc6b832462c0e63ad8aa0fe30fb5d67b75696283979",
    "src/trader_domain/risk_evaluate.py": "8c373e7a754c016f168740a928e0fec017adfa61ea5aa3f61507332bd4b81739",
    "src/trader_domain/risk_ceilings.py": "ccbf797a1f0fe0dfd28faf793eb31542624344f0039234fa53989fc83c413253",
}
watched = [
    *expected, "src/trader_domain/risk_verify.py", "src/trader_domain/risk_inputs.py",
    "src/trader_domain/risk_book.py", "tests/unit/risk/family_support.py",
    "tests/unit/risk/gate_support.py",
]
watched = [*watched, *[str(p.relative_to(repo)) for p in (repo / "src/trader_domain").glob("*.py")]]
def hashes():
    return {name: hashlib.sha256((repo / name).read_bytes()).hexdigest() for name in watched}

before = hashes()
assert all(before[name] == digest for name, digest in expected.items()), before
program = (
    "import sys;sys.path[:0]=['/repo','/repo/src'];import pytest;"
    "raise SystemExit(pytest.main(['-q','-p','no:cacheprovider',"
    "'tests/unit/risk/test_r10_gate_contracts.py::test_hash_seeds_in_fresh_unisolated_children_preserve_complete_audit_bytes',"
    "'--junitxml=/evidence/multiaccount-d3-linux.xml']))"
)
argv = [
    "docker", "run", "--rm", "--network", "none", "--pull=never", "--tmpfs", "/tmp",
    "-e", "HYPOTHESIS_PROFILE=gate", "-e", "PYTHONPATH=/repo/src:/repo", "-v", f"{repo}:/repo:ro",
    "-v", f"{evidence}:/evidence:rw", "-w", "/repo",
    "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
    "/opt/venv/bin/python", "-I", "-B", "-c", program,
]
started = datetime.now(UTC).isoformat()
result = subprocess.run(argv, cwd=repo, capture_output=True, text=True, timeout=90, check=False)
after = hashes()
receipt = dict(scope="Focused D3 import-bootstrap repair only; prior52 pass retained; no full R10 acceptance",
               started_utc=started, finished_utc=datetime.now(UTC).isoformat(), command=argv,
               exit_code=result.returncode, hashes_before=before, hashes_after=after,
               files_unchanged=before == after, stdout=result.stdout, stderr=result.stderr)
(evidence / "multiaccount-d3-linux.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
print(json.dumps({key: receipt[key] for key in ("exit_code", "files_unchanged", "stdout", "stderr")}))
raise SystemExit(result.returncode if before == after else 2)
