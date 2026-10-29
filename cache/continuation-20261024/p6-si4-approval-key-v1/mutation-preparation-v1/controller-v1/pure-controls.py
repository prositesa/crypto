"""Pure stdlib qualifier/source-boundary models only; no pytest, Docker or product imports."""
from pathlib import Path
import ast,copy,hashlib,importlib.util,json,stat,tempfile,sys
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("apk_common_models",HERE/"common.py");c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
cat=c.load(HERE/"catalog.json");policy=c.load(HERE/"policy.json");manifest=c.load(Path(policy["archive_path"])/"manifest.json");original=manifest["files"];positive=[];negative=[]
def phase(node,part,outcome="passed",predicate=None,fqcn=None,frames=None):return {"id":node,"phase":part,"outcome":outcome,"predicate":predicate,"exception_fqcn":fqcn,"project_frames":frames or []}
def frame(w):return {"path":w["path"],"sha256":w["sha256"],"function":w["function"],"line":w["line_start"]}
def model(item=None,helper=False,did=False):
 ids=item["tests"] if item else policy["union_ids"];bad=ids[0] if item else None;phases=[]
 for node in ids:
  phases.append(phase(node,"setup"))
  frames=[];predicate=None;fqcn=None
  if node==bad:
   outer=item["test_origins"][node];terminal=item["terminal_assertion_origins"][node][-1 if helper else 0];frames=[frame(outer)]
   if terminal!=outer:frames.append(frame(terminal))
   predicate="Failed: DID NOT RAISE" if did else "AssertionError";fqcn="builtins.Failed" if did else "builtins.AssertionError"
  phases.append(phase(node,"call","failed"if node==bad else"passed",predicate,fqcn,frames));phases.append(phase(node,"teardown"))
 report={"exit_status":int(item is not None),"outcomes":{"passed":len(ids)-int(item is not None)},"deselected":0,"failures":[{"id":bad,"kind":"failed"}]if item else[],"skips":{}}
 if item:report["outcomes"]["failed"]=1
 if report["outcomes"]["passed"]==0:del report["outcomes"]["passed"]
 obs={"exit_status":int(item is not None),"collected":ids.copy(),"node_origins":{n:{"path":n.split("::")[0],"sha256":original[n.split("::")[0]]}for n in ids},"phases":phases,"pytest_root":".","pytest_config":{"path":"pyproject.toml","sha256":original["pyproject.toml"]},"actual_worker_uid_gid_groups":{"uid":[1000,1000,1000],"gid":[1000,1000,1000],"groups":[]},"WORK_expected_before_and_after_tests":True,"WORK_final_pristine_restored":True,"source_ZIP_controls_release_exact":True}
 expected=dict(original)
 if item:expected[item["path"]]=item["payload_sha256"]
 return report,obs,int(item is not None),ids,expected,item
def check(m):
 report,obs,code,ids,expected,item=m;c.normalize(report,obs,expected);c.qualify(report,obs,code,ids,item)
def reject(name,change,item=None,helper=False):
 m=model(item or cat["faults"][0],helper=helper);change(m)
 try:check(m)
 except (ValueError,KeyError):negative.append(name)
 else:raise AssertionError("negative model admitted:"+name)
check(model());positive.append("all17_pristine_union")
for item in cat["faults"]:
 check(model(item));positive.append(item["id"]+"_outer_AssertionError")
 if item["test_helper_allowed_only_with_outer_named_test_frame"]:check(model(item,helper=True));positive.append(item["id"]+"_exact_assert_wiped_with_outer")
check(model(cat["faults"][0],did=True));positive.append("exact_locked_builtins_Failed_true_DIDNOTRAISE")
def call(m):return next(p for p in m[1]["phases"]if p["phase"]=="call"and p["outcome"]=="failed")
for kind,value in [("foreign_failed_namespace","_pytest.outcomes.Failed"),("nearby_failed_namespace","builtins.OtherFailed"),("arbitrary_exception","trader_safebox.vault.errors.KeyNotFoundError"),("AssertionError_subclass","public.CustomAssertion")]:
 reject(kind,lambda m,v=value:call(m).update(exception_fqcn=v))
