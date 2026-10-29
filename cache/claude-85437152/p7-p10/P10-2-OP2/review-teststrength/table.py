"""Write table.md from the review result files: python table.py <evidence_dir>."""

import json
import sys
from pathlib import Path


def main() -> None:
    evidence = Path(sys.argv[1])
    rows: dict[str, dict[str, object]] = {}
    konly: dict[str, dict[str, object]] = {}
    for path in sorted(evidence.glob("results-*.json")):
        for row in json.loads(path.read_text(encoding="utf-8")):
            target = konly if "konly" in path.name else rows
            target[str(row["id"])] = row
    lines = [
        "# P10-2-OP2 adversarial review: the reviewer's own mutants (Windows, scratch copy mtree)",
        "",
        "Head 2038f8f60 (origin/claude/p10-op2). Every mutant on a scratch copy; touched files",
        "restored and sha256-checked against the worktree after each run (worktree never edited).",
        "A = the slice's tests (OP2 file, 4 OP2 properties, r10 goldens, r10 replay, inputs,",
        "reason codes, intent schema: 705 tests); B = only if A survived: test_engine_aggregate,",
        "test_engine_mutation_guards, test_verify_independence, test_verify_gates,",
        "test_engine_gates (354 tests); K = review kill tests (test_op2_review_kills.py, 32 tests,",
        "final version, results-konly-all.json). The rest of the broad set (r11 v2 context minus",
        "its child-process test, determinism, recheck, limit set, ctl risk-engine and",
        "paper-config wiring: 676 passed + 3 tmp-path ERRORs that also occur on a pristine copy)",
        "ran once per survivor GROUP (combo-g1.json, combo-g2.json): no extra kill.",
        "",
        "| id | mutation | existing suite | A | B | review kill tests | first kill |",
        "|---|---|---|---|---|---|---|",
    ]
    for key, row in rows.items():
        a = row.get("A", {})
        b = row.get("B", {})
        k = konly.get(key, row).get("K", {})
        verdict = konly.get(key, row).get("review_kill_tests", "")
        failed = (k.get("failed") or [""])[0]  # type: ignore[union-attr]
        lines.append(
            f"| {key} | {row['plan']} | {row.get('existing_suite', '')} | "
            f"{a.get('summary', '')} | {b.get('summary', '-') if b else '-'} | "  # type: ignore[union-attr]
            f"{verdict} ({k.get('summary', '')}) | {failed} |"  # type: ignore[union-attr]
        )
    for path in sorted(evidence.glob("combo-*.json")):
        combo = json.loads(path.read_text(encoding="utf-8"))
        lines.append("")
        lines.append(
            f"Group {combo['label']} ({' '.join(combo['mutants'])}): {combo['summary']}; "
            f"errors/failures: {', '.join(combo['failed']) or 'none'}"
        )
    rerun = evidence / "rerun" / "results.json"
    if rerun.exists():
        lines.append("")
        lines.append("Re-run of the engineer's mutants (mut/mutate.py on rerun/tree):")
        for row in json.loads(rerun.read_text(encoding="utf-8")):
            lines.append(f"- {row['id']} {row['verdict']}: {row['summary']}")
    (evidence / "table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
