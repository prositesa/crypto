"""Diagnostic-only code-frame capture on one stock x86 function; no acceptance credit."""
import ast,hashlib,importlib.util,json,os,stat,subprocess,sys,time,zipfile
from dataclasses import replace
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
PLAN=json.loads((HERE/"diag-plan.json").read_text(encoding="utf-8"))
ARCHIVE=Path(PLAN["source_archive"]);SOURCE=ARCHIVE/"source"

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def require(ok,why):
 if not ok:raise ValueError(why)
def dump(p,data):p.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
def load_gate():
 path=SOURCE/"scripts/linux_gate.py"
 require(sha(path)==PLAN["gate_sha256"],"gate before import")
 spec=importlib.util.spec_from_file_location("frozen_original_arm180",path)
 gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate;spec.loader.exec_module(gate)
 return gate

def identity(gate,controls):
 require(stat.S_ISDIR(SOURCE.lstat().st_mode) and not SOURCE.is_symlink(),"source root type")
 require(sha(ARCHIVE/"manifest.json")==PLAN["manifest_sha256"] and sha(ARCHIVE/"source.zip")==PLAN["ZIP_sha256"],"archive identity")
 manifest=json.loads((ARCHIVE/"manifest.json").read_text(encoding="utf-8"))
 require(manifest["head"]==PLAN["source_head"] and len(manifest["files"])==PLAN["files"],"source coordinate")
 found={};dirs=set()
 for current,children,names in os.walk(SOURCE,followlinks=False):
  children[:]=sorted(set(children)-set(gate.PRUNED_DIRECTORIES))
  for n in children:
   p=Path(current)/n;require(stat.S_ISDIR(p.lstat().st_mode) and not p.is_symlink(),"source directory type");dirs.add(p.relative_to(SOURCE).as_posix())
  for n in names:
   p=Path(current)/n;require(stat.S_ISREG(p.lstat().st_mode) and not p.is_symlink(),"source file type");found[p.relative_to(SOURCE).as_posix()]=sha(p)
 expected_dirs={p.as_posix() for f in manifest["files"] for p in Path(f).parents if p.as_posix()!="."}
 require(found==manifest["files"] and dirs==expected_dirs,"full source/directory inventory")
 with zipfile.ZipFile(ARCHIVE/"source.zip") as z:
  rows=[x for x in z.infolist() if not x.is_dir()]
  require(len(rows)==len(found) and len({x.filename for x in rows})==len(rows) and {x.filename for x in rows}==set(found),"unique ZIPmember inventory")
  require(all(hashlib.sha256(z.read(x)).hexdigest()==found[x.filename] for x in rows),"all ZIPmember pins")
 require(all(sha(HERE/n)==h for n,h in controls.items()),"all diagnostic controls")
 require(found["scripts/linux_uid_peer_fixture.py"]==PLAN["uid_fixture_sha256"],"broker identity")

def container_spec(gate):
 # Stock B spec/UID/bootstrap/mounts/env/profile/limits remain; additive diagnostic plugin only.
 extra=("-p",PLAN["plugin_name"],PLAN["selector"])
 base=gate.leg_spec(PLAN["image_id"],PLAN["label"],"B",extra)
 plugin=gate.Mount(target=PLAN["plugin_target"],source=str(HERE/"p5_diag_c5.py"),kind="bind",readonly=True)
 output=gate.Mount(target=PLAN["output_target"],source=str(HERE/"out"),kind="bind",readonly=False)
 return replace(base,mounts=(*base.mounts,plugin,output))

def authorize():
 pins_path=HERE/"diag-control-pins.json";prepared=HERE/"prepared-diag.json";release_path=HERE/"ROOT-native-release.json"
 controls=json.loads(pins_path.read_text(encoding="utf-8"))
 require(all(sha(HERE/n)==h for n,h in controls.items()),"controls authorization")
 ready=json.loads(prepared.read_text(encoding="utf-8"))
 require(ready.get("controls")==controls and ready.get("controls_sha256")==sha(pins_path),"prepared/controlpins exact binding")
 release=json.loads(release_path.read_text(encoding="utf-8"))
 require(release.get("status")=="RELEASED_ONE_DIAGNOSTIC_X86_FRAMES" and release.get("prepared_sha256")==sha(prepared) and release.get("controls")==controls and release.get("source_head")==PLAN["source_head"] and release.get("external_timeout_s")==180 and release.get("selector")==PLAN["selector"],"exact Root one-attempt release")
 return controls,{"release":sha(release_path),"prepared":sha(prepared),"control_pins":sha(pins_path)}

def worker():
 controls,_=authorize()
 gate=load_gate();identity(gate,controls)
 outcome=gate.run_container(container_spec(gate),HERE/"native-DIAG.log",PLAN["external_timeout_s"],echo=False)
 dump(HERE/"worker-outcome.json",{"name":outcome.name,"exit_code":outcome.exit_code,"timed_out":outcome.timed_out,"result":outcome.result})
 return outcome.exit_code

def stop_owned(gate):
 # The outer worker watchdog cannot signal any other gate/container.
 key=gate.LABEL_KEY+".label"
 done=gate._docker(["docker","ps","--all","--quiet","--filter","label="+key+"="+PLAN["label"]],timeout_s=5)
 require(done.returncode==0,"enumerate own container for timeout cleanup")
 stopped=[]
 for ident in done.stdout.split():
  info=gate._docker(["docker","inspect",ident],timeout_s=5)
  require(info.returncode==0,"inspect own timeout container")
  row=json.loads(info.stdout)[0]
  require(row["Id"].startswith(ident) and row["Image"]==PLAN["image_id"] and row["Config"]["Labels"].get(key)==PLAN["label"],"timeout cleanup identity")
  if row["State"]["Running"]:
   killed=gate._docker(["docker","kill",row["Id"]],timeout_s=5);require(killed.returncode==0,"kill only own timed-out container")
  stopped.append(row["Id"])
 return stopped

