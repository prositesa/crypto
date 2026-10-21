"""Read-only independent StageA fixture migration audit; no candidate import/run."""
import ast
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parent
root = Path("C:/Users/NSDAA/CRYPTO")
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump = lambda n: ast.dump(n, include_attributes=False)
expression = lambda text: ast.parse(text, mode="eval").body
out = here / "stagea-v8-peer-review-linux-mail-01a16039.json"
assert not out.exists()
bundle_path = here / "candidate-bundle-sourcev3-testv8-six.json"
bundle = json.loads(bundle_path.read_bytes())
prior_path = here / "sourcev3-testv7-peer-review-01a16039.json"
assert sha(prior_path) == "cf4067b85af702a521ea4083762a858c48477092f0b9e1d9ff48e5477ea87847"
prior = json.loads(prior_path.read_bytes())
for name, row in bundle["paths"].items():
    assert sha(Path(row["candidate"])) == row["candidate_sha256"]
    if row["actual_preimage_sha256"] is None:
        assert not (root / name).exists()
    else:
        assert sha(root / name) == row["actual_preimage_sha256"]
    if name in prior["candidate_pins"]:
        assert row["candidate_sha256"] == prior["candidate_pins"][name]
for name in ("tests/unit/ctl/test_paper_fee_wiring.py", "tests/unit/ctl/test_native_risk_policy_binding.py"):
    assert sha(here / "test-candidates-v8" / name) == sha(here / "test-candidates-v7" / name)

relative = "tests/unit/ctl/test_stage_a_wiring.py"
old_path, new_path = root / relative, here / "test-candidates-v8" / relative
assert sha(old_path) == "186923fa5e51844b60210b7d4f8ffbe9e3554013aab504101b0aa95d76c3139b"
assert sha(new_path) == "7f6c8744e0a43336795cd48788404818b6c6e47a5802aebd9246df899af14909"
old, new = (ast.parse(p.read_bytes()) for p in (old_path, new_path))
name = "test_native_stage_a_collects_candidate_and_genuine_retained_reservation_keys"
definitions = lambda tree: {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
olddefs, newdefs = definitions(old), definitions(new)
assert olddefs.keys() == newdefs.keys()
changed = [k for k in olddefs if dump(olddefs[k]) != dump(newdefs[k])]
assert changed == [name]
normalized = copy.deepcopy(new)
function = definitions(normalized)[name]
expected_additions = [
    "risk_selected = configuration.risk_selection()",
    "assert risk_selected is not None",
    "assert risk_selected.method == case[5].method",
    "assert risk_selected.method.ewma_lambda.hex() == case[5].method.ewma_lambda.hex()",
    "assert risk_selected.configured_limits == case[2]",
    "controls = risk_selected.controls",
]
for text in expected_additions:
    exact = dump(ast.parse(text).body[0])
    matches = [n for n in function.body if dump(n) == exact]
    assert len(matches) == 1, text
    function.body.remove(matches[0])

assignment = lambda var: next(n for n in function.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == var for t in n.targets))
policy = assignment("policy").value
assert isinstance(policy, ast.Call) and dump(policy.func) == dump(expression("replace")) and [dump(x) for x in policy.args] == [dump(expression("case[5]"))]
added_policy = {
    "book_terms": "replace(case[5].book_terms, max_account_age_ns=controls.account_max_age_ns)",
    "intent_ttl_ns": "controls.intent_ttl_ns",
    "verdict_max_age_ns": "controls.execution_verdict_max_age_ns",
    "max_guard_age_ns": "controls.facts_max_age_ns",
    "authority_margin_ns": "controls.authority_margin_ns",
    "fence_margin": "controls.fence_margin",
    "funding_intervals": "risk_selected.method.funding_intervals",
}
for keyword, value in added_policy.items():
    matches = [k for k in policy.keywords if k.arg == keyword]
    assert len(matches) == 1 and dump(matches[0].value) == dump(expression(value))
    policy.keywords.remove(matches[0])
gate = next(k.value for k in policy.keywords if k.arg == "gate_policy")
assert isinstance(gate, ast.Call)
added_gate = {"instrument_max_age_ns": "controls.instrument_max_age_ns", "depth_snapshot_max_age_ns": "controls.depth_snapshot_max_age_ns"}
for keyword, value in added_gate.items():
    matches = [k for k in gate.keywords if k.arg == keyword]
    assert len(matches) == 1 and dump(matches[0].value) == dump(expression(value))
    gate.keywords.remove(matches[0])
bound = assignment("bound").value
assert isinstance(bound, ast.Tuple) and len(bound.elts) == 6
assert dump(bound.elts[2]) == dump(expression("risk_selected.configured_limits"))
bound.elts[2] = expression("case[2]")
assert dump(normalized) == dump(old), "No normalization beyond exact documented fixture statements/keywords/one limits slot"
oldassert = Counter(dump(n) for n in ast.walk(old) if isinstance(n, ast.Assert))
newassert = Counter(dump(n) for n in ast.walk(new) if isinstance(n, ast.Assert))
assert sum(oldassert.values()) == 189 and sum(newassert.values()) == 193
assert not oldassert - newassert
assert Counter(dump(n) for n in ast.walk(normalized) if isinstance(n, ast.Assert)) == oldassert

