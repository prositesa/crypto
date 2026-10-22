"""Independently verify completed source/harness metadata; never execute a runner."""
import argparse
import ast
import hashlib
import json
from pathlib import Path

V = Path(__file__).resolve().parent
F = V.parent
B = F.parent


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


parser = argparse.ArgumentParser()
parser.add_argument("--packet-sha256", required=True)
parser.add_argument("--plan-sha256", required=True)
args = parser.parse_args()
packet_path = V / "preparation-packet-v2.json"
plan_path = F / "runtime-continuation-plan-v2.json"
assert sha(packet_path) == args.packet_sha256
assert sha(plan_path) == args.plan_sha256
packet, plan = read(packet_path), read(plan_path)
assert packet["executions"] == 0
assert packet["cases_only"] == ["BC02", "BC03", "BC04", "BC05", "BC06"]
assert [case["id"] for case in plan["cases"]] == packet["cases_only"]
assert plan["future_release_required"]["status"] == "ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A"
assert plan["future_release_required"]["runtime_grant"] is False
assert plan["future_release_required"]["fresh_guard_pinned_now"] is False
host = F / packet["host"]["path"]
inner = F / packet["inner"]["path"]
assert sha(host) == packet["host"]["sha256"] == "103ed0298e0bd9caa8d5fa2c2860cb4e96582a01e831b8003ac8143484437ade"
assert sha(inner) == packet["inner"]["sha256"] == "629fbffe127acfeef6c638e54a55f448ab77bf0a77f4283cd509e083484ac0d4"
assert sha(plan_path) == packet["plan"]["sha256"]
assert inner.read_bytes() == (F / "run_causal6_inner_r11_v1.py").read_bytes()

# Recompute every declared raw evidence pin, including all retained pre-final metadata.
evidence_path = F / packet["evidence_manifest"]["path"]
assert sha(evidence_path) == packet["evidence_manifest"]["sha256"]
evidence = read(evidence_path)
assert len(evidence) == packet["evidence_count"]
for relative, pin in evidence.items():
    path = (F / relative).resolve()
    assert path.is_relative_to(F) and path.is_file() and not path.is_symlink()
    assert sha(path) == pin["sha256"] and path.stat().st_size == pin["bytes"], relative

original203 = read(F / "evidence-pins-v1.json")
assert len(original203) == 203
for relative, digest in original203.items():
    assert sha(F / relative) == digest, relative
prior_path = F / packet["prior_BC01_pins"]["path"]
assert sha(prior_path) == packet["prior_BC01_pins"]["sha256"]
prior = read(prior_path)
assert len(prior) == 18
for relative, digest in prior.items():
    assert sha(F / relative) == digest, relative
terminal = read(F / "runtime/epoch-1792662809654163700/terminal.json")
assert terminal["observed_first_oracle_kills"] == 0
assert len(terminal["cases"]) == 1 and terminal["cases"][0]["case_id"] == "BC01"
assert terminal["cases"][0]["classification"] == "UNEXPECTED_CALL_FAILURE_ZERO_KILL_STOP"

# Review each of the finite inverse transforms and independently reconstruct all bytes.
proof_path = F / packet["whole_inverse_proof"]["path"]
assert sha(proof_path) == packet["whole_inverse_proof"]["sha256"]
proof = read(proof_path)
assert len(proof["transforms"]) == 19
assert [row["label"] for row in proof["transforms"]] == [
    "metadata-only host docstring", "stdlib AST for frozen assertion metadata only",
    "finite trusted assertion matcher insertion", "separate root release namespace",
    "copied immutable inner filename", "new plan filename", "new preparation carrier",
    "exact unstarted five selection", "separate output epoch namespace",
    "clear five-case start status", "distinct owned name prefix", "distinct owned label",
    "only declared assert branch changes class matching", "five expected completions only",
    "five complete terminal status", "five incomplete terminal status",
    "explicit preserved original zero without transfer", "five label only",
    "accurate selected-five receipt key only",
]
old_host = (F / "run_causal6_host_r11_v1.py").read_bytes()
assert hashlib.sha256(old_host).hexdigest() == "765e86729d74c86ea39a66318a87aeb04d2cfcf0d2afbf32e2990fcbff173088"
inverse = host.read_text()
for row in reversed(proof["transforms"]):
    assert inverse.count(row["after"]) == row["count"], row["label"]
    inverse = inverse.replace(row["after"], row["before"])
