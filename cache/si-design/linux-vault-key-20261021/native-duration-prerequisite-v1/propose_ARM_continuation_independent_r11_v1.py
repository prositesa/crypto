"""Source/closed-evidence partition proposal only; no execution or collector."""
import ast
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
read=lambda p:json.loads(p.read_bytes())
source=HERE/"runtime-source"
plan=read(HERE/"runtime-plan-linux-01a16039-v1.json")
pins=read(HERE/"runtime-source981-pins.json")
assert len(pins)==981 and sha(HERE/"runtime-source981-pins.json")=="d24576138f7d85165e9d344aed57ab9717ae1b65d3eb9c60dcb47d0c7243a399"
run=HERE/"focused-runtime/epoch-1792650016893644400"
peer=HERE/"runtime-stopped-RED-independent-peer-r11-v2.json"
manifest=HERE/"runtime-stopped-RED-manifest-independent-addendum-r11-v1.json"
assert sha(peer)=="af5b5b5843057881b3d3aab924ef5590aecc11d0d75dc51dd4f67e8c400f7fb4"
assert sha(manifest)=="ff99c0d16f93f91253d8b3ddacde7e989b2174405f86a03adcf500e20271d9fa"
amd=read(run/"amd64-A/proof.json")
other=read(run/"amd64-B/proof.json")
assert amd["collected_unique_nodeids"]==other["collected_unique_nodeids"] and len(amd["collected_unique_nodeids"])==47
global4=plan["selectors"][-4:]
assert global4==[
 "tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module",
 "tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src",
 "tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src",
 "tests/architecture/test_tripwires.py::test_no_code_rule_is_silenced_with_noqa_in_src",
]
new_selectors=plan["selectors"][:-4]
old_ids=amd["collected_unique_nodeids"]
globals_set=set(global4)
new_ids=[v for v in old_ids if v not in globals_set]
assert len(new_ids)==43 and len(set(new_ids))==43
assert not(set(new_ids)&globals_set) and set(new_ids)|globals_set==set(old_ids)
source_stats=[]
for relative in pins:
 if not relative.endswith(".py") or relative.split("/",1)[0] not in {"src","tests","scripts","tools"}:continue
 raw=(source/relative).read_bytes()
 assert hashlib.sha256(raw).hexdigest()==pins[relative]
 tree=ast.parse(raw,filename=relative)
 source_stats.append({"path":relative,"bytes":len(raw),"AST_nodes":sum(1 for _ in ast.walk(tree))})
src=[v for v in source_stats if v["path"].startswith("src/")]
trip_path="tests/architecture/test_tripwires.py"
trip=ast.parse((source/trip_path).read_bytes(),filename=trip_path)
anchors={}
for name in [v.split("::",1)[1] for v in global4]+["test_the_native_safebox_duration_exception_is_present_and_nonvacuous"]:
 fn=next(v for v in trip.body if isinstance(v,ast.FunctionDef) and v.name==name)
 anchors[name]={"path":trip_path,"line":fn.lineno,"end_line":fn.end_lineno,"AST_sha256":hashlib.sha256(ast.dump(fn,include_attributes=False).encode()).hexdigest()}
for relative,names in {"tests/architecture/rules/sources.py":["python_files","scan_files"],"tests/architecture/rules/scope.py":["scan_scope_law"],"tests/architecture/rules/hygiene.py":["scan_import_time_state","scan_suppressions"]}.items():
 tree=ast.parse((source/relative).read_bytes(),filename=relative)
 for name in names:
  fn=next(v for v in tree.body if isinstance(v,ast.FunctionDef) and v.name==name)
  anchors[name]={"path":relative,"line":fn.lineno,"end_line":fn.end_lineno,"AST_sha256":hashlib.sha256(ast.dump(fn,include_attributes=False).encode()).hexdigest()}
