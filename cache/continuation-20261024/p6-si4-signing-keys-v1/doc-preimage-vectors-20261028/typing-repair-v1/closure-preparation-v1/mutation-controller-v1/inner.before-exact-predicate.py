from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))

import json,platform,subprocess,traceback
from si4_common import (BUNDLE,PAYLOAD_SHA,SOURCE_HEAD,ZIP_SHA,inventory,load,mutated_files,node_matches,normalize_recorders,payload_at,proof_documents,qualify,require,sha,source_contract,source_directories,validate_baseline,verify_pins,write_json)
SOURCE=Path("/src");WORK=Path("/work");ARCHIVE=Path("/si4-archive");CONTROL=Path("/si4-control");OUT=Path("/si4-evidence")
def main():
 require(len(sys.argv)==5,"qualified runtime/ZIP/control bundle args required")
 expected_python,expected_machine,expected_zip,control_json=sys.argv[1:]
 controls=json.loads(control_json);require(set(controls)==set(BUNDLE),"exact controller bundle required")
 verify_pins(CONTROL,controls)
 manifest,source,gate=source_contract(ARCHIVE);require(source.resolve()==(ARCHIVE/"source").resolve(),"archive source path differs")
 require(inventory(SOURCE,gate.PRUNED_DIRECTORIES)==manifest["files"],"official readonly /src differs")
 baseline=validate_baseline(CONTROL,ARCHIVE)
 payload,selectors=payload_at(CONTROL)
 result={"status":"RUNNING","head":SOURCE_HEAD,"source_zip_sha256":ZIP_SHA,"payload_sha256":PAYLOAD_SHA,"source_manifest_sha256":sha((ARCHIVE/"manifest.json").read_bytes()),"source_pins":1546,"python":sys.version.split()[0],"machine":platform.machine(),"platform":sys.platform,"expected_python":expected_python,"expected_machine":expected_machine,"network":"none","legs":[],"native_trials_executed":0}
 pristine=None;code=1
 try:
  require(sys.platform=="linux"and sys.version.split()[0]==expected_python==baseline["python"]and platform.machine()==expected_machine==baseline["machine"],"qualified Linux runtime differs")
  require(expected_zip==ZIP_SHA,"qualified ZIP argument differs")
  pristine=inventory(WORK,gate.PRUNED_DIRECTORIES);require(pristine==manifest["files"],"scratch initial source inventory must be exact; no extra files allowed")
  directories=source_directories(WORK,gate.PRUNED_DIRECTORIES)
  def identity(expected):
   verify_pins(CONTROL,controls);proof_documents(CONTROL)
   require(sha((ARCHIVE/"source.zip").read_bytes())==expected_zip==ZIP_SHA,"immutable source ZIP drift")
   require(inventory(SOURCE,gate.PRUNED_DIRECTORIES)==manifest["files"],"immutable source drift")
   require(inventory(WORK,gate.PRUNED_DIRECTORIES)==expected,"scratch source/inverse identity drift")
   require(source_directories(WORK,gate.PRUNED_DIRECTORIES)==directories,"scratch directory inventory drift")
  def trial(name,tests,expected=None,kill=False,predicate=None,leg="B"):
   expected_inventory=pristine if not kill else expected[1];identity(expected_inventory)
   report_path=OUT/(name+".official.json");observe_path=OUT/(name+".observation.json")
   # Explicit frozen full-gate config is the same for baseline, mutant and restoration.
   command=gate.leg_command(str(report_path),["-c","pyproject.toml","-p","strict_plugin","--si4-observation="+str(observe_path),*tests])
   command[1:1]=["-B","-X","pycache_prefix=/scratch/si4-fresh-"+name]
   environment=gate.child_environment({**gate.LEG_ENVIRONMENTS[leg],"PYTHONPATH":"/si4-control","PYTHONDONTWRITEBYTECODE":"1","PYTHONPYCACHEPREFIX":"/scratch/si4-pyc-"+name})
   result["native_trials_executed"]+=1
   with(OUT/(name+".log")).open("wb")as handle:
    done=subprocess.run(command,cwd=WORK,env=environment,stdout=handle,stderr=subprocess.STDOUT,timeout=900,check=False)
   require(report_path.is_file()and observe_path.is_file(),"missing official/control recorder")
   report,observation=normalize_recorders(load(report_path),load(observe_path),expected_inventory)
   require(observation["pytest_root"]=="."and observation["pytest_config"]["path"]=="pyproject.toml","all trials require exact full-gate pytest config/root")
   write_json(OUT/(name+".canonical.official.json"),report);write_json(OUT/(name+".canonical.observation.json"),observation)
   if expected is None:
    expected_ids=observation["collected"]
    require(all(any(node_matches(n,selector)for selector in tests)for n in expected_ids)and all(any(node_matches(n,selector)for n in expected_ids)for selector in tests),"selected baseline identity differs")
   else:expected_ids=expected[0]
   problems=qualify(report,observation,done.returncode,expected_ids,kill=kill)
   if kill:
    failed=[call for call in observation["calls"]if call["outcome"]=="failed"]
    if any(call.get("predicate")!=predicate for call in failed):problems.append("failed CALL is not exact declared causal predicate")
   record={"name":name,"leg":leg,"selectors":tests,"expected_node_ids":sorted(expected_ids),"pytest_exit":done.returncode,"outcomes":report["outcomes"],"problems":problems,"required_call_failure_predicate":predicate,"official_sha256":sha(report_path.read_bytes()),"observation_sha256":sha(observe_path.read_bytes()),"log_sha256":sha((OUT/(name+".log")).read_bytes())}
   write_json(OUT/(name+".qualified.json"),record);identity(expected_inventory)
   require(not problems,name+": "+"; ".join(problems))
   return record
  first_ids=None
  for leg in ("A","B"):
   leg_result={"leg":leg,"mutations":[]};result["legs"].append(leg_result);write_json(OUT/"result.json",result)
   baseline_record=trial(leg+"-baseline",selectors,leg=leg);leg_result["baseline"]=baseline_record;baseline_ids=baseline_record["expected_node_ids"]
   if first_ids is None:first_ids=baseline_ids
   else:require(baseline_ids==first_ids,"A/B baseline node scope differs")
   for item in payload["candidates"]:
    identity(pristine);changes=mutated_files(SOURCE,item)
    originals={name:(WORK/name).read_bytes()for name in changes}
    expected_inventory={**pristine,**{name:sha(data)for name,data in changes.items()}}
    expected_ids=[node for node in baseline_ids if node_matches(node,item["selector"])]
    require(bool(expected_ids),"mutant literal selector collected no baseline node")
    record={"id":item["id"],"killed":False,"mutated_files":{name:sha(data)for name,data in changes.items()}}
    leg_result["mutations"].append(record)
    try:
     for name,data in changes.items():
      (WORK/name).write_bytes(data)
      saved=OUT/"mutant-sources"/item["id"]/name;saved.parent.mkdir(parents=True,exist_ok=True)
      if saved.exists():require(saved.read_bytes()==data,"saved exact mutant source differs")
      else:saved.write_bytes(data)
     record["trial"]=trial(leg+"-"+item["id"],[item["selector"]],(expected_ids,expected_inventory),kill=True,predicate=item["required_call_failure_predicate"],leg=leg)
     record["killed"]=True
    finally:
     for name,data in originals.items():(WORK/name).write_bytes(data)
     identity(pristine);record["restored_all_source_exact"]=True;write_json(OUT/"result.json",result)
    print("SI4-MUTATION "+leg+" "+item["id"]+" exact causal CALL-killed/restored",flush=True)
   leg_result["restored_baseline"]=trial(leg+"-restored",selectors,(baseline_ids,pristine),leg=leg);write_json(OUT/"result.json",result)
  require(result["native_trials_executed"]==48 and len(result["legs"])==2 and all(len(leg["mutations"])==22 and all(m["killed"]for m in leg["mutations"])for leg in result["legs"]),"exact22x2 campaign incomplete")
  result["status"]="STRICT_SI4_22X2_LEGS_GREEN";code=0
 except BaseException as error:
  result.update(status="RED_OR_UNQUALIFIED",failure_type=type(error).__name__,failure=str(error));(OUT/"controller-failure.log").write_text(traceback.format_exc(),encoding="utf-8")
 finally:
  try:
   verify_pins(CONTROL,controls);validate_baseline(CONTROL,ARCHIVE)
   require(sha((ARCHIVE/"source.zip").read_bytes())==expected_zip==ZIP_SHA,"final immutable ZIP differs")
   result["source_zip_before_after_exact"]=True
   require(inventory(SOURCE,gate.PRUNED_DIRECTORIES)==manifest["files"],"final readonly source differs")
   if pristine is not None:require(inventory(WORK,gate.PRUNED_DIRECTORIES)==pristine,"final scratch restoration differs")
   result["final_source_and_scratch_identity_exact"]=True
  except BaseException as error:
   result.update(status="RED_OR_UNQUALIFIED",identity_failure=str(error));code=1
  write_json(OUT/"result.json",result);print("SI4-CONTROLLER-RESULT "+json.dumps(result),flush=True)
 return code
if __name__=="__main__":raise SystemExit(main())
