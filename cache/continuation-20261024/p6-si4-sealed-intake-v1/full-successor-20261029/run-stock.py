"""One untouched original full gate_main on frozen source; LOG_ROOT relocation only."""
from pathlib import Path
import hashlib,importlib.util,json,sys,traceback,contextlib
HERE=Path(__file__).resolve().parent
C=HERE.parent/"oracle-fixture-repair-v1"/"finite59-v1"
SHA=lambda b:hashlib.sha256(b).hexdigest()
SELF=SHA(Path(__file__).read_bytes());path=C/"controller.py"
if path.is_symlink()or not path.is_file()or SHA(path.read_bytes())!="8118e15b9a0389f75cfde82f1fa79c97f68bc7d379e4887e2860837d1de58b4e":raise ValueError("released controller pin differs before import")
sys.path.insert(0,str(C));spec=importlib.util.spec_from_file_location("si5_released_controller",path);c=importlib.util.module_from_spec(spec);sys.modules[spec.name]=c;spec.loader.exec_module(c)
release_path=C/"ROOT-release.json";prepared=c.preflight();release=c.authorize(release_path,prepared);release_sha=SHA(release_path.read_bytes());policy=c.load(C/"policy.json");archive=Path(policy["archive_path"]);m,dirs=c.archive_identity(archive,policy);source=archive/"source";g=c.gate_module(source,m,policy);image=policy["image"];c.require(g._image_exists(image["tag"])and g._image_id(image["tag"])==image["id"],"existing qualified image required; no build/download")
label="P6-SI4-SEALED-INTAKE-FULL-20261029";logroot=HERE/"stock";c.require(not(logroot/label).exists(),"one original gate already attempted; preserve it")
g.LOG_ROOT=logroot
record={"status":"RUNNING","source_head":policy["source_head"],"source_files":1559,"source_zip_sha256":policy["source_zip_sha256"],"source_manifest_sha256":policy["source_manifest_sha256"],"ROOT_release_sha256":release_sha,"ROOT_review_sha256":release["independent_review"]["sha256"],"original_gate_sha256":m["files"]["scripts/linux_gate.py"],"wrapper_sha256":SELF,"bundle":prepared["bundle"],"image":image,"only_gate_configuration_delta":"LOG_ROOT relocated to canonical evidence; original gate_main/specs/argv/limits/settings/judge untouched","original_git_head_behavior":"unknown for archive without .git; preserve stock summary field truthfully; explicit source binding is this1559file archive+ZIP+manifest","full_phase_acceptance":False,"acceptance_exit":1};c.write(HERE/"qualified.json",record);code=1
try:
 with(HERE/"original-host.log").open("w",encoding="utf-8")as out,contextlib.redirect_stdout(out),contextlib.redirect_stderr(out):
  exit_status=g.gate_main(label)
 record["original_gate_exit"]=exit_status;paths=list((logroot/label).glob("run-*/summary.json"));c.require(len(paths)==1,"one actual original summary required");summarypath=paths[0];summary=c.load(summarypath);record["summary_path"]=str(summarypath);record["summary_sha256"]=SHA(summarypath.read_bytes());record["actual_original_summary"]=summary
 c.require(exit_status==0 and summary["verdict"]=="GREEN"and not summary["findings"]and summary["policy"]=={"mode":"strict","allowed_nonwindows_skips":[]}and summary["image"]==image,"original whole gate not strict GREEN")
 c.require(summary["locks"]=={name:m["files"][name]for name in g.IMAGE_LOCKS},"original locks differ")
 actual={}
 for job in ["tools","pytest-A","pytest-B"]:
  rawpath=summarypath.parent/(job+".log");text=rawpath.read_text(encoding="utf-8");c.require(text.count(g.RESULT_MARKER)==1,"exact actual original result required:"+job);raw=g.find_result(text);actual[job]=raw;steps=raw["steps"];expected={"snapshot","install",*g.TOOL_STEPS}if job=="tools"else{"snapshot","install",job}
  c.require(raw["python"]=="3.14.8"and raw["machine"]=="x86_64"and set(steps)==expected and all(s["exit"]==0 for s in steps.values())and steps["snapshot"]["files"]==1559 and steps["snapshot"]["skipped"]==0,"actual original runtime/step inventory differs:"+job)
  if job!="tools":
   report=steps[job]["report"];passed=report["outcomes"].get("passed");c.require(type(passed)is int and passed>=g.PASSED_FLOOR and report["outcomes"]=={"passed":passed}and report["exit_status"]==0 and not report["deselected"]and not report["skips"]and not report["failures"],"actual original full pytest not zero-other:"+job)
  record[job+"_log_sha256"]=SHA(rawpath.read_bytes())
 c.require(summary["counts"]==g._counts(actual),"stock summary/raw count parity differs");record["actual_raw_results"]=actual;record["status"]="QUALIFIED_ORIGINAL_FULL_TOOLS_A_B_PENDING_ROOT_ACCEPTANCE";code=0
except BaseException as error:
 record.update(status="RED_OR_UNQUALIFIED",failure_type=type(error).__name__,failure=str(error));(HERE/"failure.log").write_text(traceback.format_exc(),encoding="utf-8")
finally:
 try:
  c.require(c.preflight()==prepared and c.authorize(release_path,prepared)==release and SHA(release_path.read_bytes())==release_sha,"source/baseline/bundle/release/review drift")
  c.require(c.inventory(source,g.PRUNED_DIRECTORIES)==(m["files"],dirs)and g._image_id(image["tag"])==image["id"]and SHA(Path(__file__).read_bytes())==SELF,"full source/image/launcher beforeafter drift");record["all_source_ZIP_controls_release_image_before_after_exact"]=True
 except BaseException as error:record.update(status="RED_OR_UNQUALIFIED",identity_failure=str(error));code=1
 record["acceptance_exit"]=code;c.write(HERE/"qualified.json",record)
print(json.dumps({k:v for k,v in record.items()if k not in {"actual_original_summary","actual_raw_results","bundle"}}),flush=True)
raise SystemExit(code)
