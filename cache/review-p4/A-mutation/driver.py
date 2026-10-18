"""A-mutation driver: apply each mutant to a work copy, run its tests in leg B, restore.

    C:/Python314/python.exe -I driver.py <workdir-name> <id> [<id> ...]
    C:/Python314/python.exe -I driver.py check          (verify every old text occurs once)
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from mutants import MUTANTS  # noqa: E402

PYTHON = "C:/Python314/python.exe"
RESULTS = HERE / "results"
TESTS = {
    "domain": [
        "tests/unit/risk",
        "tests/integration/risk",
        "tests/unit/config",
        "tests/unit/adapters/binance/test_parse_instrument_risk.py",
    ],
    "arch": ["tests/architecture/test_risk_static.py", "tests/architecture/test_tripwires.py", "tests/architecture/test_import_contracts.py"],
}
MARK = "LINUX-GATE-RESULT "
import os
EXTRA = os.environ.get("AMUT_EXTRA", "").split()


def table() -> dict[str, tuple]:
    return {row[0]: row for row in MUTANTS}


def check() -> None:
    work = HERE / "work"
    bad = 0
    for mid, _task, path, old, new, _edit, _tests in MUTANTS:
        text = (work / path).read_text(encoding="utf-8")
        n = text.count(old)
        if n != 1 or old == new:
            print(f"{mid}: old occurs {n} times")
            bad += 1
    print(f"{len(MUTANTS)} mutants, {bad} bad")


def run_one(workdir: Path, row: tuple) -> dict:
    mid, task, path, old, new, edit, tests = row
    target = workdir / path
    original = target.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    text = original.decode("utf-8")
    if text.count(old) != 1:
        return {"id": mid, "status": "BAD", "detail": "old text not unique"}
    target.write_bytes(text.replace(old, new).encode("utf-8"))
    try:
        command = [
            PYTHON, "-I", str(workdir / "scripts" / "linux_gate.py"), "pytest", "--leg", "B",
            "--label", f"A-mut-{mid}", "--", *TESTS[tests], "-x", "-q", "-p", "no:cacheprovider", *EXTRA,
        ]
        done = subprocess.run(
            command, cwd=HERE, capture_output=True, text=True, encoding="utf-8", check=False
        )
    finally:
        target.write_bytes(original)
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"{target} not restored")
    output = done.stdout + done.stderr
    (RESULTS / f"{mid}.log").write_text(output, encoding="utf-8")
    report = None
    for line in output.splitlines():
        if line.startswith(MARK):
            report = json.loads(line[len(MARK):])
    step = (report or {}).get("steps", {}).get("pytest-B", {})
    rep = step.get("report") or {}
    failures = rep.get("failures", [])
    outcomes = rep.get("outcomes", {})
    if done.returncode == 0:
        status = "SURVIVED"
    elif report is None or not rep:
        status = "ERROR"
    else:
        status = "KILLED"
    names = []
    for item in failures:
        if isinstance(item, dict):
            names.append(item.get("nodeid") or item.get("id") or json.dumps(item)[:200])
        else:
            names.append(str(item)[:200])
    result = {
        "id": mid, "task": task, "path": path, "edit": edit, "status": status,
        "exit": done.returncode, "outcomes": outcomes, "killed_by": names[:3],
    }
    (RESULTS / f"{mid}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def main() -> None:
    if sys.argv[1] == "check":
        check()
        return
    workdir = HERE / sys.argv[1]
    rows = table()
    RESULTS.mkdir(exist_ok=True)
    for mid in sys.argv[2:]:
        result = run_one(workdir, rows[mid])
        print(f"{mid} {result['status']} {result.get('killed_by', '')}", flush=True)


if __name__ == "__main__":
    main()
