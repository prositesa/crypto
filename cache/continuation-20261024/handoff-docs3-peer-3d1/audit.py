"""Read-only pinned Git/document review; writes cache evidence only."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = ROOT / ".cache/continuation-20261024/handoff-docs3-peer-3d1"
HEAD = "3d1eba406dd2618af956f914ebb5025aca1f9c47"
BASE = "bcdf167c247d69bc2fe3efba9015a9eb42b021dc"
DOCS = ["AGENTS.md", "docs/HANDOFF.md", "docs/spec/readme-answers.md"]


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def table_rows(text: str) -> dict[str, tuple[str, str]]:
    body = text.split("## Work board (claim before you start; one line per task)", 1)[1]
    values = {}
    started = False
    for line in body.splitlines():
        if line.startswith("| ") and line != "| Task | Machine | State |":
            task, owner, state = line[2:-2].split(" | ", 2)
            assert task not in values
            values[task] = (owner, state)
            started = True
        elif started and not line.startswith("|"):
            break
    return values


assert git("merge-base", BASE, HEAD).decode().strip() == BASE
changed = git("diff", "--name-only", f"{BASE}...{HEAD}").decode().splitlines()
assert sorted(changed) == sorted(DOCS)
tree_before = git("ls-tree", "-r", BASE).splitlines()
tree_after = git("ls-tree", "-r", HEAD).splitlines()
kept_before = [line for line in tree_before if line.split(b"\t", 1)[1].decode() not in DOCS]
kept_after = [line for line in tree_after if line.split(b"\t", 1)[1].decode() not in DOCS]
assert kept_before == kept_after
snapshots = {}
for relative in DOCS:
    old = git("show", f"{BASE}:{relative}")
    new = git("show", f"{HEAD}:{relative}")
    for edition, payload in (("base", old), ("head", new)):
        target = OUT / edition / relative
        assert not target.exists()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
    snapshots[relative] = {"base_sha256": sha(old), "head_sha256": sha(new)}
handoff = (OUT / "head/docs/HANDOFF.md").read_text(encoding="utf-8")
agents = (OUT / "head/AGENTS.md").read_text(encoding="utf-8")
answers = (OUT / "head/docs/spec/readme-answers.md").read_text(encoding="utf-8")
preimage = ROOT / ".cache/continuation-20261024/handoff-current-reconciliation/before-HANDOFF.md"
old_handoff = preimage.read_text(encoding="utf-8")
old_rows = table_rows(old_handoff)
new_rows = table_rows(handoff)
assert len(old_rows) == len(new_rows) == 44
assert set(old_rows) == set(new_rows)
assert all(old_rows[name][0] == new_rows[name][0] for name in old_rows)
old_now = old_handoff.split("## Now (latest checkpoint first; assistant/session ownership is on the work board)", 1)[1].split("## Work board", 1)[0].strip()
old_now = old_now.replace('## Earlier "Now" entries (2026-10-19 onwards; Codex laptop sequential continuation)', "## Earlier historical entries (2026-10-19 onwards; Codex laptop sequential continuation)")
assert old_now in handoff
assert sum(line.startswith("## Now (") for line in handoff.splitlines()) == 1
assert handoff.index("## Now (") < handoff.index("## Work board") < handoff.index("## Earlier Arabic summaries") < handoff.index("## Historical checkpoints")
assert all(fragment in agents for fragment in ["after each meaningful repair", "terminal check result, review disposition or merge", "in the SAME commit", "do not defer this until the session ends", "source commit and saved evidence, owner, remaining work/blockers and exact next step", "Keep one current Now and one current row per task", "Preserve original failures and evidence", "preserve other sessions' updates"])
assert all(fragment in answers for fragment in ["2026-10-24 — Keep HANDOFF current after every resolved step", "current summary", "same commit", "GitHub merge before marking MERGED", "not a product requirement or a gate waiver"])
claude = git("show", f"{HEAD}:CLAUDE.md").decode("utf-8")
assert "AGENTS.md" in claude
diff = git("diff", f"{BASE}...{HEAD}", "--", *DOCS)
(OUT / "docs3.patch").write_bytes(diff)
issues = [
    {"id": "CURRENT-PR10", "path": "docs/HANDOFF.md", "locations": [30, 76], "finding": "Now and KR6 board row still call gate18911 RUNNING; ROOT reports actual terminal RED with six new StageA-wiring unique findings, kr4 diagnosis active.", "required_before_merge": "Replace current Now, exact KR6 row and summary/next as appropriate with terminal RED, source/raw evidence and actual diagnostic owner/next; preserve original result, no generic GREEN/fullKR6 acceptance or replay."},
    {"id": "CURRENT-SERVER", "path": "docs/HANDOFF.md", "locations": [36, 37, 88], "finding": "Now still says native53+affected pending, but current server row correctly records actual65PASS (53new+12affected),1360sourcepins unchanged,source7083411d.", "required_before_merge": "Replace superseded pending Now bullet with actual bounded native65 result/source/evidence and remaining IMAGE/authority/S09 work; retain synthetic-positive/nativeuid1000-negative qualifications."},
]
receipt = {
    "status": "SOURCE_RULES_CLOSED_TWO_CURRENT_STATE_REFRESHES_REQUIRED_BEFORE_MERGE",
    "base": BASE,
    "head_reviewed": HEAD,
    "changed_paths_exact": changed,
    "docs3_pins": snapshots,
    "non_doc_git_entries_exact": len(kept_before),
    "no_production_tests_locks_scripts_or_grant_changes": True,
    "board_task_names44_exact": True,
    "board_owner_fields44_exact": True,
    "original_before4d_checkpoint_body_preserved_exact_with_declared_heading_rename": True,
    "single_current_Now_and_board_precede_explicit_history": True,
    "rule_review": {"status": "CLOSED", "each_meaningful_repair_terminal_result_review_merge": True, "same_commit_now_board_summary": True, "actual_source_evidence_owner_remaining_next": True, "not_end_only": True, "preserve_concurrent_owners_history_original_failures": True, "no_completed_check_replay_from_stale_history": True, "actual_github_merge_required": True, "bounded_component_vs_phase_acceptance_explicit": True, "CLAUDE_existing_AGENTS_import": True},
    "issues": issues,
    "docs_only_delta_needs_no_native_replay_or_full_gate": True,
    "new_tests_or_native_runs": 0,
    "tracked_docs_source_Git_index_mutations": 0,
    "limits": "Pinned3d1 review only. ROOT already plans both current-state refreshes; after those edits bind refreshed doc pins/diff before merge. Native65 comes from ROOT result94443/raw7d379cc0 authority, not a new independent runtime audit here.",
    "evidence": {"before_handoff": {"path": str(preimage), "sha256": sha(preimage.read_bytes())}, "docs3_patch_sha256": sha(diff), "helper_sha256": sha(Path(__file__).read_bytes())},
}
destination = OUT / "receipt.json"
assert not destination.exists()
destination.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps({"receipt": str(destination), "sha256": sha(destination.read_bytes()), "status": receipt["status"], "issues": [item["id"] for item in issues], "unchanged_other_entries": len(kept_before)}))
