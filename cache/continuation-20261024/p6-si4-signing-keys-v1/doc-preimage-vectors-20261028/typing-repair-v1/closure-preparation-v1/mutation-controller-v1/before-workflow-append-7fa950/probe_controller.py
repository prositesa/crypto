from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))

import argparse,ast,json,re,traceback
import controller
from si4_common import (BUNDLE,PAYLOAD_SHA,SOURCE_HEAD,ZIP_SHA,load,require,sha,source_contract,write_json)
HERE=Path(__file__).resolve().parent
EXTRA=("probe_controller.py","probe_inner.py","probe_observer.py","probe-policy.json")
def preflight(archive):
 base=controller.preflight(archive)
 for name in EXTRA:
  if name.endswith(".py"):ast.parse((HERE/name).read_text(encoding="utf-8"),filename=name)
 policy=load(HERE/"probe-policy.json")
 require(policy["catalog_sha256"]==PAYLOAD_SHA and policy["candidate_id"]=="M21_BATCH_DOUBLE_PUBLICATION","exact original M21 required")
 require(policy["mutant_trials"]==1 and policy["total_pytest_processes"]==3 and policy["environment"]=="B","only one isolated M21 mutant with witness calibrations allowed")
 require(policy["qualification"].startswith("Original AssertionError-only M21 predicate remains"),"no exception allowance permitted")
 pins={name:sha((HERE/name).read_bytes())for name in (*BUNDLE,*EXTRA)}
 return {"status":"PREPARED_SINGLE_M21_PROBE_BASELINE_PENDING"if not base["baseline_ready"]else"PREPARED_SINGLE_M21_PROBE_ACTUAL_BASELINE_GREEN_RELEASE_PENDING","source_head":SOURCE_HEAD,"source_manifest_sha256":base["source_manifest_sha256"],"source_zip_sha256":ZIP_SHA,"payload_sha256":PAYLOAD_SHA,"probe_id":policy["candidate_id"],"probe_bundle":pins,"probe_bundle_sha256":sha(json.dumps(pins,sort_keys=True,separators=(",",":")).encode("utf-8")),"baseline_ready":base["baseline_ready"],"baseline":base.get("baseline"),"native_legs":["B"],"mutant_trials":1,"total_pytest_processes":3,"exception_acceptance":False,"native_runs":0}
def authorize(path,prepared):
 release=controller.bound_document({"path":str(path.resolve()),"sha256":sha(path.read_bytes())})
 require(release["authority"]=="ROOT"and release["status"]=="RELEASED_ONE_M21_DIAGNOSTIC_AFTER_BASELINE_AND_REVIEW","single probe ROOT release missing")
 for key in ("source_head","source_manifest_sha256","source_zip_sha256","payload_sha256","probe_id","probe_bundle","probe_bundle_sha256"):
  require(release[key]==prepared[key],"probe release binding differs:"+key)
 require(prepared["baseline_ready"]and release["baseline"]==prepared["baseline"],"actual full+ARM GREEN prerequisite missing")
 require(release["native_legs"]==["B"]and release["mutant_trials"]==1 and release["total_pytest_processes"]==3 and release["exception_acceptance"]is False,"probe scope/acceptance expanded")
 review=controller.bound_document(release["independent_review"])
 require(review["status"]=="CLOSED"and review["findings_count"]==0 and review["probe_bundle"]==prepared["probe_bundle"]and review["source_head"]==SOURCE_HEAD,"probe review notclosed on exact bundle")
 return release
