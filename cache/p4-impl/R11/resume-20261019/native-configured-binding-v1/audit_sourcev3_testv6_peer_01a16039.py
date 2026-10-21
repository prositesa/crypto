"""Independent read-only AST/raw audit. Does not import or run candidate code/tests."""
import ast
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parent
repo = Path("C:/Users/NSDAA/CRYPTO")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_text(encoding="utf-8"))
dump = lambda n: ast.dump(n, include_attributes=False)
parse = lambda p: ast.parse(p.read_bytes())
defs = lambda t: {n.name: n for n in t.body if isinstance(n, ast.FunctionDef)}
bundle_path = root / "candidate-bundle-sourcev3-testv6.json"
bundle = load(bundle_path)
assert sha(bundle_path).startswith("03a1f41b")
for relative, row in bundle["paths"].items():
    assert sha(Path(row["candidate"])) == row["candidate_sha256"]
    if row["actual_preimage_sha256"] is not None:
        assert sha(repo / relative) == row["actual_preimage_sha256"]
for filename, field in (("sourcev3-testv6-ast-proof.json", "source_ast_proof_sha256"),
                        ("static-v3/receipt.json", "source_static_sha256"),
                        ("test-statics-v6/receipt.json", "test_static_sha256"),
                        ("context-canonical-scale-RED-diagnosis-v1.json", "preserved_RED_diagnosis_sha256")):
    assert sha(root / filename) == bundle[field]
source = load(root / "static-v3/receipt.json")
tests = load(root / "test-statics-v6/receipt.json")
assert source["all_final_statics_pass"] and tests["all_pass"]
assert not source["product_imports"] and not source["tests_or_runtime"] and not tests["runtime_imports_or_tests"]
raws = {}
source_names = ("src/trader/risk/paper_config.py", "src/trader/risk/memory_store.py", "src/trader/admin/ctl/virtual_account.py")
test_names = ("tests/unit/ctl/test_paper_fee_wiring.py", "tests/unit/ctl/test_native_risk_policy_binding.py")
for index, relative in enumerate(source_names):
    assert source["candidates"][relative] == sha(root / "candidates-v3" / relative) == tests["source_pins"][relative]
    for step in ("imports", "format", "check", "format-check"):
        row = next(x for x in source["checks"] if x.get("file") == relative and x["step"] == step)
        assert row["exit"] == 0
        for stream in ("stdout", "stderr"):
            path = root / "static-v3" / f"{index}-{step}.{stream}"
            assert sha(path) == row[stream + "_sha256"]
            raws[path.relative_to(root).as_posix()] = sha(path)
        if step == "check":
            assert load(root / "static-v3" / f"{index}-{step}.stdout") == []
for index, relative in enumerate(test_names):
    assert tests["test_pins"][relative] == sha(root / "test-candidates-v6" / relative)
    for step in ("imports", "assert-format", "format", "check", "format-check"):
        row = next(x for x in tests["checks"] if x.get("file") == relative and x["step"] == step)
        assert row["exit"] == 0
        for stream in ("stdout", "stderr"):
            path = root / "test-statics-v6" / f"{index}-{step}.{stream}"
            raws[path.relative_to(root).as_posix()] = sha(path)
        if step == "check":
            assert load(root / "test-statics-v6" / f"{index}-{step}.stdout") == []
        if step == "format":
            assert (root / "test-statics-v6" / f"{index}-{step}.stdout").read_bytes() == (root / "test-candidates-v6" / relative).read_bytes()
for folder, document in (("static-v3", source), ("test-statics-v6", tests)):
    row = document["checks"][-1]
    assert row["exit"] == 0 and "--strict" in row["command"]
    for stream in ("stdout", "stderr"):
        path = root / folder / ("mypy." + stream)
        assert path.read_bytes().decode("utf-8") == row[stream]
        raws[path.relative_to(root).as_posix()] = sha(path)

