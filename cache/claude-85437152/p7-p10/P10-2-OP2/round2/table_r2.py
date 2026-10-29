"""Write the round-2 mutation table (markdown) from results-all.json and the rerun."""

import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
first = json.loads((out / "results-all.json").read_text(encoding="utf-8"))
rerun = {row["id"]: row for row in json.loads((out / "results-C0-N11b-R11.json").read_text(encoding="utf-8"))}
notes = {
    "N11b": "run 1 SURVIVED (K 144 passed, B 712 passed); the test was strengthened (commit 33799a53b) and the rerun KILLED it",
    "R11": "run 1 'killed' by a syntax error of its own anchor (INVALID, not counted); rerun with a syntax-valid anchor KILLED it",
    "N9": "expected masked for the candidate; KILLED by P4's test_verify_gates economic-age test (no facts, stale sample, unjudged book)",
}
lines = [
    "# P10-2-OP2 review round 2: mutation table (L12)",
    "",
    "Driver: round2/mutate_r2.py (run 1: mutate_r2.run1.py, the same mutants; the rerun adds a",
    "syntax check of every mutated file and the fixed R11 anchor). Each mutant is applied to a",
    "scratch copy (round2/tree), never the worktree; every touched file is restored and its sha256",
    "checked against the worktree after each run. Windows, C:/Users/NSDAA/CRYPTO/.venv python.",
    "K = test_op2_guards, test_op2_fast_budget, the five OP2 properties, the v1 AST pin and",
    "test_verify_gates' economic-age test (-x); B (only when K passes) = test_engine_gates,",
    "test_verify_gates, test_verify_independence, test_engine_mutation_guards, test_engine_aggregate,",
    "the r10 golden and replay files, test_inputs, test_intent_schema (-x).",
    "Run 1 on worktree head 1e9e2a458 (tests at cf4f62440 + e95bae9e6); rerun on 33799a53b.",
    "",
    "| id | mutation | verdict | K | B | first failing test | note |",
    "|---|---|---|---|---|---|---|",
]


def line(row: dict, note: str) -> str:
    k = row["K"]
    b = row.get("B", {"summary": "-", "failed": []})
    failed = (k["failed"] or b["failed"] or [""])[0].replace("FAILED ", "").replace("ERROR ", "")
    return (
        f"| {row['id']} | {row['plan'].replace('|', '/')} | {row['verdict']} | {k['summary']} | "
        f"{b['summary']} | {failed.replace('|', '/')[:170]} | {note} |"
    )


final = []
for row in first:
    chosen = rerun.get(row["id"], row) if row["id"] in {"N11b", "R11"} else row
    final.append(chosen)
    lines.append(line(chosen, notes.get(row["id"], "")))
lines.append(line(rerun["C0"], "control of the rerun tree"))
mutants = [row for row in final if row["id"] != "C0"]
killed = sum(1 for row in mutants if row["verdict"] == "KILLED")
survived = [row["id"] for row in mutants if row["verdict"] != "KILLED"]
lines += [
    "",
    f"Mutants: {len(mutants)}; KILLED {killed}; not killed: {', '.join(survived) or 'none'}. "
    "Controls: run 1 C0 and rerun C0 both pass K and B.",
    "",
    "Review mutants not re-run: R10 (now N17, the same edit on the moved code), R24 (now N18: the",
    "window was removed, so 'keep any feasible L_cur' is the dropped size check), R29 and R30 (the",
    "[L*, L_hi] window they mutated no longer exists: the size check carries it), R31 (now N18).",
]
(out / "table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(lines[-6])
