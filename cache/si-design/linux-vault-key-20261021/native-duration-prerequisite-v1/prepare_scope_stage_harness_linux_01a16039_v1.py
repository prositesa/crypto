"""Prepare two SCOPE-only diagnostic fence runners; no product or runner execution."""

import ast
import copy
import difflib
import hashlib
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sha = lambda raw: hashlib.sha256(raw).hexdigest()
read = lambda path: json.loads(path.read_bytes())
write = lambda path, value: path.write_bytes((json.dumps(value, indent=2) + "\n").encode())
old_host_path, old_inner_path = HERE / "arm_single_host_r11_v1.py", HERE / "arm_single_inner_r11_v1.py"
assert sha(old_host_path.read_bytes()) == "d43f5e62aa30d2f4e0269054a80d9befa13aaff96f1b5629dc2ed3c76c99cc8e"
assert sha(old_inner_path.read_bytes()) == "c92dbe1c48f26aad2967bd73283fe71b7d9b331c04a309a87d37418d76c9d5f1"
old_host, old_inner = old_host_path.read_text(encoding="utf-8"), old_inner_path.read_text(encoding="utf-8")
old_plan = read(HERE / "arm-single-plan-r11-v1.json")
original_manifest_sha = "d24576138f7d85165e9d344aed57ab9717ae1b65d3eb9c60dcb47d0c7243a399"
assert sha((HERE / "runtime-source981-pins.json").read_bytes()) == original_manifest_sha
assert len(read(HERE / "runtime-source981-pins.json")) == 981
source_manifest = read(HERE / "runtime-source981-pins.json")
candidate = old_plan["candidate6_pins"]
assert len(candidate) == 6
for relative, expected in candidate.items():
    assert sha((HERE / "candidate" / relative).read_bytes()) == sha((HERE / "frozen-candidate6" / relative).read_bytes()) == expected
previous_names = ["runtime-red-completed-packet-linux-01a16039.json",
    "arm-split-runtime-completed-author-packet-r11-v1.json", "arm-single-runtime-completed-author-packet-r11-v1.json"]
previous = {name: sha((HERE / name).read_bytes()) for name in previous_names}
registered_old_pins = {}
for name in previous_names:
    packet = read(HERE / name)
    for section in ("evidence", "external_pins", "artifacts", "external_basis", "reused_complete_A_NEW43_artifact_pins"):
        section_pins = packet.get(section, {})
        if section == "evidence" and "path" in section_pins:
            pin_path = HERE / section_pins["path"]
            assert sha(pin_path.read_bytes()) == section_pins["sha256"]
            section_pins = read(pin_path)
        for relative, expected in section_pins.items():
            path = (HERE / relative).resolve()
            assert path.is_relative_to(HERE)
            if relative.startswith("runtime-source/"):
                assert source_manifest[relative.removeprefix("runtime-source/")] == expected
            else:
                assert sha(path.read_bytes()) == expected, relative
            registered_old_pins[relative] = expected
old_preserved = {"old_packets": previous, "registered_artifact_pins": registered_old_pins,
    "no_old_runner_receipt_source_changes": True, "no_new_981_runtime_hash_pass": True}
write(HERE / "scope-stage-prior-RED-preservation-pins-v1.json", old_preserved)
single = read(HERE / previous_names[2])
single_epoch = HERE / single["epoch"]
scope_id = "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src"
retained = {}
for leg in ("A", "B"):
    sources = ([HERE / "arm-split-runtime/epoch-1792653792425973900/arm64-A-NEW43"] if leg == "A" else [single_epoch / "arm64-B-NEW43"])
    sources += [single_epoch / ("arm64-" + leg + "-" + label) for label in ("CLOCK", "HYG", "SUPPRESS")]
    pins, ids, contributions = {}, [], []
    for directory in sources:
        receipt = read(directory / "receipt.json")
        proof = read(directory / "proof.json")
        assert receipt["status"] == "GREEN_SELECTED_COHORT_ONLY" and receipt["exit"] == 0 and receipt["timed_out"] is False
        assert proof["all_selected_passed_no_skips_errors"] and proof["collection_errors"] == proof["deselected"] == []
        assert proof["reports"] == [{"nodeid": node, "when": when, "outcome": "passed", "longrepr": None}
            for node in proof["collected_unique_nodeids"] for when in ("setup", "call", "teardown")]
        assert receipt["private_source981_pins_sha256"] == original_manifest_sha
        ids.extend(proof["collected_unique_nodeids"])
        contributions.append({"receipt_path": (directory / "receipt.json").relative_to(HERE).as_posix(),
            "proof_path": (directory / "proof.json").relative_to(HERE).as_posix(), "cases": len(proof["collected_unique_nodeids"])})
        pins.update({path.relative_to(HERE).as_posix(): sha(path.read_bytes()) for path in directory.rglob("*") if path.is_file()})
    assert len(ids) == len(set(ids)) == 46 and scope_id not in ids
    assert set(ids) | {scope_id} == set(old_plan["original47_expected_nodeids"])
    retained[leg] = {"complete_ids": ids, "artifact_pins": pins, "contributions": contributions,
        "cases": 46, "no_partial_scope45_global2_or_scope1_credit": True}
