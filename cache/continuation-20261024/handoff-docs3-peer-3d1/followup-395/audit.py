"""Incremental document-only issue closure; no source/gate replay."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
PARENT = ROOT / ".cache/continuation-20261024/handoff-docs3-peer-3d1"
OUT = PARENT / "followup-395"
OLD = "3d1eba406dd2618af956f914ebb5025aca1f9c47"
NEW = "395b2864f19e5acb66bfb0d39927413bcec5e910"


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rows(text: str) -> dict[str, tuple[str, str]]:
    part = text.split("## Work board (claim before you start; one line per task)", 1)[1]
    found = {}
    for line in part.splitlines():
        if line.startswith("| ") and line != "| Task | Machine | State |":
            task, owner, state = line[2:-2].split(" | ", 2)
            assert task not in found
            found[task] = owner, state
        elif found and not line.startswith("|"):
            break
    return found


prior_receipt = PARENT / "receipt.json"
assert sha(prior_receipt.read_bytes()) == "958ddc245760245e7199c66bad3ddea1e7302ae18cbbe53c1e8ca0f4db6285a5"
assert git("diff", "--name-only", f"{OLD}..{NEW}").decode().splitlines() == ["docs/HANDOFF.md"]
old_bytes = git("show", f"{OLD}:docs/HANDOFF.md")
new_bytes = git("show", f"{NEW}:docs/HANDOFF.md")
assert sha(new_bytes) == "d90790cf30c3e59d3fd4ede7c4c2e325e710ff49c15970388858bdbd3d47b304"
old, new = old_bytes.decode(), new_bytes.decode()
now = new.split("## Now (", 1)[1].split("## Work board", 1)[0]
old_rows, new_rows = rows(old), rows(new)
assert len(old_rows) == len(new_rows) == 44
assert set(old_rows) == set(new_rows)
assert all(old_rows[task][0] == new_rows[task][0] for task in old_rows)
assert old.split("## Earlier Arabic summaries", 1)[1] == new.split("## Earlier Arabic summaries", 1)[1]
assert sum(line.startswith("## Now (") for line in new.splitlines()) == 1
assert "PR10 latest full gate is RED (terminal)" in now
assert "Six NEW unique stage_a_wiring findings remain OPEN; kr4_review" in now
assert "PR10 is not merge-ready; no rerun" in now
assert "TERMINAL RED gate18911" in new_rows["KR6 public-read foundation, offline preparation"][1]
assert "terminalRED/6newfindings under diagnosis" in new_rows["MV and KR continuation (MV2...MV16, KR1...KR25)"][1]
assert "Server/slots v2 component CLOSED: actual65LinuxPASS (53new+12affected),1360pins unchanged" in now
assert "Synthetic positives stay synthetic; actual kernel uid1000 is a refusal proof only" in now
assert "actual65LinuxPASS (53new+12affected)" in new_rows["Phase6 SI6A server and slots"][1]
assert "exact4source v2 frozen9c14832e" in new_rows["P5 E1 models and ports"][1]
assert "Native132+affected controls pending" in new_rows["P5 E1 models and ports"][1]
assert "PR14 E0 original full gate53913 continues" in now
assert "2026-10-25، آخر نتائج المتابعة" in new
assert "بوابةPR10 انتهت RED بست حالات جديدة قيد التشخيص" in new
assert "مكوّن الخادم فيPR13 نجح في65اختبار Linux" in new
unchanged_rules = {}
for relative in ("AGENTS.md", "docs/spec/readme-answers.md"):
    data = git("show", f"{NEW}:{relative}")
    assert data == (PARENT / "head" / relative).read_bytes()
    unchanged_rules[relative] = sha(data)
patch = git("diff", "--unified=3", f"{OLD}..{NEW}", "--", "docs/HANDOFF.md")
(OUT / "incremental.patch").write_bytes(patch)
(OUT / "HANDOFF-395.md").write_bytes(new_bytes)
receipt = {
    "status": "CLOSED_DOCS3_ELIGIBLE_FOR_REVIEWED_PUBLICATION",
    "issues": [],
    "prior_review": {"path": str(prior_receipt), "sha256": sha(prior_receipt.read_bytes())},
    "old_head": OLD,
    "reviewed_head": NEW,
    "handoff_sha256": sha(new_bytes),
    "incremental_changed_paths_exact": ["docs/HANDOFF.md"],
    "unchanged_rule_doc_pins": unchanged_rules,
    "closed_issues": {"CURRENT-PR10": "Now, exactKR6row, broadMVKRcoordinationrow and Arabic summary record terminalRED6new, actual source/raw/counts, kr4diagnosis owner, no merge/retry/repair success.", "CURRENT-SERVER": "Now and all current component rows record native65 (53new+12affected),1360pins/raw/ROOTpeer; syntheticpositive/kerneluid1000negative qualification and remaining Phase6 authority stay explicit."},
    "new_context_reviewed": "PR15v2 typed-copy repair is frozen before first native; model row agrees with Now, native132+affected pending. ROOT scope metadata/static/peers explicit, UserEvent/fullE1 still OPEN.",
    "all44_task_names_and_owners_exact": True,
    "all_history_after_current_board_byte_exact": True,
    "single_current_Now": True,
    "prior1276_nondoc_entry_proof_reused_transitively_via_HANDOFF_only_delta": True,
    "docs_only_PR_merge_eligibility": True,
    "does_not_approve_PR10_PR13_PR14_PR15_or_Phase5_6_acceptance": True,
    "new_tests_native_source_replays": 0,
    "Git_index_tracked_file_mutations": 0,
    "incremental_patch_sha256": sha(patch),
    "helper_sha256": sha(Path(__file__).read_bytes()),
    "limits": "Eligibility bound to reviewed395b2864 expected HEAD and this documentation scope only. Responsible ROOT verifies actual PR head/merge result and records it under the reviewed workflow; no new product/gate waiver.",
}
destination = OUT / "receipt.json"
assert not destination.exists()
destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"path": str(destination), "sha256": sha(destination.read_bytes()), "status": receipt["status"], "issues": []}))
