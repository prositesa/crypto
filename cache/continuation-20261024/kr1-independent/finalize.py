"""Close the bounded evidence audit using saved results only; starts no checks."""
import json
from pathlib import Path

folder = Path(__file__).resolve().parent
latest = json.loads((folder / "latest.json").read_text(encoding="utf-8"))
result_path = Path(latest["report"])
result = json.loads(result_path.read_text(encoding="utf-8"))
assert result["status"] == "SECOND_INDEPENDENT_MUTATION_VERIFICATION_GREEN"
assert len(result["mutations"]) == 20
assert result["active_worktree_unchanged"] and result["baseline_unchanged"]
review_path = folder / "review.json"
review = json.loads(review_path.read_text(encoding="utf-8"))
review["status"] = "BOUNDED_REVIEW_AND_SECOND_INDEPENDENT_CAMPAIGN_COMPLETE"
for finding in review["confirmed_findings"]:
    finding["state"] = "fixed at 336f8432f63bfbf1e94616de4fec399db051876a; final source read verified; author targeted 43 SET-1 cases green"
review["verification"]["second_campaign"] = {
    "status": result["status"], "head": result["head"], "report": str(result_path),
    "baseline_named_functions": len(result["baseline_named_functions"]),
    "baseline_cases_passed": result["baseline_cases_passed"],
    "mutants_causally_killed": 20,
    "fresh_snapshot_files": len(result["immutable_snapshot_pins"]),
    "active_worktree_unchanged": result["active_worktree_unchanged"],
    "immutable_baseline_unchanged": result["baseline_unchanged"],
    "known_payload_adaptation": result["payload_adaptations"],
    "aggregate_manifest_repair": result.get("aggregate_manifest_corrected_proof"),
    "original_vacuous_manifest_report_preserved": result.get("aggregate_manifest_original_defect")
}
review_path.write_text(json.dumps(review, indent=2) + "\n", encoding="utf-8")
road_path = folder / "roadmap-closeout.json"
road = json.loads(road_path.read_text(encoding="utf-8"))
road["status"] = "BOUNDED_SAVED_EVIDENCE_AUDIT_COMPLETE_ACCEPTANCE_GATES_PENDING"
road["stale_status_warning"] = "ROADMAP sections 1 and 3 retain 2026-10-15 estimates. Root is adding a dated 2026-10-24 top summary and historical warning without rewriting old tables. Do not treat the old R2/5-percent/single-tree estimates as current progress or repeat instructions."
tasks = {row["task"]: row for row in road["current_parallel_branches"]}
tasks["KR1"]["done_saved"] = ("Settlement/hourly funding/modes/ceiling code; original focused controls and first20 mutants; inherited KR4 exact two-row controls fixed; numerical review closed; six SET-1 typed-flow repairs final source reviewed at336f8432; 43 author focused controls pass; second independent20/20 causal kills with " + str(result["baseline_cases_passed"]) + " named baseline cases and immutable/active1091-file source identity")
tasks["KR1"]["remaining"] = "Root-coordinated gate(a) now running on immutable336f8432 (owner PID46756; not polled by this audit); unchanged P4 R0-R4 golden acceptance and review/publish PR remain gated. No further scanner work or third mutation campaign requested."
tasks["MV8"]["done_saved"] = "deb3ae4bd; 131 distinct new focused cases; 1065 boundary cases; 42 shared Binance/bracket goldens and3 global scope cases;4/4 causal named mutations; final24 pins and40 fixture bytes stable; Ruff/mypy green; root reports immutabledeb3 focused LinuxB1199 PASS and draft PR6 attached depending on PR4"
tasks["MV8"]["remaining"] = "Full gate(a) now running (root report PID24844, linux-archives/MV8-FOCUSED-r2/source/.cache/linux-gate/MV8/run-0001; not polled by this audit); ARM64 gate(b) and final PR6 review remain. No source changes planned. MV12 later consumes rich codec/budget/provenance facts."
road["duplicate_check_audit"] = {
    "known_unnecessary_reading": "HANDOFF records Kimi's duplicate P5-P1/P5-P2 reading reconciled against existing Claude work; no need to redo those plan steps.",
    "known_zero_credit_attempts": "Root reports two earlier MV8 wrong-path test selections collected zero tests; originals preserved, not counted as completed reruns.",
    "unsupported_claims": "No evidence of a newly repeated successful broad gate in this bounded continuation; original failed runs and targeted repairs are not duplicate successful credit.",
    "explicit_required_repetition": "This second KR1 independent campaign, later H4 fresh mutations, and final V's two same-tree gates are requirements, not accidental repetition."
}
road["second_campaign_result"] = str(result_path)
road["aggregate_identity_evidence_repair"] = "A vacuous absolute-cache exclusion was discovered during reporting. Original report preserved; ZIP-member independent hashes now prove1091 baseline/execution/active files plus all20 per-trial import hashes. No named test was repeated. See campaign integrity-proof.json."
road_path.write_text(json.dumps(road, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"mutants": 20, "baseline_named_functions": len(result["baseline_named_functions"]),
                  "baseline_cases_passed": result["baseline_cases_passed"],
                  "snapshot_files": len(result["immutable_snapshot_pins"]),
                  "active_unchanged": result["active_worktree_unchanged"],
                  "baseline_unchanged": result["baseline_unchanged"],
                  "review": str(review_path), "roadmap": str(road_path)}))