stages = ["PYTEST_ENTER", "PYTEST_RETURNED", "CONFIG_CHECKS_ENTER", "CONFIG_CHECKS_DONE",
    "WRITABLE_981_HASH_ENTER", "WRITABLE_981_HASH_DONE", "READONLY_981_HASH_ENTER", "READONLY_981_HASH_DONE",
    "XML_READ_ENTER", "XML_READ_DONE", "RESULT_BUILD_ENTER", "RESULT_BUILD_DONE", "RESULT_EMITTED"]
plan = {"status": "PREPARED_SCOPE_STAGE_FENCES_TWO_ARM_COHORTS_METADATA_ONLY_NOT_EXECUTED",
    "private_source": "runtime-source", "private_source_inventory": 981,
    "private_source981_pins_sha256": original_manifest_sha, "candidate6_pins": candidate,
    "images": old_plan["images"], "environment": old_plan["environment"],
    "old37_unselected_families": old_plan["old37_unselected_families"],
    "original47_expected_nodeids": old_plan["original47_expected_nodeids"],
    "cohorts": [{"architecture": "arm64", "leg": leg, "cohort": "SCOPE", "selectors": [scope_id],
        "expected_cases": 1, "expected_nodeids": [scope_id], "expected_families": [scope_id],
        "hard_timeout_seconds": 300} for leg in ("A", "B")],
    "retained_complete46_per_leg": retained, "stage_order": stages,
    "stage_schema": {"prefix": "DURATION_SCOPE_STAGE_FENCE ", "closed_keys": ["stage", "tool_monotonic_ns", "architecture", "leg", "pytest_exit"],
        "meaning": "Control-tool flush stamps only; no product Clock/probe/threshold or UTC. Last fence proves only reached boundary, never latency/CPU/teardown cause."},
    "hash_pass_contract": "No new runtime hashes. Original prechecks unchanged. Existing posttest writable981 then readonly981 hash assertions separated only for flush fences, retaining short-circuit order and existing readonly filename inventory. XML/hash/result operations unchanged.",
    "guards": "Fresh actual guard only in later root release after checkpoint; no HEAD/SAME2 snapshot frozen here.",
    "stop": "First RED/source drift/infrastructure/metadata/owned-absence failure stops remaining; hard300 and kill30/query30 unchanged. Preserve all stages/partial raw; no retry.",
    "limits": "Only2 SCOPE A/B; no NEW43/old47/AMD/old37/kernel/reader/frame repeat. Historical46each retained, no partial donation. No source/policy/config/images/product5s change or actual CLK/fullowner acceptance."}
write(HERE / "scope-stage-plan-linux-v1.json", plan)
changes = []

def replace(text, old, new, label, count=1):
    found = text.count(old)
    assert found == count, (label, found)
    changes.append({"label": label, "occurrences": found, "old_sha256": sha(old.encode()), "new_sha256": sha(new.encode())})
    return text.replace(old, new)

