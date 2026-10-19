"""Focused Linux checks for the first whole-gate architecture/input-contract failures."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path.cwd()
HERE = Path(__file__).resolve().parent
IMAGE = "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
TARGETS = [
    "tests/architecture/test_tripwires.py::test_every_text_open_and_decode_names_utf8",
    "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
    "tests/unit/risk/test_inputs.py",
    "tests/unit/risk/test_r10_gate_contracts.py",
    "tests/unit/risk/test_r10_replay_context.py",
    "tests/unit/risk/test_r10_record_golden.py",
]


def hashes() -> dict[str, str]:
    names = json.loads((HERE / "r10-components-linux-141.json").read_bytes())["hashes_before"]
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names}


def main() -> int:
    label = sys.argv[1]
    assert label.replace("-", "").isalnum()
    output = HERE / f"{label}.json"
    log = HERE / f"{label}.log"
    assert not output.exists() and not log.exists()
    before = hashes()
    pytest_args = ["-q", "-p", "no:cacheprovider", *TARGETS, f"--junitxml=/evidence/{label}.xml"]
    code = "import sys;sys.path[:0]=['/repo','/repo/src'];import pytest;raise SystemExit(pytest.main(" + repr(pytest_args) + "))"
    argv = ["docker", "run", "--rm", "--network", "none", "--pull=never", "--tmpfs", "/tmp",
            "-e", "HYPOTHESIS_PROFILE=gate", "-e", "PYTHONPATH=/repo/src:/repo",
            "-v", f"{ROOT}:/repo:ro", "-v", f"{HERE}:/evidence:rw", "-w", "/repo", IMAGE,
            "/opt/venv/bin/python", "-I", "-B", "-c", code]
    started = datetime.now(timezone.utc).isoformat()
    with log.open("x", encoding="utf-8") as handle:
        result = subprocess.run(argv, stdout=handle, stderr=subprocess.STDOUT, timeout=600)
    after = hashes()
    record = {"scope": "Focused first fullgate contract/architecture repairs, not wholeR10 acceptance",
              "started_utc": started, "finished_utc": datetime.now(timezone.utc).isoformat(),
              "command": argv, "exit": result.returncode, "hashes_before": before,
              "hashes_after": after, "unchanged": before == after}
    with output.open("x", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2)
        handle.write("\n")
    print(json.dumps({"receipt": str(output), "exit": result.returncode, "unchanged": before == after}))
    print(log.read_text(encoding="utf-8")[-5000:])
    return result.returncode or int(before != after)


if __name__ == "__main__":
    raise SystemExit(main())
