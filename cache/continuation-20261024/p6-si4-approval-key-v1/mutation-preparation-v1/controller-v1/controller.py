"""Finite21 fixed approval-key producer component faults, two official native legs, four union controls.
Preparation requires no native execution. Execution requires exact ROOT integrated release.
"""
from pathlib import Path
import sys,hashlib,stat
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
_common=HERE/"common.py"
if not stat.S_ISREG(_common.lstat().st_mode)or _common.is_symlink()or hashlib.sha256(_common.read_bytes()).hexdigest()!="4714ecac9edf167b3f70d4b92a44d2a462a3d50f95ce2546a5c965a3426e3d59":raise ValueError("host helper pin/type differs before import")
sys.path.insert(0,str(HERE))
from common import archive_identity,controls,directory,inventory,load,mutant,node_matches,normalize,qualify,regular,require,selector_ast,sha,target,write
import argparse,ast,base64,dataclasses,importlib.util,json,re,shutil,traceback
NAMES=("controller.py","common.py","observer.py","catalog.json","policy.json","baseline.json")
def pins():return {n:sha((HERE/n).read_bytes())for n in NAMES}
def gate_module(source,m,policy):
 for name in policy["consumed_SOURCE_controls"]:target(source,name,m["files"][name])
 spec=importlib.util.spec_from_file_location("si5_frozen_official_gate",source/"scripts/linux_gate.py");g=importlib.util.module_from_spec(spec);sys.modules[spec.name]=g;spec.loader.exec_module(g);return g

def validate_baseline(check_original=True):
 d=load(HERE/"baseline.json");policy=load(HERE/"policy.json");require(d["status"]=="ACTUAL_APPROVAL_KEY_NEW17_PLUS4_A_B_ARM21_SOURCE_BOUND","actual producer baseline missing");values={}
 for name,item in d["entries"].items():
  raw=base64.b64decode(item["bytes_b64"],validate=True);require(sha(raw)==item["sha256"],"frozen original proof differs:"+name)
  if check_original:regular(Path(item["path"]));require(sha(Path(item["path"]).read_bytes())==item["sha256"],"actual original proof differs:"+name)
  if name.endswith(".json"):values[name]=json.loads(raw.decode("utf-8"))
 q=values["native-first-v1/qualified.json"];require(q["acceptance_exit"]==0 and q["all_source_ZIP_adapter_final_exact"]and [(e["kind"],e["passed"])for e in q["native"]]==[("A",21),("B",21),("ARM",21)],"actual focused21 qualification differs")
 for key in ["source_head","source_files","source_zip_sha256","source_manifest_sha256"]:require(q[key]==d[key]==policy[key],"baseline source binding differs:"+key)
 require(q["selection"]==d["union_ids"]+d["affected_registration_ids"]and len(d["union_ids"])==17 and len(d["affected_registration_ids"])==4 and d["union_ids"]==policy["union_ids"],"original exact17+4 case inventory differs")
 import xml.etree.ElementTree as ET
 for entry in q["native"]:
  kind=entry["kind"]
  for suffix,field in [("-raw.json","raw_sha256"),(".log","log_sha256"),(".xml","junit_sha256")]:require(d["entries"]["native-first-v1/"+kind+suffix]["sha256"]==entry[field],"actual raw/log/XML proof pin differs")
  raw=values["native-first-v1/"+kind+"-raw.json"];r=raw["result"];steps=r["steps"];leg="B"if kind=="ARM"else kind;machine="aarch64"if kind=="ARM"else"x86_64"
  require(raw["exit_code"]==0 and not raw["timed_out"]and r["python"]=="3.14.8"and r["machine"]==machine and set(steps)=={"snapshot","install","pytest-"+leg}and all(v["exit"]==0 for v in steps.values())and steps["snapshot"]["files"]==1560 and steps["snapshot"]["skipped"]==0,"actual runtime/snapshot differs")
  require(steps["pytest-"+leg]["report"]=={"exit_status":0,"outcomes":{"passed":21},"deselected":0,"failures":[],"skips":{}},"actual strict report differs")
  xml=ET.fromstring(base64.b64decode(d["entries"]["native-first-v1/"+kind+".xml"]["bytes_b64"]));ids=[n.attrib["classname"].replace(".","/")+".py::"+n.attrib["name"]for n in xml.iter("testcase")]
  require(ids==q["selection"]and not any(n.tag in {"failure","error","skipped"}for n in xml.iter()),"exact XML cases/outcomes differ")
 review=values["review/integrated-source-by-phase.json"];require(review["status"]=="CLOSED0"and review["findings"]==[]and review["source_head"]==policy["source_head"]and review["source_files"]==1560 and d["entries"]["review/integrated-source-by-phase.json"]["sha256"]==d["source_review_sha256"]==policy["source_review_sha256"],"independent whole3file source review differs")
 proof=values["source-proof-v1.json"];require(proof["all_other_base_git_blobs_held"]==1555 and proof["all_old_manifest_prefix_bytes_held"]and proof["manifest_rows_before"]==139 and proof["manifest_rows_after"]==142,"original exact3FILE source claim proof differs")
 append=values["mutation-preparation-v1/answers-append-input-qualification.json"];require(append["entire_old_byteprefix_held"]and append["old_readme_sha256"]=="987700f6cd500ad622bc5522c22bfdcc8cf448972efdd8b58200e46e71c22aac"and append["current_readme_sha256"]=="e148acbfb9d7cb524b1588e684997e7604db09cbbacbe5700a99f594b7c2b5cc"and d["entries"]["mutation-preparation-v1/answers-append-input-qualification.json"]["sha256"]==policy["current_answers_append_qualification_sha256"],"exact current ARMfixture decision append proof differs")
 return {"baseline_sha256":sha((HERE/"baseline.json").read_bytes()),"entry_count":len(d["entries"]),"actual_focused_each":{"A":21,"B":21,"ARM":21},"distinct_component":17,"affected_registration":4,"source_head":q["source_head"],"independent_source_review_sha256":d["source_review_sha256"],"current_answers_append_qualification_sha256":policy["current_answers_append_qualification_sha256"],"full_gate_pending_root_queue":True}