inner = replace(old_inner, "import sys\n", "import sys\nimport time\n", "inner control-tool time import")
fence_function = '''\n\ndef _stage(name, pytest_exit=None):
    assert name in ("PYTEST_ENTER", "PYTEST_RETURNED", "CONFIG_CHECKS_ENTER", "CONFIG_CHECKS_DONE",
        "WRITABLE_981_HASH_ENTER", "WRITABLE_981_HASH_DONE", "READONLY_981_HASH_ENTER", "READONLY_981_HASH_DONE",
        "XML_READ_ENTER", "XML_READ_DONE", "RESULT_BUILD_ENTER", "RESULT_BUILD_DONE", "RESULT_EMITTED")
    print("DURATION_SCOPE_STAGE_FENCE " + json.dumps({"stage": name,
        "tool_monotonic_ns": time.monotonic_ns(), "architecture": architecture,
        "leg": leg, "pytest_exit": pytest_exit}, sort_keys=True), flush=True)
'''
inner = replace(inner, "\n\nproof = Proof()", fence_function + "\n\nproof = Proof()", "inner stage helper")
inner = replace(inner, "exit_code = int(pytest.main(requested, plugins=[proof]))", '_stage("PYTEST_ENTER")\nexit_code = int(pytest.main(requested, plugins=[proof]))\n_stage("PYTEST_RETURNED", exit_code)\n_stage("CONFIG_CHECKS_ENTER")', "inner pytest/config enter fences")
inner = replace(inner, 'assert expected_files(root) == pins and expected_files(snapshot) == pins', '_stage("CONFIG_CHECKS_DONE")\n_stage("WRITABLE_981_HASH_ENTER")\nassert expected_files(root) == pins\n_stage("WRITABLE_981_HASH_DONE")\n_stage("READONLY_981_HASH_ENTER")\nassert expected_files(snapshot) == pins', "inner existing two hash passes only")
inner = replace(inner, 'assert {p.relative_to(snapshot).as_posix() for p in snapshot.rglob("*") if p.is_file()} == set(pins)\ncalls =', 'assert {p.relative_to(snapshot).as_posix() for p in snapshot.rglob("*") if p.is_file()} == set(pins)\n_stage("READONLY_981_HASH_DONE")\ncalls =', "inner readonly hash/inventory done")
inner = replace(inner, 'report = Path("/tmp/report.xml").read_bytes()', '_stage("XML_READ_ENTER")\nreport = Path("/tmp/report.xml").read_bytes()\n_stage("XML_READ_DONE")\n_stage("RESULT_BUILD_ENTER")', "inner XML/result fences")
inner = replace(inner, 'print("DURATION_ARM_COHORT_RESULT " + json.dumps(result, sort_keys=True))', '_stage("RESULT_BUILD_DONE")\nprint("DURATION_ARM_COHORT_RESULT " + json.dumps(result, sort_keys=True))\n_stage("RESULT_EMITTED")', "inner result emit fences")
inner_path = HERE / "scope_stage_inner_linux_01a16039_v1.py"
if inner_path.exists():
    assert inner_path.read_bytes() == inner.encode()
else:
    inner_path.write_bytes(inner.encode())

# Exact inverse: remove only time import/helper/fence expressions and recombine
# the two original hash comparisons into their original short-circuit assertion.
inverse = ast.parse(inner)
inverse.body = [node for node in inverse.body if not (isinstance(node, ast.Import) and len(node.names) == 1 and node.names[0].name == "time")
    and not (isinstance(node, ast.FunctionDef) and node.name == "_stage")
    and not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "_stage")]
root_comparison = ast.parse("expected_files(root) == pins", mode="eval").body
snapshot_comparison = ast.parse("expected_files(snapshot) == pins", mode="eval").body
for index, node in enumerate(inverse.body[:-1]):
    following = inverse.body[index + 1]
    if (isinstance(node, ast.Assert) and isinstance(following, ast.Assert)
            and ast.dump(node.test, include_attributes=False) == ast.dump(root_comparison, include_attributes=False)
            and ast.dump(following.test, include_attributes=False) == ast.dump(snapshot_comparison, include_attributes=False)):
        following = inverse.body[index + 1]
        assert isinstance(following, ast.Assert) and "snapshot" in ast.dump(following.test)
        inverse.body[index:index + 2] = [ast.Assert(test=ast.BoolOp(op=ast.And(), values=[node.test, following.test]), msg=None)]
        break
else:
    raise AssertionError("original paired posttest hash assertion not found")
assert ast.dump(inverse, include_attributes=False) == ast.dump(ast.parse(old_inner), include_attributes=False)
hash_calls = lambda tree: [ast.dump(node, include_attributes=False) for node in ast.walk(tree)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"expected_files", "sha"}]
assert Counter(hash_calls(ast.parse(inner))) == Counter(hash_calls(ast.parse(old_inner)))
assert len([node for node in ast.walk(ast.parse(inner)) if isinstance(node, ast.Call)
    and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "pytest" and node.func.attr == "main"]) == 1

