"""Freeze documentation/name records only; no product import, test or result write."""

import hashlib
import json
import re
import subprocess
from pathlib import Path

OUT = Path(__file__).parent
COHORT = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-phase-join-01a20b61")
P7 = Path("C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p7-continuation-20261124")
ROOT = Path("C:/Users/NSDAA/CRYPTO")
SOURCE_HEAD = "4c2399027f0b965601146b8a547e6bbeddbb40fd"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=True).stdout


raw = (OUT / "EXITS_PROPOSED.md").read_bytes()
table_rows = re.findall(r"^\| `([^`]+)` \| (.*?) \| (.*?) \|$", raw.decode(), flags=re.MULTILINE)
assert len(table_rows) == 17
names = [row[0] for row in table_rows]
assert len(set(names)) == 17
assert names[-3:] == ["regression_green", "docs_updated", "user_approval"]
rows = [
    {"ordinal": index + 1, "name": name, "source_constant": "PHASE_7_EXIT_NAMES" if index < 14 else "COMMON_EXIT_NAMES", "existing_authority_and_evidence": authority, "limit_and_current_disposition": limit, "proposal_only": True}
    for index, (name, authority, limit) in enumerate(table_rows)
]
proposal = {"format": "p7.phase-exit-exact-names-proposal.v1", "state": "PROPOSED_NAMES_NOT_RESULTS_NOT_YET_PRESENTED_AT_CLOSURE", "existing_process_decision": "EXIT-NAMES-P7-P8-20261113", "new_product_question": None, "new_permission_flow": False, "phase_specific_names": names[:14], "common_names_unchanged": names[14:], "exact_exit_names": names, "rows": rows, "actual_phase_gate_result_rows_written": 0, "settings_defaults_added": 0, "phase_acceptance_claimed": False}
(OUT / "EXITS_PROPOSED.json").write_text(json.dumps(proposal, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
evidence = []
for name in ("docs/ARCHITECTURE.md", "docs/spec/readme-answers.md", "docs/spec/master-prompt.md"):
    data = git(COHORT, "show", SOURCE_HEAD + ":" + name)
    evidence.append({"source": str(COHORT / name), "head": SOURCE_HEAD, "git_blob": git(COHORT, "rev-parse", SOURCE_HEAD + ":" + name).decode().strip(), "sha256": sha(data)})
p7_head = git(P7, "rev-parse", "593f3980f2^{commit}").decode().strip()
for name in ("docs/evidence/phase-7/closure-plan.md", "docs/evidence/phase-7/report.md", "docs/evidence/phase-7/openmausbot-reference.md"):
    data = git(P7, "show", p7_head + ":" + name)
    evidence.append({"source": str(P7 / name), "head": p7_head, "git_blob": git(P7, "rev-parse", p7_head + ":" + name).decode().strip(), "sha256": sha(data)})
brain = ROOT / ".cache/brain-design/PLAN.md"
brain_raw = brain.read_bytes()
evidence.append({"source": str(brain), "sha256": sha(brain_raw), "authority_sections": ["B5", "B6", "B10", "B12", "AMENDMENT COMPONENT-PHASE-EXIT-20261108", "APPROVED P7 PLAN REVISION"]})
manifest = {"format": "p7.phase7-exit-name-contract-draft.v1", "status": "CACHE_REVIEWABLE_EXACT_NAME_DRAFT_NO_ACCEPTANCE", "source_base": SOURCE_HEAD, "PR204_document_head": p7_head, "explicit_existing_decision": {"id": "EXIT-NAMES-P7-P8-20261113", "source": "docs/spec/readme-answers.md", "line_on_source_base": 2038, "process": "Names from existing obligations are shown at closure and registered with that closure; no new gate", "exact_list_presented": "NOT_ESTABLISHED", "additional_product_question_or_permission_flow": "NONE_CREATED"}, "bounded_search_finding": "No approved exact name list found in the searched architecture/readme/phase7 documents or brain PLAN; the naming process decision exists", "rows": 17, "phase_specific": 14, "common_unchanged": 3, "files": {name: sha((OUT / name).read_bytes()) for name in ("EXITS_PROPOSED.md", "EXITS_PROPOSED.json")}, "source_evidence": evidence, "tracked_source_PR204_HANDOFF_or_runtime_actions": "NONE", "product_imports_tests_or_result_writes": "NONE"}
(OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(json.dumps({"manifest_sha256": sha((OUT / "MANIFEST.json").read_bytes()), "MD_sha256": sha(raw), "JSON_sha256": sha((OUT / "EXITS_PROPOSED.json").read_bytes()), "names": names, "rows": len(rows)}, indent=2))
