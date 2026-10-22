"""B8 v2 one-test repair: independent stdlib source/static evidence review only."""
import ast
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

H = Path(__file__).resolve().parent
R = H.parents[3]
OUT = H / "test-repair-source-static-independent-peer-r11-v1.json"
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
dump = lambda n: ast.dump(n, include_attributes=False)
inv = lambda p: {q.relative_to(p).as_posix(): sha(q) for q in sorted(p.rglob("*")) if q.is_file()}
assert not OUT.exists()
packet_path = H / "test-expectation-repair-source-static-packet-linux-01a16039-v1.json"
assert sha(packet_path) == "509aeb96fa2c671665939fe5b1a5213b3f52b67e6a6168f2f1dced0da22ccf8f"
p = read(packet_path)
assert sha(H / "test-expectation-repair-cache1-root-grant-v1.json") == p["grant_sha256"] == "9a07cd3ac4ac843bd58175dae91eef323d0c70f2d5a7a09968692c1896c168e8"
for path, digest in p["basis"].items():
    assert sha(H / path) == digest
assert sha(H / p["evidence_pins_file"]) == p["evidence_pins_sha256"]
ep = read(H / p["evidence_pins_file"])
assert len(ep) == p["evidence_pins_count"] == 76
for path, digest in ep.items():
    assert sha(H / path) == digest, path
old_packet = read(H / "source-static-preparation-packet-linux-01a16039-v1.json")
old_ep = read(H / old_packet["evidence_pins_file"])
assert len(old_ep) == 268
assert all(sha(H / path) == digest for path, digest in old_ep.items())
old_red = read(H / "runtime-first-RED-completed-packet-linux-01a16039-v1.json")
assert len(old_red["artifacts"]) == 16
assert all(sha(H / path) == digest for path, digest in old_red["artifacts"].items())
old = read(H / "source-pins-final-v1.json")
new = p["source29_pins"]
assert len(old) == len(new) == 29
assert inv(H / "source") == inv(H / "frozen-source-v1") == old
assert inv(H / "source-v2") == inv(H / "frozen-source-v2") == new
target = p["only_changed_file"]
assert target == "tests/unit/brain/test_prompt_binding.py"
assert [path for path in old if old[path] != new[path]] == [target]
assert new[target] == "99ec6332de1dd81822aaea380ba8eae20d2df1b04fc965a16b9598479c4686ed"
assert inv(H / "runtime-source-v1") == read(H / "runtime-input-pins-v1.json")
before = ast.parse((H / "source" / target).read_bytes())
after = ast.parse((H / "source-v2" / target).read_bytes())
normalized = copy.deepcopy(after)
new_name = "test_wire_valid_wrong_pack_pair_reaches_context_refusal_before_rendering"
old_name = "test_bad_template_context_is_not_silently_repaired_by_rendering"
new_functions = [n for n in normalized.body if isinstance(n, ast.FunctionDef) and n.name == new_name]
assert len(new_functions) == 1
new_function = new_functions[0]
normalized.body.remove(new_function)
imports = [n for n in normalized.body if isinstance(n, ast.ImportFrom) and n.module == "trader_domain.brain_ids"]
assert len(imports) == 1 and len(imports[0].names) == 1
assert imports[0].names[0].name == "pack_ref_of" and imports[0].names[0].asname is None
normalized.body.remove(imports[0])
before_f = next(n for n in before.body if isinstance(n, ast.FunctionDef) and n.name == old_name)
after_f = next(n for n in normalized.body if isinstance(n, ast.FunctionDef) and n.name == old_name)
old_calls = [n for n in ast.walk(before_f) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "refused"]
new_calls = [n for n in ast.walk(after_f) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "refused"]
assert len(old_calls) == len(new_calls) == 1
assert len(new_calls[0].args) == len(old_calls[0].args) == 2
assert dump(new_calls[0].args[1]) == dump(ast.Constant(value="INPUT"))
assert isinstance(old_calls[0].args[1], ast.IfExp)
assert ast.unparse(old_calls[0].args[1]) == "'INPUT' if field == 'purpose' else 'CONTEXT'"
new_calls[0].args[1] = copy.deepcopy(old_calls[0].args[1])
assert dump(normalized) == dump(before)
old_asserts = Counter(dump(n) for n in ast.walk(before) if isinstance(n, ast.Assert))
new_asserts = Counter(dump(n) for n in ast.walk(after) if isinstance(n, ast.Assert))
assert all(new_asserts[key] >= count for key, count in old_asserts.items())
purpose_old = copy.deepcopy(before_f)
purpose_new = copy.deepcopy(next(n for n in after.body if isinstance(n, ast.FunctionDef) and n.name == old_name))
class Specialize(ast.NodeTransformer):
    def visit_IfExp(self, node):
        assert ast.unparse(node) == "'INPUT' if field == 'purpose' else 'CONTEXT'"
        return ast.Constant(value="INPUT")