def cases(tree):
    count = 0
    for n in tree.body:
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) or not n.name.startswith("test_"):
            continue
        total = 1
        for deco in n.decorator_list:
            if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == "parametrize":
                assert isinstance(deco.args[1], (ast.Tuple, ast.List))
                total *= len(deco.args[1].elts)
        count += total
    return count
assert cases(old) == cases(new) == 47
assert not any(isinstance(n, ast.Attribute) and n.attr in {"skip", "skipif", "xfail"} for n in ast.walk(new))

proof_path = here / "stagea-fixture-migration-v8-ast-proof.json"
assert sha(proof_path) == "8ecefde2f1561c57abd02e38115389b365417f4f920e4e467aa1596310e0080b"
proof = json.loads(proof_path.read_bytes())
assert proof["original_assert_count"] == 189 and proof["final_assert_count"] == 193 and proof["candidate_sha256"] == sha(new_path)
static_path = here / "test-statics-v8/receipt.json"
assert sha(static_path) == "9d539aa3fc83aa05b1c03b4e587eedefa4514315d2a2e030d70df7e83e414e68"
static = json.loads(static_path.read_bytes())
assert static["all_pass"] and not static["runtime_imports_or_tests"]
assert len(static["checks"]) == 16 and all(c["exit"] == 0 for c in static["checks"])
for section in ("source_pins", "test_pins"):
    assert all(bundle["paths"][n]["candidate_sha256"] == v for n, v in static[section].items())
raw_pins = {}
test_names = list(static["test_pins"])
for index, test_name in enumerate(test_names):
    pin = static["test_pins"][test_name]
    for step in ("imports", "assert-format", "format", "check", "format-check"):
        for stream in ("stdout", "stderr"):
            p = here / "test-statics-v8" / f"{index}-{step}.{stream}"
            raw_pins[p.relative_to(here).as_posix()] = sha(p)
            if step in {"imports", "assert-format", "format"} and stream == "stdout":
                assert sha(p) == pin
            elif step == "check" and stream == "stdout":
                assert json.loads(p.read_bytes()) == []
            elif step in {"check", "format-check", "format"} and stream == "stderr":
                assert p.read_bytes() == b""
            elif step == "format-check" and stream == "stdout":
                assert p.read_bytes() == b""
for stream in ("stdout", "stderr"):
    p = here / "test-statics-v8" / ("mypy." + stream)
    raw_pins[p.relative_to(here).as_posix()] = sha(p)
assert (here / "test-statics-v8/mypy.stdout").read_text(encoding="utf-8") == static["checks"][-1]["stdout"].replace("\r\n", "\n")
assert (here / "test-statics-v8/mypy.stderr").read_bytes() == b""

result = {
    "status": "CLEAR_CACHE_STAGEA_V8_SINGLE_POSITIVE_FIXTURE_MIGRATION_ONLY",
    "reviewer": "linux_mail_review",
    "bundle_sha256": sha(bundle_path), "stagea_source_sha256": sha(new_path),
    "actual_preimage_sha256": sha(old_path), "prior_v7_peer_sha256": sha(prior_path),
    "source3_and_other2_test_candidates_exact_to_prior_reviewed_v7": True,
    "candidate_pins": {n: r["candidate_sha256"] for n, r in bundle["paths"].items()},
    "only_changed_definition": name,
    "whole_module_AST_exact_after_exact_six_statements_seven_policy_two_gate_keywords_and_one_limits_slot_restored": True,
    "original189_assertions_AST_retained": True, "added4_precondition_assertions": True,
    "cases_unchanged": 47, "other46_cases_unchanged": True,
    "semantics": [
        "Actual configuration.risk_selection read and explicit nonnull/method equality/EWMAhex/configured-limit equality prerequisites precede projection. Unchanged synthetic derived economics are not silently rebound to another method.",
        "The eight direct controls and method fundingintervals map exactly to candidate paper_config's configured operand checks. This updates the known positive synthetic fixture to real selected operands instead of relaxing the production guard.",
        "Limits slot is replaced only after equality with original case[2]. Original native account, selected fees/T, native repository state and original derived inputs are retained; no native time/market/state is restamped or donated.",
        "Original _unit helper still performs approved_case/context capture/reservation construction and real repository.commit must return nonduplicate Committed; retained ledger and BTC/ETH series/decision-bars/reference/account assertions are unchanged.",
        "No negative oracle, original assertion, production limit or guard changes in this sixth-path fixture migration. Source3 and fee/newbindingv7 are byte-exact to independently reviewed predecessor."
    ],
    "statics_receipt_sha256": sha(static_path), "static_16_checks_exit0_and_three_test_shadow_mypy_reviewed": True,
    "static_raw_sha256": raw_pins,
    "receipt_label_precision": "Statics schema retains sourcev2 wording, but its source_pins and --shadow-file paths explicitly bind exact candidates-v3; those were independently checked.",
    "runtime_limit": "No candidate import/execution, no tests rerun and no in-flight cache148 output read by reviewer. Current cache148 and actual adoption remain root-owned separate evidence. Historical146SIGKILL/no report and StageA11pass/1fail stay RED.",
    "other_limits": "This is the one fixture migration review, not a fresh full source3 audit, complete R11/ENTRY/native policy or actual gate acceptance. No tracked/docs/memory/MANIFEST/git/router actions.",
    "findings": [], "audit_script_sha256": sha(Path(__file__)),
}
out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"review": str(out), "sha256": sha(out), "status": result["status"]}, indent=2))
