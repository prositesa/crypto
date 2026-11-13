"""Read source/summary as DATA only; never import the project or run tests."""

import ast
import hashlib
import json
from pathlib import Path


ROOT = Path("//?/C:/Users/NSDAA/CRYPTO")
WORK = ROOT / ".claude/worktrees/wf_716d3a0b-6d1-1"
RUN = ROOT / ".claude/worktrees/run-e2-fresh-one-commit-r9-a"
HERE = Path(__file__).parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def definition(tree, name):
    matches = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name]
    assert len(matches) == 1, (name, len(matches))
    return matches[0]


paths = {
    "prepare": "tests/unit/service/test_native_paper_primary_observed.py",
    "query": "tests/unit/service/test_native_paper_query_lifecycle.py",
    "chain": "tests/unit/service/test_native_paper_system_journal.py",
    "observer": "tests/unit/service/test_native_paper_order_records.py",
    "fresh": "tests/unit/service/test_native_paper_primary_effect_receiver.py",
    "physical": "tests/unit/service/test_native_paper_initial_state.py",
    "e2": "tests/unit/store/test_paper_primary_effect_completion_v2_full.py",
}
pins = {key: {"path": value, "current_sha256": sha(WORK / value), "actual_r9_sha256": sha(RUN / value)} for key, value in paths.items()}
assert all(row["current_sha256"] == row["actual_r9_sha256"] for row in pins.values())
trees = {key: ast.parse((WORK / value).read_text(encoding="utf-8")) for key, value in paths.items()}

prepare = definition(trees["prepare"], "_prepare_original_primary_for_source_error")
calls = [node for node in ast.walk(prepare) if isinstance(node, ast.Call)]
refresh = [node for node in calls if isinstance(node.func, ast.Attribute) and node.func.attr == "_fresh_actual_manual_funding"]
assert len(refresh) == 1
intake = [node for node in calls if isinstance(node.func, ast.Attribute) and node.func.attr == "evaluate"]
assert len(intake) == 1
assert refresh[0].lineno < intake[0].lineno
post_awaits = sorted(node.lineno for node in ast.walk(prepare) if isinstance(node, ast.Await) and refresh[0].lineno < node.lineno < intake[0].lineno)
assert post_awaits == [756, 757]

query = definition(trees["query"], "_genuine_query")
setting_calls = [node for node in ast.walk(query) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "_actual_setting_chain"]
assert len(setting_calls) == 1
assert not any(keyword.arg == "observe_cost" for keyword in setting_calls[0].keywords)
for key, name in (("chain", "_actual_setting_chain"), ("observer", "_controlled_manual_chain"), ("observer", "_observe_original_http")):
    node = definition(trees[key], name)
    defaults = dict(zip((arg.arg for arg in node.args.kwonlyargs), node.args.kw_defaults, strict=True))
    assert isinstance(defaults["observe_cost"], ast.Constant) and defaults["observe_cost"].value is True

observer = definition(trees["observer"], "_observe_original_http")
cost_assignment = next(node for node in observer.body if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "cost_codes" for target in node.targets))
assert isinstance(cost_assignment.value, ast.Dict)
cost_labels = [ast.literal_eval(value) for value in cost_assignment.value.values]
assert cost_labels == ["COST_QUALITY_PASS", "COST_RISK_PUBLISH", "COST_TYPED_COPY"]
for key in ("query", "e2"):
    assert not any(isinstance(node, ast.Attribute) and (node.attr.startswith("cost_") or node.attr == "observe_cost") for node in ast.walk(trees[key]))
    assert not any(isinstance(node, ast.Name) and node.id == "http_trace" for node in ast.walk(trees[key]))

