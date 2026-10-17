"""Merges results-rerun.json (the round-2 survivors run again after the tests that kill them were added) into
results-rev.json of RC-KR3 and RC-KR4, and records the argued-equivalent survivors. Offline; writes only those files."""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EQUIVALENT = {
    "N41 instants already past are scheduled": (
        "EQUIVALENT: FundingSchedule.next_slot deletes every instant <= now before it picks the next slot, so an "
        "instant learned in the past is never taken; the `instant > now` filter in learn() only keeps the dict "
        "small. No input reaches a different slot, tag or wait."),
}

for folder in (HERE, HERE.parent / "RC-KR4"):
    results = json.loads((folder / "results-rev.json").read_text(encoding="utf-8"))
    rerun = {r["mutant"]: r for r in json.loads((folder / "results-rerun.json").read_text(encoding="utf-8"))}
    for row in results:
        again = rerun.get(row["mutant"])
        if again is not None:
            row.clear()
            row.update(again | {"note": "survived the first run; run again after the killing test was added"})
        if row["mutant"] in EQUIVALENT and row.get("status") == "SURVIVED":
            row["status"] = "SURVIVED (argued equivalent)"
            row["equivalence"] = EQUIVALENT[row["mutant"]]
    (folder / "results-rev.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    counts: dict[str, int] = {}
    for row in results:
        key = row["status"].split(" (")[0].split(":")[0]
        counts[key] = counts.get(key, 0) + 1
    print(folder.name, counts)
