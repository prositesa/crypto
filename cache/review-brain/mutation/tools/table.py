"""One line per mutation: the final verdict of every mutant (batch1-3, batch4 re-runs, verify).

Usage: C:/Python314/python.exe -I table.py <logs dir> <all.json>
"""

import json
import sys
from pathlib import Path

PROPERTY = "test_output_properties.py::test_a_mutated_answer_is_parsed_or_abstains_with_a_clean_message"
TREE = Path("C:/Users/NSDAA/CRYPTO-brain")
EQUIVALENT = {"E2": "equivalent: no public method moves POOLED to ADVISORS_R1 (open_round has no POOLED entry)"}


def results(path: Path) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("MUTRESULT "):
            item = json.loads(line[len("MUTRESULT ") :])
            found[item["id"]] = item
    return found


def main() -> int:
    logs = Path(sys.argv[1])
    spec = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["mutants"]
    first: dict[str, dict] = {}
    for name in ("batch1.log", "batch2.log", "batch3.log"):
        first.update(results(logs / name))
    rerun = results(logs / "batch4.log")
    verify = {**results(logs / "verify.log"), **results(logs / "verify2.log")}
    counts = {"KILLED": 0, "SURVIVED": 0}
    for m in spec:
        mid = m["id"]
        text = (TREE / m["file"]).read_text(encoding="utf-8")
        line = text.count("\n", 0, text.find(m["old"])) + 1
        item = rerun.get(mid, first[mid])
        status = item["status"]
        counts[status] += 1
        where = f"{m['file'].split('/')[-1]}:{line}"
        if status == "KILLED":
            tests = [t for t in item["detail"].split("; ") if PROPERTY not in t]
            note = "KILLED by " + tests[0].split("/")[-1]
        else:
            killer = verify.get(mid)
            if mid in EQUIVALENT:
                note = "SURVIVED (" + EQUIVALENT[mid] + ")"
            else:
                state = "verified KILLED" if killer and killer["status"] == "KILLED" else "NOT verified"
                name = killer["detail"].split("::")[-1] if killer else "-"
                note = f"SURVIVED (1071 passed); killer {name} {state}"
            if mid in rerun:
                note += " [re-run with a clean example database]"
        print(f"{mid} {where} {m['desc']} -> {note}")
    print(counts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
