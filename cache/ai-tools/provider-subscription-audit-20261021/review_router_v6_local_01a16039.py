"""Independent local saved-metadata audit only: no SSH, vendor, suite or source edits."""
import hashlib
import importlib.util
import json
from decimal import Decimal
from pathlib import Path
import sys

root=Path(__file__).resolve().parent
source=root/"candidates-v6-startup-v2/install_verified_dsh.py"
source_sha="6c8320e145e48349134ad668d6bce5e6c0f8708010fd55b80fa5c587a3dbce6f"
sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
read=lambda path:json.loads(path.read_bytes())
canonical=lambda value:(json.dumps(value,sort_keys=True,allow_nan=False)+"\n").encode()
names=("router-v6-startup-status-poll3.json","router-v6-terminal-identity-final1.json","router-v6-completed-sample-analysis-01a16039.json","router-v6-post-failure-resources-snapshot1.json")
pins={name:sha(root/name) for name in names}
assert pins[names[0]]=="b291ae877ea466558180ad1129e881886178f57509ba890f09c89c70a71be1f7"
assert pins[names[1]]=="ac40ec350fa0179d944994c2dfa30b84dd7ba786a757763dcfc1bb8f0df900da"
assert pins[names[2]].startswith("9879766c")
status,identity,analysis,resources=(read(root/name) for name in names)
for observation in (status,identity,resources):
    assert observation["exit"]==0 and observation["job_launch_performed"] is False and observation["router_file_writes"] is False
    assert observation["account_files_read"] is False and observation["model_calls"]==0 and observation["vendor_launches"]==0
    assert observation["stderr_bytes_captured"]==0 and observation["stderr_sha256"]==hashlib.sha256(b"").hexdigest()
    encoded=canonical(observation["result"])
    assert len(encoded)==observation["stdout_bytes_captured"]<=32768
    assert hashlib.sha256(encoded).hexdigest()==observation["stdout_sha256"]
value=status["result"]
native=identity["result"]
raw=canonical(value)
assert len(raw)==7635 and hashlib.sha256(raw).hexdigest()=="01858dfdc0704f5dc837c1373ecc54bfc5902cd746b37515d83ffa08ae674531"
jobrow=native["records"]["job.json"]
workerrow=native["records"]["worker.json"]
resultrow=native["records"]["result.json"]
for row in (jobrow,workerrow):
    encoded=canonical(row["value"])
    assert len(encoded)==row["size"] and hashlib.sha256(encoded).hexdigest()==row["sha256"]
for row in (jobrow,workerrow,resultrow):
    assert row["mode"]=="0o600" and row["uid"]==1000
assert resultrow["sha256"]==status["stdout_sha256"] and resultrow["size"]==7635
assert all(value[k]==item for k,item in resultrow["identity_summary"].items())
owner=jobrow["value"]
assert value["job_id"]==owner["job_id"]==workerrow["value"]["job_id"]==analysis["job_id"]=="afae0fdc9dc141bfa5d435dc7fc0333f"
assert value["source_sha256"]==owner["source_sha256"]==native["sources"]["v6"]["sha256"]==analysis["source_sha256"]==source_sha
assert native["sources"]["v6"]["size"]==95943
assert value["status"]=="JOB_FAILED" and value["error"]=="TimeoutExpired" and value["operation"]=="diagnostic" and value["phase"]=="vendor-version"
assert value["diagnostic"] is None and value["verification"] is None and value["install"] is None and value["installed"] is False
assert value["purpose"]=="startup-diagnostic" and value["install_budget_seconds"]==900 and value["verification_budget_seconds"]==90
assert native["lock_free"]=={"v1":True,"v5":True,"v6":True} and native["prefix_absent"] is True and native["launcher_absent"] is True
fixture=read(root/"candidates-v6-startup-v2/previous-records.json")
expected_sources={"v1":("fe6ef143bb4bc8df9f7eab175fa9b013b73e90b40caa0b6a2440bc0d5420bedf",41753),"v5":("7188ab7141132a61a6e0c1341b84d608acc96ab46b43e737f742aa067cd97529",53244)}
for epoch,(digest,size) in expected_sources.items():
    row=native["sources"][epoch]
    assert row["sha256"]==digest and row["size"]==size and row["mode"]=="0o644" and row["uid"]==1000
    assert native["historical"][epoch]["exact_pinned_source_and_records_unchanged"] is True
    for name,previous in fixture[epoch].items():
        row=native["historical"][epoch]["records"][name]
        assert row["sha256"]==previous["sha256"] and row["size"]==previous["size"] and row["mode"]=="0o600" and row["uid"]==1000
