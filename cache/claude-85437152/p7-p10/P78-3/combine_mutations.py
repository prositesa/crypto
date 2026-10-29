"""P78-3: combine the Windows and Linux mutation results into mutations.json (one row per mutant)."""

import json
import sys
from pathlib import Path

evidence = Path(sys.argv[1])
head = sys.argv[2]
mutants = json.loads((evidence / "mutants.json").read_text(encoding="utf-8"))
windows = json.loads((evidence / "mutations-windows.json").read_text(encoding="utf-8"))
linux = json.loads((evidence / "mutations-linux.json").read_text(encoding="utf-8"))
rows = []
for mutant in mutants:
    mid = mutant["id"]
    runs = {}
    for name, table in (("windows", windows), ("linux", linux)):
        if mid in table:
            result = table[mid]
            runs[name] = {
                "status": result["status"],
                "red_test": (result.get("evidence") or [""])[0],
                "restored_sha256": result.get("restored_sha256"),
                "original_sha256": result.get("original_sha256"),
            }
    statuses = {run["status"] for run in runs.values()}
    rows.append(
        {
            "id": mid,
            "file": mutant["file"],
            "desc": mutant["desc"],
            "tests": mutant["tests"],
            "runs": runs,
            "verdict": "KILLED" if statuses == {"KILLED"} else "OPEN:" + ",".join(sorted(statuses)),
        }
    )
summary = {
    "slice": "P78-3-providers",
    "head": head,
    "copies": "git archive of the head into .cache/.../P78-3/copy (Windows) and copy-linux (Linux)",
    "rule": "each mutant applied alone; the file restored byte-exact (sha256 asserted) after the run",
    "windows_skip": "-k 'not owned_s09 and not controlled_non_events and not s09-documented' "
    "(Grok S09 owned-pipe cases fail on Windows on origin/main too)",
    "total": len(rows),
    "killed": sum(row["verdict"] == "KILLED" for row in rows),
    "rows": rows,
}
(evidence / "mutations.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
print(summary["total"], "mutants,", summary["killed"], "killed")
for row in rows:
    if row["verdict"] != "KILLED":
        print("OPEN", row["id"], row["verdict"])
