"""Ledger mutations judged by the gate's own verdict function (review of L1; not part of the tree).

The observed results are the result lines of the real gate run .cache/linux-gate/L5/run-0002 (the
L5 acceptance run, GREEN). Each mutant edits a COPY of scripts/linux_ledger.json in memory and
asks scripts/linux_gate.compare (the copy's module, identical to the tree's) for the verdict. A
GREEN verdict means the gate does not notice the ledger edit.

C:/Python314/python.exe -I .cache/review-linux/mut-l1l5/tools/ledger_mutants.py
"""

import copy
import json
import sys
from pathlib import Path

TREE = Path("C:/Users/NSDAA/CRYPTO")
WORK = TREE / ".cache" / "review-linux" / "mut-l1l5" / "work"
RUN = TREE / ".cache" / "linux-gate" / "L5" / "run-0002"
sys.path.insert(0, str(WORK))

from scripts import linux_gate as g  # noqa: E402


def observed() -> g.Observed:
    results = {}
    for job in ("tools", "pytest-A", "pytest-B"):
        text = (RUN / f"{job}.log").read_text(encoding="utf-8", errors="replace")
        result = g.find_result(text)
        assert result is not None, job
        results[job] = result
    return g.observe(results)


def verdict(document: dict, seen: g.Observed, label: str) -> tuple[str, list[str], list[str]]:
    ledger, problems = g.parse_ledger(document)
    findings, notes = g.compare(ledger, seen, label)
    findings = problems + findings
    return ("RED" if findings else "GREEN"), findings, notes


def main() -> int:
    base = json.loads((TREE / "scripts" / "linux_ledger.json").read_text(encoding="utf-8"))
    seen = observed()
    print("baseline", verdict(base, seen, "L5")[0], "skips", {k: dict(v) for k, v in seen.skips.items()})

    def ceiling_raised(doc: dict) -> None:
        doc["skips"][0]["ceiling"] = 200

    def hide_new_failure(doc: dict) -> None:
        # A later task breaks a store test and adds a ledger row for it, owned by L7.
        for leg in ("A", "B"):
            doc["pytest"].append({
                "id": "tests/unit/store/test_writer_lock.py::test_second_lock_object_is_refused_even_in_the_same_process",
                "kind": "failed", "leg": leg, "owner": "L7",
                "reason": "planted: a regression hidden by a new ledger row",
            })

    def hide_new_skips(doc: dict) -> None:
        doc["skips"].append({"reason": "planted: skipped on Linux", "ceiling": 40, "owner": "L7",
                             "why": "planted"})

    def stale_row(doc: dict) -> None:
        doc["pytest"].append({"id": "tests/unit/store/test_volume.py::test_blank_lines_are_ignored",
                              "kind": "failed", "leg": "B", "owner": "L7", "reason": "planted"})

    def mypy_count(doc: dict) -> None:
        doc["mypy"][3]["count"] = 4

    def mypy_row_removed(doc: dict) -> None:
        del doc["mypy"][0]

    def owner_earlier(doc: dict) -> None:
        doc["pytest"][0]["owner"] = "L5"

    def pytest_row_removed(doc: dict) -> None:
        del doc["pytest"][0]

    def kind_changed(doc: dict) -> None:
        doc["pytest"][6]["kind"] = "error"

    mutants = {
        "LG1 skip ceiling 113 -> 200": (ceiling_raised, None),
        "LG2 new failure + new ledger row (owner L7)": (hide_new_failure, "regression"),
        "LG3 40 new skips + new skip row (owner L7)": (hide_new_skips, "skips"),
        "LG4 row for a passing test": (stale_row, None),
        "LG5 mypy count 3 -> 4": (mypy_count, None),
        "LG6 mypy row removed": (mypy_row_removed, None),
        "LG7 L6 row re-owned to L5 (label L6)": (owner_earlier, None),
        "LG8 pytest row removed": (pytest_row_removed, None),
        "LG9 kind failed -> error": (kind_changed, None),
    }
    for name, (edit, planted) in mutants.items():
        doc = copy.deepcopy(base)
        edit(doc)
        run = copy.deepcopy(seen)
        if planted == "regression":
            node = ("tests/unit/store/test_writer_lock.py::"
                    "test_second_lock_object_is_refused_even_in_the_same_process")
            run.failures |= {(node, "failed", "A"), (node, "failed", "B")}
        if planted == "skips":
            for leg in ("A", "B"):
                run.skips[leg]["planted: skipped on Linux"] = 40
        label = "L6" if name.startswith("LG7") else "L5"
        result, findings, notes = verdict(doc, run, label)
        print(f"{name}: {result} under label {label}; findings {findings[:2]}; notes {notes[:2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