summary_path = RUN / ".cache/linux-gate/DIAG-E2-FRESH-ONE-COMMIT-R9-A/run-0001/summary.json"
summary = json.loads(summary_path.read_text(encoding="utf-8"))
report = summary["steps"]["pytest-A"]["report"]
assert report["outcomes"] == {"failed": 1}
failure = report["failures"][0]
assert failure["id"].endswith("test_actual_query_v2_same_full_visibility_rollback_and_retirement[commit]")
assert any("BEFORE_PRIMARY_APPROVAL" in value for value in failure["lines"])

result = {
    "status": "READONLY_CAUSAL_PROPOSAL_NO_CANDIDATE_NO_RUNTIME",
    "source_pins": pins,
    "actual_summary": {"path": str(summary_path), "sha256": sha(summary_path), "label": summary["label"], "verdict": summary["verdict"], "outcomes": report["outcomes"], "failed_selector": failure["id"], "fingerprint": failure["fingerprint"], "before_primary_approval": True},
    "parent_reported_observer_only_not_independently_archived_here": {"exception": "PaperFundingUnavailableError", "original_code": "paper_funding._forecast:530", "signed_event_age_ns": 4040190259, "receipt_age_ns": 3986059358, "max_age_ns": 3000000000, "other_predicates_true": 11, "retired": True, "observation_failed": False, "overflow": False, "all_fresh_helper_proofs_passed": True},
    "source_order": {"fresh_call_line": refresh[0].lineno, "postfresh_await_lines": post_awaits, "postfresh_work": ["original Writer transaction-idle observation", "physical_census: original AuditLog.verify plus outbox/order/fill SELECT", "original root capture and five financial-field equality"], "intake_line": intake[0].lineno, "elapsed_between_points": "UNMEASURED"},
    "optional_observer": {"entry": "query_lifecycle._genuine_query:82 -> system_journal._actual_setting_chain:522/526 -> order_records._controlled_manual_chain:1803/1831 -> _observe_original_http:1554", "current_effective_observe_cost": True, "optional_codes": cost_labels, "cost_consumed_by_e2_or_query_oracle": False, "observation_use": "http_trace.data only in pre-yield setup failure message:2055; core HTTP mask/retirement checks independent of cost flag", "cost_measurement_label": "INCLUSIVE_PREFIX_OVERHEAD_UNQUALIFIED", "causal_overhead_amount": "UNMEASURED"},
    "smallest_proposal": {"file": paths["query"], "function": "_genuine_query", "change": "pass existing observe_cost=False only to _actual_setting_chain", "preserve": ["one existing refresh", "all noWork/Writer-idle/physical-census/five-field conservation assertions", "original deadline position", "original fault observer", "all intake and E2 oracles", "same 3-second funding limit", "HTTP events and monitoring-mask retirement"], "source_lease_required": True, "claim": "isolate optional test observation; not a measured fix or product-latency diagnosis"},
    "rejected_unmeasured_moves": ["moving every postrefresh conservation assertion before refresh would no longer prove refresh conservation", "calling refresh a second time after proofs would change the sampled boundary and confound attribution", "moving source deadlines or increasing max_age would alter product limits"],
    "if_optional_observer_isolated_run_still_stale": "collect bounded original-clock timing at fresh-return/postproof/actual funding-read; retain failed run, do not automatically resample or move proofs without measured attribution",
    "limits": ["only one actual commit selector measured; no cause/pass credit to other five", "E2 SQL/FULL completion body not reached", "no measured Source or E2 latency cause", "no product imports, tests, Git, native calls, source edits or candidate generation"],
    "preparation_failures": ["rg Windows explicit read* path was not shell-expanded, exit1/os123; rerun with exact discovered read_data path", "one source-read output truncated; reduced exact spans for final source observations", "initial bounded summary metadata print included a truncated verdict representation; final evidence copies only scalar classification and selector, no payload representation"],
}
destination = HERE / "READONLY_CAUSAL_PROPOSAL.json"
destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(destination), "sha256": sha(destination), "current_r9_source_identity": True, "proposal_only": True}, ensure_ascii=True))
