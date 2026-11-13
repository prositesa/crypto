"""Matched measured cause + exact one-function fixture inverse; no product import/run."""
from pathlib import Path
from collections import Counter
import ast
import copy
import difflib
import hashlib
import json

e = Path(__file__).parent
w = Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1")
r = Path("C:/Users/NSDAA/CRYPTO")
logs = r / ".claude/worktrees/run-e2-firstfault-clock-r8-a/.cache/linux-gate/DIAG-E2-FIRSTFAULT-CLOCK-R8-A/run-0001"
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)
name, subject = "tests/unit/service/test_native_paper_primary_observed.py", "_prepare_original_primary_for_source_error"
old_raw, new_raw = (e / "original" / name).read_bytes(), (e / "candidate" / name).read_bytes()
assert sha(old_raw) == "c4e6934c66c9fb2d5d45420bca9518786051a20eea2725e3998472111c10448d"
assert (w / name).read_bytes() == old_raw
old, new = old_raw.decode("utf-8"), new_raw.decode("utf-8")
a, b = ast.parse(old), ast.parse(new)
compile(b, name, "exec")
af = next(node for node in a.body if isinstance(node, ast.AsyncFunctionDef) and node.name == subject)
bf = next(node for node in b.body if isinstance(node, ast.AsyncFunctionDef) and node.name == subject)
assert af.end_lineno is not None and bf.end_lineno is not None
al, bl = old.splitlines(keepends=True), new.splitlines(keepends=True)
assert al[:af.lineno-1] == bl[:bf.lineno-1] and al[af.end_lineno:] == bl[bf.end_lineno:]
restored = "".join(bl[:bf.lineno-1] + al[af.lineno-1:af.end_lineno] + bl[bf.end_lineno:]).encode("utf-8")
assert restored == old_raw
assert dump(ast.Module(body=[node for node in a.body if node is not af], type_ignores=[])) == dump(ast.Module(body=[node for node in b.body if node is not bf], type_ignores=[]))
projected = copy.deepcopy(bf)
assert [dump(node) for node in projected.body[:3]] == [dump(node) for node in af.body[:3]]
observer = next(node for node in projected.body if isinstance(node, ast.With))
index = projected.body.index(observer)
assert index > 4
# Keep existing diagnostics import and whole existing fault observer. Remove ONLY
# newly added preparation statements between that import and existing observer.
assert isinstance(projected.body[3], ast.ImportFrom)
assert projected.body[3].module == "tests.unit.service"
assert isinstance(projected.body[4], ast.ImportFrom)
assert projected.body[4].module == "tests.unit.service.test_native_paper_initial_state"
del projected.body[4:index]
assert dump(projected) == dump(af)
old_asserts = Counter(dump(node) for node in ast.walk(af) if isinstance(node, ast.Assert))
new_asserts = Counter(dump(node) for node in ast.walk(bf) if isinstance(node, ast.Assert))
assert not (old_asserts-new_asserts)
observer_name = "tests/unit/service/test_native_paper_primary_effect_receiver.py"
observer_raw = (w / observer_name).read_bytes()
assert sha(observer_raw) == "227e9346e476a5df78ae7617752897dadaaea170455904b066f98d5017dcfeba"
fn = next(node for node in ast.parse(observer_raw.decode()).body if isinstance(node, ast.AsyncFunctionDef) and node.name == "_fresh_actual_manual_funding")
helper_calls = [(node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else None) for node in ast.walk(fn) if isinstance(node, ast.Call)]
assert not set(helper_calls) & {"transaction", "call", "run", "commit", "commit_async", "commit_state_events"}
deliveries = []
for line in (logs / "pytest-A.log").read_text(encoding="utf-8").splitlines():
    row = line.strip()
    if row.startswith("ORIGINAL_EVALUATE_FAULT "):
        deliveries.append(json.loads(row.removeprefix("ORIGINAL_EVALUATE_FAULT ")))