assert native["sources"]["v6"]["mode"]=="0o644" and native["sources"]["v6"]["uid"]==1000
assert sha(source)==source_sha
# The complete module was read in the preceding source review. Top level defines
# stdlib helpers/constants only; __main__ is false. No candidate action is called.
spec=importlib.util.spec_from_file_location("v6_saved_metadata_peer_01a16039",source)
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)
assert module.terminal_valid(value,owner)
assert module.diagnostic_failure_metadata_valid(value["probe_diagnostics"])
probe,=value["probe_diagnostics"]
assert module.diagnostic_samples_valid(probe["samples"])
assert sha(source)==source_sha
assert probe["status"]=="failed" and probe["check"]=="version" and probe["cap_seconds"]==probe["effective_timeout_seconds"]==15
assert probe["elapsed_seconds"]==15.005 and probe["child"]==analysis["child_cleanup"]
assert probe["child"]["stage"]=="drain" and probe["child"]["reaped"] is True and probe["child"]["cleanup_error"] is None and probe["child"]["returncode"]==-9
assert probe["child"]["stdout_bytes"]==probe["child"]["stderr_bytes"]==0
rows=probe["samples"]
assert len(rows)==5 and [row["slot"] for row in rows]==[0,1,3,7,12]
assert len(json.dumps(rows,allow_nan=False).encode())<=16384
assert all(row["available"] is True and row["counter_scope"]=="observed-thread-only" for row in rows)
assert all(len(row["threads"])<=4 and row["directory_entries_examined"]<=5 for row in rows)
anchor={(row["pid"],row["uid"],row["start_ticks"],row["boot_id"]) for row in rows}
assert len(anchor)==1
assert all(row["clock_ticks_per_second"]==100 for row in rows)
assert rows[0]["reported_threads"]==1 and len(rows[0]["threads"])==1 and rows[0]["directory_partial"] is False and rows[0]["threads_partial"] is False
assert all(row["reported_threads"]==6 and len(row["threads"])==4 and row["directory_entries_examined"]==5 and row["directory_partial"] is True and row["threads_partial"] is True for row in rows[1:])
leaders=[]
for row,summary in zip(rows,analysis["samples"],strict=True):
    leader=next(thread for thread in row["threads"] if thread["tid"]==row["pid"])
    assert all(thread.get("pgid")==row["pid"] and thread.get("sid")==row["pid"] for thread in row["threads"])
    assert leader["start_ticks"]==row["start_ticks"] and row["elapsed_seconds"]<probe["elapsed_seconds"]
    expected={"slot":row["slot"],"elapsed_seconds":row["elapsed_seconds"],"reported_threads":row["reported_threads"],"directory_partial":row["directory_partial"],"threads_partial":row["threads_partial"],"observed_threads":len(row["threads"]),"leader":leader}
    assert summary==expected
    leaders.append(leader)