selection_calls = []
for relative in source_names:
    old = parse(root / "candidates-v2" / relative)
    new = parse(root / "candidates-v3" / relative)
    normalized = copy.deepcopy(new)
    if relative.endswith("paper_config.py"):
        helper = next(n for n in new.body if isinstance(n, ast.FunctionDef) and n.name == "_same_context_risk_value")
        normalized.body = [n for n in normalized.body if not isinstance(n, ast.FunctionDef) or n.name != helper.name]
        owner = next(n for n in normalized.body if isinstance(n, ast.ClassDef) and n.name == "PaperConfigurationOwner")
        matcher = next(n for n in owner.body if isinstance(n, ast.FunctionDef) and n.name == "_check_risk_model")
        calls = [n for n in ast.walk(matcher) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == helper.name]
        assert sorted(ast.unparse(n) for n in calls) == sorted([
            "_same_context_risk_value(limits, owned.configured_limits)",
            "_same_context_risk_value(policy.method, owned.method)",
            "_same_context_risk_value(actual, expected)"])
        selection_calls = [ast.unparse(n) for n in ast.walk(matcher) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_same_risk_native"]
        assert selection_calls == ["_same_risk_native(selected, owned)", "_same_risk_native(binding.risk_selection, owned)"]
        for call in calls:
            call.func.id = "_same_risk_native"
        finite = next(n for n in helper.body if isinstance(n, ast.If) and isinstance(n.test, ast.BoolOp))
        expected_finite = ast.parse("left.is_finite() and right.is_finite() and left == right", mode="eval").body
        assert dump(finite.body[0].value) == dump(expected_finite)
        assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in {"normalize", "quantize", "compare_total", "fma"} for n in ast.walk(helper))
    if not relative.endswith("memory_store.py"):
        seen = []
        class RemoveInventory(ast.NodeTransformer):
            def visit_Tuple(self, node):
                before = len(node.elts)
                node.elts = [n for n in node.elts if not isinstance(n, ast.Constant) or n.value != "_same_context_risk_value"]
                seen.extend([True] * (before - len(node.elts)))
                return self.generic_visit(node)
        RemoveInventory().visit(normalized)
        assert len(seen) == 1
    else:
        assert (root / "candidates-v3" / relative).read_bytes() == (root / "candidates-v2" / relative).read_bytes()
    assert dump(normalized) == dump(old), relative

old = parse(root / "test-candidates-v4" / test_names[1])
new = parse(root / "test-candidates-v6" / test_names[1])
old_defs, new_defs = defs(old), defs(new)
extra = "test_context_comparison_keeps_exact_value_finite_and_native_type"
assert set(new_defs) == set(old_defs) | {extra}
old_asserts = Counter(dump(n) for n in ast.walk(old) if isinstance(n, ast.Assert))
new_asserts = Counter(dump(n) for n in ast.walk(new) if isinstance(n, ast.Assert))
assert not old_asserts - new_asserts
assert (sum(old_asserts.values()), sum(new_asserts.values())) == (78, 79)
original_body, current_body = old_defs["_changed"].body, new_defs["_changed"].body
assert len(original_body) == len(current_body)
assert dump(original_body[0].body[0]) == dump(current_body[0].body[0])
assert dump(original_body[0].test) == dump(current_body[0].body[1].test)
assert [dump(n) for n in original_body[0].body[1:2]] == [dump(n) for n in current_body[0].body[1].body]
assert [dump(n) for n in original_body[0].body[2:]] == [dump(n) for n in current_body[0].body[2:]]
assert [dump(n) for n in original_body[1:]] == [dump(n) for n in current_body[1:]]
normalized = copy.deepcopy(new)
normalized.body = [n for n in normalized.body if not isinstance(n, ast.FunctionDef) or n.name != extra]
for node in normalized.body:
    if isinstance(node, ast.ImportFrom) and node.module == "trader.risk.paper_config":
        node.names = [n for n in node.names if n.name != "_same_context_risk_value"]
    if isinstance(node, ast.FunctionDef) and node.name == "_changed":
        node.body[0] = copy.deepcopy(original_body[0])
    if isinstance(node, ast.FunctionDef) and node.name == "test_independently_valid_math_cannot_replace_selected_configured_operands":
        values = node.decorator_list[0].args[1]
        assert isinstance(values, ast.List)
        assert sum(isinstance(n, ast.Constant) and n.value == "decimal-limits" for n in values.elts) == 1
        values.elts = [n for n in values.elts if not isinstance(n, ast.Constant) or n.value != "decimal-limits"]
assert dump(normalized) == dump(old)
assert (root / "test-candidates-v6" / test_names[0]).read_bytes() == (root / "test-candidates-v4" / test_names[0]).read_bytes()
actual = parse(repo / test_names[0])
candidate = parse(root / "test-candidates-v6" / test_names[0])
actual_defs, candidate_defs = defs(actual), defs(candidate)
assert actual_defs.keys() == candidate_defs.keys()
changed = [n for n in actual_defs if dump(actual_defs[n]) != dump(candidate_defs[n])]
assert changed == ["_configured_case"]
actual_asserts = Counter(dump(n) for n in ast.walk(actual) if isinstance(n, ast.Assert))
candidate_asserts = Counter(dump(n) for n in ast.walk(candidate) if isinstance(n, ast.Assert))
assert not actual_asserts - candidate_asserts
assert (sum(actual_asserts.values()), sum(candidate_asserts.values())) == (187, 191)
unit = defs(parse(repo / "tests/unit/risk/test_memory_store.py"))["_unit"]
approved = defs(parse(repo / "tests/unit/risk/gate_support.py"))["approved_case"]
assert any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "approved_case" for n in ast.walk(unit))
assert any(isinstance(n, ast.Assert) and ast.unparse(n.test) == "answer.approval is not None" for n in ast.walk(approved))
assert any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "verify_approval" for n in ast.walk(approved))
diagnosis = load(root / "context-canonical-scale-RED-diagnosis-v1.json")
for name, value in diagnosis.items():
    if "/run-" in name:
        path = repo / ".cache/linux-gate" / name
        assert sha(path / "run.log") == value["raw_sha256"]
        assert sha(path / "summary.json") == value["summary_sha256"]
