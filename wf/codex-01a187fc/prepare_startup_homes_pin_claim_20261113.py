"""Root-released six-literal claim preparation, before any leased source edit."""
from pathlib import Path
from datetime import UTC, datetime
import hashlib
import json

R = Path("C:/Users/NSDAA/CRYPTO")
W = R / ".claude/worktrees/p6-current-status-startup"
B = R / ".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1"
E = B / "root-homes-pin-repair-v1"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
measurement_raw = (E / "MEASUREMENT.json").read_bytes()
assert sha(measurement_raw) == "b62bc84b0ea81c97bcaf889d92313a929c8818d5b0fb95a0d0ee915821247644"
m = json.loads(measurement_raw)
original29 = json.loads((B / "root-final007-preservation-preflight-v1/SOURCE29.json").read_bytes())
pins = {name: row["sha256"] for name, row in {**original29, **m["before"]}.items()}
assert len(pins) == 33 and all(sha((W / name).read_bytes()) == expected for name, expected in pins.items())
stamp = datetime.now(UTC).isoformat()
claim = {
    "utc": stamp, "owner": "RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator / win-naji",
    "branch": "codex/p6-current-status-startup", "baseline_head": m["head"],
    "authority": "Root explicit narrow six-literal repair release; same original P6 Homes grammar dependency qualification",
    "baseline_claim": "8d9381870da0ba416037cb3c4ab0ebcce3f7e78a5f90b8c19597398754bed263",
    "selected_contract": "c70a61bc14fdc9fbd1c919654ff2da10137a3d6cfd32c91aeaccbb5a2e16039e",
    "scope_paths": m["scope_paths"], "before": m["before"],
    "changes": {"Homes": {"before": m["homes_before"], "after": m["homes_reviewed_current"], "occurrences": 4},
                "RootPolicy_transitive_test_pins": {"before": m["RootPolicy_before"], "after": m["RootPolicy_prospective_one_literal_sha256"],
                                                    "paths": m["transitive_RootPolicy_literal_paths"], "occurrences": 2}},
    "explicit_exception": "Original Root_FIXED policy23f70 whole-file baseline changes ONLY its accepted Homes identity literal. Exact one-literal candidate hashes to cd7028366153fe6cdd46ed20c22fc09ba5f5d384797538e3c2396eb9538be6cf; two test identity literals follow. No RootPolicy function, ABI, argv, grant, request, payload, limit, assertion or other nonliteral byte changes.",
    "frozen_preflight": {"four_manifest_rows": [], "four_FROZEN_headers": False,
                         "applicable_rule": "SI PLAN4.9 frozen kind/PIN binding restrictions remain unchanged; none of these four is a recorded PIN/INVARIANT file",
                         "manifest_sha256_unchanged": m["MF_sha256"]},
    "source_sets": {"original29_unchanged": original29, "dependency4_before": m["before"], "composed_named_count": 33,
                    "tracked_metadata_count": 2513, "protected_bootstrap": "ABSENT_METADATA_ONLY_NO_PHYSICAL_ACCESS"},
    "evidence": {"measurement_sha256": sha(measurement_raw), "original_pregate_RED_sha256": m["original_pregate_RED_sha256"],
                 "original_orchestration_RED_sha256": "dfc88d743d10f0c69c6bd08972cb96afe1dc73201eacc9d3d3bf5309f8086971",
                 "original_source_review_sha256": "7fd4600b7a1ece90c55f1a8bd04e5726a9c3a6f300a91b9b828dcf9828b4d473"},
    "next": "Tracked claim commit first; then exact six-literal source edit +inverse/AST/static, Rule/ledger/HF same repair commit, bounded delta review, fresh original pre-gate, HEALTHY6 only if GREEN. No formal/native/default/phase acceptance.",
    "status": "CLAIM_BEFORE_SOURCE_EDIT_OR_CHECK"
}
claim_path = E / "CLAIM.json"
assert not claim_path.exists()
claim_path.write_bytes((json.dumps(claim, indent=2) + "\n").encode("utf-8"))
claim_sha = sha(claim_path.read_bytes())
paragraph = (
    "ANSWER " + stamp + " TO ROOT / CODEX-P5 / STARTUP AUTHORS: CURRENTSTARTUP ROOTCLAIM BEFORE EDIT "
    "exact six SHA identity literals in FOUR measured companion paths: deploy/router/brain_root_policy.py and "
    "tests/unit/deploy/test_brain_clock_daemon_relay.py,test_brain_status_cancel_native.py,test_image_context.py. "
    "Owner same Root p6_gate_orchestrator/win-naji exclusively W Git/index/HF under Root release; no P5 live worktree edits. "
    "CLAIM root-homes-pin-repair-v1/CLAIM.json SHA" + claim_sha + "; originals preserved BEFORE/<repo-path>, measurementb62bc84b. "
    "Only four Homes e17a5a6c→actual reviewed c0ede44b identity literals, plus two existing test RootPolicy23f70→computedcd702836 "
    "identity literals. Explicit narrow exception to original Root_FIXED policy23f70 byte baseline ONLY that Homes digest; "
    "all policy/native functions/RootABI/argv/grants/request/payload/limits/assertions and every other nonliteral byte fixed. "
    "All four have no MF rows/FROZEN headers; SI4.9 PIN/INVARIANT kind/binding rules unchanged, MF321e43 held. "
    "Original29 source bytes unchanged, companion4 separate dependency set/composed33, actual tracked2513/protected bootstrap absent metadata only. "
    "Original pre-gate on source8c752f/T25f538 remains RED1/all2513beforeafterexact, seven stale diagnostics/four files; HEALTHY6 NOTRUN. "
    "No source edit or source repair/static/runtime result in THISCOMMIT. Original ONE integrated source review7fd4600b SOURCE_ONLY_C0 retained "
    "for original29; bounded six-literal delta review assigned same auditor. NEXT six literal edits +exact inverse/fullAST/function/assertion "
    "proof +Ruff/format/strictMypy4, Rule/ledger/HF same repair commit; frozen source fresh original3da→HEALTHY6 on GREEN only. "
    "Stop/report any further cascade; no flags/tool/pin-kind waiver. DraftPR193 OPEN/DRAFT/noautoMerge; original failures preserved; "
    "formal/native/default/cohort/portal/VERSION/release/finaltrain/merge/deploy/full6 OPEN. SyncLOCK_HELD/cachemirrorUNCONFIRMED; no lockbreak."
)
event = {"expected_head": m["head"], "evidence_leaf": "claim-commit-v1", "stage_files": [], "source_pins": pins,
         "now": paragraph, "summary_prefix": "- لم ينجح الفحص السابق للتشغيل لمسارSTATUS عند الإقلاع",
         "summary": "- حُجز تصحيح ست بصمات في أربعة ملفات لمسارSTATUS عند الإقلاع، مع حفظ أصولها وإخفاق الفحص السابق. التغيير محصور في هويةHomes وربطها، دون تغيير السياسة أو تأكيدات الاختبارات؛ الفحوص والتشغيل والقبول الكامل للمرحلة٦ باقية.",
         "row": "| P6 genuine current-account STARTUP STATUS vertical | RootCodex01a1d35d-6f16 / delegated p6_gate_orchestrator same task / win-naji; codex/p6-current-status-startup | ROOTCLAIM BEFORE EDIT companion4/six SHA literals ONLY, claim" + claim_sha + "; Homes e17a→c0ed4 +RootPolicy23f→cd702 two existing test pins. Explicit RootPolicy identity-only baseline exception; all other bytes/functions/assertions/ABI/grants fixed. No MF/FROZEN kinds changed; original29 held/composed33/count2513. Original PGRED1/7diagnostics4files preserved; HEALTHY6 NOTRUN. NEXT exact inverse/AST/static4 +Rule/ledger/HF repair commit, bounded C0 delta, fresh canonicalPG→healthy6 only on GREEN; formal/native/default/portal/VERSION/finaltrain/release/merge/deploy/full6OPEN. Draft[#193](https://github.com/prositesa/crypto/pull/193) OPEN/DRAFT/noautoMerge. |",
         "commit_message": "docs: claim exact startup Homes identity pin propagation repair",
         "scope": "CLAIM_ONLY_BEFORE_SIX_LITERAL_FOUR_FILE_EDIT_NO_RUNTIME_ACCEPTANCE"}
path = R / "_wf/codex-01a187fc/startup_homes_pin_claim_event_20261113.json"
assert not path.exists()
path.write_bytes((json.dumps(event, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
print(json.dumps({"claim_sha256": claim_sha, "event": str(path), "event_sha256": sha(path.read_bytes())}))
