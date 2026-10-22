"""Prepare nine fresh ARM cohorts and one explicitly reused complete A43. No execution."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

H = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())


def save(path, value):
    assert not path.exists()
    path.write_bytes((json.dumps(value, indent=2) + "\n").encode())


old_host = H / "arm_split_host_r11_v3.py"
old_inner = H / "arm_split_inner_r11_v1.py"
assert sha(old_host) == "f248104b757ea62a43f91068f9e5686d86ed69b6836e7da7e077509217cb4630"
assert sha(old_inner) == "db4c9c4a2f324a1fb7fabd945f19cc45420f068acd7c6da953b8667ba05d108c"
author_path = H / "arm-split-runtime-completed-author-packet-r11-v1.json"
assert sha(author_path) == "74a0b7ebc885d7e928b2b15c45fbee3b0930813566fed12b276ea2c1d12f8217"
assert sha(H / "arm-split-runtime-RED-diagnosis-author-r11-v1.json") == "fc51f90103748dadaa2e6f5de87b520b346a0acd68159f0041bd70f78de8cd71"
author = read(author_path)
old_plan = read(H / "arm-split-plan-r11-v3.json")
reused_prefix = "arm-split-runtime/epoch-1792653792425973900/arm64-A-NEW43/"
reused_artifacts = {p: value for p, value in author["artifacts"].items() if p.startswith(reused_prefix)}
assert len(reused_artifacts) >= 8 and all(sha(H / p) == value for p, value in reused_artifacts.items())
reused_receipt = read(H / reused_prefix / "receipt.json")
assert reused_receipt["status"] == "GREEN_SELECTED_COHORT_ONLY"
reused_ids = reused_receipt["proof"]["collected_unique_nodeids"]
assert len(reused_ids) == len(set(reused_ids)) == 43
assert len(reused_receipt["proof"]["reports"]) == 129
assert all(row["outcome"] == "passed" for row in reused_receipt["proof"]["reports"])
new43 = copy.deepcopy(next(row for row in old_plan["cohorts"] if row["leg"] == "B" and row["cohort"] == "NEW43"))
global_ids = next(row["expected_nodeids"] for row in old_plan["cohorts"] if row["cohort"] == "GLOBAL4")
assert len(global_ids) == 4
global_names = {"CLOCK": global_ids[0], "HYG": global_ids[1], "SCOPE": global_ids[2], "SUPPRESS": global_ids[3]}
cohorts = [new43]
# Put the previously slow SCOPE cases last; no test, timeout or refusal is omitted.
for name in ("CLOCK", "HYG", "SUPPRESS", "SCOPE"):
    for leg in ("A", "B"):
        cohorts.append({"architecture": "arm64", "leg": leg, "cohort": name,
            "selectors": [global_names[name]], "expected_cases": 1,
            "expected_nodeids": [global_names[name]], "expected_families": [global_names[name]],
            "hard_timeout_seconds": 300})
assert len(cohorts) == 9 and sum(row["expected_cases"] for row in cohorts) == 51
for leg in ("A", "B"):
    ids = reused_ids if leg == "A" else new43["expected_nodeids"]
    four = [row["expected_nodeids"][0] for row in cohorts if row["leg"] == leg and row["cohort"] != "NEW43"]
    assert len(four) == 4 and len(set(ids) | set(four)) == 47 and not (set(ids) & set(four))
    assert set(ids) | set(four) == set(old_plan["original47_expected_nodeids"])

inner = old_inner.read_text(encoding="utf-8")
inner_before = 'cohort in ("NEW43", "GLOBAL4")'
inner_after = 'cohort in ("NEW43", "CLOCK", "HYG", "SCOPE", "SUPPRESS")'
assert inner.count(inner_before) == 1
new_inner = inner.replace(inner_before, inner_after)
assert new_inner.replace(inner_after, inner_before) == inner
ast.parse(new_inner)
inner_path = H / "arm_single_inner_r11_v1.py"
if inner_path.exists():
    assert inner_path.read_bytes() == new_inner.encode()
else:
    inner_path.write_bytes(new_inner.encode())

host = old_host.read_text(encoding="utf-8")
operations = []


def replace(before, after, count=1):
    global host
    assert host.count(before) == count, (before[:120], host.count(before))
    host = host.replace(before, after)
    operations.append((before, after, count))


replace('Four immutable ARM cohorts only;', 'Nine fresh ARM cohorts plus one reused complete A43;')
replace('ROOT_RELEASE_DURATION_ARM_SPLIT47_FOUR_COHORTS', 'ROOT_RELEASE_DURATION_ARM_SINGLE_GLOBALS_NINE_COHORTS')
replace('arm_split_host_r11_v3.py', 'arm_single_host_r11_v1.py')
replace('arm_split_inner_r11_v1.py', 'arm_single_inner_r11_v1.py', 2)
replace('arm-split-plan-r11-v3.json', 'arm-single-plan-r11-v1.json', 3)
replace('actual_guard=read(actual_guard_path)\ncheck_actual_guard(actual_guard)', '''actual_guard=read(actual_guard_path)
check_actual_guard(actual_guard)
# Root must close and pin the previous RED with a different execution-artifact reviewer.
for label in ("prior_split_root_review", "prior_split_independent_execution_review"):
 path=Path(release[label+"_path"]).resolve()
 assert path.is_relative_to(HERE) and sha(path)==release[label+"_sha256"]
assert release["prior_split_author_packet_sha256"]==sha(HERE/"arm-split-runtime-completed-author-packet-r11-v1.json")=="74a0b7ebc885d7e928b2b15c45fbee3b0930813566fed12b276ea2c1d12f8217"
assert release["prior_split_RED_diagnosis_sha256"]==sha(HERE/"arm-split-runtime-RED-diagnosis-author-r11-v1.json")=="fc51f90103748dadaa2e6f5de87b520b346a0acd68159f0041bd70f78de8cd71"''')
replace('cohorts=plan["cohorts"]\nassert [(g["leg"],g["cohort"],g["expected_cases"]) for g in cohorts]==[("A","NEW43",43),("A","GLOBAL4",4),("B","NEW43",43),("B","GLOBAL4",4)]', '''def check_reused_A43():
 reuse=plan["reused_complete_A_NEW43"]
 assert all(sha(HERE/p)==h for p,h in reuse["artifact_pins"].items())
 prior=read(HERE/reuse["receipt_path"])
 assert prior["status"]=="GREEN_SELECTED_COHORT_ONLY" and prior["exit"]==0 and not prior["timed_out"]
 assert prior["proof"]["all_selected_passed_no_skips_errors"] and prior["private_source981_pins_sha256"]==sha(HERE/"runtime-source981-pins.json")
 assert prior["proof"]["collected_unique_nodeids"]==reuse["expected_nodeids"] and len(set(reuse["expected_nodeids"]))==43
 return reuse["expected_nodeids"]
check_reused_A43()
cohorts=plan["cohorts"]
assert [(g["leg"],g["cohort"],g["expected_cases"]) for g in cohorts]==[("B","NEW43",43),("A","CLOCK",1),("B","CLOCK",1),("A","HYG",1),("B","HYG",1),("A","SUPPRESS",1),("B","SUPPRESS",1),("A","SCOPE",1),("B","SCOPE",1)]''')
replace('HERE/"arm-split-runtime"', 'HERE/"arm-single-runtime"')
replace('FOUR_FRESH_ARM_COHORTS_SEQUENTIAL_MAXONE_NO_AMD_RERUN_NO_PARTIAL_CREDIT', 'NINE_FRESH_ARM_COHORTS_ONE_REUSED_COMPLETE_A43_SEQUENTIAL_MAXONE_NO_AMD_RERUN_NO_PARTIAL_CREDIT')
replace('"duration-arm-split-"+uuid.uuid4().hex[:12]', '"duration-arm-single-"+uuid.uuid4().hex[:12]')
replace('codex.task=duration-arm-split-cache47', 'codex.task=duration-arm-single-cache47')
replace('complete=len(rows)==4 and all(r["status"]=="GREEN_SELECTED_COHORT_ONLY" for r in rows)', 'complete=len(rows)==9 and all(r["status"]=="GREEN_SELECTED_COHORT_ONLY" for r in rows)')
replace('''  one=read(outbase/("arm64-"+leg+"-NEW43")/"proof.json")["collected_unique_nodeids"]
  two=read(outbase/("arm64-"+leg+"-GLOBAL4")/"proof.json")["collected_unique_nodeids"]''', '''  one=check_reused_A43() if leg=="A" else read(outbase/"arm64-B-NEW43"/"proof.json")["collected_unique_nodeids"]
  two=[node for label in ("CLOCK","HYG","SCOPE","SUPPRESS") for node in read(outbase/("arm64-"+leg+"-"+label)/"proof.json")["collected_unique_nodeids"]]''')
replace(''' check_actual_guard(actual_guard)
 assert pins(HERE/"runtime-source")==expected
except Exception:''', ''' check_actual_guard(actual_guard)
 assert pins(HERE/"runtime-source")==expected
 check_reused_A43()
except Exception:''')
replace('ALL_FOUR_ARM_COHORTS_GREEN_DISJOINT_UNION47_PER_LEG', 'ALL_NINE_FRESH_ARM_COHORTS_GREEN_WITH_REUSED_COMPLETE_A43_DISJOINT_UNION47_PER_LEG')
restored = host
for before, after, count in reversed(operations):
    assert restored.count(after) == count, (after[:120], restored.count(after))
    restored = restored.replace(after, before)
assert restored == old_host.read_text(encoding="utf-8")
ast.parse(host)
host_path = H / "arm_single_host_r11_v1.py"
assert not host_path.exists()
host_path.write_bytes(host.encode())

plan = copy.deepcopy(old_plan)
plan["cohorts"] = cohorts
plan["host_runner_sha256"] = sha(host_path)
plan["host_runner_path"] = host_path.name
plan["inner_runner_sha256"] = sha(inner_path)
plan["partition"] = "Nine fresh subprocesses B43 then A/B CLOCK,HYG,SUPPRESS,SCOPE, plus one reused COMPLETE A43 from split epoch. All original47 IDs perARMleg retained as exact disjoint unions. No AMD rerun or credit from partial2/45. Same hard300/512MiB/private981/fullconftest/config/profile/MAXONE."
plan["ordering_reason"] = "Previously slow SCOPE cases last to preserve other independent completed evidence if a single SCOPE still times out; no source/check/timeout change. Root reviews this explicit sequence before release."
plan["reused_complete_A_NEW43"] = {"receipt_path": reused_prefix + "receipt.json", "receipt_sha256": sha(H / reused_prefix / "receipt.json"), "expected_nodeids": reused_ids, "artifact_pins": reused_artifacts, "source981_pins_sha256": sha(H / "runtime-source981-pins.json"), "limit": "Only this complete43 proof is reused. Partial GLOBAL4 vv2 and originalARM45 receive zero credit."}
plan["prior_split_author_packet_sha256"] = sha(author_path)
plan["prior_split_RED_diagnosis_sha256"] = sha(H / "arm-split-runtime-RED-diagnosis-author-r11-v1.json")
plan["root_release_required_fields"][0] = "status=ROOT_RELEASE_DURATION_ARM_SINGLE_GLOBALS_NINE_COHORTS"
plan["root_release_required_fields"] += ["prior_split_root_review_path", "prior_split_root_review_sha256", "prior_split_independent_execution_review_path", "prior_split_independent_execution_review_sha256", "prior_split_author_packet_sha256", "prior_split_RED_diagnosis_sha256"]
plan["actual_guard"] = "New root release must pin an actual duration-arm-split.actual-guard.v1 guard at execution stage. Existing whole actual982/filtered981 differs from immutable historical testedprivate981; protect both, never copy actual changes into tested private snapshot. No guard or release is created by this preparation."
plan["root_review_v4_correction"] = "After splitGLOBAL4timeout, isolate each of four unchanged originalglobal tests perARMleg. Preserve hard300/ownedkill30+query30/MAXONE, priorRED and completeA43 reuse. If SCOPE alone times out, retain verification debt; no automatic retry or budget increase."
plan_path = H / "arm-single-plan-r11-v1.json"
save(plan_path, plan)
host_diff = H / "arm-single-host-vs-split-v3.diff"
inner_diff = H / "arm-single-inner-vs-split-v1.diff"
assert not host_diff.exists() and not inner_diff.exists()
host_diff.write_bytes("".join(difflib.unified_diff(old_host.read_text().splitlines(True), host.splitlines(True), fromfile=old_host.name, tofile=host_path.name)).encode())
inner_diff.write_bytes("".join(difflib.unified_diff(inner.splitlines(True), new_inner.splitlines(True), fromfile=old_inner.name, tofile=inner_path.name)).encode())
save(H / "arm-single-harness-preparation-r11-v1.json", {
    "status": "PREPARED_ONLY_NINE_FRESH_ARM_COHORTS_ROOT_PEER_REVIEW_AND_RELEASE_REQUIRED",
    "host_sha256": sha(host_path), "inner_sha256": sha(inner_path), "plan_sha256": sha(plan_path),
    "prior_host_v3_preserved": sha(old_host), "prior_inner_v1_preserved": sha(old_inner),
    "host_mechanical_inverse_whole_text_exact": True,
    "inner_inverse_one_literal_cohort_allowlist_only_wholetext_exact": True,
    "host_diff_sha256": sha(host_diff), "inner_diff_sha256": sha(inner_diff),
    "tested_source981_config_fullconftest_images_profile500_product5s_and_hard300_unchanged": True,
    "new_functional_cohorts_static_forecast": 9, "new_case_executions_static_forecast": 51,
    "reused_complete_A_NEW43_count": 43, "partial_GLOBAL4_vv2_or_originalARM45_credit": False,
    "eventual_union_each_ARMleg": "43+1+1+1+1 exact original47 IDset, across explicitly separate subprocess epochs; not single47 run.",
    "old_AMD47x2_will_be_retained_no_repeat": True,
    "actual_guard_or_root_release_created": False,
    "product_import_collection_runtime_or_container_commands_executed": 0,
    "no_actual_HF_memory_git_sync_or_policy_edits": True,
    "builder_sha256": sha(Path(__file__)),
})
print(json.dumps({"host": sha(host_path), "inner": sha(inner_path), "plan": sha(plan_path), "preparation": sha(H / "arm-single-harness-preparation-r11-v1.json")}))
