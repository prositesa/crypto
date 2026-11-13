"""Bounded READ-ONLY first-fault evidence, not a source/test candidate or runtime probe."""
from pathlib import Path
import ast
import hashlib
import json
import re

f = Path(__file__).parent
r = Path("C:/Users/NSDAA/CRYPTO")
w = r / ".claude/worktrees/wf_716d3a0b-6d1-1"
run = r / ".claude/worktrees/run-e2-paired7-changed6-r7-a"
logs = run / ".cache/linux-gate/DIAG-E2-PAIRED7-CHANGED6-R7-A/run-0001"
e = f / "actual-red-v1/DIAG-E2-PAIRED7-CHANGED6-R7-A"
e.mkdir(parents=True, exist_ok=True)
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
summary = json.loads((logs / "summary.json").read_text(encoding="utf-8"))
text = (logs / "pytest-A.log").read_text(encoding="utf-8")
step = summary["steps"]["pytest-A"]
failures = step["report"]["failures"]
assert step["exit"] == 1 and len(failures) == 6
fail_rows = [{
    "selector": row["id"],
    "BEFORE_PRIMARY_APPROVAL": any("BEFORE_PRIMARY_APPROVAL" in line for line in row["lines"]),
    "CALC_FAILURE": any("CALC_FAILURE" in line for line in row["lines"]),
    "secondary_lifetime_refusal": any("PAPER_RUNTIME_LIFETIME_CHANGED" in line for line in row["lines"]),
} for row in failures]
names = [
    "tests/unit/service/test_native_paper_primary_observed.py",
    "tests/unit/service/test_native_paper_primary_effect_receiver.py",
    "tests/unit/service/test_native_paper_query_lifecycle.py",
    "tests/unit/service/test_native_paper_receiver_reads.py",
    "tests/unit/service/test_native_paper_order_records.py",
    "tests/unit/service/test_native_paper_system_journal.py",
    "tests/unit/store/test_paper_primary_effect_completion_v2_full.py",
    "src/trader/risk/engine.py",
]
pins = {name: {"W": sha(w / name), "run_checkout": sha(run / name), "same": (w/name).read_bytes() == (run/name).read_bytes()} for name in names}
functions = {}
for name, subject in (
    (names[0], "_prepare_original_primary_for_source_error"),
    (names[1], "_observe_original_evaluate_fault"),
    (names[2], "_genuine_query"),
    (names[5], "_actual_setting_chain"),
):
    source = (w / name).read_text(encoding="utf-8")
    fn = next(node for node in ast.parse(source).body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == subject)
    segment = ast.get_source_segment(source, fn)
    assert segment is not None
    functions[name + "::" + subject] = {"line": fn.lineno, "end": fn.end_lineno, "AST_sha256": hashlib.sha256(ast.dump(fn, include_attributes=False).encode()).hexdigest(), "raw_text_sha256": hashlib.sha256(segment.encode()).hexdigest()}
trace_sites = []
for index, line in enumerate(text.splitlines(), 1):
    if line.startswith("tests/unit/service/test_native_paper_primary_observed.py:"):
        match = re.match(r"([^:]+):(\d+):\s*(\w+)?", line)
        if match:
            trace_sites.append({"log_line": index, "source": match[1], "source_line": int(match[2]), "reported_type": match[3]})
data = {
    "owner": "/root/recovery_source", "status": "ACTUAL_RED6_FIRST_BOUNDARY_IDENTIFIED_ORIGINAL_EXCEPTION_UNMEASURED",
    "run": str(logs), "summary": {"sha256": sha(logs / "summary.json"), "verdict": summary["verdict"], "exit": step["exit"], "failed": 6, "passed": step["report"]["outcomes"].get("passed", 0), "seconds": step["seconds"], "python": summary["python"]},
    "raw_log_sha256": sha(logs / "pytest-A.log"), "source_identity_note": "summary.head=unknown; Root reports source3f133/all2589 held. No Git/whole-gate source qualification inferred here. Read-only relevant W/run-checkout file equality listed.",
    "failures_scalar_only": fail_rows, "secondary_lifetime_cases_in_summary": sum(row["secondary_lifetime_refusal"] for row in fail_rows),
    "first_observed_fault": "All6 first assertion at primary_observed::_prepare_original_primary_for_source_error line752: original intake.answer.approval is None, BEFORE_PRIMARY_APPROVAL/CALC_FAILURE. _controlled_manual_chain2169 is active-yield/teardown in surrounding trace, not the approval call itself.",
    "trace_sites": trace_sites,
    "before_target": "_genuine_query calls this prepare at84 BEFORE engine.submit and BEFORE yield. Store3 and lifecycle2 never enter their scenario body. Receiver test calls same prepare271 BEFORE engine.submit/key/receiver/read. No Q FULL/completion/oneuse/rollback/budget-cut oracle reached.",
    "stage_evidence": "Root reports actual EVALUATE_FAULT/collection and same identity inputs_hash680bd469. RiskEngine._decide sets stage=collection immediately before awaited original source.collect and calls _evaluate_fault from except Exception; BaseException/cancellation remain propagated. Same identity hash identifies refusal input/stage, NOT original exception, funding/age cause, or equal underlying causes across all6.",
    "not_established": ["Original collection exception type/code/trace", "Funding, age, deadline or budget violation", "All6 same underlying exception", "E2 source exoneration (changed dependency/census can affect earlier collection)", "Any target/runtime qualification"],
    "observer": {
        "existing": "primary_effect_receiver::_observe_original_evaluate_fault at2468",
        "contract": "Original RiskEngine._evaluate_fault PY_START fixedCode; sys.exception current actual failure; bounded8rows/16traceframes, exact original funding._forecast frame only scalar predicate helper; no exception str/args or giant repr, no extra exchange/API/Source mutation; original callback refs and monitoring owner/local/global masks retired.",
        "minimal_proposal_NOT_IMPLEMENTED": "Formal Root claim ONLY primary_observed::_prepare_original_primary_for_source_error. Function-local runtime import existing primary_effect_receiver observer (module already initialized at test execution, avoids top-level dependency cycle), then wrap only ORIGINAL `intake = await original.intake.evaluate(original.intent, original occupancy)` in existing context. Keep deadline and every assertion/call/order unchanged. One literal failed case records original collection exception, no repeated whole6 until concrete cause repair.",
        "why_not_generic_fixture": "This exact prepare is common to all6 and excludes broader controlled-market/bootstrap lifetime. Wrapping _genuine_query alone misses direct receiver_reads case; wrapping _controlled_manual_chain is broader than needed.",
    },
    "source_pins": pins, "function_pins": functions,
    "preparation_limitations": ["Initial summary tool read included pretruncated pytest repr; all retained evidence here is scalar/flags/code sites only, raw logs remain original Root files.", "Earlier lookup checked BEFORE marker in order_records rather than primary_observed; actual bounded traceback resolves exact first function and source pin."],
    "next": "Await Root formal diagnostic claim; no candidate/source edit, no import/run, no age/deadline/budget/guard relaxation.",
    "physical_source_changes": False, "Git_operations": False, "product_imports_or_runtime": False,
}
p = e / "READONLY_FIRST_FAULT.json"
p.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(p), "sha256": sha(p), "failed": 6, "passed": 0, "secondary_summary_cases": data["secondary_lifetime_cases_in_summary"], "all_relevant_source_equal": all(row["same"] for row in pins.values()), "original_exception": "UNMEASURED"}))
