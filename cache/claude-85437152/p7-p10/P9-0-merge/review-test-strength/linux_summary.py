"""Summarise a linux_gate log: outcomes and whether every failure lies in the reviewer probe file."""

import json
import sys

text = open(sys.argv[1], encoding="utf-8-sig", errors="replace").read()
marker = "LINUX-GATE-RESULT "
start = text.rindex(marker) + len(marker)
result, _ = json.JSONDecoder().raw_decode(text[start:])
step = result["steps"]["pytest-B"]
report = step["report"]
failures = [f["id"] for f in report["failures"]]
outside = [f for f in failures if "test_review_" not in f]
print(json.dumps({
    "started_utc": result["started_utc"],
    "pytest_B_exit": step["exit"],
    "seconds": step["seconds"],
    "outcomes": report["outcomes"],
    "failures": len(failures),
    "failures_outside_probe": outside,
    "skips": report.get("skips"),
}, indent=1))
