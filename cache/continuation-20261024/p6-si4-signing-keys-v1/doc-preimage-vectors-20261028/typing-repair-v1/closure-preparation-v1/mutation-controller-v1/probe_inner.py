from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))

import json,platform,subprocess,traceback
from si4_common import (PAYLOAD_SHA,SOURCE_HEAD,ZIP_SHA,inventory,load,mutated_files,normalize_recorders,payload_at,proof_documents,qualify,require,sha,source_contract,source_directories,validate_baseline,verify_pins,write_json)
CONTROL=Path("/si4-control");ARCHIVE=Path("/si4-archive");SOURCE=Path("/src");WORK=Path("/work");OUT=Path("/si4-evidence")

def telemetry_parity(facts,observation,report,code,name,expected_ids):
 require(type(facts.get("exit_status"))is int and facts["exit_status"]==code==report["exit_status"]==observation["exit_status"],"telemetry/native/official/control exit mismatch")
 require(facts.get("phase")==name,"telemetry trial phase label mismatch")
 mapping=observation["raw_to_canonical"]
 require(set(observation["collected"])==set(expected_ids),"telemetry expected collected IDs differ")
 result=json.loads(json.dumps(facts))
 seen=set();calls={call["id"]:call["outcome"]for call in observation["calls"]}
 require(len(calls)==len(observation["calls"])==len(expected_ids),"telemetry control call inventory differs")
 for phase in result.get("phases",[]):
  raw=phase.get("id");require(raw in mapping,"telemetry raw node missing exact origin")
  node=mapping[raw];when=phase.get("phase")
  require(node in expected_ids and when in {"setup","call","teardown"}and(node,when)not in seen,"telemetry node/phase inventory mismatch")
  seen.add((node,when));phase["raw_id"]=raw;phase["id"]=node
  if when=="call":require(phase.get("outcome")==calls[node],"telemetry/control CALL outcome mismatch")
  else:require(phase.get("outcome")=="passed","telemetry setup/teardown notpassed")
 require(seen=={(node,when)for node in expected_ids for when in ("setup","call","teardown")},"telemetry exact setup/CALL/teardown coverage missing")
 result["raw_to_canonical"]=mapping
 return result