assert [leader["state"] for leader in leaders]==["R","D","D","D","D"]
assert all(leader["user_ticks"]==0 for leader in leaders) and [leader["system_ticks"] for leader in leaders]==[0,2,2,2,2]
assert all(leader["major_faults"]==0 for leader in leaders)
assert leaders[0]["wchan"]=="ZERO" and all(leader["wchan"]=="OTHER" and leader["syscall"]==-1 for leader in leaders[1:])
assert rows[0]["boot_id"]==workerrow["value"]["identity"]["boot_id"]
assert rows[0]["pid"]!=workerrow["value"]["identity"]["pid"]
phases={row["phase"]:Decimal(str(row["elapsed_seconds"])) for row in value["phases"]}
acquire=phases["wheel-extract"]-phases["wheel-acquire"]
extract=phases["vendor-version"]-phases["wheel-extract"]
assert acquire==Decimal("0.381") and extract==Decimal("442.389")
assert Decimal(str(analysis["wheel_acquisition_seconds"]))==acquire and Decimal(str(analysis["extraction_to_version_phase_seconds"]))==extract
before=probe["resources_before"]["counters"]["children"]
after=probe["resources_after"]["counters"]["children"]
cpu={name:Decimal(str(after[field]))-Decimal(str(before[field])) for name,field in (("user","ru_utime"),("system","ru_stime"))}
assert cpu=={"user":Decimal("0.0"),"system":Decimal("0.035636")}
assert all(Decimal(str(analysis["children_rusage_delta_seconds"][key]))==value for key,value in cpu.items())
assert analysis["input_pins"]=={names[0]:pins[names[0]],names[1]:pins[names[1]]} and analysis["result_bytes"]==7635 and analysis["result_sha256"]==resultrow["sha256"]
resource=resources["result"]
assert resource["status"]=="POST_FAILURE_RESOURCE_OBSERVATIONS_ONLY" and resource["pid_inspection"] is False
snapshots=resource["snapshots"]
assert len(snapshots)==2 and snapshots[1]["monotonic_seconds"]>snapshots[0]["monotonic_seconds"]
assert resources["started_utc"]>status["started_utc"] and resources["started_utc"]>identity["started_utc"]
assert all(s["memory"]["events"]=={"high":23651,"low":0,"max":0,"oom":0,"oom_kill":0} for s in snapshots)
assert all(s["memory"]["memory.current"]<s["memory"]["memory.high"]==12884901888 and s["memory"]["memory.max"]==15032385536 for s in snapshots)
assert all(s["memory"]["stat"]["file"]==10750885888 for s in snapshots)
assert all(all(value=={"unavailable":"FileNotFoundError"} for value in s["pressure"].values()) for s in snapshots)
assert all(all(f["filesystem_type"]=="ext4" and (f["device_major"],f["device_minor"])==(259,0) and f["available_bytes"]>739000000000 for f in s["filesystems"].values()) for s in snapshots)
assert all(s["cpu"]["nr_throttled"]==0 and s["cpu"]["throttled_usec"]==0 for s in snapshots)
report={"status":"CLEAR_EXACT_SAVED_TERMINAL_METADATA_AND_LIMITED_INTERPRETATION_CAUSE_UNKNOWN","reviewer":"worker_failure_review / 01a16039","input_pins":pins,"source_sha256":source_sha,"job_id":owner["job_id"],"canonical_terminal":{"bytes":7635,"sha256":resultrow["sha256"],"status":"JOB_FAILED","phase":"vendor-version","error":"TimeoutExpired","installed":False,"install":None},"identity":{"source_mode_uid":"0644/1000 exact;95943 bytes6c","job_worker_result":"0600/1000;canonical job422/worker193/result7635 hashes agree","old_v1_v5_sources_and_six_records":"EXACT pinned hashes/sizes/modes/UID","three_locks_free":True,"prefix_launcher_absent":True,"worker_identity":"saved worker record only, never treated as live; version child PID is a distinct identity"},"pure_local_validation":{"module_sha_before_after":source_sha,"terminal_valid":True,"diagnostic_failure_metadata_valid":True,"shared_diagnostic_samples_valid":True,"candidate_action_functions_called":[],"module_import":"Explicitly authorized stdlib-only top-level import after full source review; __main__ false; only three pure metadata predicates called","suite_or_vendor_or_SSH_calls":0},"observations":{"samples":5,"slots":[0,1,3,7,12],"leader_states":["R","D","D","D","D"],"leader_user_ticks":[0,0,0,0,0],"leader_system_ticks":[0,2,2,2,2],"clock_ticks_per_second":100,"first_observed_threads":1,"later_reported_threads":6,"later_observed_threads":4,"later_task_entries_examined":5,"later_directory_and_threads_partial":True,"wchan":"ZERO then OTHER, raw unknown channels intentionally absent","syscall":"RUNNING then -1 for leader; numeric values left uninterpreted","child":"15.005s drain TimeoutExpired;0stdout/0stderr;reaped true;SIGKILL returncode-9;cleanup_error null","children_rusage_delta_seconds":{"user":0.0,"system":0.035636},"wheel_acquisition_phase_difference_seconds":0.381,"wheel_extract_to_version_phase_difference_seconds":442.389},"post_failure_resources":{"scope":"Later saved metadata, not a concurrent trace of the failed extraction/version phase","sample_interval_seconds":round(snapshots[1]["monotonic_seconds"]-snapshots[0]["monotonic_seconds"],6),"memory_current_bytes":[s["memory"]["memory.current"] for s in snapshots],"memory_high_bytes":12884901888,"memory_max_bytes":15032385536,"file_cache_stat_bytes":10750885888,"high_event_counter":23651,"high_counter_delta_in_post_failure_interval":0,"max_oom_oomkill_counters":0,"pressure_files":"unavailable, not zero pressure","filesystem":"all three known paths ext4 same259:0,>739GB available; free space is not a latency/throughput proof","cpu":"post-failure cgroup throttling counters0, not target-process or during-probe attribution"},"interpretation_review":{"root_analysis_derived_fields":"EXACT against local inputs","D":"Consistent with the root-cited kernel proc definition of uninterruptible wait. Only four instants for the observed leader are proven; no continuity or resource identity inferred.","low_cpu":"Small observed leader ticks and reaped-children rusage delta are supported; no sum of all six threads or proof of a particular blocking cause.","extraction":"442.389s is the difference between recorded wheel-extract and vendor-version phase starts; it includes that phase's bounded verification/extraction work and does not isolate disk throughput.","memory_high":"Cumulative high events and large file-cache stat are observations. Current memory is below high during the later two snapshots and high count is unchanged over their interval; neither proves nor disproves throttling at the earlier failure.","causal_conclusion":"NOT_ESTABLISHED","not_established":["exact wait channel","which storage/memory/kernel resource caused waiting","causal relation to SSH interruptions","OOM or storage-full cause","remedy or installation/readiness"]},"authority":{"new_router_commands":0,"relaunches":0,"account_model_actions":0,"source_manifest_tracked_docs_memory_changes":False,"only_new_cache_audit_script_and_receipt":True}}
target=root/"router-v6-terminal-peer-review-worker-01a16039.json"
with target.open("x",encoding="utf-8",newline="\n") as stream:
    stream.write(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
print(json.dumps({"receipt":target.name,"sha256":sha(target),"status":report["status"],"input_pins":pins},sort_keys=True))
