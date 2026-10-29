"""Correct the round-1 summary.json of P9-0-merge (review finding 1) without losing its record.

The wrong sentence is kept under "status_now_as_first_written"; the corrected one replaces it.
Usage: python fix_summary.py <summary.json>
"""

import json
import sys

PATH = sys.argv[1]
with open(PATH, encoding="utf-8") as handle:
    data = json.load(handle)
red = data["original_red_aeffd5ad"]
if "status_now_as_first_written" not in red:
    red["status_now_as_first_written"] = red["status_now"]
red["status_now"] = (
    "tests/unit/brain/test_pool_runtime.py::...[account] PASSED on Linux leg B in both the focused "
    "run at 8f240a39d (focused-linux.log, 1012 passed / 1 failed) and the broad run at 282cf18fd "
    "(broad-linux.log, 10864 passed / 5 failed). tests/architecture/test_tripwires.py::"
    "test_no_import_time_side_effect_and_no_mutable_global_in_src was NOT in the focused run (its "
    "21 paths are all under tests/unit/{brain,config,ctl,service}); it PASSED only in the broad "
    "run at 282cf18fd. Corrected in round 2 after review finding 1; round 2 re-ran both tests in "
    "its focused Linux run (r2/focused-linux.log)."
)
data["review_corrections_round2"] = {
    "finding_1": "status_now above corrected; the first wording is kept in "
    "status_now_as_first_written",
    "finding_2": "reviewer-uncovered-linux.log (GREEN, 2514 passed, 0 failed at 3b8b5c24a over "
    "tests/integration/service tests/unit/marketcheck tests/unit/boundary tests/unit/scaffold) is "
    "part of this slice's evidence; round 2 derives the broad set from the import closure "
    "(r2/closure.out)",
    "finding_3": "the round-1 broad run stays RED as recorded (282cf18fd, 10864 passed / 5 "
    "failed); no broad GREEN is claimed for round 1. Round 2's broad run at its final head is "
    "r2/broad-linux.log",
    "see": "r2/summary.json",
}
with open(PATH, "w", encoding="utf-8") as handle:
    json.dump(data, handle, indent=2, ensure_ascii=False)
    handle.write("\n")
print("ok")