def main():
 controls,initial_bindings=authorize()
 prepared=HERE/"prepared-diag.json";release_path=HERE/"ROOT-native-release.json"
 require(not any((HERE/n).exists() for n in ["native-result.json","native-DIAG.log","worker-outcome.json","worker-driver.log","launch-binding.json"]),"prior attempt forbidden")
 require(stat.S_ISDIR((HERE/"out").lstat().st_mode) and not (HERE/"out").is_symlink() and not any((HERE/"out").iterdir()),"fresh bounded diagnostic output only")
 gate=load_gate();identity(gate,controls)
 tag,key=gate.runner_tag("amd64",SOURCE)
 require(gate._image_exists(tag) and gate._image_id(tag)==PLAN["image_id"],"exact offline x86 image")
 report={"status":"RUNNING","source_head":PLAN["source_head"],"files":PLAN["files"],"image_id":PLAN["image_id"],"image_tag":tag,"image_key":key,"selector":PLAN["selector"],"expected_passed":2,"external_timeout_s":180,"wholeARM_or_phase_acceptance":False,"all31_credit":False,"profile_plugin":"current-node/code-frame sampler only","diagnostic_not_acceptance":True,"acceptance_credit":False}
 dump(HERE/"launch-binding.json",{"Root_release_sha256":sha(release_path),"prepared_sha256":sha(prepared),"controls":controls,"plan":PLAN})
 dump(HERE/"native-result.json",report)
 started=time.monotonic();timed_out=False
 try:
  with (HERE/"worker-driver.log").open("wb") as driver:
   child=subprocess.Popen([sys.executable,"-I","-B",str(Path(__file__).resolve()),"--worker"],stdout=driver,stderr=subprocess.STDOUT)
   try:code=child.wait(timeout=PLAN["external_timeout_s"])
   except subprocess.TimeoutExpired:
    timed_out=True;child.terminate();report["stopped_owned_containers"]=stop_owned(gate)
    try:child.wait(timeout=5)
    except subprocess.TimeoutExpired:child.kill();child.wait(timeout=5)
    code=124
  report.update(exit_code=code,external_timed_out=timed_out,worker_elapsed_s=time.monotonic()-started)
  if (HERE/"worker-outcome.json").is_file():report["stock_outcome"]=json.loads((HERE/"worker-outcome.json").read_text(encoding="utf-8"))
  result=report.get("stock_outcome",{}).get("result");issues=[]
  if timed_out or code!=0 or not result:issues.append("failed/timeout/no terminal stock result")
  else:
   require(result["machine"]==PLAN["machine"] and result["python"]==PLAN["python"],"runtime identity")
   steps=result["steps"];require(set(steps)=={"snapshot","install","pytest-B"},"exact stock focused steps")
   issues+=gate.single_findings(steps)
   require(steps["snapshot"].get("files")==PLAN["files"] and steps["snapshot"].get("skipped")==0,"stock WORK snapshot")
   observed=steps["pytest-B"]["report"]
   require(observed.get("outcomes")=={"passed":2} and observed.get("deselected")==0,"exact two cases/no other outcomes")
  report.update(issues=issues,status="DIAGNOSTIC_CAPTURE_COMPLETE_NOT_ACCEPTANCE" if not issues else "DIAGNOSTIC_INCOMPLETE_NOT_ACCEPTANCE")
 except BaseException as exc:report.update(status="DIAGNOSTIC_INCOMPLETE_NOT_ACCEPTANCE",failure_type=type(exc).__name__,failure=str(exc))
 finally:
  try:
   final_controls,final_bindings=authorize()
   require(final_bindings==initial_bindings and final_controls==controls,"Rootrelease/prepared/controlpins changed afterlaunch")
   identity(gate,controls);require(gate._image_id(tag)==PLAN["image_id"],"image after");report["source_ZIP_manifest_image_controls_before_after_exact"]=True
   report["release_prepared_controlpins_before_after_exact"]=True
  except BaseException as exc:report.update(status="DIAGNOSTIC_INCOMPLETE_NOT_ACCEPTANCE",identity_failure=str(exc))
  report["artifact_sha256"]={n:sha(HERE/n) for n in ["native-DIAG.log","worker-driver.log","worker-outcome.json"] if (HERE/n).is_file()}
  allowed_output={"header.json","frames.jsonl","finish.json"}
  output_files=list((HERE/"out").iterdir())
  require(all(p.name in allowed_output and stat.S_ISREG(p.lstat().st_mode) and not p.is_symlink() and p.stat().st_size<=8*1024*1024 for p in output_files),"bounded whitelisted diagnostic output")
  report["diagnostic_output_sha256"]={p.name:sha(p) for p in output_files}
  report["acceptance_credit"]=False
  dump(HERE/"native-result.json",report)
 print(json.dumps({k:report.get(k) for k in ["status","external_timed_out","issues","source_ZIP_manifest_image_controls_before_after_exact"]}))
 return 0 if report["status"]=="DIAGNOSTIC_CAPTURE_COMPLETE_NOT_ACCEPTANCE" else 1
if __name__=="__main__":raise SystemExit(worker() if sys.argv[1:]==["--worker"] else main())
