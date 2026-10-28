from pathlib import Path
import sys
sys.dont_write_bytecode=True
import hashlib as _bootstrap_hashlib,stat as _bootstrap_stat
_bootstrap_common=Path(__file__).resolve().parent/"si4_common.py"
if not _bootstrap_stat.S_ISREG(_bootstrap_common.lstat().st_mode)or _bootstrap_common.is_symlink()or _bootstrap_hashlib.sha256(_bootstrap_common.read_bytes()).hexdigest()!="5e283dd6b690daf30150aef780bd9d6eee61711427c98dbc4d2b3d37bb1df18c":raise ValueError("host helper pin/type differs before import")
sys.path.insert(0,str(Path(__file__).resolve().parent))

import argparse,ast,hashlib,json,re,subprocess,traceback
from si4_common import (APPROVED_GATE_BUNDLE,BUNDLE,MANIFEST_SHA,PAYLOAD_SHA,SOURCE_HEAD,ZIP_SHA,bundle_pins,load,mutated_files,payload_at,require,selector_ast,sha,source_contract,validate_baseline,write_json,zip_contract,retained_B)
HERE=Path(__file__).resolve().parent
CACHE=Path("C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024").resolve()
def preflight(archive):
 archive=archive.resolve();require(archive.is_relative_to(CACHE),"archive outside canonical cache")
 manifest,source,gate=source_contract(archive)
 payload,selectors=payload_at(HERE)
 for selector in selectors:selector_ast(source,selector)
 for item in payload["candidates"]:
  selector_ast(source,item["selector"]);mutated_files(source,item)
 for name in ("controller.py","inner.py","strict_plugin.py","si4_common.py"):
  ast.parse((HERE/name).read_text(encoding="utf-8"),filename=name)
 parent=HERE.parent
 require(sha((parent/"bundle.json").read_bytes())==APPROVED_GATE_BUNDLE,"released fullgate bundle changed")
 controls=load(parent/"controls.json")
 require(sha((parent/"controls.json").read_bytes())==load(parent/"bundle.json")["files"]["controls.json"],"released gate controls changed")
 for path,digest in controls["effective_inputs"].items():
  current=Path(path).read_bytes()
  if sha(current)==digest:continue
  # Exact ROOT-authorized workflow append only; every other input remains strict.
  companion=HERE/"workflow-append-companion-v1/companion.json"
  require(Path(path).resolve()==Path("C:/Users/NSDAA/CRYPTO/docs/spec/readme-answers.md").resolve()and digest=="97b77d20e86f95b79ff260c82b52a342e5500139b57fa47bc374a809a53918fe"and sha(current)=="c9238812d4949bc7d6ede9b7ccd8c057bc44be9cd5238317c15a5b46025885cd"and sha(current[:213118])=="97b77d20e86f95b79ff260c82b52a342e5500139b57fa47bc374a809a53918fe"and sha(companion.read_bytes())=="7d97819099fd570fa9c651f21d14d974bc256cd27107ad135f768d175f5f20e8","effective plan/decision input changed:"+path)
 pins=bundle_pins(HERE)
 result={"status":"PREPARED_STATIC_GREEN_BASELINE_PENDING","source_head":SOURCE_HEAD,"source_manifest_sha256":MANIFEST_SHA,"source_zip_sha256":ZIP_SHA,"source_files":1546,"payload_sha256":PAYLOAD_SHA,"bundle":pins,"bundle_sha256":sha(json.dumps(pins,sort_keys=True,separators=(",",":")).encode("utf-8")),"source_directory":str(source),"selectors":selectors,"mutants":22,"environment_legs":["A","B"],"expected_mutant_trials":43,"expected_pytest_trials":47,"explicit_pytest_config":"pyproject.toml","no_semantic_exception_allowlist":True,"effective_inputs":controls["effective_inputs"],"baseline_ready":False,"native_runs":0}
 if load(HERE/"proofs.json").get("status")=="BOUND_ACTUAL_GREEN_FULL_AB_AND_ARM46":
  result["baseline"]=validate_baseline(HERE,archive,check_original=True)
  result["baseline_ready"]=True;result["status"]="PREPARED_STATIC_AND_ACTUAL_BASELINE_GREEN_NATIVE_RELEASE_PENDING"
 result["retained_M21_B"]=retained_B(HERE,manifest)
 result["m21_overlay_sha256"]=sha((HERE/"m21-overlay.json").read_bytes())
 result["finite_policy_sha256"]=sha((HERE/"finite-source-policy.json").read_bytes())
 result["full_unused_SOURCE_endpoint_policy"]=load(HERE/"finite-source-policy.json")
 zip_contract(archive,manifest)
 return result
