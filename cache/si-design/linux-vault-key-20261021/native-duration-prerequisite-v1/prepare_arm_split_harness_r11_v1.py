"""Prepare immutable cohort plan/inner and metadata proof only; no execution/freeze."""
import ast
import copy
import difflib
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
def write(p,value):
 assert not p.exists(),p
 p.write_bytes((json.dumps(value,indent=2)+"\n").encode())
old_inner=HERE/"runtime_inner_linux_01a16039.py"
assert sha(old_inner)=="f845ab8d580dce07ba094607f478b3f9f11bba6f85ddc412762d7a844be0f77b"
source=old_inner.read_text()
ops=[
 ('leg, architecture = sys.argv[1:]','leg, architecture, cohort = sys.argv[1:]'),
 ('assert leg in ("A", "B") and architecture in ("amd64", "arm64")','assert leg in ("A", "B") and architecture == "arm64" and cohort in ("NEW43", "GLOBAL4")'),
 ('plan = json.loads(Path("/control/runtime-plan.json").read_bytes())','plan = json.loads(Path("/control/runtime-plan.json").read_bytes())\ngroup = next(g for g in plan["cohorts"] if g["leg"] == leg and g["architecture"] == architecture and g["cohort"] == cohort)'),
 ('*plan["selectors"]','*group["selectors"]'),
 ('selected_families = set(plan["expected_families"])','selected_families = set(group["expected_families"])'),
 ('plan["static_case_forecast"]','group["expected_cases"]'),
 ('result = {"leg": leg, "architecture": architecture,','result = {"leg": leg, "architecture": architecture, "cohort": cohort,'),
 ('print("DURATION_RUNTIME_RESULT "','print("DURATION_ARM_COHORT_RESULT "'),
]
for old,new in ops:
 assert source.count(old)==1,(old,source.count(old))
 source=source.replace(old,new)
inner=HERE/"arm_split_inner_r11_v1.py"
assert not inner.exists();inner.write_bytes(source.encode())
ast.parse(inner.read_bytes())
assert 'plan["selectors"]' not in source and 'plan["static_case_forecast"]' not in source
old=old_inner.read_text()
reverse=source
for a,b in reversed(ops):
 assert reverse.count(b)==1
 reverse=reverse.replace(b,a)
assert reverse==old
diff="".join(difflib.unified_diff(old.splitlines(True),source.splitlines(True),fromfile=old_inner.name,tofile=inner.name))
(HERE/"arm-split-inner-only.diff").write_bytes(diff.encode())
original=read(HERE/"runtime-plan-linux-01a16039-v1.json")
original_ids=read(HERE/"focused-runtime/epoch-1792650016893644400/amd64-A/proof.json")["collected_unique_nodeids"]
globals=original["selectors"][-4:]
newids=[n for n in original_ids if n not in globals]
assert len(newids)==43 and len(globals)==4 and not(set(newids)&set(globals)) and set(newids)|set(globals)==set(original_ids)
groups=[]
for leg in ("A","B"):
 for cohort,selectors,ids in (("NEW43",original["selectors"][:-4],newids),("GLOBAL4",globals,globals)):
  groups.append({"architecture":"arm64","leg":leg,"cohort":cohort,"selectors":selectors,"expected_nodeids":ids,"expected_families":sorted({n.split("[",1)[0] for n in ids}),"expected_cases":len(ids),"hard_timeout_seconds":300})
host=HERE/"arm_split_host_r11_v1.py";ast.parse(host.read_bytes())
plan={"status":"IMMUTABLE_HARNESS_PREPARATION_ONLY_NO_ACTUAL_FREEZE_OR_EXECUTION","private_source":"runtime-source","private_source_inventory":981,"private_source_epoch":"ab154 old filteredtracked979+new2; unchanged testedinputs","private_source981_pins_sha256":sha(HERE/"runtime-source981-pins.json"),"candidate6_pins":original["candidate6_pins"],"images":original["images"],"environment":original["environment"],"old37_unselected_families":original["old37_unselected_families"],"original47_expected_nodeids":original_ids,"cohorts":groups,"host_runner_sha256":sha(host),"inner_runner_sha256":sha(inner),"partition":"NEW43+GLOBAL4 disjoint exactly original47 perARMleg. Four fresh subprocesses; no AMD repeat or partial45 donation. Each hard300/512MiB/sameoriginalfullconftest/config/profile/MAXONE coordinated byroot.","actual_guard":"NOT_CAPTURED. Root must supply a later release-pinned duration-arm-split.actual-guard.v1 JSON protecting current HEAD/origin/main/status/filteredtracked+nonignorednewfiles/SAME2. Dynamic actual inventory may be982tracked/981filtered after funding adoption; private981 is a different historical snapshot and is never refreshed with those actual changes.","root_release_required_fields":["status=ROOT_RELEASE_DURATION_ARM_SPLIT47_FOUR_COHORTS","host_runner_sha256","inner_runner_sha256","plan_sha256","runtime_source981_pins_sha256","source_static_packet_sha256","root_source_static_review_sha256","independent_source_static_review_sha256","independent_RED_peer_sha256","independent_RED_manifest_sha256","actual_guard_path","actual_guard_sha256"],"fresh_actual_guard_schema":{"schema":"duration-arm-split.actual-guard.v1","workspace":"C:/Users/NSDAA/CRYPTO","branch":"main","head":"FRESH_ROOT_RELEASE_STAGE_HEAD","origin_main":"SAME_HEAD","git_status_porcelain":"EXACT_FRESH_BYTES_DECODED_NOT_REQUIRED_CLEAN","actual_source_pins":"FRESH git ls-files --cached --others --exclude-standard excluding ONLY .claude/settings.json, keyset exact/hashbytes; no snapshotcopy","actual_filtered_file_count":"len(actual_source_pins), dynamic, NOT assumed979","excluded_tracked_Claude_config_git_metadata":"git ls-files -s -- .claude/settings.json output; no contentread/copy","shared_memory_pins":"ONLY SAME existing MEMORY.md and project_ai-trader-desktop.md absolute paths to freshsha"},"limits":"Current policy not adopted; no product5s change, source change, skipped check, no actualSI3/fullowner/UTC/risk/nativechronology claim. Global4 may stilltimeout; preserveRED and stop, no automatic retry/capraise."}
write(HERE/"arm-split-plan-r11-v1.json",plan)
proof={"status":"PREPARATION_ONLY_NOT_EXECUTED_OR_COLLECTED","original_inner_sha256":sha(old_inner),"new_inner_sha256":sha(inner),"new_host_sha256":sha(host),"plan_sha256":sha(HERE/"arm-split-plan-r11-v1.json"),"declared_inner_literal_replacements":ops,"reverse_exact_original_text":True,"all_original_source981_and_conftest_security_checks_unchanged_in_inner":True,"separate_actual_fresh_guard_not_captured":True,"actual_files_docs_HEAD_SAME2_read_or_changed_by_preparation":False,"functional_runs_imports_or_collection":0,"source981_pins_sha256":sha(HERE/"runtime-source981-pins.json"),"four_groups":[{"leg":g["leg"],"cohort":g["cohort"],"cases_forecast_only":g["expected_cases"]} for g in groups]}
write(HERE/"arm-split-harness-preparation-r11-v1.json",proof)
print(json.dumps({"host_sha256":sha(host),"inner_sha256":sha(inner),"plan_sha256":sha(HERE/"arm-split-plan-r11-v1.json"),"preparation_sha256":sha(HERE/"arm-split-harness-preparation-r11-v1.json"),"actual_fresh_guard_captured":False,"execution":0}))