assert inverse.encode() == old_host
assert ast.dump(ast.parse(inverse), include_attributes=True) == ast.dump(ast.parse(old_host), include_attributes=True)
old_tree, tree = ast.parse(old_host), ast.parse(host.read_bytes())
for name in ("check_actual", "check_private", "git", "write"):
    before = next(node for node in old_tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    after = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    assert ast.dump(before) == ast.dump(after), name

# Same five original cases, with only two declared native-assert classification anchors.
old_plan = read(F / "runtime-plan-v1.json")
contracts_path = F / packet["assertion_contracts"]["path"]
assert sha(contracts_path) == packet["assertion_contracts"]["sha256"]
contracts = read(contracts_path)
assert [row["id"] for row in contracts] == ["BC03", "BC06"]
for new, old in zip(plan["cases"], old_plan["cases"][1:], strict=True):
    stripped = {key: value for key, value in new.items() if key != "assertion_source_contract"}
    assert stripped == old, new["id"]
    if new["id"] in {"BC03", "BC06"}:
        contract = new["assertion_source_contract"]
        assert {"id": new["id"], **contract} == next(row for row in contracts if row["id"] == new["id"])
        raw = (F / new["source_relative"] / contract["path"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == contract["sha256"]
        nodes = [node for node in ast.walk(ast.parse(raw)) if isinstance(node, ast.Assert) and node.lineno == contract["line"]]
        assert len(nodes) == 1
        assert hashlib.sha256(ast.dump(nodes[0], include_attributes=False).encode()).hexdigest() == contract["assert_AST_sha256"]
        assert ast.get_source_segment(raw.decode(), nodes[0]) == contract["statement"] == new["first_oracle_rules"]["statement_fragment"]
    else:
        assert new["first_oracle_rules"]["class_fragment"] == "Failed: DID NOT RAISE"

changed_top = {"status", "cases", "immutable_basis", "first_oracle_policy", "future_release_required"}
assert {key: value for key, value in plan.items() if key not in changed_top | {"prior_BC01"}} == {
    key: value for key, value in old_plan.items() if key not in changed_top
}
expected_release = dict(old_plan["future_release_required"])
expected_release["status"] = "ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A"
assert plan["future_release_required"] == expected_release
assert plan["immutable_basis"] == old_plan["immutable_basis"] | {"finite-causal6-v1/" + relative: digest for relative, digest in prior.items()}
for relative, digest in plan["immutable_basis"].items():
    assert sha(B / relative) == digest, relative
assert plan["prior_BC01"]["recorded_credited_kills"] == 0
assert plan["prior_BC01"]["no_automatic_kill_transfer"] is True
assert plan["prior_BC01"]["BC01_or_baseline_rerun"] is False
release_template = read(V / "runtime-release-template-v2.json")
assert release_template["required_status_on_future_root_release"] == plan["future_release_required"]["status"]
assert release_template["host_sha256"] == sha(host) and release_template["plan_sha256"] == sha(plan_path)

correction_path = V / "future-release-status-only-proof-v2.json"
correction = read(correction_path)
assert correction["old_plan_sha256"] == "76c3ad9678c013d2d4aba464684a1daf04d746f8d99c52c9a7446a75d00a4682"
assert correction["new_plan_sha256"] == sha(plan_path)
old_plan_path = V / "history-pre-five-release-status/runtime-continuation-plan-v2.json"
assert sha(old_plan_path) == correction["old_plan_sha256"]
old_metadata = read(old_plan_path)
old_metadata["future_release_required"]["status"] = "ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A"
assert old_metadata == plan
new_plan_raw = plan_path.read_bytes()
assert new_plan_raw.count(b"ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A") == 1
assert new_plan_raw.replace(b"ROOT_RELEASE_B8_FINITE_CAUSAL5_CONTINUATION_AMD_A", b"ROOT_RELEASE_B8_FINITE_CAUSAL6_AMD_A") == old_plan_path.read_bytes()
saved19 = correction["old17_plus_packet_and_evidence_all_saved_raw_exact"]
assert len(saved19) == 19
for relative, pin in saved19.items():
    saved = F / pin["saved_path"]
    assert sha(saved) == pin["sha256"] and saved.stat().st_size == pin["bytes"], relative
for relative in correction["unchanged_evidence_paths"]:
    assert sha(F / relative) == saved19[relative]["sha256"], relative
old_template = V / "history-pre-five-release-status/continuation-v2/runtime-release-template-v2.json"
assert (V / "runtime-release-template-v2.json").read_bytes().replace(sha(plan_path).encode(), correction["old_plan_sha256"].encode()) == old_template.read_bytes()

out = V / "source-harness-metadata-independent-peer-linux-01a16039-v1.json"
assert not out.exists()
report = {
    "status": "CLEAR_FIVE_UNSTARTED_CONTINUATION_SOURCE_HARNESS_METADATA_ONLY_NO_RUNTIME_RELEASE",
    "independence": "Original B8 source/test author and prior BC01 execution-artifact reviewer; independent of worker continuation source/harness author. No runtime or classifier-function execution in this review.",
    "packet_sha256": sha(packet_path), "plan_sha256": sha(plan_path),
    "host_sha256": sha(host), "inner_sha256": sha(inner),
    "all_final_evidence_raw_exact": len(evidence), "all_original203_raw_exact": True,
    "prior_BC01_18_raw_pins_exact_official_RED_zero_unchanged": True,
    "only_BC02_through_BC06_selected_original_case_metadata_exact": True,
    "independent_host_whole_raw_and_location_AST_inverse_exact": True,
    "nineteen_reviewed_transform_labels": [row["label"] for row in proof["transforms"]],
    "inner_raw_and_original_test_config_mutants_unchanged": True,
    "classifier_review": {
        "BC03_BC06": "Native frozen selected ast.Assert, exact source SHA/line/node hash and statement; identical XML failure text, message begins assert; final actual traceback frame/path/line and immediately following statement must match. This is a trusted finite-source inference, not a serialized exception-class or hostile-traceback authentication guarantee.",
        "BC02_BC04_BC05": "Original Failed:DIDNOTRAISE all-fragment branch remains byte/AST exact through the inverse; no new assertion matcher applies.",
        "unchanged_failure_gates": "Exit1/callFAIL/setup+teardownPASS/one exact vv+hook+XML ID; survivor=0, unexpected/infra/source/owned-absence failure stops; no later-assertion credit.",
    },
    "corrected_release_enum": plan["future_release_required"]["status"],
    "metadata_previous_stale_SIX_plan_not_cleared": "Original6c0d packet was withheld because plan.future_release_required.status disagreed with enforced FIVE host/template. Final root-authorized literal-only metadata correction reviewed here; old epoch retained by author.",
    "metadata_status_correction_independent_raw_and_JSON_inverse_exact": True,
    "old17_plus_packet_evidence19_preserved_raw_exact": True,
    "runtime_boundaries_preserved": "AMD-A only, selected1 per fresh container, five sequential/MAXONE, hard300/ownedkill30/query30; immutable Python3.14.8 image/defaultHOME/UID1000/networknone/rootRO/sourceRO/controlRO/capsnone/noNewPrivs/originalfullconftest/config and Hypothesis gate. Actual guard count remains dynamic and is not read/frozen here.",
    "observed_new_cases_or_kills": 0, "findings": [],
    "actual_guard_product_import_collection_runtime_git_sync_or_actual_edits": False,
    "future_release_required": True,
    "helper_sha256": sha(Path(__file__)),
}
out.write_text(json.dumps(report, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"path": str(out), "sha256": sha(out), "final_evidence": len(evidence), "runtime": 0}))
