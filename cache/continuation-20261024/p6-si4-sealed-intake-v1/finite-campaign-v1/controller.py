"""Finite35 SI4 sealed intake component faults, two official native legs, four union controls.
Preparation requires no native execution. Execution requires exact ROOT integrated release.
"""
from pathlib import Path
import sys,hashlib,stat
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
_common=HERE/"common.py"
if not stat.S_ISREG(_common.lstat().st_mode)or _common.is_symlink()or hashlib.sha256(_common.read_bytes()).hexdigest()!="586d72e319477cb38d9caccfacc976d38168f46f86d3e87632bc89ecc3e64c77":raise ValueError("host helper pin/type differs before import")
sys.path.insert(0,str(HERE))
from common import archive_identity,controls,directory,inventory,load,mutant,node_matches,normalize,qualify,regular,require,selector_ast,sha,target,write
import argparse,ast,base64,dataclasses,importlib.util,json,re,shutil,traceback
NAMES=("controller.py","common.py","observer.py","catalog.json","policy.json","baseline.json")
def pins():return {n:sha((HERE/n).read_bytes())for n in NAMES}
def gate_module(source,m,policy):
 for name in policy["consumed_SOURCE_controls"]:target(source,name,m["files"][name])
 spec=importlib.util.spec_from_file_location("si5_frozen_official_gate",source/"scripts/linux_gate.py");g=importlib.util.module_from_spec(spec);sys.modules[spec.name]=g;spec.loader.exec_module(g);return g

def validate_baseline(check_original=True):
 d=load(HERE/"baseline.json");require(d["status"]=="ACTUAL_SEALED_INTAKE_FOCUSED96_AND_CURRENT_DEPENDENCY_BASELINE_BOUND_FULL_GATE_PENDING","actual intake baseline missing")
 values={}
 for name,item in d["entries"].items():
  raw=base64.b64decode(item["bytes_b64"],validate=True);require(sha(raw)==item["sha256"],"frozen original proof differs:"+name)
  if check_original:regular(Path(item["path"]));require(sha(Path(item["path"]).read_bytes())==item["sha256"],"actual original proof differs:"+name)
  if name.endswith(".json"):values[name]=json.loads(raw.decode("utf-8"))
 def actual(key,expected):
  q=values[key+"qualified.json"];require(q["acceptance_exit"]==0 and q["all_source_ZIP_adapter_final_exact"] and [(e["kind"],e["passed"])for e in q["native"]]==expected,"actual qualified legs differ:"+key)
  for entry in q["native"]:
   kind=entry["kind"]
   for suffix,field in [("-raw.json","raw_sha256"),(".log","log_sha256"),(".xml","junit_sha256")]:require(d["entries"][key+kind+suffix]["sha256"]==entry[field],"actual raw proof pin differs")
   raw=values[key+kind+"-raw.json"];r=raw["result"];steps=r["steps"];leg="B"if kind=="ARM"else kind;machine="aarch64"if kind=="ARM"else"x86_64"
   require(raw["exit_code"]==0 and not raw["timed_out"] and r["python"]=="3.14.8"and r["machine"]==machine and set(steps)=={"snapshot","install","pytest-"+leg}and all(s["exit"]==0 for s in steps.values())and steps["snapshot"]["files"]==q["source_files"]and steps["snapshot"]["skipped"]==0,"actual runtime/snapshot differs")
   report=steps["pytest-"+leg]["report"];require(report=={"exit_status":0,"outcomes":{"passed":entry["passed"]},"deselected":0,"failures":[],"skips":{}},"actual strict report differs")
  return q
 boundary=actual("native-boundary/",[("A",5),("B",88),("ARM",88)]);oracle=actual("native-oracle/",[("A",9),("B",9),("ARM",9)]);current=actual("dependency-union-v1/native-precheck/",[("A",29),("B",29),("ARM",8)])
 saved=values["native-first/saved-A-qualified.json"];require(saved["actual_passed"]==84 and saved["new_cases"]==59 and saved["affected_cases"]==25 and not saved["native_replayed"]and saved["raw_sha256"]==d["entries"]["native-first/A-raw.json"]["sha256"],"saved actual A84 qualification differs")
 old=values["native-first/qualified.json"];require(old["acceptance_exit"]==1 and old["failure"]=="exactaffected/noother report differs"and old["all_source_ZIP_adapter_final_exact"],"original strict count failure lost")
 proof=values["oracle-source-proof.json"];require(proof["entire_old63_test_byteprefix_function_AST_helpers_constants_exact"]and proof["production420line_intake_and_gate_ARM47_all_byteexact"]and proof["manifest_inverse_sha_only_owned_test_FILE_exact"],"test-only oracle dependency proof differs")
 current_proof=values["dependency-union-v1/source-proof.json"];inputs=values["dependency-union-v1/input-qualification.json"];policy=load(HERE/"policy.json")
 require(current_proof["all_incoming_nonowned_blobs_exact"]==1551 and current_proof["all_owned_intake_test71_blobs_exact"]and current_proof["manifest_main139_complete_prefix_plus_twoFILE141_all_other_kinds_locks_exact"]and current_proof["whole_main_gate_UIDhelper_code_other_than_sole_ARM47_AST_exact"]and current_proof["scope_main_exact_plus_sole_intake_CRED_grant_PIN_inverse_exact"],"current union source proof differs")
 require(inputs["closure_count"]==27 and inputs["retained_component96_each_qualified_by_exact_runtime27_and_changed_input_checks"]and inputs["current_ARM_runtime_import_manifest47_and_UIDspec_checks_actual_green"],"current retained behavior inputs not qualified")
 require(current["source_head"]==d["source_head"]==policy["source_head"]and current["source_files"]==d["source_files"]==policy["source_files"]==1559 and current["source_zip_sha256"]==d["source_zip_sha256"]==policy["source_zip_sha256"]and current["source_manifest_sha256"]==d["source_manifest_sha256"]==policy["source_manifest_sha256"],"current baseline source binding differs")
 require(policy["dependency_source_proof_sha256"]==d["entries"]["dependency-union-v1/source-proof.json"]["sha256"]and policy["dependency_input_qualification_sha256"]==d["entries"]["dependency-union-v1/input-qualification.json"]["sha256"],"union proof pins differ")
 return {"baseline_sha256":sha((HERE/"baseline.json").read_bytes()),"entry_count":len(d["entries"]),"focused_component_distinct_each":96,"current_union_source_head":current["source_head"],"current_union_counts":{"A":29,"B":29,"ARM":8},"full_gate_pending_root_queue":True}


