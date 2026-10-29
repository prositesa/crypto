"""Exact final-source companion for original gate_main; no native execution in preflight."""
from pathlib import Path
import hashlib,importlib.util,json,sys
HERE=Path(__file__).resolve().parent
p=HERE/"common.py"
if p.is_symlink()or not p.is_file()or hashlib.sha256(p.read_bytes()).hexdigest()!="4714ecac9edf167b3f70d4b92a44d2a462a3d50f95ce2546a5c965a3426e3d59":raise ValueError("exact helper differs before import")
sys.path.insert(0,str(HERE))
from common import archive_identity,directory,inventory,load,regular,require,sha,target,write

def gate_module(source,m,policy):
 for name in policy["consumed_SOURCE_controls"]:target(source,name,m["files"][name])
 spec=importlib.util.spec_from_file_location("approval_final_official_gate",source/"scripts/linux_gate.py");g=importlib.util.module_from_spec(spec);sys.modules[spec.name]=g;spec.loader.exec_module(g);return g

def affected(policy):
 root=Path(policy["affected_directory"]);regular(root/"run-frozen.py");require(sha((root/"run-frozen.py").read_bytes())==policy["affected_adapter_sha256"],"current affected adapter changed")
 qpath=root/"qualified.json"
 if not qpath.exists():return {"qualified":False,"reason":"current affected15 each A/B/ARM not yet run; full release refuses until actual proof"}
 regular(qpath);q=load(qpath)
 for key in ["source_head","source_files","source_zip_sha256","source_manifest_sha256"]:require(q[key]==policy[key],"current affected source differs:"+key)
 require(q["acceptance_exit"]==0 and q["all_source_ZIP_adapter_final_exact"]and q["adapter_sha256"]==policy["affected_adapter_sha256"]and [(x["kind"],x["passed"])for x in q["native"]]==[("A",15),("B",15),("ARM",15)],"current affected actual legs not GREEN")
 for x in q["native"]:
  kind=x["kind"]
  for suffix,key in [("-raw.json","raw_sha256"),(".log","log_sha256"),(".xml","junit_sha256")]:regular(root/(kind+suffix));require(sha((root/(kind+suffix)).read_bytes())==x[key],"current affected raw artifact differs")
 return {"qualified":True,"qualification_path":str(qpath),"qualification_sha256":sha(qpath.read_bytes()),"actual_each":15,"native":q["native"]}

def preflight():
 policy=load(HERE/"policy.json");archive=Path(policy["archive_path"]);m,dirs=archive_identity(archive,policy);source=archive/"source";g=gate_module(source,m,policy);require(inventory(source,g.PRUNED_DIRECTORIES)==(m["files"],dirs),"full final source files/types/dirs differ");require(not g.ALLOWED_NONWINDOWS_SKIPS,"original strict judge required")
 for path,digest in policy["effective_inputs"].items():regular(Path(path));require(sha(Path(path).read_bytes())==digest,"current effective input differs")
 proofs={}
 for name,p in policy["proofs"].items():
  path=Path(p["path"]);regular(path);raw=path.read_bytes();require(sha(raw)==p["sha256"],"frozen source/retained proof differs:"+name);proofs[name]=json.loads(raw.decode("utf-8"))
 require(proofs["source_union"]["all1557_incoming_nonowned_main_blobs_exact"]and proofs["source_union"]["all3_owned_approval_product_tests_and_reused_KeyManager_FileVault_exact64bb"],"actualmain union source proof differs")
 require(proofs["input_retention"]["runtime_import_closure_count"]==27 and proofs["input_retention"]["gate_whole_module_AST_inverse_only_ARM46_append_intake47"],"retained runtime/gate dependency qualification differs")
 for n,h in proofs["input_retention"]["runtime_import_closure_all_old_bytes_exact"].items():target(source,n,h)
 for n,h in proofs["input_retention"]["config_locks_conftest_clock_UID_helper_inputs_exact"].items():target(source,n,h)
 require(proofs["source_review"]["status"]==proofs["finite_controller_review"]["status"]=="CLOSED0"and proofs["source_review"]["findings"]==proofs["finite_controller_review"]["findings"]==[]and proofs["finite_controller_review"]["findings_count"]==0 and proofs["finite_actual_independent"]["status"]=="CLOSED0_BOUNDED_FINITE21_TWO_ROUNDS_RAW_ACCEPTANCE"and proofs["finite_actual_independent"]["findings_count"]==0 and proofs["finite_actual_independent"]["findings"]==[],"retained source/controller/actualraw review incomplete")
 require(proofs["finite_result"]["acceptance_exit"]==0 and proofs["finite_result"]["native_trials"]==46 and proofs["finite_result"]["mutant_trials"]==42 and proofs["finite_result"]["all_source_WORK_restores_ZIP_controls_release_final_exact"],"actual original finite46 incomplete")
 require(proofs["finite_owner_actual230"]["all_saved_raw_log_observation_trial_qualification_pins_verified"]==230,"actual230 savedraw qualification incomplete")
 bundle={n:sha((HERE/n).read_bytes())for n in ["controller.py","common.py","policy.json"]};return {"status":"PREPARED_ORIGINAL_FULL_FINAL_SOURCE_AFFECTED_ACTUAL_AND_ROOT_RELEASE_REQUIRED","source_head":policy["source_head"],"source_files":policy["source_files"],"source_zip_sha256":policy["source_zip_sha256"],"source_manifest_sha256":policy["source_manifest_sha256"],"bundle":bundle,"bundle_sha256":sha(json.dumps(bundle,sort_keys=True,separators=(",",":")).encode()),"effective_inputs":policy["effective_inputs"],"proofs":policy["proofs"],"affected":affected(policy),"retained17_and42_input_qualified":True,"original_gate_sha256":m["files"]["scripts/linux_gate.py"],"full_phase_acceptance":False}

def authorize(path,prepared):
 regular(path);release=load(path);require(release["authority"]=="ROOT"and release["status"]=="RELEASED_ONE_ORIGINAL_FULL_APPROVAL_KEY_FINAL_SOURCE","ROOT exact final full release missing")
 for key in ["source_head","source_files","source_zip_sha256","source_manifest_sha256","bundle","bundle_sha256","effective_inputs","proofs","affected","original_gate_sha256"]:require(release[key]==prepared[key],"exact ROOT full release binding differs:"+key)
 require(prepared["affected"]["qualified"],"current affected input checks required before full")
 review=release["independent_review"];regular(Path(review["path"]));raw=Path(review["path"]).read_bytes();d=json.loads(raw.decode("utf-8"));require(sha(raw)==review["sha256"]and d["status"]=="CLOSED0"and d["findings_count"]==0 and d["source_head"]==prepared["source_head"]and d["bundle"]==prepared["bundle"],"exact final source/wrapper integrated review missing")
 return release