report={
 "status":"CACHE_SOURCE_AND_CLOSED_EVIDENCE_ARM_CONTINUATION_PROPOSAL_ONLY_ROOT_RELEASE_REQUIRED",
 "author":"r11_feasibility / SAME root claim / 01a16039",
 "direct_root_instruction":"Keep all original47 selected cases. Split NEW43 and originalglobal4 into separate functional subprocesses, each hard300s. No source change, raised product5s bound, dropped check or execution now.",
 "basis":{"RED_terminal_sha256":sha(run/"terminal.json"),"RED_packet_sha256":sha(HERE/"runtime-red-completed-packet-linux-01a16039.json"),"independent_RED_peer_sha256":sha(peer),"independent_manifest_addendum_sha256":sha(manifest),"source981_pins_sha256":sha(HERE/"runtime-source981-pins.json"),"original_harness_sha256":sha(HERE/"runtime_host_guarded_linux_01a16039.py"),"original_inner_sha256":sha(HERE/"runtime_inner_linux_01a16039.py")},
 "closed_actual_facts":{"AMD_A47_and_B47_complete":True,"ARM_A":"Host124 at300.467s;45 vvPASSED lines only, no terminalhook/XML/privatepostrun proof. Scope-law had last visible start; suppression not observed. No demonstrated failed assertion.","ARM_B":"Not started.","latency_cause":"UNPROVEN. No per-case durations, stack sample, CPU profile or ARM postrun payload exists. Emulation, contention, total repeated scan cost or a particular stall cannot be declared proven."},
 "static_cost_inspection":{
  "method":"Read original private981 source bytes and ast.parse/dump/count only. No scanner function execution, benchmark or product import.",
  "ALL_CODE_discovery":"Original python_files over src/tests/scripts/tools, sorted, caches pruned. No directory removal or shortened inventory.",
  "ALL_CODE_python_files":len(source_stats),"ALL_CODE_bytes":sum(v["bytes"] for v in source_stats),"ALL_CODE_AST_nodes":sum(v["AST_nodes"] for v in source_stats),
  "SRC_CODE_python_files":len(src),"SRC_CODE_bytes":sum(v["bytes"] for v in src),"SRC_CODE_AST_nodes":sum(v["AST_nodes"] for v in src),
  "global_clock":"scan_files over original ALL_CODE, original core clock exemption and exact new paired duration wrapper; parses each file and runs resolver/scanner. No timer-policy exemption can be widened.",
  "global_HYG":"scan_files over full SRC_CODE, Resolver plus module-state/function mutation AST traversal.",
  "global_SCOPE":"scan_files over full SRC_CODE; per-file Resolver/import collection plus dynamic-project/literal/name/environment/private-stream passes, then original exact grants. This static structure may be substantial work; it does not prove the timeout cause.",
  "global_suppressions":"Full SRC_CODE UTF-8 source and original suppression/token processing, separate from AST scope scan.",
  "no_cross_test_AST_cache":"Original scan_files reads/parses anew per global scan. No caching/parallel scanner rewrite is proposed.",
  "largest_SRC_by_AST_nodes":sorted(src,key=lambda v:v["AST_nodes"],reverse=True)[:5],
  "finite_source_anchors":anchors,
 },
 "proposed_four_fresh_subprocesses_MAXONE":[
  {"leg":"arm64-A","cohort":"NEW43","selectors":new_selectors,"expected_IDs_from_completed_AMD_source_epoch":new_ids,"forecast_only_until_fresh_runtime":43,"hard_timeout_seconds":300},
  {"leg":"arm64-A","cohort":"ORIGINAL_GLOBAL4","selectors":global4,"expected_IDs_from_completed_AMD_source_epoch":global4,"forecast_only_until_fresh_runtime":4,"hard_timeout_seconds":300},
  {"leg":"arm64-B","cohort":"NEW43","selectors":new_selectors,"expected_IDs_from_completed_AMD_source_epoch":new_ids,"forecast_only_until_fresh_runtime":43,"hard_timeout_seconds":300},
  {"leg":"arm64-B","cohort":"ORIGINAL_GLOBAL4","selectors":global4,"expected_IDs_from_completed_AMD_source_epoch":global4,"forecast_only_until_fresh_runtime":4,"hard_timeout_seconds":300},
 ],
 "partition_proof":{"new43_and_global4_disjoint":True,"union_equals_original47_complete_AMD_node_set":True,"no_original_case_or_assertion_removed":True,"old37_still_unselected":True,"source6_and_full_runtime981_unchanged":True,"original_container_or_pytest_flags_markers_profile_not_reduced":True},
 "required_harness_only_delta":[
  "Preserve original runner/inner/RED epoch. New host executes only the four specified ARM cohort subprocesses sequential/MAXONE, each same300 hardtimeout/timeout kill of its own exactname.",
  "New plan supplies explicit cohort selectors and expected subset ID/family counts. New inner retains original config/conftest/profile500 and all source981/isolation checks; no changed/mocked global scanner or source filtering.",
  "Same original arm64 image/uid1000/HOMEtester/networknone/read-onlyroot/privateROsnapshot/512MiB/capdrop/no-new-privileges/A-Blocale+UTF8. No AMD rerun and no other suite.",
  "Every fresh cohort records raw vv, complete hook IDs with setup/call/teardown, raw JUnit and exact source snapshot/private postrun hashes. Stop on any RED/drift, preserve partials, never synthesize missing hook/XML.",
  "After all complete compare unique/disjoint43+4 node sets against original47 for each ARMleg. This is a two-cohort union, not a single47 run or four-new-green epoch. AMD47x2 remains its original proven epoch; original ARM45partial is not donated.",
 ],
 "time_budget_distinction":"Host300s limits test-process execution. The original production VAULT_LOCK_WAIT_NS remains5000000000; no retry loop or deadline implementation is added, and no change to that product policy is authorized.",
 "honest_remaining_risk":"Global4 still includes all four complete full-tree scans and might itself exceed300s. Static inspection and raw45prefix cannot promise completion. If it times out, preserve a new RED; root may separately review splitting those unchanged four test functions into individual hard300 subprocesses. No automatic retry, increased cap, source optimization, dropped check or imported old partial credit.",
 "source_epoch_vs_future_actual_docs":"The private981 snapshot remains the accepted ab154 filtered source epoch. Root may now checkpoint HF/SAME2 after whole2 closure; a later harness must name its guard policy explicitly and not claim old979 actual-doc hashes still match a newer checkpoint without verifying/documenting that exact committed docs delta. Never copy tracked/ignored Claude configs into this private snapshot.",
 "execution_or_candidate_harness_changes_performed":0,"actual_source_policy_HF_SAME2_memory_git_sync_or_runtime_modified":False,
 "acceptance_limit":"No ARM completed47, current CLK policy adoption, actual timer/fullowner5s/UTC/risk/financial/current/fullR11 acceptance is conferred by this proposal.",
}
out=HERE/"ARM-continuation-split47-independent-proposal-r11-v1.json"
assert not out.exists()
out.write_bytes((json.dumps(report,indent=2)+"\n").encode())
print(json.dumps({"path":str(out),"sha256":sha(out),"NEW":43,"originalglobal":4,"four_fresh_ARM_processes_forecast_only":4,"ALL_CODE_py":len(source_stats),"SRC_CODE_py":len(src),"execution":0}))