def preflight():
 policy=load(HERE/"policy.json");archive=Path(policy["archive_path"]);m,dirs=archive_identity(archive,policy);source=archive/"source";g=gate_module(source,m,policy);require(inventory(source,g.PRUNED_DIRECTORIES)==(m["files"],dirs),"all pristine SOURCE inventory/types/dirs differ")
 require(not g.ALLOWED_NONWINDOWS_SKIPS,"strict official gate required")
 for path,digest in policy["effective_inputs"].items():regular(Path(path));require(sha(Path(path).read_bytes())==digest,"effective input changed:"+path)
 catalog=load(HERE/"catalog.json");require(catalog["source_head"]==policy["source_head"]and catalog["source_zip_sha256"]==policy["source_zip_sha256"]and len(catalog["candidates"])==policy["candidate_count"]==35 and catalog["rounds"]==policy["rounds"]==["A","B"],"exact finite source/scope differs")
 require(len({e["id"]for e in catalog["candidates"]})==35,"duplicate mutation ID")
 for item in catalog["candidates"]:
  mutant(source,item);f=selector_ast(source,item["selector"]);require(sha(ast.dump(f,include_attributes=False).encode())==item["witness"]["AST_sha256"],"original witness AST differs")
  require(item["failure_predicate"]in {"AssertionError","Failed: DID NOT RAISE"}and item["native_status"]=="NOTRUN_CANDIDATE_NO_KILL_CREDIT","catalog predicate/status changed")
 for name in ["common.py","controller.py","observer.py"]:ast.parse((HERE/name).read_text(encoding="utf-8"),filename=name)
 control=pins();controls(HERE,control);baseline=validate_baseline()
 return {"status":"PREPARED_COMPONENT_BASELINE_BOUND_ROOT_INTEGRATED_REVIEW_RELEASE_PENDING","source_head":policy["source_head"],"source_files":policy["source_files"],"source_zip_sha256":policy["source_zip_sha256"],"source_manifest_sha256":policy["source_manifest_sha256"],"catalog_sha256":control["catalog.json"],"bundle":control,"bundle_sha256":sha(json.dumps(control,sort_keys=True,separators=(",",":")).encode()),"baseline":baseline,"effective_inputs":policy["effective_inputs"],"candidate_count":35,"rounds":["A","B"],"expected_mutant_trials":70,"expected_union_controls":4,"expected_pytest_trials":74,"selectors":sorted({e["selector"]for e in catalog["candidates"]}),"native_trials":0,"all_whole_SI4_obligations_closed":False,"known_limits":catalog["known_oracle_limits"],"equivalent_not_counted":catalog["equivalent_not_counted"]}

