"""Pin and inventory retained SI3/L6 recovery authorities; never run cached candidates."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

ROOT = Path("C:/Users/NSDAA/CRYPTO")
OUT = Path(__file__).resolve().parent / "linux-vault-recovery"
CANDIDATE = ROOT / ".cache/si-impl/SI3/candidate"
BASE = ROOT / ".cache/si-design/linux-vault-key-20261021"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pin(path: Path) -> dict[str, object]:
    return {"path": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path), "sha256": sha(path), "bytes": path.stat().st_size}


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    OUT.mkdir(exist_ok=True)
    results = read(CANDIDATE / "results.json")
    provenance = read(CANDIDATE / "provenance.json")
    pins = read(CANDIDATE / "tree-pins.json")
    assert results["status"] == "DONE_PENDING_INDEPENDENT_REVIEW_NOT_ADOPTED"
    assert len(pins) == 42
    for relative, expected in pins.items():
        assert sha(CANDIDATE / "tree" / relative) == expected
        entry = provenance["paths"][relative]
        assert entry["sha256"] == expected
        assert sha(ROOT / entry["from"]) == expected
    assert sha(CANDIDATE / "provenance.json") == results["step2_merged_tree"]["provenance_sha256"]
    assert sha(CANDIDATE / "tree-pins.json") == results["step2_merged_tree"]["tree_pins_sha256"]
    source = CANDIDATE / "tree/src/trader_safebox/vault/filevault.py"
    module = ast.parse(source.read_text(encoding="utf-8"))
    definitions = [{"name": node.name, "line": node.lineno, "kind": type(node).__name__} for node in module.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))]
    assert "read_index" in {node["name"] for node in definitions}
    assert "_replace_complete_at" in {node["name"] for node in definitions}
    assert "FileVault" not in {node["name"] for node in definitions}
    proof_paths = [
        BASE / "peer-review-01a16039-final.json",
        BASE / "atomic-writer-v1/runtime53-four-union-completed-root-audit.json",
        BASE / "atomic-writer-v1/causal10-completed-independent-peer-r11-v1.json",
        BASE / "atomic-writer-v1/final-source-static-independent-peer-r11-v1.json",
        BASE / "held-transaction-owner-next-contract-worker-01a16039-v1.json",
        BASE / "native-duration-prerequisite-v1/runtime-red-completed-packet-linux-01a16039.json",
        CANDIDATE / "evidence/probe-crypto-closure.json",
    ]
    receipts = [{**pin(path), "status": read(path).get("status", "RETAINED_PROBE_RESULT")} for path in proof_paths]
    selected_sources = {relative: {"sha256": expected, "from_part": provenance["paths"][relative]["from_part"], "source": provenance["paths"][relative]["from"]} for relative, expected in pins.items() if relative.startswith("src/")}
    workflow = ROOT / "_wf/claude-85437152/stopped-runs-20261024.txt"
    pending = {"stopped_run_authority": pin(workflow), "historical_statuses": {"impl:SB-SI3-CONS": "DONE; independent review/rebase map still needed, no adoption", "review-plan:SB-SI3-CONS": "CHANGES REQUESTED, minor rework only; pin/tree/union claims independently reproduced in historical reviewer text", "review-tests:SB-SI3-CONS": "FAILED/stopped; saved review scratch and proposed strengthening remain", "fix:SB-SI3-CONS": "FAILED/stopped", "impl:SB-SI3-OWNER": "FAILED/stopped; no complete owner candidate inferred"}}
    strength = CANDIDATE / "review-scratch/test-strength"
    strength_paths = [strength / name for name in ["summary-mutation.json", "prove-additions-v2.json", "prove-filevault.json", "prove-held-linux.json"]]
    proposals = [path for path in (strength / "proposed").iterdir() if path.is_file() and path.suffix in {".py", ".txt"}]
    receipt = {
        "status": "RECOVERY_INVENTORY_COMPLETE_A3_AUTHORITATIVE_NO_ADOPTION_OR_REPLAY",
        "author": "/root/kr4_review",
        "governing_later_user_decision": {"path": "docs/spec/readme-answers.md", "lines": [800,808], "decision": "Q-SI3-1=1/A3: own program-side Linux vault until SI9; no TMP-SB-L6/direct safebox import/ignore_imports or frozen test edit; same format paired known-answer data; SI9 imports data and removes program vault; original5second budget retained.", "readme_pin_at_inventory": pin(ROOT / "docs/spec/readme-answers.md"), "decisions": pin(ROOT / ".cache/si-impl/SI3/decisions.md")},
        "older_plan_reconciliation": {"SI3": {**pin(ROOT / ".cache/si-design/PLAN.md"), "lines": [[260,263],[1840,1853]], "meaning": "Original retargeted safebox vault/thinshim text is amended by later A3; do not introduce its now-forbidden TMP-SB-L6 shortcut."}, "L6": {**pin(ROOT / ".cache/linux-design/PLAN.md"), "lines": [[302,356],[358,370],[783,803]], "meaning": "Encrypted Linux program vault/fileformat/key/fdintake/flock/commands/processguard obligations stay substantive. AMD6 placement is read with A3 until SI9."}},
        "shared_memory": {"index": pin(Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/MEMORY.md")), "relevant_existing_note": pin(Path("C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_ai-trader-desktop.md")), "authority": "HANDOFF current state and verified receipts win over old dated status. No new memory store created."},
        "current_handoff": {**pin(ROOT / "docs/HANDOFF.md"), "existing_board": "Linux SAFE BOX foundation existing SI3/SI7 row: handed to Codex after Claude85437152 stopped; root now coordinates explicit Windows reconciliation claim."},
        "most_mature_saved_assembly": {
            "root": str(CANDIDATE), "task": "SB-SI3-CONS", "status": results["status"],
            "results": pin(CANDIDATE / "results.json"), "provenance": pin(CANDIDATE / "provenance.json"), "tree_pins": pin(CANDIDATE / "tree-pins.json"),
            "all42_source_files_and_selected_part_origins_match_now": True,
            "assembly_parts": results["step2_merged_tree"]["from_part"],
            "selected_source_origins": selected_sources,
            "claim_limits": "Author consolidation with pending independent review/rework; not a product source/adoption or ready FileVault. Prior evidence is indexed and preserved, not rerun or requalified wholesale.",
        },
        "retained_functional_evidence": {
            "x64_union": {"authoritative_receipt": str(CANDIDATE / "results.json"), "A": results["union_run_linux_x64"]["vault_tmpfs_leg_A"], "B": results["union_run_linux_x64"]["vault_tmpfs_leg_B"], "explicit_provisioning_delta": results["union_run_linux_x64"]["harness_delta_from_plain_gate_leg"], "no_fresh_replay_or_new_1429_credit": True},
            "plain_gate_red": {"A": results["union_run_linux_x64"]["plain_gate_leg_A"], "B": results["union_run_linux_x64"]["plain_gate_leg_B"], "cause_reported": "137 file-I/O setup errors without required /vault-test mount; retain actualRED, do not call unchanged official plain gateGREEN."},
            "component_case_counts": results["union_run_linux_x64"]["collected_per_module_leg_B"],
            "merged_ARM": "NOT RUN; do not transfer earlier disjoint component ARM or partial duration evidence as complete merged ARM acceptance.",
            "private_kernel": "Retained53 unique EACH x64A/B+ARM A/B in distinct epoch union, plus independent finite10 actual functional mutation kills. These prove private mechanics only, conditional on trusted owner/auth/heldFD/cooperative flock; no5s owner/CRUD/latestness/generation/rotation/powerloss claim.",
            "native_duration": "Retained original47 x64A/B complete, ARM45 partial/timeout300RED; consolidated candidate includes16 pure duration tests only. No current CLK implementation-policy adoption or real5s flock owner accepted.",
            "proof_receipts": receipts,
        },
        "actual_filevault_api_inventory": {"path": pin(source), "top_level_definitions": definitions, "complete_public_writer_exists": False, "meaning": "Authenticated reader read_index + held-reader extraction + private _replace_complete_at syscall mechanics. No FileVault protocol implementation, transaction-owner auth/flock/generation/transform lifecycle or durable CRUD facade."},
        "preserved_unfinished_reviews": {**pending, "strength_artifacts": [pin(path) for path in strength_paths], "unadopted_test_proposals": [pin(path) for path in proposals], "meaning": "Saved survivor/semantic classifications and proposed meaningful tests are reusable source work, not accepted newkills or a reason to repeat passed campaigns. Review-tests/fix were stopped; preserve candidate and overlay separately."},
        "specific_remaining_debts": results["open_items"] + [
            "Complete under-lock authenticated transaction owner with original5s acquisition clock, independent process flock, generation+1, transform/nonce ownership, retained oldFD and phase-aware closed outcomes; do not market syscall kernel as owner.",
            "Public FileVault init/create/store/fetch/delete/names/status/assess/rotate/backup/restore facade and actual Linux CLI/processguard/key-fd intake are not supplied by this candidate.",
            "A3 core copy and safe-box copy must share exact fileformat/tvk1 KAT data, never cross-import. Existing native program KeyManager is retained until SI9.",
            "B2 cryptography native closure conflict applies to safe-box adoption. Do not alter LOCKED frozen node or invent global import exception to ship the CORE interim. Parent coordinates explicit policy/placement review.",
        ],
        "next_disjoint_work": {"kr4_review": "Cache-only exact L6 format/key reuse namespace/API ownership + meaningful tests/sharedKAT proposal; root must claim/sync before source writes.", "handoff_audit": "Cache-only authenticated FileVault transaction-owner/full public API proposal; coordinate with retained read_index/_replace_complete_at and same originalformat/key contract.", "ROOT": "Publish exact A3 program vault/CLI Windows removal ownership, resolve prerequisite policy/protection/fdintake/gate provisioning explicitly; source adoption and native checks occur only after coherent checkpoint."},
        "actions": {"project_imports": 0, "tests_or_static_tools": 0, "native_or_mutants": 0, "Git_or_source_or_docs_mutations": 0, "router_network_accounts_credentials": 0},
    }
    target = OUT / "receipt.json"
    target.write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(json.dumps({"receipt": str(target), "sha256": sha(target), "candidate_results_sha256": sha(CANDIDATE / "results.json"), "42pins_verified": True, "filevault_sha256": sha(source)}))


if __name__ == "__main__":
    main()