def preflight():
 policy=load(HERE/"policy.json");archive=Path(policy["archive_path"]);m,dirs=archive_identity(archive,policy);source=archive/"source";g=gate_module(source,m,policy);require(inventory(source,g.PRUNED_DIRECTORIES)==(m["files"],dirs),"all pristine SOURCE inventory/types/dirs differ")
 require(not g.ALLOWED_NONWINDOWS_SKIPS,"strict official gate required")
 for path,digest in policy["effective_inputs"].items():regular(Path(path));require(sha(Path(path).read_bytes())==digest,"effective input changed:"+path)
 catalog=load(HERE/"catalog.json");require(sha((HERE/"catalog.json").read_bytes())=="97c776c347e3f8c0fc98f18b62402a0b0998c2131dd9e2352d5324940e80d7ad","original finite21 catalog bytes differ")
 for key in ["source_head","source_files","source_zip_sha256","source_manifest_sha256"]:require(catalog[key]==policy[key],"exact finite source differs:"+key)
 require(len(catalog["faults"])==policy["candidate_count"]==21 and catalog["rounds"]==policy["rounds"]==["A","B"]and len({e["id"]for e in catalog["faults"]})==21,"finite scope/unique ID differs")
 union=policy["union_ids"];require(len(union)==len(set(union))==17 and set(union)=={n for e in catalog["faults"]for n in e["tests"]},"all exact17 witness union differs")
 for item in catalog["faults"]:
  mutant(source,item);require(item["policy"]=="NAMED_TEST_OR_PINNED_TEST_HELPER_ASSERTION_ONLY"and item["native_status"]=="NOTRUN_NO_KILL_CREDIT"and item["primary_nodes"]and set(item["primary_nodes"])<=set(item["tests"])and set(item["test_origins"])==set(item["terminal_assertion_origins"])==set(item["tests"]),"catalog witness policy differs")
  for selector in item["tests"]:
   f=selector_ast(source,selector);origin=item["test_origins"][selector];require(sha(ast.dump(f,include_attributes=False).encode())==origin["AST_sha256"]and f.name==origin["function"]and f.lineno==origin["line_start"]and f.end_lineno==origin["line_end"],"original named witness AST/span differs");target(source,origin["path"],origin["sha256"])
   for w in item["terminal_assertion_origins"][selector]:
    n=selector_ast(source,w["path"]+"::"+w["function"]);require(w==origin or(item["test_helper_allowed_only_with_outer_named_test_frame"]and w["path"]==origin["path"]and w["function"]=="assert_wiped"),"only exact named outer and test-only cleanup helper allowed")
    require(sha(ast.dump(n,include_attributes=False).encode())==w["AST_sha256"]and n.lineno==w["line_start"]and n.end_lineno==w["line_end"],"terminal test/helper AST/span differs");target(source,w["path"],w["sha256"])
 for name in ["common.py","controller.py","observer.py"]:ast.parse((HERE/name).read_text(encoding="utf-8"),filename=name)
 control=pins();controls(HERE,control);baseline=validate_baseline()
 return {"status":"PREPARED_APPROVAL_KEY_FINITE21_ROOT_INTEGRATED_REVIEW_RELEASE_PENDING","source_head":policy["source_head"],"source_files":policy["source_files"],"source_zip_sha256":policy["source_zip_sha256"],"source_manifest_sha256":policy["source_manifest_sha256"],"catalog_sha256":control["catalog.json"],"bundle":control,"bundle_sha256":sha(json.dumps(control,sort_keys=True,separators=(",",":")).encode()),"baseline":baseline,"effective_inputs":policy["effective_inputs"],"candidate_count":21,"rounds":["A","B"],"expected_mutant_trials":42,"expected_union_controls":4,"expected_pytest_trials":46,"selectors":union,"native_trials":0,"all_whole_SI4_obligations_closed":False,"source_review_sha256":policy["source_review_sha256"],"known_limits":catalog["whole_goal_scope"],"equivalent_not_counted":catalog["excluded_not_credited"]}