host = old_host
for old, new in {"ROOT_RELEASE_DURATION_ARM_SINGLE_GLOBALS_NINE_COHORTS": "ROOT_RELEASE_DURATION_ARM_SCOPE_STAGE_FENCES_TWO_COHORTS",
    "arm_single_host_r11_v1.py": "scope_stage_host_linux_01a16039_v1.py",
    "arm_single_inner_r11_v1.py": "scope_stage_inner_linux_01a16039_v1.py",
    "arm-single-plan-r11-v1.json": "scope-stage-plan-linux-v1.json",
    "arm-single-runtime": "scope-stage-runtime"}.items():
    count = host.count(old)
    assert count > 0
    host = replace(host, old, new, "host rename " + old, count)
start = host.index('# Root must close and pin the previous RED')
end = host.index('plan=read(HERE/"scope-stage-plan-linux-v1.json")', start)
host = host[:start] + '''# The latest terminal RED must be dual-closed before a new diagnostic release.
for label in ("prior_single_root_review", "prior_single_independent_execution_review"):
 path=Path(release[label+"_path"]).resolve()
 assert path.is_relative_to(HERE) and sha(path)==release[label+"_sha256"]
assert release["prior_single_author_packet_sha256"]==sha(HERE/"arm-single-runtime-completed-author-packet-r11-v1.json")=="04cca835caee230da830f97dcc318c30a8dcef8c6e324c442c681fe9b88f70cc"
''' + host[end:]
start = host.index('def check_reused_A43():')
end = host.index('outbase=HERE/', start)
host = host[:start] + '''def check_reused46():
 retained={}
 for leg,reuse in plan["retained_complete46_per_leg"].items():
  assert all(sha(HERE/p)==h for p,h in reuse["artifact_pins"].items())
  ids=[]
  for contribution in reuse["contributions"]:
   prior=read(HERE/contribution["receipt_path"])
   proof=read(HERE/contribution["proof_path"])
   assert prior["status"]=="GREEN_SELECTED_COHORT_ONLY" and prior["exit"]==0 and not prior["timed_out"]
   assert proof["all_selected_passed_no_skips_errors"] and prior["private_source981_pins_sha256"]==sha(HERE/"runtime-source981-pins.json")
   assert proof["reports"]==[{"nodeid":n,"when":w,"outcome":"passed","longrepr":None} for n in proof["collected_unique_nodeids"] for w in ("setup","call","teardown")]
   ids.extend(proof["collected_unique_nodeids"])
  assert ids==reuse["complete_ids"] and len(ids)==len(set(ids))==46
  retained[leg]=ids
 return retained
check_reused46()
cohorts=plan["cohorts"]
assert [(g["leg"],g["cohort"],g["expected_cases"]) for g in cohorts]==[("A","SCOPE",1),("B","SCOPE",1)]
assert all(g["architecture"]=="arm64" and g["hard_timeout_seconds"]==300 for g in cohorts)
''' + host[end:]
host = replace(host, '"NINE_FRESH_ARM_COHORTS_ONE_REUSED_COMPLETE_A43_SEQUENTIAL_MAXONE_NO_AMD_RERUN_NO_PARTIAL_CREDIT"', '"TWO_SCOPE_ONLY_STAGE_FENCE_COHORTS_RETAIN_46EACH_SEQUENTIAL_MAXONE_NO_BASELINE_REPEAT"', "host descriptive start status")
parse_stages = ''' fences=[]
 try:
  for line in stdout.splitlines():
   if not line.startswith(b"DURATION_SCOPE_STAGE_FENCE "):continue
   item=json.loads(line.split(b" ",1)[1])
   assert type(item) is dict and set(item)=={"stage","tool_monotonic_ns","architecture","leg","pytest_exit"}
   assert type(item["stage"]) is str and item["stage"]==plan["stage_order"][len(fences)]
   assert type(item["tool_monotonic_ns"]) is int and item["tool_monotonic_ns"]>=0
   assert not fences or item["tool_monotonic_ns"]>=fences[-1]["tool_monotonic_ns"]
   assert item["architecture"]=="arm64" and item["leg"]==leg
   assert item["pytest_exit"] is None if item["stage"]!="PYTEST_RETURNED" else type(item["pytest_exit"]) is int
   fences.append(item)
 except Exception as stage_error:
  metadata_errors.append("stage-"+type(stage_error).__name__)
'''
host = replace(host, ' source_exact=False\n actual_exact=False', parse_stages + ' source_exact=False\n actual_exact=False', "host parse bounded closed fences")
host = replace(host, 'green=(code==0 and not timed_out', 'green=(len(fences)==len(plan["stage_order"]) and fences[1]["pytest_exit"]==0 and code==0 and not timed_out', "host full fences required for green")
host = replace(host, '"actual_source_or_memory_modified":False}', '"actual_source_or_memory_modified":False,"stage_fences":fences,"last_completed_stage":fences[-1]["stage"] if fences else None,"fences_are_control_tool_only":True,"latency_cause_proven":False}', "host preserve partial diagnostic stages")
start = host.index('complete=len(rows)==9')
end = host.index('final_source_guard=True', start)
host = host[:start] + '''complete=len(rows)==2 and all(r["status"]=="GREEN_SELECTED_COHORT_ONLY" for r in rows)
unions={}
if complete:
 retained=check_reused46()
 for leg in ("A","B"):
  fresh=read(outbase/("arm64-"+leg+"-SCOPE")/"proof.json")["collected_unique_nodeids"]
  assert len(fresh)==1 and not set(fresh)&set(retained[leg])
  assert set(fresh)|set(retained[leg])==set(plan["original47_expected_nodeids"])
  unions[leg]={"old_completed_cases_retained":46,"fresh_SCOPE":1,"cross_epoch_disjoint_union":47,"single47_run":False}
''' + host[end:]
host = replace(host, 'check_reused_A43()', 'check_reused46()', "host final retained check")
host = replace(host, '"ALL_NINE_FRESH_ARM_COHORTS_GREEN_WITH_REUSED_COMPLETE_A43_DISJOINT_UNION47_PER_LEG"', '"BOTH_SCOPE_STAGE_COHORTS_GREEN_RETAINED46_PLUS1_CROSS_EPOCH47_PER_LEG"', "host clear terminal stage scope label")
host_path = HERE / "scope_stage_host_linux_01a16039_v1.py"
assert not host_path.exists()
host_path.write_bytes(host.encode())
ast.parse(host, filename=host_path.name)