def bound_document(item):
 path=Path(item["path"]).resolve()
 require(path.is_relative_to(CACHE)and path.is_file()and sha(path.read_bytes())==item["sha256"],"bound ROOT receipt differs")
 return load(path)
def authorize(archive,path,prepared):
 path=path.resolve();require(path.is_relative_to(CACHE)and path.is_file(),"ROOT mutation release missing")
 release=load(path)
 require(release["authority"]=="ROOT"and release["status"]=="RELEASED_FINITE43_FAST_AFTER_INTEGRATED_REVIEW","ROOT mutation release not granted")
 for key in ("source_head","source_manifest_sha256","source_zip_sha256","payload_sha256","bundle","bundle_sha256","retained_M21_B","m21_overlay_sha256","finite_policy_sha256"):
  require(release[key]==prepared[key],"ROOT release does not bind:"+key)
 require(prepared["baseline_ready"]and release["baseline"]==prepared["baseline"],"actual complete full/ARM baseline not bound")
 require(release["environment_legs"]==["A","B"]and release["mutants"]==22 and release["expected_mutant_trials"]==43 and release["expected_pytest_trials"]==47,"campaign scope changed")
 require(release["semantic_exception_allowlist"]==[] and release["M21_exact_positive_CALL_A"]is True and release["reuse_M21_B_without_replay"]is True,"only exactM21A+retainedB permitted; no generic fallback")
 review=bound_document(release["independent_review"])
 require(review["status"]=="CLOSED"and review["findings_count"]==0 and review["bundle"]==prepared["bundle"]and review["source_head"]==SOURCE_HEAD and review["payload_sha256"]==PAYLOAD_SHA,"controller independent review not closed on exact source/bundle")
 return release
