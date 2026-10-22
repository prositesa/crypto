"""Independent source/metadata review only; no runner or project code execution."""

import ast
import copy
import difflib
import hashlib
import json
from collections import Counter
from pathlib import Path


HERE = Path(__file__).resolve().parent
OUT = HERE / "runtime-continuation-harness-independent-metadata-review-worker-v1.json"
assert not OUT.exists()
read = lambda name: json.loads((HERE / name).read_bytes())
sha = lambda raw: hashlib.sha256(raw).hexdigest()
dump = lambda node: ast.dump(node, include_attributes=False)


def pin(name: str) -> dict[str, object]:
    raw = (HERE / name).read_bytes()
    return {"path": name, "sha256": sha(raw), "bytes": len(raw)}


expected = {
    "runtime-continuation-harness-preparation-v2.json": "b14aa80768908fa082b0842aa919ef228a904b4689c6fed98f8d031e4cdb5e5d",
    "run_b8_owner_continuation_host_linux_01a16039_v2.py": "0b9a5a27de400b644f25e5614bf1391d236981032abed6bb7e834d334a052b2b",
    "run_b8_owner_continuation_inner_linux_01a16039_v2.py": "bbe198a8321c9b7209ccdb121438eec0570b9182bcfa4391e6f9ced86c43abf5",
    "runtime-plan-v2.json": "96e824ca6f9add88711ad2ff5a31a2106375cc69f7212f38681ae9ec2dfe7420",
    "runtime-input-pins-v2.json": "abeebcf67b4520e6030cdb57fa530f5f0b847938a346130a855b8e9bccadb377",
    "continuation-harness-evidence-pins-v2.json": "ca8fda4559198ef06a17f1e05e0e3c72195f37dfab02766936489d59188fabfc",
    "test-expectation-repair-source-static-packet-linux-01a16039-v1.json": "509aeb96fa2c671665939fe5b1a5213b3f52b67e6a6168f2f1dced0da22ccf8f",
}
# The author provided the evidence digest prefix; recompute its full raw value.
expected.pop("continuation-harness-evidence-pins-v2.json")
for name, digest in expected.items():
    assert pin(name)["sha256"] == digest, name
prep = read("runtime-continuation-harness-preparation-v2.json")
evidence = read("continuation-harness-evidence-pins-v2.json")
assert len(evidence) == 51
for name, digest in evidence.items():
    assert pin(name)["sha256"] == digest, name
plan = read("runtime-plan-v2.json")
runtime_pins = read("runtime-input-pins-v2.json")
v2pins = read("source-pins-final-v2.json")
v1pins = read("source-pins-final-v1.json")
assert len(runtime_pins) == 30 and len(v1pins) == len(v2pins) == 29
assert runtime_pins == {**v2pins, "tests/conftest.py": plan["original_full_conftest_sha256"]}
assert plan["original_config_sha256"] == runtime_pins["pyproject.toml"]
for prefix, pins in (("runtime-source-v2", runtime_pins), ("source-v2", v2pins),
                     ("frozen-source-v2", v2pins), ("source", v1pins), ("frozen-source-v1", v1pins)):
    actual = {path.relative_to(HERE / prefix).as_posix(): sha(path.read_bytes())
              for path in sorted((HERE / prefix).rglob("*")) if path.is_file()}
    assert actual == pins, prefix
assert [name for name in v1pins if v1pins[name] != v2pins[name]] == ["tests/unit/brain/test_prompt_binding.py"]

reuse = plan["reused_AMD_A63"]
for name, digest in reuse["artifact_pins"].items():
    assert pin(name)["sha256"] == digest
for label in ("old_source29_pins", "source_projection_proof", "closed_RED_packet", "closed_RED_root", "closed_RED_execution_peer"):
    assert pin(reuse[label + "_path"])["sha256"] == reuse[label + "_sha256"]
