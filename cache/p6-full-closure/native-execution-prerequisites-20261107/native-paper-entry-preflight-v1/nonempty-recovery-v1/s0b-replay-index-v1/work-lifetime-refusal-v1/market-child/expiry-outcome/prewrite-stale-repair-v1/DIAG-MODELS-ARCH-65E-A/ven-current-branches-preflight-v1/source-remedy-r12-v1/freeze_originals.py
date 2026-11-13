"""Preserve exact R12 leased originals and preparation facts, never product execution."""

import ast
import hashlib
import json
from pathlib import Path


ROOT = Path("//?/C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_716d3a0b-6d1-1"
HERE = Path(__file__).parent
CLAIM = ROOT / ".cache/claude-85437152/p5-primary-receiver/root-takeover-20261113/REMAINING_ARCH_AND_E2_SOURCE_CLAIM_R12.json"
CLAIM_SHA = "e1e579fc1116ba0db14801c695964156851d8e969183db6028c001afde1cbb8d"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


assert sha(CLAIM.read_bytes()) == CLAIM_SHA
claim = json.loads(CLAIM.read_text(encoding="utf-8"))
assert len(claim["VEN"]["files"]) == 16
assert claim["VEN"]["author"] == "recovery_source"
plan = ROOT / ".cache/p5-design/PLAN.md"
assert sha(plan.read_bytes()) == claim["plan_sha256"]
observed = {}
for name in claim["VEN"]["files"]:
    source = WORK / name
    raw = source.read_bytes()
    ast.parse(raw.decode("utf-8"))
    target = HERE / "original" / name
    assert not target.exists()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    observed[name] = {"sha256": sha(raw), "bytes": len(raw), "copy": str(target)}
for name, row in observed.items():
    assert sha((WORK / name).read_bytes()) == row["sha256"]
assert sha(CLAIM.read_bytes()) == CLAIM_SHA and sha(plan.read_bytes()) == claim["plan_sha256"]
result = {
    "status": "ORIGINALS_FROZEN_NO_SOURCE_CANDIDATE_YET",
    "owner": "RootCodex01a1d35d / recovery_source / win-naji",
    "claim": {"path": str(CLAIM), "sha256": CLAIM_SHA},
    "root_reported_source_commit": "e17101aebc; code c11743a10714802ae90df3c5790ff496b87187e7; no Git read by child",
    "effective_p5_plan": {"path": str(plan), "sha256": claim["plan_sha256"]},
    "originals": observed,
    "source_before_after_unchanged": True,
    "exact_requested_added_scope_pending_root": {
        "src/trader_domain/venues.py": "No defining original guard/model completion exists through EOF413; consumer-import first-seen snapshot is insufficient for donor0 requirement",
        "tests/unit/recon/test_account_reader.py": "Actual same-read and healthy other-venue projection controls for two recon discriminators, not fabricated assertions in unrelated tests",
    },
    "runtime": "UNRUN",
    "no_candidate_or_product_source_edits": True,
}
destination = HERE / "CLAIM_AND_ORIGINALS.json"
destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
ledger = {
    "actions": [
        {"action": "Read current HANDOFF exact VEN R12 row and claim; verify full claim hash/effective d89", "exit": 0},
        {"action": "Read actual original supplier definitions/EOF and existing original-class/source metadata consumers; no product imports", "exit": 0},
        {"action": "Report exact missing defining supplier-anchor input and request two existing file leases from Root", "exit": 0},
        {"action": "Freeze16 exact leased original raw files/AST parse/hash and verify source before/after", "exit": 0},
    ],
    "preparation_failures": [
        {"action": "Inline source-span read", "exit": 1, "cause": "one extra closing parenthesis in read-only Python command; corrected bounded command; no source/candidate writes"},
        {"action": "Funding source-span read", "exit": 1, "cause": "requested upper line beyond actual EOF; source not truncated or missing; final read uses actual length"},
    ],
    "mypy": "NOT_STARTED; Root/HYG coordination required before shared Mypy",
    "runtime": "UNRUN; no product/test imports, Git, physical W writes, tests or native calls",
}
ledger_path = HERE / "ACTION_LEDGER_INITIAL.json"
ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"claim_and_originals": str(destination), "sha256": sha(destination.read_bytes()), "files": len(observed), "ledger_sha256": sha(ledger_path.read_bytes())}, ensure_ascii=True))
