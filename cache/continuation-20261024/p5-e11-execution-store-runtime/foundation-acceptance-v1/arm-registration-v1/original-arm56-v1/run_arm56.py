"""One original ARM56 pipeline through the unchanged strict native UID broker."""
import ast,hashlib,importlib.util,json,os,stat,sys,zipfile
from pathlib import Path
from typing import Sequence
HERE=Path(__file__).resolve().parent
PLAN=json.loads((HERE/"plan.json").read_text(encoding="utf-8"))
ARCHIVE=Path(PLAN["source_archive"]);SOURCE=ARCHIVE/"source"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def require(ok,why):
 if not ok:raise ValueError(why)
def write(data):(HERE/"native-result.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
def main():
 controls=json.loads((HERE/"control-pins.json").read_text(encoding="utf-8"))
 require(all(sha(HERE/n)==h for n,h in controls.items()),"controls before")
 require(sha(ARCHIVE/"manifest.json")==PLAN["manifest_sha256"],"manifest before")
 manifest=json.loads((ARCHIVE/"manifest.json").read_text(encoding="utf-8"))
 require(manifest["head"]==PLAN["source_head"] and len(manifest["files"])==PLAN["files"],"source binding")
 path=SOURCE/"scripts/linux_gate.py";require(sha(path)==PLAN["gate_sha256"]==manifest["files"]["scripts/linux_gate.py"],"gate before import")
 spec=importlib.util.spec_from_file_location("original_frozen_arm56",path);gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate;spec.loader.exec_module(gate)
 def identity():
  require(sha(ARCHIVE/"manifest.json")==PLAN["manifest_sha256"] and sha(ARCHIVE/"source.zip")==PLAN["ZIP_sha256"],"archive drift")
  found={};dirs=set()
  for current,children,names in os.walk(SOURCE,followlinks=False):
   children[:]=sorted(set(children)-set(gate.PRUNED_DIRECTORIES))
   for n in children:
    p=Path(current)/n;require(not p.is_symlink(),"directory symlink");dirs.add(p.relative_to(SOURCE).as_posix())
   for n in names:
    p=Path(current)/n;require(stat.S_ISREG(p.lstat().st_mode) and not p.is_symlink(),"special source");found[p.relative_to(SOURCE).as_posix()]=sha(p)
  expected_dirs={p.as_posix() for f in manifest["files"] for p in Path(f).parents if p.as_posix()!="."}
  require(found==manifest["files"] and dirs==expected_dirs,"all source/inventory/directory identity")
  with zipfile.ZipFile(ARCHIVE/"source.zip") as z:
   entries=[x for x in z.infolist() if not x.is_dir()];require(len(entries)==len(found) and {x.filename for x in entries}==set(found),"ZIP inventory")
   require(all(hashlib.sha256(z.read(x)).hexdigest()==found[x.filename] for x in entries),"all ZIPmember pins")
 identity()
 require(sha(SOURCE/"scripts/linux_uid_peer_fixture.py")==PLAN["uid_fixture_sha256"],"broker identity")
 require(len(gate.ARM64_SPOT_TESTS)==PLAN["spots"] and len(set(gate.ARM64_SPOT_TESTS))==PLAN["spots"],"exact ARM56")
 for rel in gate.ARM64_SPOT_TESTS:
  t=ast.parse((SOURCE/rel).read_text(encoding="utf-8"));require(any(isinstance(n,(ast.FunctionDef,ast.ClassDef)) for n in t.body),"literal ARMfile")
  for n in ast.walk(t):
   if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=="parametrize":
    names=ast.literal_eval(n.args[0]);require("request" not in ([x.strip() for x in names.split(",")] if isinstance(names,str) else names),"reserved request")
 original=gate.inner_command("arm64");require(original[-1:]==("--",),"original emptyseparator")
 command=original[:-1]
 # The original broker admits exactly this ARM tail. Only the unused empty
 # remainder separator is omitted; original parser/_rest semantics stay equal.
 namespace={"Sequence":Sequence,"_require":lambda ok:require(ok,"UID command refused")}
 tree=ast.parse((SOURCE/"scripts/linux_uid_peer_fixture.py").read_text(encoding="utf-8"));validator=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="validate_command")
 exec(compile(ast.Module(body=[validator],type_ignores=[]),"pinned_validate_command_only","exec"),namespace)
 namespace["validate_command"](command)
 try:namespace["validate_command"](original)
 except ValueError:pass
 else:raise ValueError("expected originalemptyseparator refusal missing")
 old_args=gate._parser().parse_args(list(original[3:]));new_args=gate._parser().parse_args(list(command[3:]))
 old_args.rest=gate._rest(old_args.rest);new_args.rest=gate._rest(new_args.rest)
 require(vars(old_args)==vars(new_args),"original parser semantics differ")
 tag,key=gate.runner_tag("arm64",SOURCE);require(gate._image_exists(tag) and gate._image_id(tag)==PLAN["image_id"],"offline exact ARMimage")
 native=gate.uid_fixture_spec(gate.ContainerSpec(image=PLAN["image_id"],command=command,platform="linux/arm64",mounts=(gate.source_mount(SOURCE),gate.Mount(target=gate.SCRATCH)),labels=gate._labels("P5-FOUNDATION-ORIGINAL-ARM56-20261029","arm64")),gate.ARM64_TIMEOUT_S)
 require(not native.network and not native.env and native.user=="0:0","originalspec defaults")
 report={"status":"RUNNING","source_head":PLAN["source_head"],"files":PLAN["files"],"manifest_sha256":PLAN["manifest_sha256"],"ZIP_sha256":PLAN["ZIP_sha256"],"image_id":PLAN["image_id"],"image_tag":tag,"image_key":key,"spots":56,"original_arm64_inner":True,"pure_command_validator_and_parser_equivalence":True,"A_B_reruns":0};write(report)
 try:
  outcome=gate.run_container(native,HERE/"native-ARM56.log",gate.ARM64_TIMEOUT_S,echo=False);report.update(exit=outcome.exit_code,timed_out=outcome.timed_out,summary=outcome.result,raw_sha256=sha(HERE/"native-ARM56.log"));issues=[];result=outcome.result
  if outcome.exit_code!=0 or outcome.timed_out or result is None:issues.append("ARM failed/infra")
  else:
   if result["machine"]!=PLAN["machine"] or result["python"]!=PLAN["python"]:issues.append("runtime identity")
   steps=result["steps"];expected={"snapshot","install","pip-check","vp08-runtime","vp08-dev","ruff-src",gate.SPOT_STEP}
   if set(steps)!=expected:issues.append("original ARMstep inventory")
   issues+=gate.single_findings(steps)
   snap=steps.get("snapshot",{})
   if snap.get("files")!=PLAN["files"] or snap.get("skipped")!=0:issues.append("snapshot identity")
   observed=steps.get(gate.SPOT_STEP,{}).get("report")or{}
   if observed.get("deselected")!=0 or set(observed.get("outcomes",{}))!={"passed"}:issues.append("nonpass/deselection")
  report.update(issues=issues,status="ORIGINAL_ARM56_GREEN" if not issues else "RED_OR_UNQUALIFIED")
 except BaseException as exc:report.update(status="RED_OR_UNQUALIFIED",failure_type=type(exc).__name__,failure=str(exc))
 finally:
  try:
   identity();require(all(sha(HERE/n)==h for n,h in controls.items()),"controls after");require(gate._image_id(tag)==PLAN["image_id"],"image drift");report["source_ZIP_image_controls_before_after_exact"]=True
  except BaseException as exc:report.update(status="RED_OR_UNQUALIFIED",identity_failure=str(exc))
  write(report)
 print(json.dumps({k:report.get(k) for k in ["status","source_head","issues","source_ZIP_image_controls_before_after_exact"]}))
 return 0 if report["status"]=="ORIGINAL_ARM56_GREEN" else 1
if __name__=="__main__":raise SystemExit(main())