def main():
 require(len(sys.argv)==2,"exact probe bundle required");controls=json.loads(sys.argv[1]);verify_pins(CONTROL,controls)
 manifest,archive_source,gate=source_contract(ARCHIVE);baseline=validate_baseline(CONTROL,ARCHIVE);payload,_=payload_at(CONTROL)
 item=next(x for x in payload["candidates"]if x["id"]=="M21_BATCH_DOUBLE_PUBLICATION");policy=load(CONTROL/"probe-policy.json");require(policy["candidate"]==item,"original M21 changed")
 require(sys.platform=="linux"and sys.version.split()[0]==baseline["python"]and platform.machine()==baseline["machine"],"qualified probe runtime required")
 pristine=inventory(WORK,gate.PRUNED_DIRECTORIES);require(pristine==manifest["files"],"probe scratch source differs")
 directories=source_directories(WORK,gate.PRUNED_DIRECTORIES)
 result={"status":"RUNNING_ONE_M21_PROBE","head":SOURCE_HEAD,"ZIP":ZIP_SHA,"catalog_sha256":PAYLOAD_SHA,"python":sys.version.split()[0],"machine":platform.machine(),"platform":sys.platform,"native_trials_executed":0,"one_M21_mutant_trial":True,"strict_acceptance_exit":1,"exception_acceptance":False}
 code=1
 def identity(expected):
  verify_pins(CONTROL,controls);proof_documents(CONTROL)
  require(sha((ARCHIVE/"source.zip").read_bytes())==ZIP_SHA,"probe immutable ZIP drift")
  require(inventory(SOURCE,gate.PRUNED_DIRECTORIES)==manifest["files"]and inventory(archive_source,gate.PRUNED_DIRECTORIES)==manifest["files"],"probe readonly source differs")
  require(inventory(WORK,gate.PRUNED_DIRECTORIES)==expected and source_directories(WORK,gate.PRUNED_DIRECTORIES)==directories,"probe scratch/inverse differs")
 def trial(name,expected,kill=False):
  identity(expected)
  official=OUT/(name+".official.json");observation=OUT/(name+".observation.json");telemetry=OUT/(name+".telemetry.json")
  command=gate.leg_command(str(official),["-c","pyproject.toml","-p","probe_observer","--si4-observation="+str(observation),"--si4-probe-telemetry="+str(telemetry),"--si4-probe-phase="+name,item["selector"]])
  command[1:1]=["-B","-X","pycache_prefix=/scratch/si4-M21-"+name]
  environment=gate.child_environment({**gate.LEG_ENVIRONMENTS["B"],"PYTHONPATH":"/si4-control","PYTHONDONTWRITEBYTECODE":"1","PYTHONPYCACHEPREFIX":"/scratch/si4-M21-pyc-"+name})
  result["native_trials_executed"]+=1
  with(OUT/(name+".log")).open("wb")as handle:done=subprocess.run(command,cwd=WORK,env=environment,stdout=handle,stderr=subprocess.STDOUT,timeout=900,check=False)
  require(official.is_file()and observation.is_file()and telemetry.is_file(),"missing probe official/control/telemetry recorder")
  report,observed=normalize_recorders(load(official),load(observation),expected)
  require(observed["pytest_root"]=="."and observed["pytest_config"]["path"]=="pyproject.toml","probe fullgate config/root required")
  expected_ids=[item["selector"]]
  problems=qualify(report,observed,done.returncode,expected_ids,kill=kill,predicate=item["required_call_failure_predicate"]if kill else None)
  facts=telemetry_parity(load(telemetry),observed,report,done.returncode,name,expected_ids)
  require(not facts["observer_errors"],"probe telemetry observer failed")
  require(all(event["source"]["matches_expected_trial_source"]for event in facts["events"]),"probe event source SHA differs")
  require(all(frame["matches_expected_trial_source"]for phase in facts["phases"]for frame in phase.get("project_traceback",[])),"probe traceback source SHA differs")
  if not kill:require(not problems,"probe same-witness calibration failed:"+",".join(problems))
  write_json(OUT/(name+".canonical.official.json"),report);write_json(OUT/(name+".canonical.observation.json"),observed);write_json(OUT/(name+".canonical.telemetry.json"),facts)
  identity(expected)
  return {"phase":name,"pytest_exit":done.returncode,"outcomes":report["outcomes"],"strict_problems":problems,"official_sha256":sha(official.read_bytes()),"observation_sha256":sha(observation.read_bytes()),"telemetry_sha256":sha(telemetry.read_bytes()),"log_sha256":sha((OUT/(name+".log")).read_bytes()),"telemetry":facts}
 try:
  result["pristine"]=trial("pristine",pristine);result["pristine_pass"]=True
  changes=mutated_files(SOURCE,item);originals={name:(WORK/name).read_bytes()for name in changes};expected={**pristine,**{name:sha(data)for name,data in changes.items()}}
  try:
   for name,data in changes.items():(WORK/name).write_bytes(data)
   result["mutant"]=trial("mutant",expected,kill=True)
  finally:
   for name,data in originals.items():(WORK/name).write_bytes(data)
   identity(pristine);result["mutant_source_restored_exact"]=True
  result["restored"]=trial("restored",pristine);result["restored_pass"]=True
  require(result["native_trials_executed"]==3,"probe expanded beyond three processes")
  facts=result["mutant"]["telemetry"]
  calls=[phase for phase in facts["phases"]if phase["phase"]=="call"and phase["id"]==item["selector"]]
  result["predicted_fixed_refusal_observed"]=len(calls)==1 and calls[0].get("is_predicted_fixed_exception")is True and calls[0].get("message_matches_prediction")is True
  result["strict_qualifier_problems"]=result["mutant"]["strict_problems"]
  if not result["strict_qualifier_problems"]:
   result["status"]="STRICT_SINGLE_B_M21_ASSERTION_KILL";code=0
  else:result["status"]="UNQUALIFIED_SINGLE_M21_DIAGNOSTIC_PRESERVED_FOR_ROOT_ADJUDICATION"
 except BaseException as error:
  result.update(status="RED_OR_UNQUALIFIED_SINGLE_M21_PROBE",failure_type=type(error).__name__,failure=str(error));(OUT/"probe-failure.log").write_text(traceback.format_exc(),encoding="utf-8")
 finally:
  try:
   verify_pins(CONTROL,controls);validate_baseline(CONTROL,ARCHIVE);identity(pristine);result["final_source_and_scratch_identity_exact"]=True
  except BaseException as error:
   result.update(status="RED_OR_UNQUALIFIED_SINGLE_M21_PROBE",identity_failure=str(error));code=1
  result["strict_acceptance_exit"]=code;write_json(OUT/"probe-result.json",result);print("SI4-M21-PROBE-RESULT "+json.dumps(result),flush=True)
 return code
if __name__=="__main__":raise SystemExit(main())
