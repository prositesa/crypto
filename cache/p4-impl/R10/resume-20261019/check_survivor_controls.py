"""One offline Linux run of four unmasked survivor and monetary control modules."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
NAME = "crypto-r10-survivor-controls-20261019"
TARGETS = [
    "tests/unit/risk/test_verify_gates.py",
    "tests/unit/risk/test_engine_gates.py",
    "tests/unit/risk/test_records.py",
    "tests/unit/risk/test_r10_record_golden.py",
]


def hashes() -> dict[str, str]:
    names = json.loads((HERE / "fullgate-risk-fixtures-linux.json").read_bytes())["hashes_after"]
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}


def main() -> int:
    label = "survivor-controls-linux"
    paths = {suffix: HERE / f"{label}.{suffix}" for suffix in ("json", "xml", "log")}
    assert not any(path.exists() for path in paths.values())
    before = hashes()
    assert len(before) == 667
    args = ["-q", "-p", "no:cacheprovider", *TARGETS,
            f"--junitxml=/evidence/{label}.xml"]
    code = (
        "import sys;sys.path[:0]=['/repo/src','/repo'];import platform,json;"
        "from pathlib import Path;import trader_domain.risk_evaluate as engine;"
        "assert platform.python_version()=='3.14.8';"
        "assert Path(engine.__file__).resolve()==Path('/repo/src/trader_domain/risk_evaluate.py');"
        "print(json.dumps({'python':sys.version,'engine':engine.__file__}));"
        "import pytest;raise SystemExit(pytest.main(" + repr(args) + "))"
    )
    command = ["docker", "run", "--rm", "--name", NAME, "--network", "none", "--pull=never",
               "--tmpfs", "/tmp", "-e", "HYPOTHESIS_PROFILE=gate", "-e",
               "PYTHONPATH=/repo/src:/repo", "-e", "PYTHONDONTWRITEBYTECODE=1",
               "-v", f"{ROOT}:/repo:ro", "-v", f"{HERE}:/evidence:rw", "-w", "/repo",
               IMAGE, "/opt/venv/bin/python", "-I", "-B", "-c", code]
    started = datetime.now(timezone.utc).isoformat()
    exit_code = None
    error = None
    cleanup = None
    try:
        with paths["log"].open("x", encoding="utf-8") as stream:
            result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, timeout=330)
        exit_code = result.returncode
    except subprocess.TimeoutExpired as exc:
        error = repr(exc)
        result = subprocess.run(["docker", "rm", "-f", NAME], capture_output=True,
                                text=True, encoding="utf-8", timeout=30, check=False)
        cleanup = {"returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
    except Exception as exc:
        error = repr(exc)
    after = hashes()
    counts = None
    cases = []
    if paths["xml"].exists():
        xml = ET.parse(paths["xml"]).getroot()
        suites = list(xml.iter("testsuite"))
        counts = {key: sum(int(s.attrib.get(key, "0")) for s in suites)
                  for key in ("tests", "failures", "errors", "skipped")}
        cases = [[c.attrib["classname"], c.attrib["name"]] for c in xml.iter("testcase")]
    complete = (exit_code == 0 and error is None and before == after and counts is not None
                and counts["tests"] > 0 and all(counts[k] == 0 for k in ("errors", "failures", "skipped")))
    receipt = {"schema": "r10-control-gap-repairs-linux-v1",
               "scope": "Only four TEST modules; unmasked survivor and monetary controls; no production or mutant execution",
               "started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(),
               "image_id": IMAGE, "command": command, "exit_code": exit_code,
               "error": error, "timeout_cleanup": cleanup, "hashes_before": before,
               "hashes_after": after, "files_unchanged": before == after,
               "watched_file_count": len(before), "junit_counts": counts,
               "junit_cases": cases, "focused_acceptance": complete, "phase_acceptance": False,
               "mutant_execution_count": 0}
    with paths["json"].open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"receipt": str(paths["json"]), "exit": exit_code,
                      "counts": counts, "unchanged": before == after, "complete": complete}))
    print(paths["log"].read_text(encoding="utf-8")[-4500:])
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
