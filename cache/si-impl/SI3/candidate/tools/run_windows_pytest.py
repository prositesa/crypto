"""SB-SI3-CONS: the union of the part suites on Windows (laptop .venv), in the scratch whole tree.

Supplementary only: the product is Linux only (user, 2026-10-15) and every part was proven on
Linux; the vault's FIFO/flock/O_NOFOLLOW/fchmod code paths cannot run on Windows. The Linux legs
(scripts/linux_gate.py pytest --leg A/B) are the authority. PYTHONPATH puts the scratch tree's
src first, so trader_safebox resolves to the candidate (checked before the run).
Writes candidate/evidence/windows-pytest/run-NNNN/{stdout,stderr,junit.xml,receipt.json}.
Run: C:/Python314/python.exe -I run_windows_pytest.py
"""

import collections
import hashlib
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATE = HERE.parent
CRYPTO = CANDIDATE.parents[3]
assert CRYPTO.name == "CRYPTO"
PYTHON = CRYPTO / ".venv" / "Scripts" / "python.exe"
SELECTION = ["tests/safebox/vault", "tests/safebox/test_duration.py"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    scratch_record = json.loads((CANDIDATE / "evidence" / "scratch-tree.json").read_bytes())
    scratch = CRYPTO / scratch_record["scratch"]
    for relative, entry in scratch_record["overlay"].items():
        if entry.get("overlaid"):
            assert sha(scratch / relative) == entry["sha256"], relative
    base = CANDIDATE / "evidence" / "windows-pytest"
    base.mkdir(parents=True, exist_ok=True)
    number = 1 + max([int(p.name.split("-")[1]) for p in base.glob("run-*")] or [0])
    out = base / f"run-{number:04d}"
    out.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST", "PYTHON"))}
    env["PYTHONPATH"] = os.pathsep.join([str(scratch / "src"), str(scratch)])
    env["PYTHONUTF8"] = "1"
    where = subprocess.run(
        [str(PYTHON), "-c", "import trader_safebox.vault as v, trader_safebox._duration as d;"
         "print(v.__file__); print(d.__file__)"],
        cwd=scratch, env=env, capture_output=True, check=True).stdout.decode().split()
    assert all(Path(p).resolve().is_relative_to(scratch.resolve()) for p in where), where
    command = [str(PYTHON), "-m", "pytest", "-p", "no:cacheprovider", *SELECTION,
               "--continue-on-collection-errors", "-q", "-rfE", f"--junitxml={out / 'junit.xml'}",
               "-o", "junit_family=xunit2"]
    done = subprocess.run(command, cwd=scratch, env=env, capture_output=True, check=False,
                          timeout=1800)
    (out / "stdout.txt").write_bytes(done.stdout)
    (out / "stderr.txt").write_bytes(done.stderr)
    root = ET.parse(out / "junit.xml").getroot()
    cases = []
    for case in root.iter("testcase"):
        outcome = "passed"
        message = ""
        for tag in ("failure", "error", "skipped"):
            node = case.find(tag)
            if node is not None:
                outcome = tag
                message = (node.get("message") or "")[:300]
        cases.append({"file": case.get("classname", ""), "name": case.get("name", ""),
                      "outcome": outcome, "message": message})
    counts = collections.Counter(c["outcome"] for c in cases)
    by_module = collections.defaultdict(collections.Counter)
    for c in cases:
        by_module[c["file"]][c["outcome"]] += 1
    tail = done.stdout.decode("utf-8", "backslashreplace").strip().splitlines()[-1:]
    not_passed = [c for c in cases if c["outcome"] != "passed"]
    reasons = collections.Counter(
        re.sub(r"\s+", " ", c["message"])[:120] for c in not_passed)
    receipt = {
        "task": "SB-SI3-CONS Windows union run (supplementary)",
        "runner_sha256": sha(Path(__file__)),
        "scratch": scratch_record["scratch"],
        "commit": scratch_record["commit"],
        "trader_safebox_resolved_to": where,
        "command": command,
        "exit": done.returncode,
        "summary_line": tail,
        "junit_counts": dict(counts),
        "junit_sha256": sha(out / "junit.xml"),
        "stdout_sha256": sha(out / "stdout.txt"),
        "by_module": {k: dict(v) for k, v in sorted(by_module.items())},
        "not_passed_reasons": dict(reasons.most_common()),
        "not_passed": not_passed,
    }
    (out / "receipt.json").write_bytes((json.dumps(receipt, indent=1) + "\n").encode())
    print(json.dumps({"receipt": str(out / "receipt.json"), "exit": done.returncode,
                      "summary": tail, "junit": dict(counts),
                      "reasons": dict(reasons.most_common())}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