assert len(deliveries) == 1
delivery = deliveries[0]
assert not delivery["observation_failed"] and not delivery["overflow"] and delivery["retired"]
assert len(delivery["rows"]) == 1
fault = delivery["rows"][0]
assert fault["exception_type"] == ["trader.sys.service.paper_funding", "PaperFundingUnavailableError"]
assert fault["stage"] == "collection" and not fault["trace_overflow"]
facts = fault["funding_pair_predicates"]
assert facts["original_signed_event_age_ns"] == 4203219596
assert facts["original_signed_receipt_age_ns"] == 4038143887
assert facts["original_max_age_ns"] == 3000000000
false_facts = [key for key,value in facts.items() if type(value) is bool and not value]
assert set(false_facts) == {"original_event_age_in_limit", "original_receipt_age_in_limit"}
assert sum(type(value) is bool and value for value in facts.values()) == 11
assert fault["trace_code_lines"][-1] == ["/work/src/trader/sys/service/paper_funding.py", "_forecast", 530]
cause = {
    "status": "ONE_ACTUAL_CONFIRMED_CAUSE_ONLY", "log_sha256": sha((logs / "pytest-A.log").read_bytes()),
    "summary_sha256": sha((logs / "summary.json").read_bytes()), "observer": delivery,
    "matched_predicate": "Original _forecast530 current-pair refusal: received monotonic age4,038,143,887 and signed event age4,203,219,596 > same unchanged3,000,000,000 max; all other11 original booleans true.",
    "limits": "No measured E2 body or E2 latency cause; no cause credit for other5 unrerun cases; observer is diagnostic not acceptance/performance.",
    "source_hashes": {path: sha((w/path).read_bytes()) for path in [observer_name, "src/trader/sys/service/paper_funding.py", "src/trader/risk/engine.py", "tests/unit/service/test_native_paper_order_records.py"]},
}
(e / "MATCHED_ACTUAL_CAUSE.json").write_text(json.dumps(cause, indent=2) + "\n", encoding="utf-8")
proof = {
    "owner": "/root/recovery_source", "logical": name, "only_function": subject,
    "original": sha(old_raw), "candidate": sha(new_raw), "whole_module_byte_inverse": sha(restored),
    "outside_function_RAW_and_AST_exact": True, "entire_original_function_projection_AST_exact": True,
    "removed_only": "New original physical_census import+noWorks/idleWriter/census/financial snapshot checks and one call to existing original refresh; existing fault observer/import and every original statement retained.",
    "original_first3_deadline_statements_exact_and_first": True,
    "original_arguments_assertions_settings_and_return_preserved": True,
    "old_assertions_preserved": sum(old_asserts.values()),
    "existing_refresh": {"module": observer_name, "module_sha256": sha(observer_raw), "function_AST_sha256": sha(dump(fn).encode()), "direct_calls_do_not_submit_Writer_or_FULL": True},
    "no_under_Work_mutation": "Explicit empty original owner._works before+after; original refresh asserts same; only same actual collector/hub/source/controller and new real stream MARK before original intake; no preexisting selected Work/root under Stale is altered.",
    "Writer_and_financial": "Actual original Writer owner.run confirms no active transaction before+after helper; helper has no Writer submission path. Physical audit/outbox/order/fill census exactly equal; Root financial head/books/receipts/contexts/records exactly equal. Clock+market metadata may advance before Work. No absent-Writer/SQLite-connection claim.",
    "age_budget": "Original3s capture/validate unchanged; all post-refresh observations consume current freshness and original pre-sampled caller deadline. No automatic resample if later measured failure.",
    "runtime": "UNRUN_PENDING_LINUX", "physical_changes": False,
}
(e / "PROOF.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
(e / "FRESH_FIXTURE.patch").write_text("".join(difflib.unified_diff(al, bl, fromfile="a/"+name, tofile="b/"+name, n=8)), encoding="utf-8", newline="\n")
print(json.dumps({"candidate": sha(new_raw), "proof": sha((e / "PROOF.json").read_bytes()), "cause": sha((e / "MATCHED_ACTUAL_CAUSE.json").read_bytes()), "patch": sha((e / "FRESH_FIXTURE.patch").read_bytes())}))