def authorize(path,prepared):
 regular(path);release=load(path);require(release["authority"]=="ROOT"and release["status"]=="RELEASED_SI4_APPROVAL_KEY_FINITE21_TWO_ROUNDS","ROOT exact release missing")
 for key in ["source_head","source_files","source_zip_sha256","source_manifest_sha256","catalog_sha256","bundle","bundle_sha256","baseline","effective_inputs","candidate_count","rounds","expected_mutant_trials","expected_union_controls","expected_pytest_trials","source_review_sha256"]:require(release[key]==prepared[key],"ROOT release binding differs:"+key)
 require(release["semantic_exception_allowlist"]==[]and release["collection_fixture_error_credit"]is False,"no generic exception/error allowance")
 review=release["independent_review"];regular(Path(review["path"]));raw=Path(review["path"]).read_bytes();d=json.loads(raw.decode("utf-8"));require(sha(raw)==review["sha256"]and d["status"]=="CLOSED0"and d["findings_count"]==0 and d["bundle"]==prepared["bundle"]and d["source_head"]==prepared["source_head"],"exact integrated controller/catalog review not CLOSED0")
 return release

def execute(release_path,label):
 require(re.fullmatch("[A-Za-z0-9_-]{1,80}",label)is not None,"controlled label required");prepared=preflight();release=authorize(release_path,prepared);release_sha=sha(release_path.read_bytes());policy=load(HERE/"policy.json");archive=Path(policy["archive_path"]);m,dirs=archive_identity(archive,policy);source=archive/"source";g=gate_module(source,m,policy);image=policy["image"];require(g._image_exists(image["tag"])and g._image_id(image["tag"])==image["id"],"existing qualified image differs; no build/download")
 run=HERE/"runs"/label;run.mkdir(parents=True,exist_ok=False);mirror=run/"trial-source";shutil.copytree(source,mirror);require(inventory(mirror,g.PRUNED_DIRECTORIES)==(m["files"],dirs),"fresh finite trial mirror differs")
 write(run/"preflight.json",prepared);write(run/"release.json",release);catalog=load(HERE/"catalog.json");result={"status":"RUNNING","source_head":policy["source_head"],"bundle":prepared["bundle"],"ROOT_release_sha256":release_sha,"rounds":[],"native_trials":0,"mutant_trials":0,"full_phase_acceptance":False};code=1
 def bindings():
  controls(HERE,prepared["bundle"]);archive_identity(archive,policy);require(sha(release_path.read_bytes())==release_sha and authorize(release_path,prepared)==release,"release/review changed")
  for path,digest in policy["effective_inputs"].items():require(sha(Path(path).read_bytes())==digest,"effective input drift")
  require(g._image_id(image["tag"])==image["id"],"image drift")
  target(source,catalog["source_path"],catalog["source_sha256"])
  for name in policy["consumed_SOURCE_controls"]:target(source,name,m["files"][name]);target(mirror,name,m["files"][name])
 def trial(name,leg,selectors,expected,item=None):
  bindings();expected_files=dict(m["files"])
  if item:expected_files[item["path"]]=item["payload_sha256"];target(mirror,item["path"],item["payload_sha256"])
  require(inventory(mirror,g.PRUNED_DIRECTORIES)==(expected_files,dirs),"actual trial SOURCE full inventory differs")
  evidence=run/name;evidence.mkdir();t={"controls":prepared["bundle"],"release_sha256":release_sha,"item":item,"expected_files":expected_files,"pruned":sorted(g.PRUNED_DIRECTORIES)};write(evidence/"trial.json",t)
  options=["-c","pyproject.toml","-o","pythonpath=. /si5-control","-p","observer","--si5-trial=/si5-evidence/trial.json","--si5-trial-sha="+sha((evidence/"trial.json").read_bytes()),*selectors]
  spec=g.leg_spec(image["id"],label+"-"+name,leg,options);require(spec.user=="0:0"and not spec.network,"official fixed UID bootstrap/offline profile required")
  mounts=tuple(g.source_mount(mirror)if x.target==g.SOURCE_MOUNT else x for x in spec.mounts)
  spec=dataclasses.replace(spec,mounts=(*mounts,g.Mount(target="/si5-control",source=str(HERE),kind="bind",readonly=True),g.Mount(target="/si5-archive",source=str(archive),kind="bind",readonly=True),g.Mount(target="/si5-release.json",source=str(release_path),kind="bind",readonly=True),g.Mount(target="/si5-evidence",source=str(evidence),kind="bind")))
  result["native_trials"]+=1;result["mutant_trials"]+=int(item is not None);out=g.run_container(spec,evidence/"container.log",g.PYTEST_TIMEOUT_S,echo=False)
  write(evidence/"raw.json",json.loads(json.dumps(dataclasses.asdict(out),default=lambda v:str(v)if isinstance(v,Path)else(_ for _ in()).throw(TypeError()))))
  require(not out.timed_out and out.result is not None and out.exit_code==(1 if item else 0),"native failed/timeout/unexpected exit")
  r=out.result;steps=r["steps"];require(r["python"]==policy["python"]and r["machine"]==policy["machine"]and set(steps)=={"snapshot","install","pytest-"+leg}and steps["snapshot"]["exit"]==steps["install"]["exit"]==0 and steps["pytest-"+leg]["exit"]==(1 if item else 0)and steps["snapshot"]["files"]==1560 and steps["snapshot"]["skipped"]==0,"official runtime/step/snapshot parity differs")
  report=steps["pytest-"+leg]["report"];obs=load(evidence/"observation.json");normalize(report,obs,expected_files)
  if expected is None:
   expected=obs["collected"];require(all(any(node_matches(n,s)for s in selectors)for n in expected)and all(any(node_matches(n,s)for n in expected)for s in selectors),"current pristine union literal coverage differs")
  qualify(report,obs,out.exit_code,expected,item);require(obs["WORK_expected_before_and_after_tests"]and obs["WORK_final_pristine_restored"]and obs["source_ZIP_controls_release_exact"],"actual native identity/restore missing");bindings();require(inventory(mirror,g.PRUNED_DIRECTORIES)==(expected_files,dirs),"actual trial mirror drift after native")
  record={"name":name,"leg":leg,"selectors":selectors,"expected_ids":expected,"outcomes":report["outcomes"],"exit":out.exit_code,"raw_sha256":sha((evidence/"raw.json").read_bytes()),"log_sha256":sha((evidence/"container.log").read_bytes()),"observation_sha256":sha((evidence/"observation.json").read_bytes()),"native_WORK_pristine_restored":True,"source_ZIP_controls_release_before_after_exact":True};write(evidence/"qualified.json",record);return record
 try:
  union_ids=prepared["selectors"]
  for leg in ["A","B"]:
   round={"leg":leg,"mutations":[]};result["rounds"].append(round);selectors=prepared["selectors"];base=trial(leg+"-pristine",leg,selectors,union_ids);union_ids=base["expected_ids"];round["pristine"]=base
   for item in catalog["faults"]:
    require(inventory(mirror,g.PRUNED_DIRECTORIES)==(m["files"],dirs),"trial mirror not pristine before mutation");target(source,item["path"],item["base_sha256"]);p=mirror/item["path"];original=p.read_bytes();changed=mutant(source,item);record={"id":item["id"],"killed":False};round["mutations"].append(record)
    try:
     p.write_bytes(changed);record["trial"]=trial(leg+"-"+item["id"],leg,item["tests"],item["tests"],item);record["killed"]=True
    finally:
     p.write_bytes(original);require(inventory(mirror,g.PRUNED_DIRECTORIES)==(m["files"],dirs),"host actual trial mirror restore differs");record["trial_source_pristine_restored"]=True;write(run/"result.json",result)
    print("SI4-APPROVAL-MUTATION "+leg+" "+item["id"]+" qualified/restored",flush=True)
   round["restored"]=trial(leg+"-restored",leg,selectors,union_ids);write(run/"result.json",result)
  require(result["native_trials"]==46 and result["mutant_trials"]==42 and all(len(r["mutations"])==21 and all(x["killed"]and x["trial_source_pristine_restored"]for x in r["mutations"])for r in result["rounds"]),"finite21x2+4 union controls incomplete")
  result["status"]="QUALIFIED_FINITE21_APPROVAL_KEY_TWO_ROUNDS_PENDING_ROOT_ACCEPTANCE";code=0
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
