"""Independent finite scope-stage metadata/AST review; no project code execution."""

import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
OUT = HERE / "scope-stage-independent-source-harness-review-worker-v1.json"
assert not OUT.exists()
digest = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda name: json.loads((HERE / name).read_bytes())
dump = lambda node: ast.dump(node, include_attributes=False)
hashes = {}


def pin(name: str) -> dict[str, object]:
    if name not in hashes:
        raw = (HERE / name).read_bytes()
        hashes[name] = {"path": name, "sha256": digest(raw), "bytes": len(raw)}
    return hashes[name]


expected = {
    "scope-stage-preparation-packet-linux-v1.json": "0bd32cdedc5ac3277ab816b0f8dbe35d141af03f5e8900ab20c799574ee47fd1",
    "scope-stage-harness-preparation-linux-v1.json": "dded9c2e4e212e2561f38cda550936beb50aad822a84934df38b852d3d0947f7",
    "scope_stage_host_linux_01a16039_v1.py": "c722e57c66ec94a455b6678f56966ff3a12c19438d8a10acf0ef11c955eb9ac8",
    "scope_stage_inner_linux_01a16039_v1.py": "6b2994d1a3fb1c1b2c07afd4d78276a049bfe97fb7fe99b85a90233f051fc051",
    "scope-stage-plan-linux-v1.json": "6375c5f84a461d52ef9078215eeba0db54d313c7c52613f91bfe412782f07f56",
    "runtime-source981-pins.json": "d24576138f7d85165e9d344aed57ab9717ae1b65d3eb9c60dcb47d0c7243a399",
    "scope-stage-preparation-evidence-pins-linux-v1.json": "b12b39146b56b0f1115c047c1b58faa1e78e3572fad97be67a399aa7f390cc7e",
    "arm_single_host_r11_v1.py": "d43f5e62aa30d2f4e0269054a80d9befa13aaff96f1b5629dc2ed3c76c99cc8e",
    "arm_single_inner_r11_v1.py": "c92dbe1c48f26aad2967bd73283fe71b7d9b331c04a309a87d37418d76c9d5f1",
}
for name, value in expected.items():
    assert pin(name)["sha256"] == value, name
packet = read("scope-stage-preparation-packet-linux-v1.json")
prep = read("scope-stage-harness-preparation-linux-v1.json")
plan = read("scope-stage-plan-linux-v1.json")
evidence = read("scope-stage-preparation-evidence-pins-linux-v1.json")
assert len(evidence) == packet["evidence_pins_count"] == 20
for name, value in evidence.items():
    assert pin(name)["sha256"] == value, name
manifest = read("runtime-source981-pins.json")
assert len(manifest) == 981
# Deliberately do not repeat a full source981 content-hash pass during metadata review.
assert {p.relative_to(HERE / "runtime-source").as_posix()
        for p in (HERE / "runtime-source").rglob("*") if p.is_file()} == set(manifest)
assert packet["candidate6_pins"] == prep["candidate6_pins"] == plan["candidate6_pins"]
assert len(plan["candidate6_pins"]) == 6
for relative, value in plan["candidate6_pins"].items():
    assert manifest[relative] == value
    for prefix in ("candidate", "frozen-candidate6", "runtime-source"):
        assert pin(prefix + "/" + relative)["sha256"] == value
scope = "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src"
assert [(g["architecture"], g["leg"], g["cohort"], g["expected_cases"]) for g in plan["cohorts"]] == [
    ("arm64", "A", "SCOPE", 1), ("arm64", "B", "SCOPE", 1)]
for group in plan["cohorts"]:
    assert group["selectors"] == group["expected_nodeids"] == group["expected_families"] == [scope]
    assert group["hard_timeout_seconds"] == 300