diffs = {}
for name, before, after in (("scope-stage-host-vs-arm-single.diff", old_host, host),
    ("scope-stage-inner-vs-arm-single.diff", old_inner, inner),
    ("scope-stage-plan-vs-arm-single.diff", (HERE / "arm-single-plan-r11-v1.json").read_text(encoding="utf-8"), (HERE / "scope-stage-plan-linux-v1.json").read_text(encoding="utf-8"))):
    raw = "".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True), fromfile="preserved-arm-single", tofile="scope-stage-diagnostic")).encode()
    (HERE / name).write_bytes(raw)
    diffs[name] = sha(raw)
old_host_tree, host_tree = ast.parse(old_host), ast.parse(host)
for name in ("write", "git", "check_actual_guard"):
    old = next(node for node in old_host_tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    new = next(node for node in host_tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
    assert ast.dump(old, include_attributes=False) == ast.dump(new, include_attributes=False)
proof = {"status": "SOURCE_ONLY_SCOPE_FENCE_INNER_WHOLE_AST_INVERSE_EXACT",
    "inner_inverse": "Remove only control-tool time import, _stage function and thirteen _stage expression calls; recombine the separated original posttest two-hash assertion with original short-circuit and. Entire original inner AST exact thereafter.",
    "whole_original_inner_AST_exact_after_inverse": True,
    "existing_expected_files_and_sha_call_AST_multiset_exact_original_order_from_inverse": True,
    "no_added_runtime_hash_pass": True, "original_pytest_main_call_AST_unchanged": True,
    "host_write_git_actual_guard_functions_AST_exact": True,
    "no_product_source_policy_config_images_5s_changes": True,
    "fixed_budgets": {"cohort": 300, "owned_kill": 30, "owned_query": 30},
    "host_only_change_scope": "Two SCOPE cohorts + retained46 artifact checks + closed stage-prefix parser/receipt facts; lifecycle/resource/timeout code preserved.",
    "diffs": diffs, "exact_transform_fragments": changes,
    "tool_clock_limit": "Monotonic control-tool stamps label existing boundaries; no product Clock call, injected UTC or new timing policy. Latency/failure cause remains unproven unless later evidence establishes it.",
    "source_manifest_sha256_unchanged": original_manifest_sha,
    "preparation_did_not_hash_product981_again_or_import_collect_execute": True}
write(HERE / "scope-stage-harness-inverse-proof-linux-v1.json", proof)
release = read(HERE / "arm-single-root-release-v1.json")
template = {key: value for key, value in release.items() if key in {
    "runtime_source981_pins_sha256", "source_static_packet_sha256", "root_source_static_review_sha256",
    "independent_source_static_review_sha256", "independent_RED_peer_sha256", "independent_RED_manifest_sha256"}}
template.update({"status": "TEMPLATE_NOT_A_RELEASE_NO_EXECUTION", "host_runner_sha256": sha(host_path.read_bytes()),
    "inner_runner_sha256": sha(inner_path.read_bytes()), "plan_sha256": sha((HERE / "scope-stage-plan-linux-v1.json").read_bytes()),
    "actual_guard_path": "ROOT_MUST_CREATE_FRESH_AFTER_CHECKPOINT", "actual_guard_sha256": "ROOT_MUST_PIN_FRESH_GUARD",
    "prior_single_root_review_path": str(HERE / "arm-single-runtime-RED-completed-root-v1.json"),
    "prior_single_root_review_sha256": sha((HERE / "arm-single-runtime-RED-completed-root-v1.json").read_bytes()),
    "prior_single_independent_execution_review_path": str(HERE / "arm-single-runtime-completed-independent-peer-linux-01a16039-v1.json"),
    "prior_single_independent_execution_review_sha256": sha((HERE / "arm-single-runtime-completed-independent-peer-linux-01a16039-v1.json").read_bytes()),
    "prior_single_author_packet_sha256": previous["arm-single-runtime-completed-author-packet-r11-v1.json"]})
write(HERE / "scope-stage-release-template-linux-v1.json", template)
prep = {"status": "SCOPE_STAGE_TWO_ARM_COHORTS_PREPARATION_ONLY_NO_EXECUTION",
    "host": host_path.name, "host_sha256": sha(host_path.read_bytes()), "inner": inner_path.name,
    "inner_sha256": sha(inner_path.read_bytes()), "plan": "scope-stage-plan-linux-v1.json",
    "plan_sha256": sha((HERE / "scope-stage-plan-linux-v1.json").read_bytes()),
    "inverse_proof_sha256": sha((HERE / "scope-stage-harness-inverse-proof-linux-v1.json").read_bytes()),
    "source981_manifest_sha256": original_manifest_sha, "candidate6_pins": candidate,
    "only_future_selectors": {"A": [scope_id], "B": [scope_id]},
    "retained_complete_per_leg": {"A": 46, "B": 46}, "old3RED_packets_preserved": previous,
    "prior_preservation_pins_sha256": sha((HERE / "scope-stage-prior-RED-preservation-pins-v1.json").read_bytes()),
    "13_flush_fence_stages": stages, "no_extra_runtime_source_hash_passes": True,
    "actual_guard_HEAD_SAME2_not_read_or_frozen_here": True,
    "harness_diff_pins": diffs, "production_clock_or_probe_or_timeout_raise": False,
    "full_source_config_images_product5s_hard300_unchanged": True,
    "no47_or_AMD_or_old37_reader_kernel_frame_baseline_repeat": True,
    "cause": "UNPROVEN; later stamps identify last observed reached boundary only",
    "release_needed": "Root review + separate exact release/fresh actual guard required before guarded host --execute.",
    "helper_sha256": sha(Path(__file__).read_bytes()), "imports_collection_runtime": 0}
write(HERE / "scope-stage-harness-preparation-linux-v1.json", prep)
for relative, expected in registered_old_pins.items():
    if relative.startswith("runtime-source/"):
        assert source_manifest[relative.removeprefix("runtime-source/")] == expected
    else:
        assert sha((HERE / relative).read_bytes()) == expected, relative
assert sha(old_host_path.read_bytes()) == "d43f5e62aa30d2f4e0269054a80d9befa13aaff96f1b5629dc2ed3c76c99cc8e"
assert sha(old_inner_path.read_bytes()) == "c92dbe1c48f26aad2967bd73283fe71b7d9b331c04a309a87d37418d76c9d5f1"
print(json.dumps({"preparation_sha256": sha((HERE / "scope-stage-harness-preparation-linux-v1.json").read_bytes()),
    "host_sha256": prep["host_sha256"], "inner_sha256": prep["inner_sha256"], "plan_sha256": prep["plan_sha256"],
    "inverse_proof_sha256": prep["inverse_proof_sha256"], "old_registered_pins_preserved": len(registered_old_pins), "runtime": 0}))
