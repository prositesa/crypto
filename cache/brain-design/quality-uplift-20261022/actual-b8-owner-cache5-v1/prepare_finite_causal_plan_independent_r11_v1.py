"""Six finite causal recipes as metadata only; never create/parse/execute mutants."""
import ast
import hashlib
import json
from pathlib import Path

H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
packet = H / "source-static-preparation-packet-linux-01a16039-v1.json"
assert sha(packet) == "4a7cdd8e08b859bfda4a69b0accb3ee1945fd475de31d4b15beaf1c4f098800f"
p = read(packet)
assert sha(H / "source-static-independent-peer-r11-v1.json") == "f217f87040d2f425def29233f431246c3808eacbcffd81cb9f2cb2837d90da3a"
root_review = H / "source-static-completed-root-review-v1.json"
assert sha(root_review).startswith("0f775")
sources = p["source_pins"]
assert len(sources) == 29
assert all(sha(H / "source" / name) == sha(H / p["frozen_snapshot"] / name) == value for name, value in sources.items())
PRO = "src/trader/agent/brain/prompts.py"
CHK = "src/trader/agent/brain/check.py"
TP = "tests/unit/brain/test_prompt_binding.py"
TC = "tests/unit/brain/test_output_check_owner.py"
trees = {path: ast.parse((H / "source" / path).read_bytes()) for path in (PRO, CHK, TP, TC)}
texts = {path: (H / "source" / path).read_text(encoding="utf-8") for path in trees}


