"""Terminal-only independent artifact review; never starts a product or container.

Invocation after explicit root terminal permission:
    python -I this.py EXACT_TERMINAL_SHA PACKET_BASENAME EXACT_AUTHOR_PACKET_SHA
Both exact completed-artifact hashes are required; no partial-output read occurs
on preparation/ast.parse or without those explicit arguments.
"""
import ast
import collections
import hashlib
import json
import re
import sys
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
assert ROOT.name=="CRYPTO"
assert len(sys.argv)==4 and all(re.fullmatch("[0-9a-f]{64}",v) for v in (sys.argv[1],sys.argv[3]))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
allpins=lambda b:{p.relative_to(b).as_posix():sha(p) for p in sorted(b.rglob("*")) if p.is_file()}
run=HERE/"focused-runtime/epoch-1792650016893644400"
terminal_path=run/"terminal.json"
assert Path(sys.argv[2]).name==sys.argv[2] and sys.argv[2].endswith(".json")
packet_path=HERE/sys.argv[2]
assert sha(terminal_path)==sys.argv[1],"Wrong/not-root-announced terminal artifact"
assert sha(packet_path)==sys.argv[3],"Wrong/not-root-announced completed packet"
terminal,packet=read(terminal_path),read(packet_path)
findings=[]
def need(condition,label):
 if not condition:findings.append(label)

plan=read(HERE/"runtime-plan-linux-01a16039-v1.json")
release=read(HERE/"runtime-root-release-four-v1.json")
need(release["status"]=="ROOT_RELEASE_DURATION_FOCUSED_RUNTIME_FOUR_LEGS","root_release_status")
for field,path in {
 "host_runner_sha256":"runtime_host_guarded_linux_01a16039.py",
 "inner_runner_sha256":"runtime_inner_linux_01a16039.py",
 "runtime_plan_sha256":"runtime-plan-linux-01a16039-v1.json",
 "runtime_source981_pins_sha256":"runtime-source981-pins.json",
 "source_static_packet_sha256":"packet.json",
 "root_source_static_review_sha256":"source-static-completed-root-review-v1.json",
 "independent_source_static_review_sha256":"source-static-completed-independent-peer-r11-v1.json",
 "root_harness_review_sha256":"runtime-harness-completed-root-review-v1.json",
}.items():need(sha(HERE/path)==release[field],"release_pin:"+path)
need(sha(HERE/"runtime_host_guarded_linux_01a16039.py")=="2c2237acaf31933aa7ef5f1ee91d85c8b871558c4b5416288354d27f645dcff5","held_host_sha")
need(sha(HERE/"runtime_inner_linux_01a16039.py")=="f845ab8d580dce07ba094607f478b3f9f11bba6f85ddc412762d7a844be0f77b","held_inner_sha")
need(sha(HERE/"runtime-plan-linux-01a16039-v1.json")=="489df4f02e6696109c5ea81f8a9429327953de430d17d4fa2630adc6f9fdae6d","held_plan_sha")
for relative in ("runtime_host_guarded_linux_01a16039.py","runtime_inner_linux_01a16039.py"):
 ast.parse((HERE/relative).read_bytes(),filename=relative)
need(sha(run/"host_runner.py")==release["host_runner_sha256"],"executed_host_exact")
need(sha(run/"control/run_inner.py")==release["inner_runner_sha256"],"executed_inner_exact")
need(sha(run/"control/runtime-plan.json")==release["runtime_plan_sha256"],"executed_plan_exact")
need(sha(run/"control/runtime-source981-pins.json")==release["runtime_source981_pins_sha256"],"executed_source_pins_exact")
sourcepins=read(HERE/"runtime-source981-pins.json")
basepins=read(HERE/"runtime-base979-pins.json")
original=read(HERE/"runtime-original975-pins.json")
candidate=read(HERE/"candidate-pins.json")
need(len(sourcepins)==981 and len(basepins)==979 and len(original)==975 and len(candidate)==6,"source_inventory_counts")
need(allpins(HERE/"runtime-source")==sourcepins,"private_source981_exact_now")
need(all(sha(ROOT/p)==h for p,h in basepins.items()),"actual_original979_filtered_bytes_exact_now")
need(all(sha(HERE/"runtime-source"/p)==h for p,h in original.items()),"private_original975_raw_exact_now")
need(all(sha(HERE/"candidate"/p)==h==sha(HERE/"frozen-candidate6"/p)==sourcepins[p] for p,h in candidate.items()),"candidate6_frozen_and_runtime_exact")
for p in sourcepins:
 need(not p.startswith((".claude/",".cache/",".git/")) and not Path(p).name.startswith(".env"),"private_excluded_config:"+p)
