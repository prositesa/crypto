"""Independent cache-artifact reversal and complete board-owner coverage check."""

import hashlib
import json
from pathlib import Path

OUT = Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/handoff-current-reconciliation")
before = (OUT / "before-HANDOFF.md").read_bytes().decode("utf-8").replace("\r\n", "\n")
after = (OUT / "after-HANDOFF-proposed.md").read_bytes().decode("utf-8").replace("\r\n", "\n")
old_board = (OUT / "before-board.md").read_bytes().decode("utf-8").replace("\r\n", "\n")
new_board = (OUT / "after-board-proposed.md").read_bytes().decode("utf-8").replace("\r\n", "\n")
old_now = "## Now (latest checkpoint first; assistant/session ownership is on the work board)"
historical = "## Historical checkpoints (superseded; not current claims or instructions)\n\nThe complete earlier checkpoint bytes are retained below for provenance. Only the single Now\nsection and current work board above describe active work; later authoritative evidence wins.\n"
reversed_text = after[:after.index("## Now (")] + old_now + after[after.index(historical) + len(historical):]
reversed_text = reversed_text.replace("\n\n### ملخصات تاريخية — ليست الحالة الحالية", "", 1)
reversed_text = reversed_text.replace("## Earlier historical entries (2026-10-19 onwards; Codex laptop sequential continuation)", '## Earlier "Now" entries (2026-10-19 onwards; Codex laptop sequential continuation)', 1)
fv_at = reversed_text.index("## FV rows")
reversed_text = reversed_text[:fv_at] + old_board + reversed_text[fv_at:]
assert reversed_text == before


def rows(board: str) -> dict[str, tuple[str, str]]:
    values = {}
    for line in board.splitlines():
        if line.startswith("| ") and line != "| Task | Machine | State |":
            task, owner, state = line[2:-2].split(" | ", 2)
            assert task not in values
            values[task] = owner, state
    return values


old_rows, new_rows = rows(old_board), rows(new_board)
assert set(old_rows) == set(new_rows)
assert all(old_rows[task][0] == new_rows[task][0] for task in old_rows)
receipt = json.loads((OUT / "receipt.json").read_text(encoding="utf-8"))
updated_tasks = {item["task"] for item in receipt["changes"]}
assert all(old_rows[task] == new_rows[task] for task in old_rows if task not in updated_tasks)
phase4 = [task for task in old_rows if task.startswith(("P4 ", "Phase 4 ", "H4 R9", "Integrated180", "Coherent phase4", "Shared gate closure", "R14 three", "KR1 settlement", "MV8 OKX"))]
assert all(task in updated_tasks for task in phase4)
result = {
    "status": "EXACT_REVERSAL_AND_BOARD_COVERAGE_CLOSED",
    "proposal_receipt_sha256": hashlib.sha256((OUT / "receipt.json").read_bytes()).hexdigest(),
    "normalized_full_original_reconstructed_exactly": True,
    "meaning": "Only declared new current state, owner-preserving board state replacements/relocation and historical headings need reversing; all original checkpoint/history bytes and untouched sections reconstruct exactly.",
    "all_board_task_names_exact": True,
    "all44_owner_fields_exact": True,
    "all13_untouched_rows_exact": True,
    "all_phase4_related_rows_reviewed": phase4,
    "phase4_related_row_count": len(phase4),
    "separate_extension_rows_not_declared_complete": ["KR6 public-read foundation, offline preparation", "KR5 Kraken book sync", "MV and KR continuation (MV2...MV16, KR1...KR25)"],
    "no_history_deleted": True,
    "tracked_file_edits": 0,
}
destination = OUT / "reversal-coverage.json"
assert not destination.exists()
destination.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"path": str(destination), "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(), "status": result["status"], "phase4_rows": len(phase4)}))