def function(path, name):
    nodes = [node for node in ast.walk(trees[path]) if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(nodes) == 1, (path, name)
    return nodes[0]


def anchor(path, node):
    return {"path": path, "file_sha256": sources[path], "line": node.lineno,
        "end_line": node.end_lineno, "original_text": ast.get_source_segment(texts[path], node),
        "whole_AST_sha256": hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()}


def scope_anchor(path, name):
    return anchor(path, function(path, name))


make = function(PRO, "_make_plan")
render_calls = [node for node in ast.walk(make) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "pack_bytes"]
assert len(render_calls) == 1 and ast.unparse(render_calls[0]) == "pack_bytes(held_pack)"
entry = function(CHK, "exchange_once")
pending_guards = [node for node in ast.walk(entry) if isinstance(node, ast.If) and ast.unparse(node.test) == "not self._pending"]
assert len(pending_guards) == 1
run = function(CHK, "_run_closed")
budgets = sorted([node for node in ast.walk(run) if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "timeout" and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "_budget"], key=lambda n: n.lineno)
assert len(budgets) == 2
late = [node for node in ast.walk(run) if isinstance(node, ast.Compare) and ast.unparse(node) == "_remaining(read) <= 0"]
assert len(late) == 1
outer_try = run.body[4]
assert isinstance(outer_try, ast.Try)
outer_exception = next(handler for handler in outer_try.handlers if isinstance(handler.type, ast.Name) and handler.type.id == "Exception")
assert len(outer_exception.body) == 1 and isinstance(outer_exception.body[0], ast.Return)
fence_return = outer_exception.body[0]
assert ast.unparse(fence_return) == "return ('UNAVAILABLE', None)"
cleanup = function(CHK, "_cleanup")
control = [node for node in ast.walk(cleanup) if isinstance(node, ast.If) and ast.unparse(node.test) == "pending is not None and (not active_control)"]
assert len(control) == 1

test_names = {
    "BC01": (TP, "test_self_review_only_change_changes_fullpack_text_pair_frame_but_not_market_sha"),
    "BC02": (TC, "test_distinct_id_reentry_cannot_overlap_pending_but_next_ordinary_call_is_allowed"),
    "BC03": (TC, "test_begin_time_is_subtracted_again_at_handoff_without_renewing_budget"),
    "BC04": (TC, "test_deadline_exhaustion_never_invents_a_transport_result"),
    "BC05": (TC, "test_ordinary_journal_or_cleanup_failure_never_releases_checked_call_facts"),
    "BC06": (TC, "test_active_control_identity_survives_cleanup_and_no_checked_facts_are_released"),
}
tests = {key: scope_anchor(path, name) for key, (path, name) in test_names.items()}
root = Path("C:/Users/NSDAA/CRYPTO")
pack_path = root / "src/trader_domain/brain_pack.py"
pack_tree = ast.parse(pack_path.read_bytes())
pack_text = pack_path.read_text(encoding="utf-8")
seal = next(node for node in ast.walk(pack_tree) if isinstance(node, ast.FunctionDef) and node.name == "seal")
assert "has_self_review=self_review is not None" in ast.get_source_segment(pack_text, seal)
builder = H / "source/tests/unit/brain/pack_builders.py"
assert "self_review: SelfReview | None = None" in builder.read_text(encoding="utf-8")
cases = [
    {
        "id": "BC01", "status": "DESIGNED_NOT_EXECUTED", "property": "Full SelfReview content and section membership enter offered user text/frame, separately from original market SHA.",
        "original_function": scope_anchor(PRO, "_make_plan"), "exact_one_edit_anchor": anchor(PRO, render_calls[0]),
        "edit_unit": "One renderer Call expression replacement; all other source and tests unchanged.",
        "replacement_text_recipe_only": "pack_bytes(EvidencePack.seal(as_of_exch_ms=held_pack.as_of_exch_ms, symbols=held_pack.symbols))",
        "selected_test": tests["BC01"], "nodeid_forecast_requires_baseline_confirmation": TP + "::" + test_names["BC01"][1], "parameters": {},
        "genuine_positive_prerequisite": "Original evidence_pack defaults to no SelfReview; the test seals a second genuine EvidencePack with SelfReview using the same as_of/symbols. Both original plan captures must return non-None, with equal market SHA and different full-pack SHA. Fresh unchanged baseline case must PASS before any causal execution.",
        "expected_first_oracle": "assert first.binding.core_text_pair_v1_sha256 != second.binding.core_text_pair_v1_sha256",
        "expected_functional_result_not_observed": "The recipe re-seals a valid no-SelfReview copy ONLY for rendering, including matching section membership. Both offered text pairs become equal while held context full-pack hashes still differ; the first text-pair inequality should fail by AssertionError.",
        "guard_interactions_and_limits": "Merely model_copy(self_review=None) is NOT selected: retained self_review section membership can keep text/frame unequal and survive this oracle. No invalid-pack/constructor refusal is accepted as a functional kill. No later user-text/frame inequality credit if the first text-pair assertion already fails.",
    },
    {
        "id": "BC02", "status": "DESIGNED_NOT_EXECUTED", "property": "Same-owner distinct-ID reentry cannot overlap a pending call.",
        "original_function": scope_anchor(CHK, "exchange_once"), "exact_one_edit_anchor": anchor(CHK, pending_guards[0].test),
        "edit_unit": "Replace only the pending predicate, preserving exact self/seen/pending type checks, reservations, finally release and seen-ID fence.", "replacement_text_recipe_only": "True",
        "selected_test": tests["BC02"], "nodeid_forecast_requires_baseline_confirmation": TC + "::" + test_names["BC02"][1] + "[begin]", "parameters": {"where": "begin"},
        "genuine_positive_prerequisite": "Two actual prepare_call_plan calls bind distinct original request IDs and genuine original B1/B2-valid Forecast responses. Original baseline proves the first outer call and the second later ordinary call both return Parsed; nested second call alone is refused before any of its port events.",
        "expected_first_oracle": "The nested refused(...) helper's pytest.raises(GroundingContractError) reports DID NOT RAISE when the distinct-ID call incorrectly runs to a real checked result.",
        "expected_functional_result_not_observed": "With only the pending predicate removed, distinct ID is not in seen and the second good call can complete. This is an expected functional missing-refusal failure, not an AttributeError/setup/type failure.",
        "guard_interactions_and_limits": "Same-ID reuse is still rejected by seen and would be an expected survivor, so the selected test uses a genuinely DIFFERENT ID. No credit for later second_link.sent/events assertions if pytest.raises fails first. No cross-thread or durable replay claim.",
    },
    {
        "id": "BC03", "status": "DESIGNED_NOT_EXECUTED", "property": "Recompute supplied C9 budget after BEGIN without renewing the deadline.",
        "original_function": scope_anchor(CHK, "_run_closed"), "exact_one_edit_anchor": anchor(CHK, budgets[1]),
        "edit_unit": "Delete the SECOND timeout=_budget assignment after begin(binding), preserving initial admission calculation and every configured value/limit.", "replacement_text_recipe_only": "DELETE_THIS_ONE_ASSIGNMENT",
        "selected_test": tests["BC03"], "nodeid_forecast_requires_baseline_confirmation": TC + "::" + test_names["BC03"][1], "parameters": {},
        "genuine_positive_prerequisite": "A canonical good result is checked before the timeout assertion (type(facts.checked_output) is Parsed). Fake remaining values 20s,7s,6s and supplied original example margin2s make correct handoff budget5s. Unchanged baseline must PASS.",
        "expected_first_oracle": "assert link.sent[0][1] == 5 * NS",
        "expected_functional_result_not_observed": "Removing only the post-BEGIN recomputation keeps initial18s timeout. The next positive remaining7s read still permits canonical result validation, then 18s versus5s fails the exact timeout assertion.",
        "guard_interactions_and_limits": "No C9 threshold/default/financial limit is altered. A timeout/early refusal before the Parsed prerequisite is not this causal result; report it separately. Supplied fake durations do not prove real Clock ownership.",
    },
    {
        "id": "BC04", "status": "DESIGNED_NOT_EXECUTED", "property": "A returned response at exhausted local remaining duration is refused even when original wire chronology is valid.",
        "original_function": scope_anchor(CHK, "_run_closed"), "exact_one_edit_anchor": anchor(CHK, late[0]),
        "edit_unit": "Change only this post-exchange comparison operator LtE to Lt; keep the same remaining read, zero literal, caps, pre-BEGIN/post-BEGIN calculations and canonical result validator.", "replacement_text_recipe_only": "_remaining(read) < 0",
        "selected_test": tests["BC04"], "nodeid_forecast_requires_baseline_confirmation": TC + "::" + test_names["BC04"][1] + "[after_exchange]", "parameters": {"when": "after_exchange"},
        "genuine_positive_prerequisite": "The actual setup encodes a valid original result (started100/received101 <= request deadline200) and original prepared context. Fake remaining20s,20s,0 reaches a real handoff; unchanged baseline refuses only at localTIMEOUT and sends one original cancel/finish.",
        "expected_first_oracle": "refused(...) helper pytest.raises(GroundingContractError) reports DID NOT RAISE after the zero-boundary condition is incorrectly accepted.",
        "expected_functional_result_not_observed": "Zero is not less than zero; unchanged canonical wire chronology therefore allows Parsed success and terminal sink, causing the explicit missing-refusal oracle.",
        "guard_interactions_and_limits": "Do not choose received_utc_ns201: independent canonical CHRONOLOGY guard would reject and be a survivor/preemption rather than a local-deadline kill. No later cancel counts/journal assertions credit once pytest.raises fails. This does not prove physical latency ownership.",
    },
    {
        "id": "BC05", "status": "DESIGNED_NOT_EXECUTED", "property": "A real checked result is withheld when completed sink append fails.",
        "original_function": scope_anchor(CHK, "_run_closed"), "exact_one_edit_anchor": anchor(CHK, fence_return),
        "edit_unit": "Replace only the outer ordinary-exception return tuple's second element Constant(None) with the already-local Name(answer). No success-path or journal method change.", "replacement_text_recipe_only": "return 'UNAVAILABLE', answer",
        "selected_test": tests["BC05"], "nodeid_forecast_requires_baseline_confirmation": TC + "::" + test_names["BC05"][1] + "[completed]", "parameters": {"where": "completed"},
        "genuine_positive_prerequisite": "setup() makes a real valid B1 frame/canonical context; ordinary completed_error is injected ONLY after decode/check succeeds and successful finish. The separately selected original roundtrip test in NEW65 and this unchanged baseline must PASS.",
        "expected_first_oracle": "refused(...) helper pytest.raises(GroundingContractError) reports DID NOT RAISE when already-validated answer escapes the failed completed sink.",
        "expected_functional_result_not_observed": "The outer frame still holds the good answer when _record.completed raises. Returning that answer evaluates the tuple before finally clears local aliases, so OutputCheck returns CheckedCallFacts without accepted terminal correlation.",
        "guard_interactions_and_limits": "Choose completed, not begin or finish: begin has no answer and failed finish explicitly resets answer=None, so those are expected survivors for this one edit. No claim that all ordinary refusal fences were killed; no later events/counts credit after the first missing-refusal failure.",
    },
    {
        "id": "BC06", "status": "DESIGNED_NOT_EXECUTED", "property": "Active body BaseException identity takes precedence over a different cleanup control of the same class.",
        "original_function": scope_anchor(CHK, "_cleanup"), "exact_one_edit_anchor": anchor(CHK, control[0].test),
        "edit_unit": "Remove only the and-not-active_control conjunct; preserve first-cleanup selection, both cleanup attempts and every ordinary failure handler.", "replacement_text_recipe_only": "pending is not None",
        "selected_test": tests["BC06"], "nodeid_forecast_requires_baseline_confirmation": TC + "::" + test_names["BC06"][1] + "[exchange-SystemExit]", "parameters": {"where": "exchange", "control_type": "SystemExit"},
        "genuine_positive_prerequisite": "Actual good plan/frame setup reaches exchange. The original SystemExit(CANARY) is active; cancel raises a different SystemExit('secondary cancel') and finish raises KeyboardInterrupt. Unchanged baseline catches exactly the original object while both owned cleanup actions are attempted.",
        "expected_first_oracle": "assert caught.value is original",
        "expected_functional_result_not_observed": "The mutated cleanup raises its first pending secondary SystemExit over the active original SystemExit. Same exception class satisfies pytest.raises, then the direct object-identity assertion fails by AssertionError.",
        "guard_interactions_and_limits": "No body control or no cleanup control would be equivalent/surviving for this edit and is not selected. Choosing the same class isolates identity rather than counting an unexpected exception type/runner termination as a kill. No later traceback/cleanup-count credit after identity failure.",
    },
]
assert len(cases) == 6 and {row["id"] for row in cases} == {"BC01", "BC02", "BC03", "BC04", "BC05", "BC06"}
out = {
    "status": "FINITE_CAUSAL6_DESIGN_ONLY_REVIEW_AND_FRESH_BASELINE_REQUIRED",
    "source_static_packet_sha256": sha(packet),
    "paired_source_review_pins": {"source-static-independent-peer-r11-v1.json": sha(H / "source-static-independent-peer-r11-v1.json"), "source-static-completed-root-review-v1.json": sha(root_review)},
    "exact_original_NEW5_pins": {name: sources[name] for name in ("src/trader/agent/brain/__init__.py", PRO, CHK, TP, TC)},
    "whole_source29_pins": sources,
    "fixture_and_domain_basis_pins": {"tests/unit/brain/pack_builders.py": sha(builder), "src/trader_domain/brain_pack.py": sha(pack_path)},
    "cases": cases,
    "common_pre_execution_requirements": [
        "Root reviews this finite6 plan and grants any later causal execution separately. This report authorizes no mutant construction, code/test edits or runtime.",
        "First NEW65 frozen original runtime must be genuinely completed/dual-audited. Pin actual selected baseline nodeIDs from that report to the proposed parameter rows; do not collect again just to learn IDs. Forecast strings here are not observed nodeIDs.",
        "Exactly one source AST edit per case, original other source28/config/test bytes exact and inverse proof before runtime. No tests/asserts/oracles may change. If a recipe is not uniquely located by file/hash/function/AST/line, keep it OPEN and ask root rather than adapt it silently.",
        "Only one unchanged selected test per case, with setup/collection/teardown/ID integrity checked. Genuine original positive prerequisite must hold; compile/import/type/fixture/early-refusal failures are not functional kills.",
        "Credit only the actual first reached failure. A surviving/equivalent mutant, independent downstream guard, changed exception type, infrastructure failure or unreachable later assertion remains explicit with zero invented kill credit.",
        "No original52/139/87 reruns, real account/provider/model calls, actual phase opening, active card adoption, timing policy change or financial authority."
    ],
    "open_items": ["Fresh original65 runtime/dual audit pending; this is source-only causal design, zero observed kills/survivors.", "Actual nodeIDs for parameterized selections must match completed baseline before any later root release.", "Effective provider/attestd bytes, B6/B7/L8 ownership, durable records/readiness/native clock and CFE-S01 remain outside this prototype."],
    "created_mutant_files_or_full_mutant_AST": False,
    "candidate_or_test_edits": False,
    "product_imports_pytest_collection_functional_or_mutant_runs": 0,
    "actual_HF_SAME2_git_sync_edits": False,
    "original_source_packet_before_after_exact": all(sha(H / "source" / name) == sha(H / p["frozen_snapshot"] / name) == value for name, value in sources.items()),
    "metadata_builder_sha256": sha(Path(__file__)),
}
target = H / "finite-causal-plan-independent-r11-v1.json"
assert not target.exists()
target.write_bytes((json.dumps(out, indent=2) + "\n").encode())
print(json.dumps({"path": str(target), "sha256": sha(target), "cases": len(cases), "mutants_created": False, "runtime": 0}))
