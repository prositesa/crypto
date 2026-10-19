"""One focused Linux run after the seven full-gate fixture failures; not phase acceptance."""
from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[4]
EVIDENCE = Path(__file__).resolve().parent
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
EXPECTED = {
    "tests/unit/risk/test_engine_boundaries.py": "5d12803221f72482121bdf1bdc5e4d1cce72c03483d21639578e50d781f151d4",
    "tests/unit/risk/test_engine_execution_caps.py": "dc0f05004ce87735a2ac17e2fe7a527d932cec261417156ef3eece3cafdc889f",
    "tests/unit/risk/test_engine_gates.py": "0ece3adf50f8f5c65a7db5edd50160de24e11f64c6ae241ba8189bef217da18f"
}
TARGETS = tuple(EXPECTED)
NAME = "crypto-r10-risk-fixture-20261019"
RECEIPT = EVIDENCE / "fullgate-risk-fixtures-linux.json"
JUNIT = EVIDENCE / "fullgate-risk-fixtures-linux.xml"


def hashes() -> dict[str, str]:
    paths = [*ROOT.joinpath("src").rglob("*.py"), *ROOT.joinpath("tests").rglob("*.py"),
             *ROOT.joinpath("tests/unit/risk/data").rglob("*.json")]
    return {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(paths)}


def main() -> int:
    if RECEIPT.exists() or JUNIT.exists():
        raise ValueError("Focused receipt already exists; do not overwrite or rerun unchanged tests")
    before = hashes()
    if any(before[name] != expected for name, expected in EXPECTED.items()):
        raise ValueError("Authorized test-source pin changed before run")
    args = ["-q", "-p", "no:cacheprovider", *TARGETS,
            "--junitxml=/evidence/fullgate-risk-fixtures-linux.xml"]
    program = (
        "import sys;sys.path[:0]=['/repo/src','/repo'];"
        "import platform,json;from pathlib import Path;"
        "import trader_domain.risk_evaluate as engine;"
        "assert platform.python_version()=='3.14.8';"
        "assert Path(engine.__file__).resolve()==Path('/repo/src/trader_domain/risk_evaluate.py');"
        "print(json.dumps({'python':sys.version,'engine':engine.__file__}));"
        f"import pytest;raise SystemExit(pytest.main({args!r}))"
    )
    command = [
        "docker", "run", "--rm", "--name", NAME, "--network", "none", "--pull=never",
        "--tmpfs", "/tmp", "-e", "HYPOTHESIS_PROFILE=gate",
        "-e", "PYTHONPATH=/repo/src:/repo", "-e", "PYTHONDONTWRITEBYTECODE=1",
        "-v", f"{ROOT}:/repo:ro", "-v", f"{EVIDENCE}:/evidence:rw", "-w", "/repo",
        IMAGE, "/opt/venv/bin/python", "-I", "-B", "-c", program,
    ]
    started = datetime.now(UTC).isoformat()
    timed_out = False
    error = None
    cleanup = None
    try:
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                              encoding="utf-8", timeout=240, check=False)
        exit_code, stdout, stderr = done.returncode, done.stdout, done.stderr
    except subprocess.TimeoutExpired as failure:
        timed_out = True
        exit_code = None
        stdout = failure.stdout.decode("utf-8", "replace") if isinstance(failure.stdout, bytes) else failure.stdout or ""
        stderr = failure.stderr.decode("utf-8", "replace") if isinstance(failure.stderr, bytes) else failure.stderr or ""
        stopped = subprocess.run(["docker", "rm", "--force", NAME], cwd=ROOT, capture_output=True,
                                 text=True, encoding="utf-8", timeout=30, check=False)
        cleanup = {"exit": stopped.returncode, "stdout": stopped.stdout, "stderr": stopped.stderr}
    except OSError as failure:
        exit_code, stdout, stderr, error = None, "", "", str(failure)
    after = hashes()
    counts = {}
    cases = []
    try:
        xml = ET.parse(JUNIT).getroot()
        suites = list(xml.iter("testsuite"))
        counts = {key: sum(int(suite.get(key, "0")) for suite in suites)
                  for key in ("tests", "failures", "errors", "skipped")}
        cases = [(case.get("classname"), case.get("name")) for case in xml.iter("testcase")]
    except (OSError, ET.ParseError) as failure:
        error = (error or "") + " JUnit: " + str(failure)
    modules = {name.rsplit("/", 1)[-1].removesuffix(".py") for name in TARGETS}
    actual_modules = {name.rsplit(".", 1)[-1] for name, _ in cases if name}
    passed = (exit_code == 0 and not timed_out and error is None and before == after
              and counts.get("tests", 0) > 0
              and all(counts.get(key) == 0 for key in ("failures", "errors", "skipped"))
              and actual_modules == modules)
    record = {
        "schema": "r10-fullgate-risk-fixtures-linux-v1", "scope": "Three authorized TEST-only repairs; no whole-R10 or mutation acceptance",
        "started_utc": started, "finished_utc": datetime.now(UTC).isoformat(),
        "image_id": IMAGE, "command": command, "exit_code": exit_code, "timed_out": timed_out,
        "error": error, "timeout_cleanup": cleanup, "hashes_before": before, "hashes_after": after,
        "files_unchanged": before == after, "watched_file_count": len(before),
        "junit_counts": counts, "junit_cases": cases, "all_three_modules_present": actual_modules == modules,
        "focused_acceptance": passed, "phase_acceptance": False, "stdout": stdout, "stderr": stderr,
    }
    with RECEIPT.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(record, indent=2) + "\n")
    print(json.dumps({key: record[key] for key in ("exit_code", "timed_out", "error",
          "files_unchanged", "watched_file_count", "junit_counts", "all_three_modules_present",
          "focused_acceptance", "stdout", "stderr")}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
