from pathlib import Path
import sys,json,hashlib,stat
sys.dont_write_bytecode=True
CONTROL=Path(__file__).resolve().parent
if len(sys.argv)!=5:raise ValueError("qualified runtime/ZIP/control arguments required")
_PREIMPORT=json.loads(sys.argv[4])
_NAMES={"controller.py","inner.py","strict_plugin.py","si4_common.py","payload.json","proofs.json","provenance.json","m21-overlay.json","ROOT-M21-exact-positive-call-adjudication.json","retained-M21-B.json","probe_observer.py","probe-policy.json","finite-source-policy.json"}
if set(_PREIMPORT)!=_NAMES or not stat.S_ISDIR(CONTROL.lstat().st_mode)or CONTROL.is_symlink():raise ValueError("exact control directory/bundle required before import")
for _name,_sha in _PREIMPORT.items():
 _path=CONTROL/_name
 if not stat.S_ISREG(_path.lstat().st_mode)or _path.is_symlink()or hashlib.sha256(_path.read_bytes()).hexdigest()!=_sha:raise ValueError("control pin/type differs before helper import")
sys.path.insert(0,str(CONTROL))
import platform,subprocess,traceback
from si4_common import (BUNDLE,PAYLOAD_SHA,SOURCE_HEAD,ZIP_SHA,exact_source_target,fast_trial_identity,inventory,load,mutated_files,node_matches,normalize_recorders,payload_at,qualify,require,sha,source_contract,source_directories,validate_baseline,verify_pins,write_json,canonical_causal,m21_facts_match,retained_B)
SOURCE=Path("/src");WORK=Path("/work");ARCHIVE=Path("/si4-archive");OUT=Path("/si4-evidence")
def main():
 expected_python,expected_machine,expected_zip,control_json=sys.argv[1:]
 controls=json.loads(control_json);require(set(controls)==set(BUNDLE),"exact executed controls required");verify_pins(CONTROL,controls)
 manifest,archive_source,gate=source_contract(ARCHIVE);baseline=validate_baseline(CONTROL,ARCHIVE);payload,_=payload_at(CONTROL);overlay=load(CONTROL/"m21-overlay.json")
 retained=retained_B(CONTROL,manifest)
 result={"status":"RUNNING","head":SOURCE_HEAD,"source_zip_sha256":ZIP_SHA,"payload_sha256":PAYLOAD_SHA,"python":sys.version.split()[0],"machine":platform.machine(),"platform":sys.platform,"network":"none","legs":[],"native_trials_executed":0,"new_mutant_trials":0,"retained_M21_B":retained,"unused_mirror_policy":"Full endpoints, consumed target/gate pins per use; explicit transient-unusedmirror detection delta","actual_WORK_policy":"Full1546/types/dirs/inverse+ZIP/manifest/allmembers+all13controls eachtrial"}
 pristine=None;code=1
 try:
  require(sys.platform=="linux"and sys.version.split()[0]==expected_python==baseline["python"]and platform.machine()==expected_machine==baseline["machine"]and expected_zip==ZIP_SHA,"qualified Linux runtime/ZIP differs")
  require(inventory(SOURCE,gate.PRUNED_DIRECTORIES)==manifest["files"],"initial unusedSOURCE mirror differs")
  pristine=inventory(WORK,gate.PRUNED_DIRECTORIES);require(pristine==manifest["files"],"initial actualWORK differs")
  def identity(expected):fast_trial_identity(SOURCE,archive_source,WORK,ARCHIVE,manifest,expected,CONTROL,controls,gate.PRUNED_DIRECTORIES)
  def trial(name,tests,expected=None,kill=False,item=None,leg="B"):
   expected_inventory=pristine if not kill else expected[1];identity(expected_inventory)
   official=OUT/(name+".official.json");observed=OUT/(name+".observation.json")
   m21=kill and item["id"]=="M21_BATCH_DOUBLE_PUBLICATION"
   options=["-c","pyproject.toml","-p","probe_observer"if m21 else"strict_plugin","--si4-observation="+str(observed)]
   telemetry=OUT/(name+".telemetry.json")
   if m21:options+=["--si4-probe-telemetry="+str(telemetry),"--si4-probe-phase=mutant"]
   command=gate.leg_command(str(official),[*options,*tests]);command[1:1]=["-B","-X","pycache_prefix=/scratch/si4-fast-"+name]
   env=gate.child_environment({**gate.LEG_ENVIRONMENTS[leg],"PYTHONPATH":"/si4-control","PYTHONDONTWRITEBYTECODE":"1","PYTHONPYCACHEPREFIX":"/scratch/si4-fast-pyc-"+name})
   result["native_trials_executed"]+=1
   if kill:result["new_mutant_trials"]+=1
   with(OUT/(name+".log")).open("wb")as handle:done=subprocess.run(command,cwd=WORK,env=env,stdout=handle,stderr=subprocess.STDOUT,timeout=900,check=False)
   require(official.is_file()and observed.is_file(),"missing official/control recorder")
   report,observation=normalize_recorders(load(official),load(observed),expected_inventory)
   require(observation["pytest_root"]=="."and observation["pytest_config"]["path"]=="pyproject.toml","frozen fullgate config required")
   if expected is None:
    expected_ids=observation["collected"];require(all(any(node_matches(n,s)for s in tests)for n in expected_ids)and all(any(node_matches(n,s)for n in expected_ids)for s in tests),"union literal coverage differs")
   else:expected_ids=expected[0]
   if m21:
    require(leg=="A"and tests==[overlay["test_id"]]and telemetry.is_file(),"only remaining exact M21 A requires causal telemetry")
    facts=canonical_causal(load(telemetry),observation,report,done.returncode,"mutant",expected_ids)
    m21_facts_match(report,observation,facts,done.returncode,overlay);problems=[]
    write_json(OUT/(name+".canonical.telemetry.json"),facts)
   else:problems=qualify(report,observation,done.returncode,expected_ids,kill=kill,predicate=item["required_call_failure_predicate"]if kill else None)
   write_json(OUT/(name+".canonical.official.json"),report);write_json(OUT/(name+".canonical.observation.json"),observation)
   record={"name":name,"leg":leg,"selectors":tests,"expected_node_ids":sorted(expected_ids),"pytest_exit":done.returncode,"outcomes":report["outcomes"],"problems":problems,"qualification":"exactRootM21positiveCALL"if m21 else"originalstrictassertion","official_sha256":sha(official.read_bytes()),"observation_sha256":sha(observed.read_bytes()),"log_sha256":sha((OUT/(name+".log")).read_bytes())}
   if m21:record["telemetry_sha256"]=sha(telemetry.read_bytes())
   write_json(OUT/(name+".qualified.json"),record);identity(expected_inventory);require(not problems,name+":"+ ";".join(problems));return record
  a_ids=None
  for leg in ("A","B"):
   planned=[item for item in payload["candidates"]if not(leg=="B"and item["id"]=="M21_BATCH_DOUBLE_PUBLICATION")]
   selectors=sorted({item["selector"]for item in planned});leg_result={"leg":leg,"mutations":[]};result["legs"].append(leg_result)
   expected_B=[node for node in a_ids if not node_matches(node,overlay["test_id"])]if leg=="B"else None
   base=trial(leg+"-baseline",selectors,(expected_B,pristine)if leg=="B"else None,leg=leg);leg_result["baseline"]=base;ids=base["expected_node_ids"]
   if leg=="A":a_ids=ids
   for item in planned:
    identity(pristine)
    for mirror in (SOURCE,archive_source):exact_source_target(mirror,item["source_path"],item["source_sha256"])
    changes=mutated_files(SOURCE,item);originals={name:(WORK/name).read_bytes()for name in changes};expected={**pristine,**{name:sha(data)for name,data in changes.items()}}
    selected=[node for node in ids if node_matches(node,item["selector"])];require(bool(selected),"mutant witness missing union node")
    record={"id":item["id"],"killed":False,"mutated_files":{name:sha(data)for name,data in changes.items()}};leg_result["mutations"].append(record)
    try:
     for name,data in changes.items():(WORK/name).write_bytes(data)
     record["trial"]=trial(leg+"-"+item["id"],[item["selector"]],(selected,expected),kill=True,item=item,leg=leg);record["killed"]=True
    finally:
     for name,data in originals.items():(WORK/name).write_bytes(data)
     identity(pristine);record["restored_all_source_exact"]=True;write_json(OUT/"result.json",result)
    print("SI4-MUTATION "+leg+" "+item["id"]+" qualified/restored",flush=True)
   leg_result["restored_baseline"]=trial(leg+"-restored",selectors,(ids,pristine),leg=leg);write_json(OUT/"result.json",result)
  require(result["native_trials_executed"]==47 and result["new_mutant_trials"]==43 and[len(x["mutations"])for x in result["legs"]]==[22,21]and all(m["killed"]for x in result["legs"]for m in x["mutations"]),"remaining43/unioncontrols incomplete")
  result["status"]="QUALIFIED_ORIGINAL44_WITH_RETAINED_M21_B";code=0
 except BaseException as error:
  result.update(status="RED_OR_UNQUALIFIED",failure_type=type(error).__name__,failure=str(error));(OUT/"controller-failure.log").write_text(traceback.format_exc(),encoding="utf-8")
 finally:
  try:
   verify_pins(CONTROL,controls);validate_baseline(CONTROL,ARCHIVE);retained_B(CONTROL,manifest)
   require(inventory(SOURCE,gate.PRUNED_DIRECTORIES)==manifest["files"]and inventory(archive_source,gate.PRUNED_DIRECTORIES)==manifest["files"],"final fullunusedSOURCE endpoint differs")
   if pristine is not None:identity(pristine)
   result["source_ZIP_controls_endpoints_and_executedWORK_final_exact"]=True
   result["final_source_and_scratch_identity_exact"]=True;result["source_zip_before_after_exact"]=True
  except BaseException as error:result.update(status="RED_OR_UNQUALIFIED",identity_failure=str(error));code=1
  write_json(OUT/"result.json",result);print("SI4-CONTROLLER-RESULT "+json.dumps(result),flush=True)
 return code
if __name__=="__main__":raise SystemExit(main())
