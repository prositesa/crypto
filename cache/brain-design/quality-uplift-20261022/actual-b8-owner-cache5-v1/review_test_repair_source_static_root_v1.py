"""Verify one explicit oracle correction, one genuine new context case and reuse."""
import ast
import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
dump = lambda node: ast.dump(node, include_attributes=False)
packet_path = HERE / "test-expectation-repair-source-static-packet-linux-01a16039-v1.json"
assert sha(packet_path) == "509aeb96fa2c671665939fe5b1a5213b3f52b67e6a6168f2f1dced0da22ccf8f"
packet = load(packet_path)
assert sha(HERE / "test-expectation-repair-cache1-root-grant-v1.json") == packet["grant_sha256"]
for name, digest in packet["basis"].items():
    assert sha(HERE / name) == digest
ep = HERE / packet["evidence_pins_file"]
assert sha(ep) == packet["evidence_pins_sha256"]
evidence = load(ep)
assert len(evidence) == packet["evidence_pins_count"] == 76
for name, digest in evidence.items():
    assert sha(HERE / name) == digest, name
old_packet = load(HERE / "source-static-preparation-packet-linux-01a16039-v1.json")
old_pins, new_pins = old_packet["source_pins"], packet["source29_pins"]
assert len(old_pins) == len(new_pins) == 29
target = packet["only_changed_file"]
assert target == "tests/unit/brain/test_prompt_binding.py"
assert {name for name in new_pins if new_pins[name] != old_pins[name]} == {target}
assert new_pins[target] == "99ec6332de1dd81822aaea380ba8eae20d2df1b04fc965a16b9598479c4686ed"
for folder, expected in (("source", old_pins), ("frozen-source-v1", old_pins),
                         (packet["source_directory"], new_pins), (packet["frozen_directory"], new_pins),
                         ("runtime-source-v1", load(HERE / "runtime-input-pins-v1.json"))):
    directory = HERE / folder
    assert {p.relative_to(directory).as_posix(): sha(p) for p in directory.rglob("*") if p.is_file()} == expected
# The v1 evidence/raw paths are immutable; a new source epoch does not repaint them.
for name, digest in load(HERE / old_packet["evidence_pins_file"]).items():
    assert sha(HERE / name) == digest
red_packet = load(HERE / "runtime-first-RED-completed-packet-linux-01a16039-v1.json")
assert all(sha(HERE / name) == digest for name, digest in red_packet["artifacts"].items())
old_tree = ast.parse((HERE / "source" / target).read_bytes())
new_tree = ast.parse((HERE / packet["source_directory"] / target).read_bytes())
new_name = "test_wire_valid_wrong_pack_pair_reaches_context_refusal_before_rendering"
new_function = [n for n in new_tree.body if isinstance(n, ast.FunctionDef) and n.name == new_name]
assert len(new_function) == 1 and new_function[0].decorator_list == []
new_import = [n for n in new_tree.body if isinstance(n, ast.ImportFrom) and n.module == "trader_domain.brain_ids"]
assert len(new_import) == 1 and dump(new_import[0]) == dump(ast.ImportFrom(
    module="trader_domain.brain_ids", names=[ast.alias(name="pack_ref_of", asname=None)], level=0))
inverse = copy.deepcopy(new_tree)
inverse.body = [node for node in inverse.body if not (
    isinstance(node, ast.FunctionDef) and node.name == new_name or
    isinstance(node, ast.ImportFrom) and node.module == "trader_domain.brain_ids")]
function_name = "test_bad_template_context_is_not_silently_repaired_by_rendering"
old_function = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == function_name)
new_old_function = next(n for n in inverse.body if isinstance(n, ast.FunctionDef) and n.name == function_name)
calls = lambda f: [n for n in ast.walk(f) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "refused"]
old_calls, new_calls = calls(old_function), calls(new_old_function)
assert len(old_calls) == len(new_calls) == 1
assert dump(old_calls[0].args[1]) == dump(ast.parse('"INPUT" if field == "purpose" else "CONTEXT"', mode="eval").body)
assert dump(new_calls[0].args[1]) == dump(ast.Constant(value="INPUT"))
new_calls[0].args[1] = copy.deepcopy(old_calls[0].args[1])
assert dump(inverse) == dump(old_tree)
assert [dump(n) for n in ast.walk(inverse) if isinstance(n, ast.Assert)] == [dump(n) for n in ast.walk(old_tree) if isinstance(n, ast.Assert)]
proof_path = HERE / packet["inverse_and_reuse_proof"]
assert sha(proof_path) == packet["inverse_proof_sha256"]
reuse = load(proof_path)
baseline = load(HERE / "runtime-first-RED-completed-root-review-v1.json")
assert len(reuse["original63_passed_IDs_source_projection"]) == 63
assert set(reuse["original63_passed_IDs_source_projection"]) == set(baseline["passed_ids"])
fresh = packet["prospective_runtime_not_release"]["fresh_AMD_A_exact3"]
assert len(fresh) == len(set(fresh)) == 3 and not set(fresh) & set(baseline["passed_ids"])
assert set(fresh[:2]) == set(baseline["failed_ids"])
assert fresh[-1] == target + "::" + new_name
assert len(set(fresh) | set(baseline["passed_ids"])) == 66
statics_path = HERE / packet["statics_receipt"]
assert sha(statics_path) == packet["statics_receipt_sha256"]
statics = load(statics_path)
assert statics["final_sha256"] == new_pins[target] and len(statics["rows"]) == 4
for row in statics["rows"]:
    assert row["exit"] == 0
    for stream in ("stdout", "stderr"):
        assert sha(statics_path.parent / (row["label"] + "." + stream)) == row[stream + "_sha256"]
assert "--strict" in statics["rows"][-1]["argv"]
assert "Success: no issues found in 1 source file" in (statics_path.parent / "strict-mypy.stdout").read_text()
assert packet["forecast_only_not_collected"] == {"prompt": 22, "output": 44, "total": 66}
out = HERE / "test-repair-source-static-completed-root-review-v1.json"
assert not out.exists()
report = {"status": "ROOT_TEST_ONLY_V2_SOURCE_STATIC_REVIEW_CLOSED_NO_RUNTIME_RELEASE",
    "packet_sha256": sha(packet_path), "new_test_sha256": new_pins[target],
    "all76_new_evidence_and_v1_static268_raw16_exact": True,
    "old29_and_new29_frozen_pairs_exact_other28_unchanged": True,
    "whole_module_AST_inverse_exact": True, "old_assert_AST_and_param_IDs_preserved": True,
    "sole_old_oracle_argument_change": "INPUT if purpose else CONTEXT becomes INPUT; purpose specialization unchanged, only two original wire-invalid cases change expected code.",
    "new_meaningful_case": "Original strict B1 validation of different hash+pack_ref_of pair precedes canonical CONTEXT refusal; supplied pack differs; renderer spy must remain untouched. Original context/validator is not replaced.",
    "changed_test_Ruff_format_strict1_zero": True,
    "retained_original_AMD_A63_source_projection_verified": True,
    "fresh_exact3_selectors": fresh, "prospective_disjoint_union": "63+3=66, NOT single66run",
    "forecast66_only_not_runtime_credit": True, "runtime_grant": False,
    "actual_CFE_S01_still_NONCLEAR": True,
    "next": "Different source/static peer, then reviewed per-leg continuation harness and exact root release: AMD-A3 only, other3 full66, fresh actual guard; original RED preserved."}
out.write_bytes((json.dumps(report, indent=2) + "\n").encode())
print(json.dumps({"path": str(out), "sha256": sha(out), "forecast_only": 66, "runtime_granted": False}))