reject("generic_refusal_is_not_assertion",lambda m:call(m).update(predicate=None,exception_fqcn="trader_safebox.vault.errors.KeyMismatchError"))
reject("DIDNOTRAISE_without_observer_flag",lambda m:call(m).update(predicate=None,exception_fqcn="builtins.Failed"))
reject("setup_failure",lambda m:m[1]["phases"][0].update(outcome="failed"))
reject("teardown_failure",lambda m:m[1]["phases"][2].update(outcome="failed"))
reject("foreign_phase",lambda m:m[1]["phases"][0].update(phase="collect"))
reject("missing_phase",lambda m:m[1]["phases"].pop())
reject("duplicate_phase",lambda m:m[1]["phases"].append(copy.deepcopy(m[1]["phases"][0])))
reject("official_exit_mismatch",lambda m:m[0].update(exit_status=0))
reject("observer_exit_mismatch",lambda m:m[1].update(exit_status=0))
reject("no_failed_primary",lambda m:call(m).update(outcome="passed"))
reject("official_count_mismatch",lambda m:m[0]["outcomes"].update(failed=2))
reject("official_failure_missing",lambda m:m[0]["failures"].clear())
reject("official_failure_foreign_ID",lambda m:m[0]["failures"][0].update(id="tests/foreign.py::test_foreign"))
reject("official_failure_kind_error",lambda m:m[0]["failures"][0].update(kind="error"))
reject("deselected",lambda m:m[0].update(deselected=1))
reject("skip",lambda m:m[0].update(skips={"reason":1}))
reject("xfail",lambda m:m[0]["outcomes"].update(xfailed=1))
reject("collection_error",lambda m:m[0]["outcomes"].update(error=1))
reject("wrong_node_ID",lambda m:m[1]["collected"].__setitem__(0,"tests/foreign.py::test_foreign"))
reject("duplicate_node_ID",lambda m:m[1]["collected"].append(m[1]["collected"][0]))
reject("root_mismatch",lambda m:m[1].update(pytest_root="tests/safebox"))
reject("config_mismatch",lambda m:m[1]["pytest_config"].update(sha256="0"*64))
reject("origin_hash_mismatch",lambda m:next(iter(m[1]["node_origins"].values())).update(sha256="0"*64))
reject("origin_path_mismatch",lambda m:next(iter(m[1]["node_origins"].values())).update(path="tests/foreign.py"))
reject("frame_hash_mismatch",lambda m:call(m)["project_frames"][0].update(sha256="0"*64))
reject("outer_frame_missing",lambda m:call(m)["project_frames"].clear())
reject("outer_frame_wrong_function",lambda m:call(m)["project_frames"][0].update(function="foreign_test"))
reject("outer_frame_wrong_line",lambda m:call(m)["project_frames"][0].update(line=999999))
reject("product_AssertionError_not_credit",lambda m:call(m)["project_frames"].append({"path":m[5]["path"],"sha256":m[5]["payload_sha256"],"function":"sign","line":63}))
cleanup=next(e for e in cat["faults"]if e["test_helper_allowed_only_with_outer_named_test_frame"])
reject("helper_without_named_outer",lambda m:call(m)["project_frames"].pop(0),cleanup,True)
reject("unlisted_test_helper",lambda m:call(m)["project_frames"][-1].update(function="close_all"),cleanup,True)
reject("helper_line_outside_pin",lambda m:call(m)["project_frames"][-1].update(line=65),cleanup,True)
reject("helper_wrong_source_hash",lambda m:call(m)["project_frames"][-1].update(sha256="0"*64),cleanup,True)
for field in ["WORK_expected_before_and_after_tests","WORK_final_pristine_restored","source_ZIP_controls_release_exact"]:reject(field+"_missing",lambda m,k=field:m[1].update({k:False}))
for field,value in [("uid",[0,0,0]),("gid",[0,0,0]),("groups",[0])]:reject("worker_"+field+"_not_permanent1000",lambda m,k=field,v=value:m[1]["actual_worker_uid_gid_groups"].update({k:v}))
with tempfile.TemporaryDirectory(prefix="apk-pure-root-",dir=HERE)as td:
 root=Path(td);c.directory(root);positive.append("actual_regular_directory_root")
 f=root/"file";f.write_bytes(b"PUBLIC");c.regular(f);positive.append("actual_regular_file")
 try:c.inventory(f,[])
 except ValueError:negative.append("actual_regular_file_as_root")
 else:raise AssertionError("file root admitted")
 class ModeledLink:
  def lstat(self):return type("S",(),{"st_mode":stat.S_IFDIR})()
  def is_symlink(self):return True
  def is_junction(self):return False
  def __str__(self):return "modeled-root-symlink-no-native-privilege"
 class ModeledJunction(ModeledLink):
  def is_symlink(self):return False
  def is_junction(self):return True
 for label,obj in [("modeled_symlink_root",ModeledLink()),("modeled_junction_root",ModeledJunction())]:
  try:c.directory(obj)
  except ValueError:negative.append(label)
  else:raise AssertionError(label+" admitted")
result={"status":"PURE_MODELS_GREEN_NATIVE0_NOT_MUTANT_KILL_CREDIT","positive_count":len(positive),"negative_count":len(negative),"positives":positive,"negatives":negative,"controls_sha256":{n:c.sha((HERE/n).read_bytes())for n in ["common.py","controller.py","observer.py","catalog.json","policy.json","baseline.json"]},"root_types":"Actual physical directory/file controls; root symlink/junction boundaries honestly modeled via lstat/type methods only. No claim of actual symlink creation or native execution.","new_native_runs":0}
c.write(HERE/"pure-controls-result.json",result);print(json.dumps(result))