assert plan["images"]["arm64"] == "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"
original47 = plan["original47_expected_nodeids"]
assert len(original47) == len(set(original47)) == 47 and scope in original47
retained = {}
for leg, reuse in plan["retained_complete46_per_leg"].items():
    for name, value in reuse["artifact_pins"].items():
        assert pin(name)["sha256"] == value
    ids = []
    for contribution in reuse["contributions"]:
        prior = read(contribution["receipt_path"])
        proof = read(contribution["proof_path"])
        assert prior["status"] == "GREEN_SELECTED_COHORT_ONLY" and prior["exit"] == 0 and not prior["timed_out"]
        assert prior["private_source981_pins_sha256"] == expected["runtime-source981-pins.json"]
        assert proof["all_selected_passed_no_skips_errors"]
        assert len(proof["collected_unique_nodeids"]) == contribution["cases"]
        assert proof["reports"] == [{"nodeid": n, "when": w, "outcome": "passed", "longrepr": None}
            for n in proof["collected_unique_nodeids"] for w in ("setup", "call", "teardown")]
        ids.extend(proof["collected_unique_nodeids"])
    assert ids == reuse["complete_ids"] and len(ids) == len(set(ids)) == 46
    assert scope not in ids and set(ids) | {scope} == set(original47)
    retained[leg] = {"complete_cases": 46, "contribution_cases": [c["cases"] for c in reuse["contributions"]],
        "artifact_pins_checked": len(reuse["artifact_pins"]), "no_partial_SCOPE_credit": True,
        "only_future_disjoint_SCOPE_may_complete_cross_epoch47": True}
assert set(retained) == {"A", "B"}
preservation = read("scope-stage-prior-RED-preservation-pins-v1.json")
assert len(preservation["old_packets"]) == 3
for name, value in preservation["old_packets"].items():
    assert pin(name)["sha256"] == value
manifest_only = 0
for name, value in preservation["registered_artifact_pins"].items():
    if name.startswith("runtime-source/"):
        assert manifest[name.removeprefix("runtime-source/")] == value
        manifest_only += 1
    else:
        assert pin(name)["sha256"] == value, name

old_inner_text = (HERE / "arm_single_inner_r11_v1.py").read_text(encoding="utf-8")
inner_text = (HERE / "scope_stage_inner_linux_01a16039_v1.py").read_text(encoding="utf-8")
old_host_text = (HERE / "arm_single_host_r11_v1.py").read_text(encoding="utf-8")
host_text = (HERE / "scope_stage_host_linux_01a16039_v1.py").read_text(encoding="utf-8")
old_inner, inner = ast.parse(old_inner_text), ast.parse(inner_text)
old_host, host = ast.parse(old_host_text), ast.parse(host_text)
stage_calls = [node for node in inner.body if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
               and isinstance(node.value.func, ast.Name) and node.value.func.id == "_stage"]
stage_order = [node.value.args[0].value for node in stage_calls]
assert len(stage_calls) == len(set(stage_order)) == 13
assert stage_order == plan["stage_order"] == prep["13_flush_fence_stages"]
stage_function = next(n for n in inner.body if isinstance(n, ast.FunctionDef) and n.name == "_stage")
calls = [n for n in ast.walk(stage_function) if isinstance(n, ast.Call)]
assert sum(isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
           and n.func.value.id == "time" and n.func.attr == "monotonic_ns" for n in calls) == 1
assert sum(isinstance(n.func, ast.Name) and n.func.id == "print"
           and any(k.arg == "flush" and isinstance(k.value, ast.Constant) and k.value.value is True for k in n.keywords)
           for n in calls) == 1
assert plan["stage_schema"]["closed_keys"] == ["stage", "tool_monotonic_ns", "architecture", "leg", "pytest_exit"]
inverse_inner = copy.deepcopy(inner)
inverse_inner.body = [node for node in inverse_inner.body
    if not (isinstance(node, ast.Import) and len(node.names) == 1 and node.names[0].name == "time")
    and not (isinstance(node, ast.FunctionDef) and node.name == "_stage")
    and not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
             and isinstance(node.value.func, ast.Name) and node.value.func.id == "_stage")]
root_assert = dump(ast.parse("assert expected_files(root) == pins").body[0])
snapshot_assert = dump(ast.parse("assert expected_files(snapshot) == pins").body[0])
position = next(i for i, n in enumerate(inverse_inner.body[:-1]) if dump(n) == root_assert
                and dump(inverse_inner.body[i + 1]) == snapshot_assert)
