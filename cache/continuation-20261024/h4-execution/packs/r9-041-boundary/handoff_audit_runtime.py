"""Read retained041 baseline/mutant/restored artifacts; no project imports or execution."""
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT=Path(__file__).resolve().parents[5]
H4=ROOT/".cache/continuation-20261024/h4-execution"
PACK=H4/"packs/r9-041-boundary"
RUN=H4/"runs/R9-041-BOUNDARY"
ARCHIVE=ROOT/".cache/continuation-20261024/linux-archives/P4-H4-041-BOUNDARY"
OLD=ROOT/".cache/continuation-20261024/linux-archives/P4-RESIDUAL-CLOSURE"
load=lambda p:json.loads(p.read_text(encoding="utf-8"))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def audit():
 launcher=H4/"launchers/R9-041-BOUNDARY-result.json"
 if not launcher.exists() or not (RUN/"results.json").exists():
  raise SystemExit("Terminal041 artifacts unavailable; no receipt written")
 cat=load(PACK/"catalogue.json"); manifest=load(ARCHIVE/"manifest.json"); prior=load(OLD/"manifest.json")
 result=load(RUN/"results.json"); host=load(RUN/"host-result.json"); request=load(RUN/"host-request.json")
 assert cat["source_head"]==manifest["head"]==result["source_head"]=="cef0f2a9ab1b2dae56a2bbc97db867409796cc79"
 assert sha(ARCHIVE/"manifest.json")==cat["source_manifest_sha256"]
 assert manifest["archive_sha256"]==cat["source_archive_sha256"]=="95a2647d0551cd2a45243942f40bc9ba03394bd4591dac6a2762fc59a17e951b"
 assert sha(PACK/"catalogue.json")==result["catalogue_sha256"]==request["catalogue_sha256"]
 assert result["bundle_sha256"]==request["bundle_sha256"] and result["bundle_sha256"].startswith("937b07a")
 inv=manifest["files"]; assert len(inv)==1257
 assert inv==request["source_files_before"]==host["source_files_after"]==result["private_postinstall_inventory"]
 assert {k:v for k,v in inv.items() if k.startswith("src/")}=={k:v for k,v in prior["files"].items() if k.startswith("src/")}
 assert result["source_unchanged"] and result["private_fully_restored"] and host["source_unchanged"]
 assert host["inner"]==result and not host["timed_out"] and host["error"] is None
 assert result["completed_selected_rows"] and result["summary"]=={"KILLED_CANDIDATE":1}
 assert len(cat["mutations"])==len(result["baselines"])==len(result["results"])==1
 row=cat["mutations"][0]; item=result["results"][0]; baseline=next(iter(result["baselines"].values())); restored=item["restored_recheck"]
 assert row["id"]==item["id"]=="H4-R9-R9-M02-041" and row["recheck_restored"] is True
 assert item["mutant_sha256"]=="e98024d1b622668b2d4df1e7922cc8fbec3f8628b7a2871bb8a7ba168be7c83f"
 assert row["base_sha256"]==item["base_sha256"]==inv[row["path"]]
 assert item["byte_exact_restored"] and item["whole_private_inventory_restored"]
 recovery=load(next(RUN.glob("row-H4-R9-R9-M02-041-*.recovery.json")))
 assert recovery["restored"] and recovery["whole_inventory_restored"] and recovery["original_sha256"]==item["base_sha256"]
 assert sha(RUN/recovery["backup"])==sha(ARCHIVE/"source"/row["path"])==item["base_sha256"]
 assert load(next(RUN.glob("row-H4-R9-R9-M02-041-*.restored-recheck.json")))==restored
 proofs=[]; trials=[]
 for label,entry,mutated in [("baseline",baseline,False),("mutant",item,True),("restored",restored,False)]:
  proof=load(RUN/entry["import_proof"]); assert proof==entry["proof"]
  assert proof["configured"] and proof["finished"] and not proof["integrity_errors"] and not entry["unexpected_live_processes"]
  assert proof["pid"]==entry["pid"] and proof["cwd"]=="/work" and proof["executable"]=="/opt/venv/bin/python"
  assert proof["platform"]=="linux" and proof["machine"]=="x86_64" and proof["version"]=="3.14.8"
  assert proof["hash_seed"]=="1" and proof["utf8_mode"]==1
  assert proof["profile"]=={"database_is_none":True,"deadline_is_none":True,"derandomize":True,"max_examples":500,"name":"gate"}
  assert proof["bytecode_before_imports"]==proof["bytecode_after_tests"]==[]
  expected=dict(inv)
  if mutated:expected[row["path"]]=item["mutant_sha256"]
  for origins in [proof["module_origins_before"],proof["module_origins"]]:
   for origin in origins.values():
    assert origin["path"].startswith("/work/") and origin["sha256"]==expected[origin["path"][6:]]
  assert proof["target_before"]==proof["target_after"] and proof["target_before"]["sha256"]==expected[row["path"]]
  child_request=load(RUN/entry["command"][2].split("/")[-1])
  assert child_request["expected_private_inventory"]==expected and child_request["target"]["sha256"]==expected[row["path"]]
  xml=ET.parse(RUN/entry["junit_file"]).getroot(); cases=list(xml.iter("testcase")); assert len(cases)==3
  assert all(t.find("error") is None and t.find("skipped") is None for t in cases)
  failures=sum(t.find("failure") is not None for t in cases)
  if mutated:
   assert entry["exit"]==1 and entry["status"]=="KILLED_CANDIDATE" and failures==1
   assert entry["gate"]["outcomes"]=={"passed":2,"failed":1}
   failed=proof["failures"]; assert len(failed)==1
   f=failed[0]; assert f["when"]=="call" and f["actual_assertion"] and f["exception_type"]=="AssertionError"
   assert f["nodeid"]==row["primary_nodes"][0]+"[0]" and "LIQUIDITY_UNKNOWN" in f["longrepr"]
  else:
   assert entry["exit"]==0 and entry["status"]=="BASELINE_PASS" and failures==0 and not proof["failures"]
   assert entry["gate"]["outcomes"]=={"passed":3}
  proofs.append(proof)
  trials.append({"stage":label,"pid":entry["pid"],"exit":entry["exit"],"passed":3-failures,"failed":failures,"origins":len(proof["module_origins"]),"target_sha256":expected[row["path"]]})
 assert len({x["pid"] for x in proofs})==3
 assert proofs[0]["collected_nodeids"]==proofs[1]["collected_nodeids"]==proofs[2]["collected_nodeids"]
 assert proofs[0]["effective_test_settings"]==proofs[1]["effective_test_settings"]==proofs[2]["effective_test_settings"]
 out={"status":"RAW041_AUDIT_COMPLETE_MANUAL_TRACE_REVIEW_PENDING","issues":[],"source_head":result["source_head"],"source_files":1257,"catalogue_sha256":result["catalogue_sha256"],"bundle_sha256":result["bundle_sha256"],"source_manifest_sha256":sha(ARCHIVE/"manifest.json"),"source_archive_sha256":manifest["archive_sha256"],"production_source_unchanged_from043":True,"trials":trials,"distinct_cases":3,"case_executions":9,"execution_passes":8,"execution_assertion_failures":1,"actual_failure":proofs[1]["failures"][0],"same_collection_profile_settings":True,"restored_original_target_hash_verified":True,"source_and_private1257_restored":True,"prior041_survivor":"04315PASS retained0credit; not overwritten","prior129":"Not rerun; reuse only unchanged witness scope already reviewed","H4_credit":0,"phase_acceptance":False,"raw_artifact_sha256":{p.name:sha(p) for p in sorted(RUN.iterdir()) if p.is_file()},"reviewer_runtime":"Read retained JSON/XML/raw proofs only; no pytest/mutant/projectimport/Docker/source/Git."}
 output=PACK/"handoff-runtime-review.json"; output.write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")
 print(json.dumps({"status":out["status"],"sha256":sha(output),"trials":trials}))

if __name__=="__main__":audit()
