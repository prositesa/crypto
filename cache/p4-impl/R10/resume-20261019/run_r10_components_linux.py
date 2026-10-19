"""One exact pinned 141-case R10 component run, not the authoritative phase gate."""
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

repo = Path(__file__).resolve().parents[4]
evidence = Path(__file__).resolve().parent
expected = {
    "src/trader_domain/risk_evaluate.py": "bac6b2f12aa68eab151f12c1deeb7f76791f08f9166e5394f602521dee090529",
    "src/trader_domain/risk_intent.py": "e68b736ea0afe48e5f0c3f187690608582021dbbd807579daea2e721e155b2f7",
    "src/trader_domain/risk_verdict.py": "9d94d1dd9f11fd8c61d4f0ad5da151cf50dadc5c0ab8018ec3bd2982215bccf7",
    "src/trader_domain/risk_ceilings.py": "ccbf797a1f0fe0dfd28faf793eb31542624344f0039234fa53989fc83c413253",
    "src/trader_domain/risk_replay.py": "fc13032f0bfddbea567b208f9a35401020fd2de23390831e3af2a2c89f4641fb",
    "tests/unit/risk/test_r10_gate_contracts.py": "918a358e4834947718aa7dc6b832462c0e63ad8aa0fe30fb5d67b75696283979",
    "tests/unit/risk/test_r10_numeric_context.py": "084c3018de8dfb29c8eb9f963dd16e151947b92c6f58d8cc39ef4e00d5541071",
    "tests/unit/risk/test_r10_benchmark_context.py": "78e6b0602d2a4100c9a7e674654fef5e82501d10b9aed496a4998b24a9809f0f",
    "tests/unit/risk/test_r10_record_golden.py": "f19299907d84a7effbc51499386c09dc8983184d897383f139c671ab3218ac8e",
    "tests/unit/risk/test_r10_replay_context.py": "5cd1fec1b22447a9cb0c2c771d5b7cc60a6b4a85922442b6dcc3f241ea6b84bf",
    "tests/unit/risk/test_r10_mutation_controls.py": "659142e7f5c9d48a73e7a8ea3e6ee946267e11c81df63b69942b3313e6a8dc82",
}
targets = [name for name in expected if name.startswith("tests/")]

def hashes():
    paths = [*repo.joinpath("src").rglob("*.py"), *repo.joinpath("tests").rglob("*.py"),
             *repo.joinpath("tests/unit/risk/data").rglob("*.json")]
    return {p.relative_to(repo).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(paths)}

before = hashes()
assert all(before[name] == digest for name, digest in expected.items()), {
    name: before[name] for name in expected
}
pytest_args = ["-q", "-p", "no:cacheprovider", *targets,
               "--junitxml=/evidence/r10-components-linux-141.xml"]
program = (
    "import sys;sys.path[:0]=['/repo','/repo/src'];import pytest;"
    f"raise SystemExit(pytest.main({pytest_args!r}))"
)
argv = [
    "docker", "run", "--rm", "--network", "none", "--pull=never", "--tmpfs", "/tmp",
    "-e", "HYPOTHESIS_PROFILE=gate", "-e", "PYTHONPATH=/repo/src:/repo",
    "-v", f"{repo}:/repo:ro", "-v", f"{evidence}:/evidence:rw", "-w", "/repo",
    "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
    "/opt/venv/bin/python", "-I", "-B", "-c", program,
]
started = datetime.now(UTC).isoformat()
result = subprocess.run(argv, cwd=repo, capture_output=True, text=True, timeout=180, check=False)
after = hashes()
junit_path = evidence / "r10-components-linux-141.xml"
suites = ET.parse(junit_path).getroot().findall("testsuite") if junit_path.exists() else []
counts = {name: sum(int(suite.get(name, "0")) for suite in suites)
          for name in ("tests", "failures", "errors", "skipped")}
accepted = result.returncode == 0 and before == after and counts == {
    "tests": 141, "failures": 0, "errors": 0, "skipped": 0
}
receipt = dict(scope="Six frozen R10 component files only; no whole-phase gate or mutation acceptance",
               started_utc=started, finished_utc=datetime.now(UTC).isoformat(), command=argv,
               exit_code=result.returncode, hashes_before=before, hashes_after=after,
               files_unchanged=before == after, watched_file_count=len(before),
               junit_counts=counts, component_acceptance=accepted,
               stdout=result.stdout, stderr=result.stderr)
(evidence / "r10-components-linux-141.json").write_text(json.dumps(receipt, indent=2)+"\n", encoding="utf-8")
print(json.dumps({key: receipt[key] for key in ("exit_code", "files_unchanged", "watched_file_count",
      "junit_counts", "component_acceptance", "stdout", "stderr")}))
raise SystemExit(0 if accepted else 1)