assert dump(inverse_inner.body[position + 1]) == dump(ast.parse("assert expected_files(snapshot) == pins").body[0])
inverse_inner.body[position:position + 2] = ast.parse("assert expected_files(root) == pins and expected_files(snapshot) == pins").body
assert dump(inverse_inner) == dump(old_inner)
loop = lambda tree: next(n for n in tree.body if isinstance(n, ast.For)
    and isinstance(n.target, ast.Name) and n.target.id == "group" and isinstance(n.iter, ast.Name) and n.iter.id == "cohorts")
inverse_loop = copy.deepcopy(loop(host))
index = next(i for i, n in enumerate(inverse_loop.body) if isinstance(n, ast.Assign)
             and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "fences")
assert isinstance(inverse_loop.body[index + 1], ast.Try)
del inverse_loop.body[index:index + 2]
green = next(n for n in ast.walk(inverse_loop) if isinstance(n, ast.Assign) and len(n.targets) == 1
             and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "green" and isinstance(n.value, ast.BoolOp))
assert dump(green.value.values[0]) == dump(ast.parse('len(fences)==len(plan["stage_order"])', mode="eval").body)
assert dump(green.value.values[1]) == dump(ast.parse('fences[1]["pytest_exit"]==0', mode="eval").body)
green.value.values = green.value.values[2:]
receipt = next(n for n in ast.walk(inverse_loop) if isinstance(n, ast.Assign) and len(n.targets) == 1
               and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "receipt")
extra = {"stage_fences", "last_completed_stage", "fences_are_control_tool_only", "latency_cause_proven"}
entries = [(k, v) for k, v in zip(receipt.value.keys, receipt.value.values, strict=True)
           if not (isinstance(k, ast.Constant) and k.value in extra)]
assert len(entries) == len(receipt.value.keys) - 4
receipt.value.keys, receipt.value.values = [p[0] for p in entries], [p[1] for p in entries]
assert dump(inverse_loop) == dump(loop(old_host))
for name in ("write", "git", "check_actual_guard"):
    select = lambda tree: next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    assert dump(select(host)) == dump(select(old_host))
for before, after, filename in ((old_inner_text, inner_text, "scope-stage-inner-vs-arm-single.diff"),
                                (old_host_text, host_text, "scope-stage-host-vs-arm-single.diff")):
    raw = "".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
        fromfile="preserved-arm-single", tofile="scope-stage-diagnostic")).encode()
    assert (HERE / filename).read_bytes() == raw
template = read("scope-stage-release-template-linux-v1.json")
assert template["status"] == "TEMPLATE_NOT_A_RELEASE_NO_EXECUTION"
assert template["actual_guard_path"] == "ROOT_MUST_CREATE_FRESH_AFTER_CHECKPOINT"
assert template["actual_guard_sha256"] == "ROOT_MUST_PIN_FRESH_GUARD"
for key, name in (("host_runner_sha256", "scope_stage_host_linux_01a16039_v1.py"),
                  ("inner_runner_sha256", "scope_stage_inner_linux_01a16039_v1.py"),
                  ("plan_sha256", "scope-stage-plan-linux-v1.json")):
    assert template[key] == pin(name)["sha256"]