need(terminal["source981_pins_sha256"]==release["runtime_source981_pins_sha256"] and terminal["root_release_sha256"]==sha(HERE/"runtime-root-release-four-v1.json"),"terminal_root_source_binding")
need(terminal["status"]=="RED_STOPPED","honest_RED_terminal_status")
need([r["directory"] for r in terminal["legs"]]==["amd64-A","amd64-B","arm64-A"],"three_started_sequential_leg_order")
need(not (run/"arm64-B").exists(),"ARM_B_not_started")
need(terminal["old37_or_other_suites_run"] is False,"terminal_no_unaffected_rerun")
cfg=tomllib.loads((HERE/"runtime-source/pyproject.toml").read_text(encoding="utf-8"))["tool"]["pytest"]["ini_options"]
expected_before=["--rootdir=/tmp/source","-c","/tmp/source/pyproject.toml","-vv","--tb=short","--junitxml=/tmp/report.xml",*plan["selectors"]]
expected_families=set(plan["expected_families"])
old37=set(plan["old37_unselected_families"])
need(len(expected_families)==15 and len(plan["selectors"])==10,"declared_selected_scope")
rows=[]
all_ids=None
for index,name in enumerate(("amd64-A","amd64-B","arm64-A")):
 out=run/name
 receipt=read(out/"receipt.json")
 start=read(out/"start.json")
 termrow=terminal["legs"][index]
 need(sha(out/"receipt.json")==termrow["receipt_sha256"],name+":terminal_receipt_pin")
 need(receipt["stdout_sha256"]==sha(out/"stdout.txt") and receipt["stderr_sha256"]==sha(out/"stderr.txt"),name+":raw_hashes")
 raw=(out/"stdout.txt").read_bytes()
 vv=[m.group(1).decode("utf-8") for m in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$",raw,re.MULTILINE)]
 if name=="arm64-A":
  need(receipt["status"]==termrow["status"]=="RED_STOP_REMAINING_LEGS" and receipt["exit"]==termrow["exit"]==124,name+":timeout124_honest_status")
  need(receipt["proof"] is None and not(out/"proof.json").exists() and not(out/"report.xml").exists(),name+":no_final_hook_XML_or_payload")
  need(not any(line.startswith(b"DURATION_RUNTIME_RESULT ") for line in raw.splitlines()),name+":no_final_payload_in_raw")
  need(vv==receipt["successful_unique_vv_nodeids"] and len(vv)==len(set(vv))==45,name+":partial45_vv_only")
  need(all_ids is not None and vv==all_ids[:45],name+":45_prefix_of_completed_AMD_IDs")
  need(raw.rstrip().endswith(b"tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src"),name+":last_visible_started_case")
  need(not re.search(rb"^.*\b(?:FAILED|ERROR|SKIPPED)\b.*$",raw,re.MULTILINE),name+":no_observed_product_fail_marker")
  need(receipt["seconds"]>=300 and receipt["source981_before_after_exact"] is True,name+":timeout_budget_and_source_exact")
  need(receipt["command"]==start["command"] and receipt["image"]==plan["images"]["arm64"],name+":same_started_pinned_command")
  need((out/"timeout-kill-stdout.txt").is_file() and (out/"timeout-kill-stderr.txt").is_file(),name+":host_timeout_cleanup_records")
  rows.append({"leg":name,"host_exit":124,"final_pytest_exit":None,"partial_unique_vv_passed":45,"phase_or_XML_credits":0,"unstarted_after_timeout":["arm64-B"],"last_visible_started_case":"tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src","not_yet_observed_case":"tests/architecture/test_tripwires.py::test_no_code_rule_is_silenced_with_noqa_in_src","classification":"HARNESS_EXTERNAL_300S_TIMEOUT_INCOMPLETE_NO_FUNCTIONAL_FAILURE_OBSERVED_NO_PASS_EPOCH","receipt_sha256":sha(out/"receipt.json"),"stdout_sha256":sha(out/"stdout.txt"),"stderr_sha256":sha(out/"stderr.txt"),"seconds":receipt["seconds"]})
  continue
 proof=read(out/"proof.json")
 need(receipt["proof"]==proof,name+":proof_exact_receipt")
 need(receipt["status"]==termrow["status"]=="GREEN_SELECTED_ONLY" and receipt["exit"]==termrow["exit"]==0,name+":host_exit_status")
 blocks=[json.loads(line.split(b" ",1)[1]) for line in raw.splitlines() if line.startswith(b"DURATION_RUNTIME_RESULT ")]
 need(len(blocks)==1,name+":single_original_payload")
 if len(blocks)==1:
  block=blocks[0]
  import base64
  need(base64.b64decode(block.pop("junit_raw_base64"),validate=True)==(out/"report.xml").read_bytes(),name+":raw_payload_xml_exact")
  need(block==proof,name+":raw_payload_proof_exact")
 need(proof["junit_raw_sha256"]==sha(out/"report.xml"),name+":xml_hash")
 ids=proof["collected_unique_nodeids"]
 vv=[m.group(1).decode("utf-8") for m in re.finditer(rb"^(tests/[^\r\n]+?::[^\r\n]+?) PASSED(?: \[\s*\d+%\])?\r?$",raw,re.MULTILINE)]
 need(vv==ids==receipt["successful_unique_vv_nodeids"] and len(ids)==len(set(ids)),name+":vv_hook_unique_correspondence")
 families={n.split("[",1)[0] for n in ids}
 need(families==expected_families and not(families&old37),name+":selected_families_exact_no_old37")
 phases=proof["reports"]
 phasecount=collections.Counter((r["nodeid"],r["when"]) for r in phases)
 need(phasecount==collections.Counter({(n,phase):1 for n in ids for phase in ("setup","call","teardown")}),name+":all_three_phases_once")
 need(all(r["outcome"]=="passed" and r["longrepr"] is None for r in phases),name+":phase_outcomes")
 need(proof["collection_errors"]==proof["deselected"]==[],name+":no_collecterror_deselect")
 xml=ET.fromstring((out/"report.xml").read_bytes())
 xmlcases=xml.findall(".//testcase")
 xmlids=[c.attrib["classname"].replace(".","/")+".py::"+c.attrib["name"] for c in xmlcases]
 need(collections.Counter(xmlids)==collections.Counter(ids),name+":xml_nodeids_exact")
 need(not any(list(c) for c in xmlcases),name+":xml_no_failure_error_skip_payload")
 groups=dict(collections.Counter(n.split("::",1)[0] for n in ids))
 need(groups==proof["observed_cases_by_module"],name+":observed_module_counts")
 need(len(ids)==plan["static_case_forecast"] and groups==plan["module_static_forecasts"],name+":observed_forecast_comparison_only")
 need(proof["pytest_exit"]==0 and proof["all_selected_passed_no_skips_errors"] is True,name+":pytest0_hook_green")
 need(proof["requested_pytest_command_before_pytest"]==expected_before,name+":exact_selectors_flags")
 need(proof["pytest_argument_list_after_original_config"]==cfg["addopts"]+expected_before,name+":original_config_prefix_only")
 need(proof["pytest_config"]=={"rootpath":"/tmp/source","inipath":"/tmp/source/pyproject.toml","configured_addopts":cfg["addopts"]},name+":original_pytest_config")
 need(proof["source981_before_after_exact"] is True and proof["original_conftest_loaded_without_stub"] is True and proof["original_conftest_sha256"]==sourcepins["tests/conftest.py"],name+":original_conftest_source_pins")
 need(proof["PROJECT_ROOT"]=="/tmp/source" and proof["hypothesis_profile"]=="gate" and proof["hypothesis_max_examples"]==500 and proof["hypothesis_database"] is None and proof["hypothesis_derandomized"] is True and proof["property_examples_claimed"] is False,name+":gate_profile_no_property_credit")
 arch,leg=name.split("-")
 need(proof["architecture"]==receipt["architecture"]==arch and proof["leg"]==receipt["leg"]==leg,name+":platform_labels")
 need(proof["python"].startswith("3.14.8 ") and proof["machine"]=={"amd64":"x86_64","arm64":"aarch64"}[arch],name+":native_python_machine")
 need(proof["uid"]==proof["gid"]==1000 and proof["HOME"]=="/home/tester",name+":user_HOME")
 need(proof["LC_ALL"]==("C" if leg=="A" else "C.UTF-8") and proof["PYTHONUTF8"]==str(int(leg=="B")) and proof["utf8_mode"]==int(leg=="B") and (leg=="A" or proof["TZ"]=="UTC"),name+":A_B_locale_utf8")
 need(proof["network_interfaces"]==["lo"] and proof["security_status"]=={"CapEff":"0000000000000000","NoNewPrivs":"1"},name+":network_privileges")
 mountflags={v.split()[4]:v.split()[5].split(",") for v in proof["mountinfo_relevant"]}
 need(set(mountflags)=={"/","/tmp","/prototype","/control"} and all("ro" in mountflags[p] for p in ("/","/prototype","/control")) and "rw" in mountflags["/tmp"],name+":readonly_mount_model")
 command=receipt["command"]
 need(command==start["command"] and receipt["image"]==plan["images"][arch]==start["image"],name+":exact_started_command_image")
 for flag,value in (("--pull=never",None),("--network","none"),("--read-only",None),("--user","1000:1000"),("--memory","512m"),("--cap-drop","ALL"),("--security-opt","no-new-privileges")):
  need(flag in command and (value is None or command[command.index(flag)+1]==value),name+":docker_flag:"+flag)
 mountargs=[command[i+1] for i,v in enumerate(command) if v=="--mount"]
 need(len(mountargs)==2 and {v.split(",target=",1)[1] for v in mountargs}=={"/prototype,readonly","/control,readonly"},name+":only_two_private_mounts")
 need(all(str(ROOT).lower()!=v.lower() for v in command),name+":no_checkout_mount")
 need(receipt["source981_before_after_exact"] is True and receipt["source981_pins_sha256"]==release["runtime_source981_pins_sha256"] and receipt["old37_reader_kernel_frame_or_other_suites_run"] is False and receipt["actual_files_modified"] is False,name+":receipt_unchanged_unaffected")
 if all_ids is None:all_ids=ids
 else:need(ids==all_ids,name+":same_selected_IDs_four_legs")
 rows.append({"leg":name,"host_exit":receipt["exit"],"pytest_exit":proof["pytest_exit"],"observed_unique_cases":len(ids),"observed_module_counts":groups,"observed_families":len(families),"phase_counts":dict(collections.Counter(r["when"] for r in phases)),"all_phases_passed":all(r["outcome"]=="passed" for r in phases),"receipt_sha256":sha(out/"receipt.json"),"stdout_sha256":sha(out/"stdout.txt"),"stderr_sha256":sha(out/"stderr.txt"),"xml_sha256":sha(out/"report.xml"),"proof_sha256":sha(out/"proof.json"),"seconds":receipt["seconds"]})

evidence={p.relative_to(run).as_posix():sha(p) for p in sorted(run.rglob("*")) if p.is_file()}
result={"status":"INDEPENDENT_DURATION_STOPPED_RED_ARTIFACT_AUDIT_CLOSED" if not findings else "INDEPENDENT_COMPLETED_RED_AUDIT_NONCLEAR","reviewer":"r11_feasibility / SAME root claim / 01a16039","terminal_sha256":sys.argv[1],"author_packet_sha256":sys.argv[3],"root_release_sha256":sha(HERE/"runtime-root-release-four-v1.json"),"evidence_pins":evidence,"legs_observed":rows,"findings":findings,"complete_AMD_legs":2,"complete_AMD_each_observed_unique_cases":47,"ARM_A_timeout_RED124_partial_vv_only":45,"ARM_B_not_run":True,"all_four_runtime_pass":False,"prepared_GREEN_auditor_preserved_never_executed_sha256":sha(HERE/"audit_runtime_four_independent_r11_v1.py"),"source_private981_filtered_not_whole981":True,"private_snapshot981_original975_candidate6_raw_exact_now":True,"actual_original979_filtered_bytes_exact_now":True,"old37_or_reader70_kernel53_composition133_frame52_rerun":False,"original_conftest_and_config_without_stub_on_completed_AMD_legs":True,"functional_runs_or_collection_by_this_reviewer":0,"actual_CLK_exception_duration_owner_lock_or_full_project_acceptance":False,"next_step_requires_root_release":"A host/container timeout budget correction may justify fresh unfinished ARM legs; no AMD repeat or source/product five-second allowance change. Partial ARM vv lines give no hook/XML/teardown or completed-leg claim.","scope":"Only the private proposed duration primitive and strict paired policy behavior; source artifacts stable. External timeout is preserved RED, not renamed GREEN or a product failure. No actual policy adoption, five-second lock-owner, UTC/financial/current/native authority or MEDIA/latestness claim."}
output=HERE/"runtime-stopped-RED-independent-peer-r11-v2.json"
assert not output.exists()
output.write_bytes((json.dumps(result,indent=2)+"\n").encode())
print(json.dumps({"output":str(output),"sha256":sha(output),"status":result["status"],"complete_AMD":[r.get("observed_unique_cases") for r in rows[:2]],"partial_ARM_vv_only":45,"findings":findings}))
raise SystemExit(bool(findings))