old = read(reuse["proof_path"])
old_ids = old["collected_unique_nodeids"]
old_passed = [r["nodeid"] for r in old["phase_reports"] if r["when"] == "call" and r["outcome"] == "passed"]
old_failed = [r["nodeid"] for r in old["phase_reports"] if r["when"] == "call" and r["outcome"] == "failed"]
assert len(old_ids) == len(set(old_ids)) == 65 and old["pytest_exit"] == 1
assert len(old_passed) == 63 and len(old_failed) == 2
assert old_passed == reuse["ids"] == prep["reuse_old63_only_after_projection"]
assert all(r["outcome"] == "passed" for r in old["phase_reports"] if r["when"] != "call")
new_id = "tests/unit/brain/test_prompt_binding.py::test_wire_valid_wrong_pack_pair_reaches_context_refusal_before_rendering"
fresh3 = [*old_failed, new_id]
assert fresh3 == prep["fresh_AMD_A_only3"]
assert not set(fresh3) & set(old_passed)
first_output = next(i for i, node in enumerate(old_ids) if node.startswith("tests/unit/brain/test_output_check_owner.py::"))
assert first_output == 21
full66 = old_ids[:first_output] + [new_id] + old_ids[first_output:]
assert len(full66) == len(set(full66)) == 66
assert full66 == plan["full66_expected_nodeids_prospective"]
assert set(full66) == set(old_passed) | set(fresh3)
legs = plan["legs"]
assert [(r["architecture"], r["leg"]) for r in legs] == [("amd64", "A"), ("amd64", "B"), ("arm64", "A"), ("arm64", "B")]
leg_review = []
for index, group in enumerate(legs):
    ids = fresh3 if index == 0 else full66
    assert group["expected_nodeids"] == ids
    assert group["expected_cases"] == len(ids)
    assert group["hard_timeout_seconds"] == 300
    assert group["cohort"] == ("REPAIRED3" if index == 0 else "FULL66")
    assert dict(Counter(node.split("[", 1)[0] for node in ids)) == group["expected_family_case_counts_from_AST_and_prior_actual_IDs"]
    assert dict(Counter(node.split("::", 1)[0] for node in ids)) == group["expected_module_case_counts_from_AST_and_prior_actual_IDs"]
    assert group["selectors"] == (fresh3 if index == 0 else ["tests/unit/brain/test_prompt_binding.py", "tests/unit/brain/test_output_check_owner.py"])
    leg_review.append({"architecture": group["architecture"], "leg": group["leg"], "cohort": group["cohort"],
        "expected_cases": len(ids), "ordered_IDs_sha256": sha(json.dumps(ids).encode()),
        "families": len(group["expected_family_case_counts_from_AST_and_prior_actual_IDs"]),
        "modules": group["expected_module_case_counts_from_AST_and_prior_actual_IDs"]})

# Independently invert the one old test-body change, then remove only its new import/function.
test_name = "tests/unit/brain/test_prompt_binding.py"
old_test = ast.parse((HERE / "source" / test_name).read_bytes())
new_test = ast.parse((HERE / "source-v2" / test_name).read_bytes())
inverse = copy.deepcopy(new_test)
inverse.body = [n for n in inverse.body if not (
    isinstance(n, ast.ImportFrom) and n.module == "trader_domain.brain_ids"
    and len(n.names) == 1 and n.names[0].name == "pack_ref_of") and not (
    isinstance(n, ast.FunctionDef) and n.name == new_id.split("::")[1])]
