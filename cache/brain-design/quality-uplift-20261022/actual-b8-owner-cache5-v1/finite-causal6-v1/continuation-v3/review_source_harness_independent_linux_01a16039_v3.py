"""Read-only finite-four source/harness metadata review, no runner execution."""
import ast
import hashlib
import json
from pathlib import Path

V = Path(__file__).resolve().parent
F = V.parent
B = F.parent
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
read = lambda path: json.loads(path.read_bytes())
dump = lambda node: ast.dump(node, include_attributes=False)
packet_path = V / "preparation-packet-v3.json"
plan_path = F / "runtime-continuation-plan-v3.json"
assert sha(packet_path) == "c3cc99337bab41a4dc88d435c2eb2ffcc8c1f4e715ef82368799619fd71e62a2"
assert sha(plan_path) == "036a2c6685b302b0ef2f7a084bfb463425e5820bd90526ba91da5160c30c8c5f"
p, plan = read(packet_path), read(plan_path)
host = F / p["host"]["path"]
inner = F / p["inner"]["path"]
assert sha(host) == p["host"]["sha256"] == "15e742852a21399c4a8978900a97c945bc67bfe93149786027c6cdb047df546e"
assert sha(inner) == p["inner"]["sha256"] == "629fbffe127acfeef6c638e54a55f448ab77bf0a77f4283cd509e083484ac0d4"
assert inner.read_bytes() == (F / "run_causal5_continuation_inner_worker_v2.py").read_bytes()
assert p["functional_or_classifier_executions_product_imports_collection"] == 0
assert [case["id"] for case in plan["cases"]] == p["cases_only"] == ["BC03", "BC04", "BC05", "BC06"]

evidence_path = F / p["evidence_manifest"]["path"]
assert sha(evidence_path) == p["evidence_manifest"]["sha256"]
evidence = read(evidence_path)
assert len(evidence) == p["evidence_count"] == 10
for relative, pin in evidence.items():
    path = (F / relative).resolve()
    assert path.is_relative_to(F) and path.is_file() and not path.is_symlink()
    assert sha(path) == pin["sha256"] and path.stat().st_size == pin["bytes"], relative
old203 = read(F / "evidence-pins-v1.json")
assert len(old203) == 203
for relative, digest in old203.items():
    assert sha(F / relative) == digest, relative
old40_path = F / "continuation-v2/evidence-pins-v2.json"
assert sha(old40_path) == "65f69aa03fa8ee476f9f1fb61886fcaf49fb0145c51168fcff7dab6af181e6f4"
old40 = read(old40_path)
assert len(old40) == 40
for relative, pin in old40.items():
    assert sha(F / relative) == pin["sha256"], relative
prior_path = F / p["prior_raw_manifest"]["path"]
assert sha(prior_path) == p["prior_raw_manifest"]["sha256"]
prior = read(prior_path)
assert len(prior) == 18
for relative, digest in prior.items():
    assert sha(F / relative) == digest, relative
for relative, digest in p["prior_BC02_completed_root_and_different_peer_bound"].items():
    assert prior[relative] == digest and sha(F / relative) == digest

proof_path = F / p["whole_host_inverse"]["path"]
assert sha(proof_path) == p["whole_host_inverse"]["sha256"]
proof = read(proof_path)
expected_labels = [
    "four-case host description", "new finite raises matcher insertion only",
    "FOUR runtime release enum", "inner copy filename only", "plan filename",
    "packet filename", "exact remaining four selection", "new output epoch namespace",
    "four-case start label", "owned name prefix", "owned label",
    "replace only DIDNOTRAISE branch", "selected-four receipt label",
    "four expected completions", "four completed status", "four incomplete status",
    "explicit BC02 original zero no transfer", "four event label",
]
assert [row["label"] for row in proof["transforms"]] == expected_labels
old_host_path = F / "run_causal5_continuation_host_worker_v2.py"
assert sha(old_host_path) == "103ed0298e0bd9caa8d5fa2c2860cb4e96582a01e831b8003ac8143484437ade"
inverse = host.read_text()
for row in reversed(proof["transforms"]):
    assert inverse.count(row["after"]) == row["count"], row["label"]
    inverse = inverse.replace(row["after"], row["before"])
