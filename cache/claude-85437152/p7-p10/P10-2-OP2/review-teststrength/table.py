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
        "A = the slice's tests (OP2 file, 4 OP2 properties, r10 goldens, r10 replay, inputs,",
        "reason codes, intent schema); B = only if A survived: aggregate, mutation guards, verifier",
        "independence and gates, engine gates, r11 v2 context (child-process test deselected),",
        "determinism, recheck, limit set; K = review kill tests (test_op2_review_kills.py).",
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
    (evidence / "table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