def execute(archive,release_path,label):
 require(bool(re.fullmatch("[A-Za-z0-9_-]{1,80}",label)),"invalid controlled run label")
 prepared=preflight(archive);release=authorize(archive,release_path,prepared)
 manifest,source,gate=source_contract(archive.resolve());baseline=prepared["baseline"]
 tag=baseline["image"]["tag"]
 require(gate._image_exists(tag),"existing qualified runner unavailable; no build/download allowed")
 image=gate._image_id(tag);require(image==baseline["image"]["id"],"actual qualified image differs")
 release_sha=sha(release_path.read_bytes());review_sha=release["independent_review"]["sha256"]
 run=HERE/"runs"/label;run.mkdir(parents=True,exist_ok=False)
 write_json(run/"preflight.json",prepared);write_json(run/"execution-release.json",release)
 command=gate.inner_command("run",rest=(gate.VENV_PYTHON,"-I","-B","-X","pycache_prefix=/scratch/si4-controller-fresh","/si4-control/inner.py",baseline["python"],baseline["machine"],ZIP_SHA,json.dumps(prepared["bundle"],sort_keys=True,separators=(",",":"))))
 spec=gate.ContainerSpec(image=image,command=command,platform="linux/amd64",network=False,mounts=(gate.source_mount(source),gate.Mount(target=gate.SCRATCH),gate.Mount(target="/si4-control",source=str(HERE),kind="bind",readonly=True),gate.Mount(target="/si4-archive",source=str(archive.resolve()),kind="bind",readonly=True),gate.Mount(target="/si4-evidence",source=str(run),kind="bind")),labels=((gate.LABEL_KEY,"1"),(gate.LABEL_KEY+".label",label),(gate.LABEL_KEY+".step","SI4-finite43-fast")))
 result={"status":"RUNNING","source_head":SOURCE_HEAD,"source_manifest_sha256":MANIFEST_SHA,"source_zip_sha256":ZIP_SHA,"payload_sha256":PAYLOAD_SHA,"bundle":prepared["bundle"],"bundle_sha256":prepared["bundle_sha256"],"baseline":baseline,"image":baseline["image"],"ROOT_release_sha256":release_sha,"ROOT_review_sha256":review_sha,"acceptance_exit":1}
 code=1
 try:
  outcome=gate.run_container(spec,run/"container.log",gate.PYTEST_TIMEOUT_S,echo=False)
  result.update(container_exit=outcome.exit_code,timed_out=outcome.timed_out,official_container_result=outcome.result)
  require(not outcome.timed_out and outcome.exit_code==0 and outcome.result is not None,"campaign infra/timeout/missing official result")
  require(set(outcome.result["steps"])=={"snapshot","install","run"}and all(step["exit"]==0 for step in outcome.result["steps"].values()),"official prepare/run not complete0")
  require(outcome.result["python"]==baseline["python"]and outcome.result["machine"]==baseline["machine"],"native campaign runtime differs")
  require(outcome.result["steps"]["snapshot"]["files"]==1546 and outcome.result["steps"]["snapshot"]["skipped"]==0,"campaign snapshot differs")
  native=load(run/"result.json");result["native_result_sha256"]=sha((run/"result.json").read_bytes())
  require(native["status"]=="QUALIFIED_ORIGINAL44_WITH_RETAINED_M21_B"and native["native_trials_executed"]==47 and native["new_mutant_trials"]==43,"exact43newmutant+4unionbaseline trials incomplete")
  require(native["final_source_and_scratch_identity_exact"]is True and native["source_zip_before_after_exact"]is True,"source/scratch restoration not qualified")
  require(native["python"]==baseline["python"]and native["machine"]==baseline["machine"]and native["platform"]=="linux","native trial runtime differs")
  require([leg["leg"]for leg in native["legs"]]==["A","B"]and[len(leg["mutations"])for leg in native["legs"]]==[22,21]and all(all(item["killed"]is True and item["restored_all_source_exact"]is True for item in leg["mutations"])for leg in native["legs"])and native["retained_M21_B"]==prepared["retained_M21_B"],"exact43new/retainedB named obligations incomplete")
  result["status"]="QUALIFIED_ORIGINAL44_WITH_RETAINED_M21_B_PENDING_ROOT_ACCEPTANCE";code=0
 except BaseException as error:
  result.update(status="RED_OR_UNQUALIFIED",failure_type=type(error).__name__,failure=str(error));(run/"host-failure.log").write_text(traceback.format_exc(),encoding="utf-8")
 finally:
  try:
   require(preflight(archive)==prepared,"source/plan/controller/proof inputs drift after campaign")
   require(authorize(archive,release_path,prepared)==release and sha(release_path.read_bytes())==release_sha,"ROOT release bytes changed")
   require(release["independent_review"]["sha256"]==review_sha,"ROOT review binding changed")
   require(gate._image_id(tag)==image,"runner tag/image changed aftercampaign")
   result["host_source_plan_bundle_proofs_release_image_before_after_exact"]=True
  except BaseException as error:
   result.update(status="RED_OR_UNQUALIFIED",identity_failure=str(error));code=1
  result["acceptance_exit"]=code
  result["container_log_sha256"]=sha((run/"container.log").read_bytes())if(run/"container.log").is_file()else None
  write_json(run/"qualified.json",result);print(json.dumps(result),flush=True)
 return code
def main():
 parser=argparse.ArgumentParser();parser.add_argument("mode",choices=("preflight","execute"));parser.add_argument("archive",type=Path);parser.add_argument("--report",type=Path);parser.add_argument("--release",type=Path);parser.add_argument("--label")
 args=parser.parse_args()
 if args.mode=="preflight":
  result=preflight(args.archive)
  if args.report:
   report=args.report.resolve();require(report.is_relative_to(HERE)and report.name not in BUNDLE,"report path outside controlled newcache")
   write_json(report,result)
  print(json.dumps(result),flush=True);return 0
 require(args.release is not None and args.label is not None,"explicit ROOT release+label required")
 return execute(args.archive,args.release,args.label)
if __name__=="__main__":raise SystemExit(main())