assert inverse.encode() == old_host_path.read_bytes()
assert ast.dump(ast.parse(inverse), include_attributes=True) == ast.dump(ast.parse(old_host_path.read_bytes()), include_attributes=True)
old_tree, tree = ast.parse(old_host_path.read_bytes()), ast.parse(host.read_bytes())
for name in ("check_actual", "check_private", "git", "write", "_matches_declared_assertion"):
    a = next(node for node in old_tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    b = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    assert dump(a) == dump(b), name
    if name == "_matches_declared_assertion":
        assert ast.dump(a, include_attributes=True) == ast.dump(b, include_attributes=True)

old_plan = read(F / "runtime-continuation-plan-v2.json")
assert len(old_plan["cases"]) == 5
contract_path = F / p["new_raises_contract"]["path"]
assert sha(contract_path) == p["new_raises_contract"]["sha256"]
contracts = read(contract_path)
assert [row["id"] for row in contracts] == ["BC04", "BC05"]
for new, old in zip(plan["cases"], old_plan["cases"][1:], strict=True):
    assert {key: value for key, value in new.items() if key != "raises_source_contract"} == old, new["id"]
    if new["id"] not in {"BC04", "BC05"}:
        assert new["assertion_source_contract"] == old["assertion_source_contract"]
        continue
    contract = new["raises_source_contract"]
    assert {"id": new["id"], **contract} == next(row for row in contracts if row["id"] == new["id"])
    raw = (F / new["source_relative"] / contract["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == contract["sha256"]
    test_tree = ast.parse(raw)
    selected_name = new["nodeid"].split("::", 1)[1].split("[", 1)[0]
    selected = next(node for node in test_tree.body if isinstance(node, ast.FunctionDef) and node.name == selected_name)
    helper = next(node for node in test_tree.body if isinstance(node, ast.FunctionDef) and node.name == "refused")
    with_node = helper.body[0]
    imported = next(node for node in test_tree.body if isinstance(node, ast.ImportFrom) and node.module == "trader_domain.brain_grounding")
    pytest_import = next(node for node in test_tree.body if isinstance(node, ast.Import) and any(alias.name == "pytest" for alias in node.names))
    for node, key in ((selected, "selected_test_AST_sha256"), (helper, "helper_AST_sha256"), (with_node, "with_AST_sha256"), (imported, "exception_import_AST_sha256"), (pytest_import, "pytest_import_AST_sha256")):
        assert hashlib.sha256(dump(node).encode()).hexdigest() == contract[key]
    assert contract["selected_test_AST_sha256"] == new["selected_test_AST_sha256"]
    assert isinstance(with_node, ast.With) and with_node.lineno == contract["line"] == 207
    assert dump(with_node) == dump(ast.parse("with pytest.raises(GroundingContractError) as caught:\n    action()\n").body[0])
    assert dump(imported) == dump(ast.parse("from trader_domain.brain_grounding import GroundingContractError").body[0])
    assert dump(pytest_import) == dump(ast.parse("import pytest").body[0])
    assert ast.get_source_segment(raw.decode(), with_node).splitlines()[0].strip() == contract["statement"] == new["first_oracle_rules"]["statement_fragment"]
    assert contract["native_exact_message"] == "Failed: DID NOT RAISE GroundingContractError"

expected_changed = {"status", "cases", "immutable_basis", "first_oracle_policy", "future_release_required", "prior_BC02"}
assert {key: value for key, value in plan.items() if key not in expected_changed} == {key: value for key, value in old_plan.items() if key not in expected_changed}
assert plan["immutable_basis"] == old_plan["immutable_basis"] | {"finite-causal6-v1/" + relative: digest for relative, digest in prior.items()}
for relative, digest in plan["immutable_basis"].items():
    assert sha(B / relative) == digest, relative
release = dict(old_plan["future_release_required"])
release["status"] = "ROOT_RELEASE_B8_FINITE_CAUSAL4_CONTINUATION_AMD_A"
assert release == plan["future_release_required"]
assert release["fresh_guard_pinned_now"] is release["runtime_grant"] is False
template = read(V / "runtime-release-template-v3.json")
assert template["required_status_on_future_root_release"] == release["status"] == p["runtime_release_status_enum_consistent_host_plan_template"]
assert template["host_sha256"] == sha(host) and template["inner_sha256"] == sha(inner) and template["plan_sha256"] == sha(plan_path)
for relative in ("runtime/epoch-1792662809654163700/terminal.json", "continuation-runtime-v2/epoch-1792663879690590200/terminal.json"):
    terminal = read(F / relative)
    assert terminal["observed_first_oracle_kills"] == 0 and len(terminal["cases"]) == 1
assert plan["prior_BC01"]["recorded_credited_kills"] == plan["prior_BC02"]["recorded_credited_kills"] == 0
assert plan["prior_BC02"]["no_automatic_kill_transfer"] is True
assert plan["prior_BC02"]["BC01_BC02_or_baseline_rerun"] is False

out = V / "source-harness-metadata-independent-peer-linux-01a16039-v3.json"
assert not out.exists()
report = {
    "status": "CLEAR_FOUR_UNSTARTED_CONTINUATION_SOURCE_HARNESS_METADATA_ONLY_NO_RUNTIME_RELEASE",
    "independence": "Original B8 source/test author and prior BC01/BC02 execution-artifact reviewer; independent of worker continuation source/harness author. No matcher/runner execution or product imports in this review.",
    "packet_sha256": sha(packet_path), "host_sha256": sha(host), "inner_sha256": sha(inner), "plan_sha256": sha(plan_path),
    "new10_original203_v2new40_priorBC02_18_raw_exact": True,
    "selected_original_four_cases_exact_except_declared_raises_contracts2": True,
    "independent_wholehost_RAW_and_location_AST_inverse_exact_to_103e": True,
    "actual_reviewed_inverse_transform_count": len(expected_labels),
    "inner629f_raw_exact": True,
    "BC03_BC06_assertion_matcher_whole_AST_including_locations_exact": True,
    "BC04_BC05_original_source_selected_helper_With207_import_AST_contracts_exact": True,
    "matcher_source_review": "Only04/05: sourceSHA and all finite original AST anchors; exact actual final refused frame/header; XML failure text must equal hook, exact message Failed: DID NOT RAISE GroundingContractError and exact terminal E line. Old fully-qualified case-rule spelling remains historical. No substring-only donation or earlier refusal credit.",
    "original_runtime_and_security_cutset": "Whole inverse retains sequential/MAXONE AMD-A selected1, 300/kill30/query30, locked3.14.8 image, defaultHOME/UID1000/networknone/rootRO/sourceRO/controlRO/capsnone/noNewPrivs/originalconftest/config, exact3phase/vv/XML checks, survivor0/infra-stop/later0.",
    "FOUR_release_status_host_plan_template_consistent": True,
    "official_BC01_and_BC02_RED_zero_unchanged_no_rerun_transfer": True,
    "new_cases_or_kills_observed": 0, "findings": [],
    "limits": ["Trusted finite-source/traceback contracts only, no arbitrary Python provenance or hostile same-UID isolation guarantee.", "No runtime release, actual guard/HEAD freeze, actual namespace or product/financial/Clock authority.", "No source/harness/mutant/test/config/actual/HF/SAME2/Git/sync/network/router modifications or current partial runtime reads."],
    "helper_sha256": sha(Path(__file__)),
}
out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(out), "sha256": sha(out), "inverse_transforms": len(expected_labels), "executions": 0}))
