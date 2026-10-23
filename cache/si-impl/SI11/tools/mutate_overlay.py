"""Run the SI11 mutation table on a scratch COPY of the overlay, never on a tracked tree.

    C:/Python314/python.exe -I mutate_overlay.py <mutroot> <mutations.json> <out.json> <rounds> <python>

For each round and each mutation: the old text must occur exactly once in the copy; it is
replaced, the named tests run (Windows pytest, HYPOTHESIS_PROFILE=gate: derandomized, no example
database, so a stored failure cannot do the killing), the file is restored and its sha256
checked. KILLED means pytest exit 1 with at least one failed test; any other exit is INFRA. A
baseline run of the union of the named tests on the unmutated copy must pass first. A file left
mutated by an interrupted run is restored at the start (the state file names it).
"""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

TIMEOUT_S = 900
_FAILED = re.compile(r"(\d+) failed")
_PASSED = re.compile(r"(\d+) passed")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(root: Path, python: str, tests: list[str], tag: str) -> dict[str, object]:
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(root / "src")
    environment["HYPOTHESIS_PROFILE"] = "gate"
    command = [
        python, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
        f"--basetemp={root / '.cache' / 'mut-pt' / tag}", *tests,
    ]  # fmt: skip
    done = subprocess.run(
        command, cwd=root, env=environment, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=TIMEOUT_S, check=False,
    )  # fmt: skip
    tail = (done.stdout + done.stderr).strip().splitlines()[-1:] or [""]
    failed = _FAILED.search(tail[0])
    passed = _PASSED.search(tail[0])
    return {
        "exit": done.returncode,
        "failed": int(failed[1]) if failed else 0,
        "passed": int(passed[1]) if passed else 0,
        "tail": tail[0],
    }


def recover(state: Path, root: Path) -> None:
    if not state.is_file():
        return
    record = json.loads(state.read_text(encoding="utf-8"))
    target = root / record["path"]
    original = Path(record["backup"]).read_bytes()
    if sha256(original) != record["sha256"]:
        raise SystemExit("the backup does not match its hash; restore by hand")
    target.write_bytes(original)
    state.unlink()


def main() -> int:
    root, table, out = (Path(arg).resolve() for arg in sys.argv[1:4])
    rounds, python = int(sys.argv[4]), sys.argv[5]
    state = root / ".cache" / "mutate-state.json"
    backups = root / ".cache" / "mut-backups"
    backups.mkdir(parents=True, exist_ok=True)
    recover(state, root)
    mutations = json.loads(table.read_text(encoding="utf-8"))
    union = sorted({test for mutation in mutations for test in mutation["tests"]})
    baseline = run(root, python, union, "baseline")
    results: dict[str, object] = {"baseline": baseline, "rounds": []}
    if baseline["exit"] != 0:
        out.write_text(json.dumps(results, indent=1), encoding="utf-8")
        print("baseline is not green", baseline)
        return 1
    for number in range(1, rounds + 1):
        rows = []
        for mutation in mutations:
            target = root / mutation["path"]
            original = target.read_bytes()
            old = mutation["old"].encode("utf-8")
            new = mutation["new"].encode("utf-8")
            if original.count(old) != 1:
                rows.append({"id": mutation["id"], "verdict": "INFRA", "why": "old text count"})
                continue
            backup = backups / f"{mutation['id']}.bak"
            backup.write_bytes(original)
            state.write_text(
                json.dumps(
                    {"path": mutation["path"], "backup": str(backup), "sha256": sha256(original)}
                ),
                encoding="utf-8",
            )
            target.write_bytes(original.replace(old, new))
            try:
                outcome = run(root, python, mutation["tests"], f"r{number}-{mutation['id']}")
            finally:
                target.write_bytes(original)
                if sha256(target.read_bytes()) != sha256(original):
                    raise SystemExit(f"{target} could not be restored")
                state.unlink()
            killed = outcome["exit"] == 1 and int(str(outcome["failed"])) > 0
            rows.append(
                {"id": mutation["id"], "verdict": "KILLED" if killed else "SURVIVED_OR_INFRA"}
                | outcome
            )
            print(number, mutation["id"], rows[-1]["verdict"], outcome["tail"], flush=True)
        results["rounds"].append(rows)  # type: ignore[union-attr]
        out.write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