family = "test_bad_template_context_is_not_silently_repaired_by_rendering"
old_fn = next(n for n in old_test.body if isinstance(n, ast.FunctionDef) and n.name == family)
new_fn = next(n for n in inverse.body if isinstance(n, ast.FunctionDef) and n.name == family)
find_call = lambda fn: next(n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "refused")
old_arg, new_arg = find_call(old_fn).args[1], find_call(new_fn).args[1]
assert isinstance(old_arg, ast.IfExp) and isinstance(new_arg, ast.Constant) and new_arg.value == "INPUT"
assert isinstance(old_arg.body, ast.Constant) and old_arg.body.value == new_arg.value
assert dump(old_arg.test) == dump(ast.parse("field == 'purpose'", mode="eval").body)
find_call(new_fn).args[1] = copy.deepcopy(old_arg)
assert dump(inverse) == dump(old_test)
projection = read(reuse["source_projection_proof_path"])
assert projection["original63_passed_IDs_source_projection"] == old_passed
assert projection["old_passed_purpose_case_effective_INPUT_exact"] is True

host_old_name = "run_b8_owner_host_linux_01a16039_v1.py"
host_new_name = "run_b8_owner_continuation_host_linux_01a16039_v2.py"
inner_old_name = "run_b8_owner_inner_linux_01a16039_v1.py"
inner_new_name = "run_b8_owner_continuation_inner_linux_01a16039_v2.py"
host_old = (HERE / host_old_name).read_text(encoding="utf-8")
host_new = (HERE / host_new_name).read_text(encoding="utf-8")
inner_old = (HERE / inner_old_name).read_text(encoding="utf-8")
inner_new = (HERE / inner_new_name).read_text(encoding="utf-8")
for before, after, name in ((host_old, host_new, "host-v1-to-continuation-v2.diff"),
                            (inner_old, inner_new, "inner-v1-to-continuation-v2.diff")):
    computed = "".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="original", tofile="continuation")).encode()
    assert (HERE / name).read_bytes() == computed
old_funcs = {n.name: n for n in ast.parse(host_old).body if isinstance(n, ast.FunctionDef)}
new_funcs = {n.name: n for n in ast.parse(host_new).body if isinstance(n, ast.FunctionDef)}
assert set(new_funcs) == set(old_funcs) | {"check_reused63"}
for name in old_funcs:
    assert dump(old_funcs[name]) == dump(new_funcs[name])
old_reports = next(n for n in ast.parse(inner_old).body if isinstance(n, ast.ClassDef) and n.name == "Reports")
new_reports = next(n for n in ast.parse(inner_new).body if isinstance(n, ast.ClassDef) and n.name == "Reports")
assert dump(old_reports) == dump(new_reports)
template = read("runtime-release-field-template-v2.json")
assert template["status"] == "TEMPLATE_NOT_A_RELEASE_NO_EXECUTION"
assert template["actual_guard_path"] == "ROOT_MUST_CREATE_FRESH_AFTER_NEXT_CHECKPOINT"
assert template["actual_guard_sha256"] == "ROOT_MUST_PIN_FRESH_GUARD"
for field in ("host_sha256", "inner_sha256", "plan_sha256", "runtime_input_pins_sha256", "source_static_packet_sha256"):
    assert template[field] == prep[field]
assert plan["images"] == {"amd64": "sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba",
    "arm64": "sha256:6be338f89ab4a3dff7328ad516db6cceb970f0dbf5c1e407f4ddb125bf79445e"}

all_names = set(expected) | set(evidence) | set(reuse["artifact_pins"])
all_names.update(reuse[k] for k in reuse if k.endswith("_path"))
all_names.update((host_old_name, host_new_name, inner_old_name, inner_new_name,
    "source-pins-final-v1.json", "source-pins-final-v2.json", "runtime-release-field-template-v2.json",
    "continuation-harness-evidence-pins-v2.json", "continuation-harness-diff-proof-v2.json"))