report = {
    "status": "CLEAR_SCOPE_STAGE_PREPARATION_METADATA_AND_SOURCE_ONLY_PENDING_ROOT_RUNTIME_RELEASE",
    "author": "worker_failure_review / SAME R11 /01a16039 / independent of source author linux_mail_review",
    "packet": pin("scope-stage-preparation-packet-linux-v1.json"),
    "host": pin("scope_stage_host_linux_01a16039_v1.py"),
    "inner": pin("scope_stage_inner_linux_01a16039_v1.py"),
    "plan": pin("scope-stage-plan-linux-v1.json"),
    "new_evidence20_raw_exact": True,
    "two_exact_ARM_A_B_SCOPE_selectors_only": True,
    "each_expected_case": scope,
    "retained_completed46_each": retained,
    "old_RED_preservation": {
        "old_closed_packets": preservation["old_packets"],
        "registered_pins": len(preservation["registered_artifact_pins"]),
        "runtime_source_entries_bound_to_unchanged_manifest_not_rehashed": manifest_only,
        "other_registered_artifacts_raw_rechecked": len(preservation["registered_artifact_pins"]) - manifest_only,
        "old_RED_states_and_partial_SCOPE_not_relabelled": True,
    },
    "source981_policy6": {
        "manifest": pin("runtime-source981-pins.json"),
        "inventory_names981_equal_manifest": True,
        "candidate6_frozen6_and_private_source6_raw_exact": True,
        "current_full981_content_rehash_performed_by_this_review": False,
        "scope": "Existing fixed private source981 manifest remains the binding; all original runtime pre/post hash operations preserved. No claim about current actual source or a new HEAD/SAME2 freeze.",
    },
    "independent_AST": {
        "whole_inner_inverse_exact": True,
        "inverse_allowed": "Remove time import, stage function and13 stage calls; rejoin only the original root-and-snapshot hash assert preserving short-circuit order.",
        "whole_container_loop_inverse_exact": True,
        "loop_inverse_allowed": "Remove only fences list/parser try,2 fence completeness green conjuncts and4 diagnostic receipt keys.",
        "original_write_git_actual_guard_functions_exact": True,
        "existing_hash_pass_count_and_order_unchanged": True,
        "no_extra_expected_files_sha_or_product_Clock_invocation": True,
    },
    "closed_stage_schema": {
        "stages": stage_order, "count": 13,
        "keys": plan["stage_schema"]["closed_keys"],
        "flush_each": True, "tool_monotonic_call_per_stage": 1,
        "host_rejects_extra_missing_wrong_order_wrong_type_or_decreasing_stamps_for_GREEN": True,
        "only_PYTEST_RETURNED_carries_integer_exit": True,
        "partial_valid_prefix_and_last_completed_stage_retained_on_RED": True,
        "no_raw_paths_account_args_env_Clock_results_or_other_dynamic_text_added": True,
        "meaning": "Control-tool reached-boundary evidence only. It does not prove elapsed CPU, underlying IO, teardown cause or product Clock/5s authority; printing/flush also consumes the unchanged attempt budget.",
    },
    "security_and_lifecycle": [
        "Pinned original ARM6be image, Python3.14.8, UID/GID1000/defaultHOME, networknone/read-only private source+control/root, capsnone/noNewPrivs,512m memory/tmpfs512MiB; original conftest and locked config retained.",
        "Exact SCOPE1 A/B; inner all selected PASS/count/families and host vv/hook/XML bind one expected ID. No new46/47/AMD/old37/baseline execution.",
        "Per-cohort original300 Docker timeout and owned-name kill30/query30, raw retention and first-RED stop unchanged. Cleanup may extend host time by60; no global total300 guarantee.",
        "Sequential MAXONE within this harness; root must ensure no other cache functional harness runs. Fresh actual guard and separate exact root release are mandatory; none read or created here.",
        "Full actual guard code and inherited prelaunch/non-timeout host exception behavior are unchanged. Unexpected host failure may propagate instead of a new receipt; this review does not claim new general infrastructure recovery.",
    ],
    "notes": [
        "Host module docstring still says nine cohorts from its ancestor; checked executable plan and assertions restrict exactly two. This is a nonfunctional stale label, not nine-run authority or a blocker.",
        "Only completed original46 per leg can combine with a fresh successful SCOPE1 into cross-epoch47. Neither original timeout/partial stamps nor future diagnostic stamps donate PASS credit.",
        "Reviewer helper initially stopped on an incorrect top-level AST index assumption; preserved under scope-stage-review-worker-history-v1. Corrected only its selector to the exact adjacent root/snapshot assertion pattern. Candidate/harness bytes unchanged; no product execution occurred.",
    ],
    "findings": [],
    "runtime_executions_imports_collection_or_static_reruns": 0,
    "actual_HF_SAME2_Git_sync_router_or_source_mutations": False,
    "pins": [hashes[name] for name in sorted(hashes)],
}
for name, value in evidence.items():
    assert digest((HERE / name).read_bytes()) == value
OUT.write_bytes((json.dumps(report, indent=2, ensure_ascii=True) + "\n").encode("ascii"))
print(json.dumps({"path": str(OUT), "sha256": digest(OUT.read_bytes()), "source981_full_rehash": False}))