def execute(archive,release_path,label):
 require(bool(re.fullmatch("[A-Za-z0-9_-]{1,80}",label)),"invalid probe label")
 prepared=preflight(archive);release=authorize(release_path,prepared);release_sha=sha(release_path.read_bytes())
 manifest,source,gate=source_contract(archive.resolve());image=prepared["baseline"]["image"];require(gate._image_exists(image["tag"])and gate._image_id(image["tag"])==image["id"],"qualified image absent/drift; no build allowed")
 run=HERE/"probe-runs"/label;run.mkdir(parents=True,exist_ok=False)
 write_json(run/"preflight.json",prepared);write_json(run/"execution-release.json",release)
 command=gate.inner_command("run",rest=(gate.VENV_PYTHON,"-I","-B","-X","pycache_prefix=/scratch/si4-m21-probe-fresh","/si4-control/probe_inner.py",json.dumps(prepared["probe_bundle"],sort_keys=True,separators=(",",":"))))
 spec=gate.ContainerSpec(image=image["id"],command=command,platform="linux/amd64",network=False,mounts=(gate.source_mount(source),gate.Mount(target=gate.SCRATCH),gate.Mount(target="/si4-control",source=str(HERE),kind="bind",readonly=True),gate.Mount(target="/si4-archive",source=str(archive.resolve()),kind="bind",readonly=True),gate.Mount(target="/si4-evidence",source=str(run),kind="bind")),labels=((gate.LABEL_KEY,"1"),(gate.LABEL_KEY+".label",label),(gate.LABEL_KEY+".step","SI4-one-M21-diagnostic")))
 result={"status":"RUNNING_SINGLE_M21_DIAGNOSTIC","source":SOURCE_HEAD,"ZIP":ZIP_SHA,"probe_bundle":prepared["probe_bundle"],"ROOT_release_sha256":release_sha,"acceptance_exit":1}
 code=1
 try:
  outcome=gate.run_container(spec,run/"container.log",gate.PYTEST_TIMEOUT_S,echo=False)
  result.update(container_exit=outcome.exit_code,timed_out=outcome.timed_out,official_result=outcome.result)
  require(not outcome.timed_out and outcome.result is not None,"probe timeout/missing official result")
  require(set(outcome.result["steps"])=={"snapshot","install","run"}and all(outcome.result["steps"][name]["exit"]==0 for name in ("snapshot","install")),"probe setup notcomplete0")
  require(outcome.result["python"]==prepared["baseline"]["python"]and outcome.result["machine"]==prepared["baseline"]["machine"],"probe runtime differs")
  native=load(run/"probe-result.json");result["native_result_sha256"]=sha((run/"probe-result.json").read_bytes())
  require(native["native_trials_executed"]==3 and native["one_M21_mutant_trial"]is True and native["final_source_and_scratch_identity_exact"]is True,"single probe/restoration incomplete")
  require(outcome.result["steps"]["run"]["exit"]==native["strict_acceptance_exit"]==outcome.exit_code,"official/native probe exit mismatch")
  require(native["pristine_pass"]is True and native["restored_pass"]is True,"same-witness calibration notGREEN")
  result.update(diagnostic_completed=True,predicted_fixed_refusal_observed=native["predicted_fixed_refusal_observed"],strict_qualifier_problems=native["strict_qualifier_problems"],exception_acceptance=False)
  if not native["strict_qualifier_problems"]:
   result["status"]="STRICT_SINGLE_B_M21_ASSERTION_KILL_PENDING_ROOT_REVIEW";code=0
  else:result["status"]="UNQUALIFIED_SINGLE_M21_DIAGNOSTIC_PRESERVED_FOR_ROOT_ADJUDICATION"
 except BaseException as error:
  result.update(status="RED_OR_UNQUALIFIED_SINGLE_M21_PROBE",failure_type=type(error).__name__,failure=str(error));(run/"host-failure.log").write_text(traceback.format_exc(),encoding="utf-8")
 finally:
  try:
   require(preflight(archive)==prepared,"probe source/plan/proofs/bundle changed")
   require(authorize(release_path,prepared)==release and sha(release_path.read_bytes())==release_sha,"probe ROOT release bytes changed")
   require(gate._image_id(image["tag"])==image["id"],"probe image changed")
   result["all_host_source_bundle_proofs_release_image_before_after_held"]=True
  except BaseException as error:
   result.update(status="RED_OR_UNQUALIFIED_SINGLE_M21_PROBE",identity_failure=str(error));code=1
  result["acceptance_exit"]=code
  result["container_log_sha256"]=sha((run/"container.log").read_bytes())if(run/"container.log").is_file()else None
  write_json(run/"qualified.json",result);print(json.dumps(result),flush=True)
 return code
def main():
 parser=argparse.ArgumentParser();parser.add_argument("mode",choices=("preflight","execute"));parser.add_argument("archive",type=Path);parser.add_argument("--report",type=Path);parser.add_argument("--release",type=Path);parser.add_argument("--label");args=parser.parse_args()
 if args.mode=="preflight":
  result=preflight(args.archive)
  if args.report:
   report=args.report.resolve();require(report.is_relative_to(HERE)and report.name not in (*BUNDLE,*EXTRA),"controlled report path required");write_json(report,result)
  print(json.dumps(result));return 0
 require(args.release is not None and args.label is not None,"explicit ROOT probe release+label required")
 return execute(args.archive,args.release,args.label)
if __name__=="__main__":raise SystemExit(main())