assert dump(Specialize().visit(purpose_old)) == dump(purpose_new)
new_text = ast.get_source_segment((H / "source-v2" / target).read_text(), new_function)
assert new_text.index('BrainCallRequest.model_validate(tree, strict=True)') < new_text.index('monkeypatch.setattr') < new_text.index('refused(lambda: plan_for(bad, pack), "CONTEXT")')
for expected in ('tree["pack_sha256"] = wrong_sha', 'tree["pack_ref"] = pack_ref_of(wrong_sha)',
    'assert wrong_sha != pack.content_sha256()', 'assert type(bad) is BrainCallRequest',
    'assert bad.pack_ref != pack.pack_ref', 'assert rendered == []', 'rendered.append(value)',
    'monkeypatch.setattr(prompts, "pack_bytes", forbidden_render)'):
    assert expected in new_text
proof = read(H / p["inverse_and_reuse_proof"])
assert sha(H / p["inverse_and_reuse_proof"]) == p["inverse_proof_sha256"]
baseline = read(H / "fresh-runtime/epoch-1792657970823371700/amd64-A/proof.json")
passed = [row["nodeid"] for row in baseline["phase_reports"] if row["when"] == "call" and row["outcome"] == "passed"]
failed = [row["nodeid"] for row in baseline["phase_reports"] if row["when"] == "call" and row["outcome"] == "failed"]
assert len(passed) == len(set(passed)) == 63 and len(failed) == 2
future = p["prospective_runtime_not_release"]
assert future["reuse_original_AMD_A63_not_rerun"] == proof["original63_passed_IDs_source_projection"] == passed
fresh = future["fresh_AMD_A_exact3"]
assert fresh == proof["future_exact3_selectors_not_executed"]
assert fresh[:2] == failed and fresh[2] == target + "::" + new_name
assert set(fresh).isdisjoint(passed) and len(set(passed + fresh)) == 66
receipt = read(H / p["statics_receipt"])
assert sha(H / p["statics_receipt"]) == p["statics_receipt_sha256"]
assert receipt["target"] == target and receipt["final_sha256"] == new[target]
assert [row["label"] for row in receipt["rows"]] == ["format-preparation", "ruff-check", "format-check", "strict-mypy"]
assert all(row["exit"] == 0 for row in receipt["rows"])
for row in receipt["rows"]:
    for stream in ("stdout", "stderr"):
        assert sha(H / "test-repair-statics-v1" / (row["label"] + "." + stream)) == row[stream + "_sha256"]
    assert Path(row["cwd"]).resolve() == (H / "source-v2").resolve()
    if row["stdin_sha256"] is not None:
        assert row["stdin_sha256"] == new[target]
        assert row["argv"][row["argv"].index("--stdin-filename") + 1] == target
        assert Path(row["argv"][row["argv"].index("--config") + 1]).resolve() == H / "source-v2/pyproject.toml"
    else:
        assert "--strict" in row["argv"] and "--no-incremental" in row["argv"] and "--follow-imports=silent" in row["argv"]
        assert row["argv"][-1] == target
assert read(H / "test-repair-statics-v1/ruff-check.stdout") == []
assert (H / "test-repair-statics-v1/format-check.stdout").read_bytes() == b""
assert b"Success: no issues found in 1 source file" in (H / "test-repair-statics-v1/strict-mypy.stdout").read_bytes()
scope = read(H / "test-repair-original-HYG-scope-projection-v1.json")
assert scope["findings"] == [] and scope["actual_CFE_S01_package2_NONCLEAR_unchanged"]
assert all(sha(R / path) == digest for path, digest in scope["original_helpers_raw_exact"].items())
assert inv(H / "source-v2") == inv(H / "frozen-source-v2") == new
result = {
    "status": "CLEAR_CACHE1_TEST_REPAIR_SOURCE_STATIC_ONLY_FUTURE_RUNTIME_NOT_GRANTED",
    "packet_sha256": sha(packet_path), "candidate_sha256": new[target], "evidence76_recomputed": True,
    "basis6_and_original268_and_RED16_recomputed": True, "source29_frozen29_other28_exact": True,
    "independent_whole_module_AST_inverse_exact": True,
    "declared_AST_delta": ["one pack_ref_of import", "one expected-code expression to INPUT", "one new strict-B1-valid wrong-pair CONTEXT test"],
    "all_old_assert_AST_multiplicities_preserved": True, "all_old_parameters_decorators_arguments_preserved": True,
    "old_purpose_specialization_AST_exact": True,
    "new_case_semantics": "Actual original BrainCallRequest strict validation establishes hash/ref consistency before the CONTEXT refusal; wrong fullpack hash is explicit, and core renderer spy must never be called. No production relaxation.",
    "static_raw_rows": {row["label"]: row["exit"] for row in receipt["rows"]},
    "changed_only_strict_target": 1, "original_HYG_scope_findings": [],
    "observed_prior63_PASS_IDs_bound": passed, "future_exact3_not_executed": fresh,
    "prospective_union_count": 66, "union_disjoint": True, "single66_run_claim": False,
    "full66_other3_legs_not_run": True, "actual_package_CFE_S01_NONCLEAR": True,
    "source_imports_pytest_collection_or_functional_runs": 0,
    "actual_HF_SAME2_git_sync_edits": False,
    "findings": [], "helper_sha256": sha(Path(__file__)),
}
OUT.write_bytes((json.dumps(result, indent=2) + "\n").encode())
print(json.dumps({"path": str(OUT), "sha256": sha(OUT), "status": result["status"]}))