observed = diagnosis["measured_cause"]
assert observed["pairs"] == {"active_vs_owned": True, "original_vs_owned": True, "context_limits_vs_owned": False, "context_method_vs_owned": False}
assert observed["financial_approval"] and observed["no_commit"]
assert all(n["left_type"] == n["right_type"] == "Decimal" and n["numeric_equal"] and n["both_finite"] for n in observed["differences"])

review = {
    "status": "CLEAR_CACHE_SOURCEV3_TESTV6_EXACT_CONTEXT_VALUE_COMPARISON_RUNTIME_SEPARATE",
    "bundle_sha256": sha(bundle_path),
    "candidate_pins": {n: v["candidate_sha256"] for n, v in bundle["paths"].items()},
    "no_candidate_import_test_execution_source_docs_memory_git_manifest_router_writes": True,
    "source_assessment": [
        "Prior measured RED is Decimal representation after canonical context replay: original active/native sources match the owned getter; only context scale differs while finite values are exactly equal. Historical diagnostic raw/summary pins checked; these remain RED/probe evidence, not new runtime GREEN.",
        "Only three context operand calls change. Both selected/native-original comparisons retain strict _same_risk_native. Source selection/provenance/storage identity, held guards, _risk_current and final CAS remain exact v2 AST; memory_store stays byte exact.",
        "The new helper requires exact same types, then exact Decimal operands must both be finite and compare with native ==. It uses no arithmetic tolerance, rounding, quantize, normalize or float conversion. Known model dictionaries use the existing original descriptor/fixed fields; tuple comparison checks length. Context equality does not donate selection authority.",
        "One helper identity name is added to each existing owner/native module guard inventory. No other guard-table change is present.",
    ],
    "AST_preservation": {
        "all3_whole_source_modules_exact_after_only_helper_inventory_and3call_normalization": True,
        "strict_selection_calls_retained": selection_calls,
        "memory_v3_byte_exact_v2": True,
        "whole_new_test_module_exact_after_only_decimal_branch_param_and8control_normalization": True,
        "prior27_binding_cases_retained": True, "prior_current_binding_asserts": [78, 79],
        "fee_v6_byte_exact_v4": True, "actual_fee_only_changed_definitions": changed,
        "actual_fee_old_current_asserts": [187, 191],
    },
    "test_assessment": [
        "New decimal-limits changes max_net_exposure_fraction by .001, retains status and rebuilds RiskLimitSet. _unit calls approved_case, which runs gates/evaluate, requires approval non-null and independently verifies before binding refusal. This is a different financially valid operand, not malformed metadata or a rejected risk answer.",
        "Altered method still derives fresh H1/D1 synthetic raw bars under that method; SIM positive/mismatch retains its own native factory account/state/config/fees/guard origin. Prior financial/mutation/close/substitution assertions remain.",
        "Eight direct controls cover scale equality, zero-sign numeric equality, tiny exact inequality, NaN, Infinity and Decimal/int or bool/int confusion. No previous expected refusal, economics or hard limit is weakened.",
    ],
    "case_counts": {"prior": "27+28+35+47=137", "current": "36+28+35+47=146", "delta": "1 real Decimal financial mismatch +8 finite/type/precision controls", "runtime": "First-case/full146 runtime is separate and was not repeated or audited while mutable in this source review."},
    "statics": {"source_receipt_sha256": sha(root / "static-v3/receipt.json"), "test_receipt_sha256": sha(root / "test-statics-v6/receipt.json"), "all_checks_exit0": True, "strict_shadow_source3_test2_mypy": True, "raw_files_reviewed_sha256": raws},
    "preserved_RED_diagnosis_sha256": sha(root / "context-canonical-scale-RED-diagnosis-v1.json"),
    "audit_correction": "Read-only audit first compared read_text-normalized mypy raw with literal CRLF decoded output; next compared ast.unparse text with a string missing optional comparison parentheses. Both failed before writing a review. Reviewer only now uses literal read_bytes().decode('utf-8') and structural AST comparison. No candidate/test/source or old evidence changed; no runtime rerun.",
    "scope_limits": [
        "Independent cache source/test/static/raw-pin CLEAR only. Actual five-path adoption and authoritative runtime/full gates belong to root.",
        "No whole native policy,69/18P,ENTRY,nonflat ledger,evaluate/recheck route,durability or wider R11 completion is established.",
        "Old -9/OOM and canonical-scale positive-case RED remain preserved. Source/test proofs do not relabel them GREEN.",
    ],
}
for relative, row in bundle["paths"].items():
    assert sha(Path(row["candidate"])) == row["candidate_sha256"]
target = root / "sourcev3-testv6-peer-review-01a16039.json"
with target.open("x", encoding="utf-8") as output:
    output.write(json.dumps(review, indent=2) + "\n")
print(json.dumps({"path": str(target), "sha256": sha(target), "status": review["status"], "static_raw_files": len(raws)}, indent=2))