def authorize(path,prepared):
 regular(path);release=load(path);require(release["authority"]=="ROOT"and release["status"]=="RELEASED_SI4_SEALED_INTAKE_FINITE_MUTATIONS","ROOT exact release missing")
 for key in ["source_head","source_files","source_zip_sha256","source_manifest_sha256","catalog_sha256","bundle","bundle_sha256","baseline","effective_inputs","candidate_count","rounds","expected_mutant_trials","expected_union_controls","expected_pytest_trials"]:require(release[key]==prepared[key],"ROOT release binding differs:"+key)
 require(release["semantic_exception_allowlist"]==[]and release["collection_fixture_error_credit"]is False,"no generic exception/error allowance")
 review=release["independent_review"];regular(Path(review["path"]));raw=Path(review["path"]).read_bytes();d=json.loads(raw.decode("utf-8"));require(sha(raw)==review["sha256"]and d["status"]=="CLOSED"and d["findings_count"]==0 and d["bundle"]==prepared["bundle"]and d["source_head"]==prepared["source_head"],"exact integrated review not CLOSED0")
 return release

def execute(release_path,label):
 require(re.fullmatch("[A-Za-z0-9_-]{1,80}",label)is not None,"controlled label required");prepared=preflight();release=authorize(release_path,prepared);release_sha=sha(release_path.read_bytes());policy=load(HERE/"policy.json");archive=Path(policy["archive_path"]);m,dirs=archive_identity(archive,policy);source=archive/"source";g=gate_module(source,m,policy);image=policy["image"];require(g._image_exists(image["tag"])and g._image_id(image["tag"])==image["id"],"existing qualified image differs; no build/download")
 run=HERE/"runs"/label;run.mkdir(parents=True,exist_ok=False);mirror=run/"trial-source";shutil.copytree(source,mirror);require(inventory(mirror,g.PRUNED_DIRECTORIES)==(m["files"],dirs),"fresh finite trial mirror differs")
 write(run/"preflight.json",prepared);write(run/"release.json",release);catalog=load(HERE/"catalog.json");result={"status":"RUNNING","source_head":policy["source_head"],"bundle":prepared["bundle"],"ROOT_release_sha256":release_sha,"rounds":[],"native_trials":0,"mutant_trials":0,"full_phase_acceptance":False};code=1
 def bindings():
  controls(HERE,prepared["bundle"]);archive_identity(archive,policy);require(sha(release_path.read_bytes())==release_sha and authorize(release_path,prepared)==release,"release/review changed")
  for path,digest in policy["effective_inputs"].items():require(sha(Path(path).read_bytes())==digest,"effective input drift")
  require(g._image_id(image["tag"])==image["id"],"image drift")
  for name in policy["consumed_SOURCE_controls"]:target(source,name,m["files"][name]);target(mirror,name,m["files"][name])
 def trial(name,leg,selectors,expected,item=None):
  bindings();expected_files=dict(m["files"])
  if item:expected_files[item["source_path"]]=item["mutant_source_sha256"];target(mirror,item["source_path"],item["mutant_source_sha256"])
  require(inventory(mirror,g.PRUNED_DIRECTORIES)==(expected_files,dirs),"actual trial SOURCE full inventory differs")
  evidence=run/name;evidence.mkdir();t={"controls":prepared["bundle"],"release_sha256":release_sha,"item":item,"expected_files":expected_files,"pruned":sorted(g.PRUNED_DIRECTORIES)};write(evidence/"trial.json",t)
  options=["-c","pyproject.toml","-o","pythonpath=. /si5-control","-p","observer","--si5-trial=/si5-evidence/trial.json","--si5-trial-sha="+sha((evidence/"trial.json").read_bytes()),*selectors]
  spec=g.leg_spec(image["id"],label+"-"+name,leg,options);require(spec.user=="0:0"and not spec.network,"official fixed UID bootstrap/offline profile required")
  mounts=tuple(g.source_mount(mirror)if x.target==g.SOURCE_MOUNT else x for x in spec.mounts)
  spec=dataclasses.replace(spec,mounts=(*mounts,g.Mount(target="/si5-control",source=str(HERE),kind="bind",readonly=True),g.Mount(target="/si5-archive",source=str(archive),kind="bind",readonly=True),g.Mount(target="/si5-release.json",source=str(release_path),kind="bind",readonly=True),g.Mount(target="/si5-evidence",source=str(evidence),kind="bind")))
  result["native_trials"]+=1;result["mutant_trials"]+=int(item is not None);out=g.run_container(spec,evidence/"container.log",g.PYTEST_TIMEOUT_S,echo=False)
  write(evidence/"raw.json",json.loads(json.dumps(dataclasses.asdict(out),default=lambda v:str(v)if isinstance(v,Path)else(_ for _ in()).throw(TypeError()))))
  require(not out.timed_out and out.result is not None and out.exit_code==(1 if item else 0),"native failed/timeout/unexpected exit")
  r=out.result;steps=r["steps"];require(r["python"]==policy["python"]and r["machine"]==policy["machine"]and set(steps)=={"snapshot","install","pytest-"+leg}and steps["snapshot"]["exit"]==steps["install"]["exit"]==0 and steps["pytest-"+leg]["exit"]==(1 if item else 0)and steps["snapshot"]["files"]==1559 and steps["snapshot"]["skipped"]==0,"official runtime/step/snapshot parity differs")
  report=steps["pytest-"+leg]["report"];obs=load(evidence/"observation.json");normalize(report,obs,expected_files)
  if expected is None:
   expected=obs["collected"];require(all(any(node_matches(n,s)for s in selectors)for n in expected)and all(any(node_matches(n,s)for n in expected)for s in selectors),"current pristine union literal coverage differs")
  qualify(report,obs,out.exit_code,expected,item);require(obs["WORK_expected_before_and_after_tests"]and obs["WORK_final_pristine_restored"]and obs["source_ZIP_controls_release_exact"],"actual native identity/restore missing");bindings();require(inventory(mirror,g.PRUNED_DIRECTORIES)==(expected_files,dirs),"actual trial mirror drift after native")
  record={"name":name,"leg":leg,"selectors":selectors,"expected_ids":expected,"outcomes":report["outcomes"],"exit":out.exit_code,"raw_sha256":sha((evidence/"raw.json").read_bytes()),"log_sha256":sha((evidence/"container.log").read_bytes()),"observation_sha256":sha((evidence/"observation.json").read_bytes()),"native_WORK_pristine_restored":True,"source_ZIP_controls_release_before_after_exact":True};write(evidence/"qualified.json",record);return record
 try:
  union_ids=None
  for leg in ["A","B"]:
   round={"leg":leg,"mutations":[]};result["rounds"].append(round);selectors=prepared["selectors"];base=trial(leg+"-pristine",leg,selectors,union_ids);union_ids=base["expected_ids"];round["pristine"]=base
   for item in catalog["candidates"]:
    require(inventory(mirror,g.PRUNED_DIRECTORIES)==(m["files"],dirs),"trial mirror not pristine before mutation");target(source,item["source_path"],item["source_sha256"]);p=mirror/item["source_path"];original=p.read_bytes();changed=mutant(source,item);record={"id":item["id"],"killed":False};round["mutations"].append(record)
    try:
     p.write_bytes(changed);record["trial"]=trial(leg+"-"+item["id"],leg,[item["selector"]],[item["selector"]],item);record["killed"]=True
    finally:
     p.write_bytes(original);require(inventory(mirror,g.PRUNED_DIRECTORIES)==(m["files"],dirs),"host actual trial mirror restore differs");record["trial_source_pristine_restored"]=True;write(run/"result.json",result)
    print("SI5-MUTATION "+leg+" "+item["id"]+" qualified/restored",flush=True)
   round["restored"]=trial(leg+"-restored",leg,selectors,union_ids);write(run/"result.json",result)
  require(result["native_trials"]==74 and result["mutant_trials"]==70 and all(len(r["mutations"])==35 and all(x["killed"]and x["trial_source_pristine_restored"]for x in r["mutations"])for r in result["rounds"]),"finite35x2+4 union controls incomplete")
  result["status"]="QUALIFIED_FINITE35_TWO_ROUNDS_PENDING_ROOT_ACCEPTANCE";code=0
 except BaseException as e:
  result.update(status="RED_OR_UNQUALIFIED",failure_type=type(e).__name__,failure=str(e));(run/"failure.log").write_text(traceback.format_exc(),encoding="utf-8")
 finally:
  try:
   bindings();require(inventory(mirror,g.PRUNED_DIRECTORIES)==(m["files"],dirs)and inventory(source,g.PRUNED_DIRECTORIES)==(m["files"],dirs),"final full mirror/source pristine endpoint differs");require(preflight()==prepared,"prepared source/plan/baseline/bundle differs");result["all_source_WORK_restores_ZIP_controls_release_final_exact"]=True
  except BaseException as e:result.update(status="RED_OR_UNQUALIFIED",identity_failure=str(e));code=1
  result["acceptance_exit"]=code;write(run/"result.json",result);print(json.dumps(result),flush=True)
 return code

def main():
 p=argparse.ArgumentParser();p.add_argument("mode",choices=["preflight","execute"]);p.add_argument("--release",type=Path);p.add_argument("--label");a=p.parse_args()
 if a.mode=="preflight":d=preflight();write(HERE/"prepared.json",d);print(json.dumps(d),flush=True);return 0
 require(a.release is not None and a.label is not None,"exact ROOT release/controlled label required");return execute(a.release.resolve(),a.label)
if __name__=="__main__":raise SystemExit(main())