report = {
    "status": "CLEAR_PREPARED_CONTINUATION_HARNESS_METADATA_ONLY_PENDING_FRESH_ROOT_RELEASE_NOT_RUNTIME",
    "author": "worker_failure_review / SAME R11 /01a16039",
    "preparation": pin("runtime-continuation-harness-preparation-v2.json"),
    "harness_full_read": [pin(host_new_name), pin(inner_new_name)],
    "plan": pin("runtime-plan-v2.json"),
    "evidence_manifest": pin("continuation-harness-evidence-pins-v2.json"),
    "raw_evidence51_checked": True,
    "v2_source29_frozen_and_runtime30_exact": True,
    "v1_source29_and_frozen_unchanged": True,
    "old_RED_artifact9_and_packet_root_peer_raw_exact": True,
    "independent_source_inverse_projection": {
        "whole_original_test_AST_after_only_new_import_new_function_removal_and_expected_code_inverse_exact": True,
        "old_purpose_case_effective_INPUT_unchanged": True,
        "other28_original_input_files_raw_exact": True,
        "old63_actual_passed_IDs_exact": True,
        "old_original_leg_remains_RED65_with_63PASS_2FAIL": True,
    },
    "per_leg_checked": leg_review,
    "AMD_A_union": {
        "reused_completed_passed63": 63, "fresh_expected3": 3,
        "disjoint": True, "union_expected66": True, "single66_execution": False,
        "old_passed_order_and_original_failed2_plus_added1_match": True,
    },
    "ordered66_basis": "Original completed65 actual collection order plus one new prompt test before first output-module case; full66 counts prompt22/output44 and27 families. This is metadata, not new collection.",
    "unchanged_harness_AST": {"host_original_helpers": sorted(old_funcs), "inner_Reports_class": True},
    "checked_acceptance_mechanics": [
        "Host and inner both require per-leg exact ordered IDs, unique counts, family/module counters, no deselected/collection errors, and exact setup/call/teardown PASS sequence.",
        "Host independently binds verbose PASS IDs, hook IDs and unmodified XML IDs; parses exactly one result line and raw XML SHA. No generated result is credited before execution.",
        "Original full pyproject and conftest are private raw inputs; --rootdir and --confcutdir both /tmp/source; no stub, fake Clock, rule waiver or original52/139/87 rerun.",
        "Locked images, UID/GID1000, defaultHOME, A/B UTF8/locales and Hypothesis gate500 are retained. Networknone, readonly/private30 mounts, no capabilities/new privileges,512MiB tmpfs and512m memory.",
        "Sequential fresh names; subprocess timeout300, owned-name kill<=30 and exact owned-name absence query<=30. RED/timeout/metadata/source/absence failure breaks remaining legs; no retry.",
        "Raw stdout/stderr and XML preserved. Kill/query uncertainty yields RED and no cache-slot-free claim unless all attempted owned names confirmed absent. MAXONE across other harnesses remains root scheduling responsibility.",
        "Actual guard is deferred; fresh root release must pin clean HEAD/source/SAME2 after its checkpoint. This review reads no live HEAD, guard or actual state and supplies no freeze assumption.",
    ],
    "findings": [],
    "limits": [
        "Metadata/source review only, not execution release, runtime PASS, causal result, current actual freeze, adoption or phase acceptance.",
        "CFE-S01 package/boundary condition remains NONCLEAR. Private fake owner ports do not prove actual provider delivery, durable journal, clock/source authority or B7/B8 activation.",
        "No product imports, pytest collection, scanner/static rerun, Docker/runtime, source fix, actual/HANDOFF/SAME2/Git/sync/router action.",
        "Host timeout is300 for the attempt; bounded kill/query can extend host cleanup by up to60. No claim that overall receipt completes within300 seconds.",
    ],
    "pins": [pin(name) for name in sorted(all_names)],
}
# Recheck all metadata after review; this file is the only result mutation.
for name, digest in evidence.items():
    assert pin(name)["sha256"] == digest
OUT.write_bytes((json.dumps(report, indent=2, ensure_ascii=True) + "\n").encode("ascii"))
print(json.dumps({"path": str(OUT), "sha256": sha(OUT.read_bytes()), "pins": len(all_names)}))
