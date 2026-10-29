"""Add the run heads and the per-finding resolution to r2/summary.json."""

import json
import sys

PATH = sys.argv[1]
with open(PATH, encoding="utf-8") as handle:
    data = json.load(handle)
data["run_heads"] = {
    "windows_focused_and_mypy": "working tree of f7250106c (before the HANDOFF-only merge)",
    "linux_focused": "33a35b8a2 (unpushed first merge of 9cadb8267; replaced by 3abde9de4, which "
    "differs from it only in docs/HANDOFF.md)",
    "mutation_scratch_trees": "git archive of 33a35b8a2 (code identical to 3abde9de4)",
    "linux_broad": "3abde9de4 (pushed head)",
}
data["broad_paths"] = (
    "r2/broad_paths.txt (251 paths): whole tests/unit/{brain,config,ctl,service}, tests/architecture, "
    "tests/integration/{brain,service}, tests/unit/{marketcheck,boundary,scaffold}, plus 241 other "
    "test files in the transitive import closure of the 53 Python modules changed by origin/main.."
    "HEAD (r2/closure.py, r2/closure.out)"
)
data["findings"] = {
    "1 summary wording": "FIXED in ../summary.json (first wording kept as status_now_as_first_written; "
    "byte copy ../summary.round1-as-written.json). Round 2 focused Linux ran both original-RED tests "
    "(test_pool_runtime [account] and the HYG tripwire): GREEN",
    "2 uncovered folders": "ACCEPTED: ../reviewer-uncovered-linux.log is slice evidence; round 2 broad "
    "set derived from the import closure and is GREEN",
    "3 no broad GREEN at final head": "FIXED: r2/broad-linux.log GREEN at 3abde9de4; round 1's broad "
    "stays RED as recorded",
    "4 keys.py mojibake": "FIXED bf567a7c8 (4 lines restored byte-exact from origin/main; keys.py diff "
    "vs main now only the brain_keys import and *BRAIN_KEYS); tripwire MOJ-1 bcf104514; it also found "
    "tests/unit/brain/test_brain_context.py:275 damaged on main since 8d1de9f64, repaired",
    "5 R20": "FIXED 611ee23dc: test_a_replayed_line_breaks_the_chain_at_the_replay (3 positions); "
    "R20 KILLED 3 failed",
    "6 E01": "FIXED f7250106c: test_every_model_row_must_match_the_model_id_pattern (5 refusals x 21 "
    "keys, 128 accepted); E01 KILLED",
    "7 B01-B06": "FIXED f7250106c: PLAN_RANGES typed from brain PLAN.md 466-500, completeness test and "
    "per-key range test (54 keys); all KILLED",
    "8 E02-E04": "FIXED f7250106c: symbols 1..8 of 2..32 chars, full horizon set; all KILLED",
    "9 mutation replayability": "FIXED: r2/mutate.py holds exact old/new for M1-M7 and all new "
    "mutants; every row stores old/new; each mutant ran against whole test files",
}
with open(PATH, "w", encoding="utf-8") as handle:
    json.dump(data, handle, indent=2)
    handle.write("\n")
print("ok")
