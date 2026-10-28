"""Frozen changed-fixture correctness only; never a timing measurement or phase gate."""
import ast,hashlib,importlib.util,json,subprocess,sys,traceback
from pathlib import Path
ROOT=Path("C:/Users/NSDAA/CRYPTO");BASE=Path(__file__).resolve().parent;E=BASE.parent
ARCHIVE=ROOT/".cache/continuation-20261024/linux-archives/P5-E2-COLD-FIXTURES-FIRST-SOURCE-20261028";SOURCE=ARCHIVE/"source";HEAD="ff40f758481fa3abe65de02d781b06c1ad171148";LEG=sys.argv[1];assert LEG in {"A","B"}
manifest=json.loads((ARCHIVE/"manifest.json").read_text(encoding="utf-8"));assert manifest["head"]==HEAD and len(manifest["files"])==1579
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();manifest_sha=sha(ARCHIVE/"manifest.json")
controls={name:sha(BASE/name) for name in ["verify_factories.py","inner.py","selectors.json","reference-pins.json","extraction-map.json","run_qualification.py"]};refs=json.loads((BASE/"reference-pins.json").read_text(encoding="utf-8"))
for name,digest in refs.items():
 assert sha(E/"before"/name)==digest
 assert hashlib.sha256(subprocess.check_output(["git","show","8c270d9d915cd977da535b68a5ceccba68dc2934:tests/unit/execution/"+name],cwd=ROOT)).hexdigest()==digest,name

def intact():
 assert sha(ARCHIVE/"manifest.json")==manifest_sha and sha(ARCHIVE/"source.zip")==manifest["archive_sha256"]
 assert all(sha(SOURCE/name)==digest for name,digest in manifest["files"].items())
 assert all(sha(BASE/name)==digest for name,digest in controls.items())
 assert all(sha(E/"before"/name)==digest for name,digest in refs.items())
intact();selectors=json.loads((BASE/"selectors.json").read_text(encoding="utf-8"))
for selector in selectors:
 name,separator,node=selector.partition("::");tree=ast.parse((SOURCE/name).read_text(encoding="utf-8"))
 if separator:assert sum(isinstance(x,ast.FunctionDef) and x.name==node for x in tree.body)==1,selector
 for fn in ast.walk(tree):
  if not isinstance(fn,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
  for dec in fn.decorator_list:
   if not(isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=="parametrize"):continue
   arg=dec.args[0] if dec.args else next((x.value for x in dec.keywords if x.arg=="argnames"),None)
   names=[x.strip() for x in arg.value.split(",")] if isinstance(arg,ast.Constant) and isinstance(arg.value,str) else [x.value for x in arg.elts if isinstance(x,ast.Constant)] if isinstance(arg,(ast.Tuple,ast.List)) else []
   assert "request" not in names
spec=importlib.util.spec_from_file_location("cold_fixture_host_gate",SOURCE/"scripts/linux_gate.py");gate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gate;spec.loader.exec_module(gate)
tag,key=gate.runner_tag("amd64",SOURCE);assert gate._image_exists(tag);image=gate._image_id(tag);assert image=="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
out=BASE/("native-"+LEG);out.mkdir(exist_ok=False)
container=gate.ContainerSpec(image=image,command=gate.inner_command("run",rest=(gate.VENV_PYTHON,"-I","/cold-control/inner.py",LEG)),mounts=(gate.source_mount(SOURCE),gate.Mount(target=gate.SCRATCH),gate.Mount(target="/cold-control",source=str(BASE),kind="bind",readonly=True),gate.Mount(target="/cold-reference",source=str(E/"before"),kind="bind",readonly=True),gate.Mount(target="/cold-evidence",source=str(out),kind="bind")),labels=((gate.LABEL_KEY,"1"),(gate.LABEL_KEY+".label","P5-E2-COLD-FIXTURES-CORRECTNESS-"+LEG),(gate.LABEL_KEY+".step","fixture-correctness")))
result={"status":"RUNNING","source_head":HEAD,"source_pins":1579,"source_zip_sha256":manifest["archive_sha256"],"manifest_sha256":manifest_sha,"leg":LEG,"image_tag":tag,"image_id":image,"controls":controls,"reference_pins":refs,"timing_credit":0,"Pfile7_included":LEG=="A","B7_reserved_for_ROOT_cold_timing":True,"acceptance_exit":1}
(out/"running.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
try:
 outcome=gate.run_container(container,out/"container.log",timeout_s=gate.PYTEST_TIMEOUT_S)
 result.update(container_exit=outcome.exit_code,timed_out=outcome.timed_out,official_container_result=outcome.result)
 assert not outcome.timed_out and outcome.exit_code==0 and outcome.result is not None
 assert outcome.result["machine"]=="x86_64" and outcome.result["python"]=="3.14.8"
 assert set(outcome.result["steps"])=={"snapshot","install","run"} and all(x["exit"]==0 for x in outcome.result["steps"].values())
 native=json.loads((out/"native-result.json").read_text(encoding="utf-8"));result["native"]=native;report=native["official_report"]
 assert native["status"]=="CORRECTNESS_ONLY_GREEN" and report["exit_status"]==0 and set(report["outcomes"])=={"passed"} and report["deselected"]==0 and not report["failures"] and not report["skips"]
 if LEG=="A":
  eq=json.loads((out/"fixture-equivalence.json").read_text(encoding="utf-8"));assert eq["status"]=="NATIVE_PARENT_FIXTURE_EQUIVALENCE_GREEN" and eq["independent_frozen_parent_dependency_graph"] and eq["Pfile_import_avoids_whole_unit_modules"];result["fixture_equivalence"]=eq
 result["status"]="CHANGED_FIXTURE_CORRECTNESS_GREEN_ONLY";result["acceptance_exit"]=0
except BaseException as exc:
 result.update(status="RED_OR_UNQUALIFIED",failure=str(exc));(out/"host-failure.log").write_text(traceback.format_exc(),encoding="utf-8")
 if (out/"native-result.json").is_file():result["native"]=json.loads((out/"native-result.json").read_text(encoding="utf-8"))
finally:
 try:intact();assert gate._image_id(tag)==image;result["source_manifest_zip_controls_reference_image_before_after_exact"]=True
 except BaseException as exc:result.update(status="RED_OR_UNQUALIFIED",identity_failure=str(exc),acceptance_exit=1)
 result["raw_container_log_sha256"]=sha(out/"container.log") if (out/"container.log").is_file() else None
 for name in ["fixture-equivalence.log","pytest.log","pytest-official.json","fixture-equivalence.json"]:
  if (out/name).is_file():result[name+"_sha256"]=sha(out/name)
 (out/"qualified.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(json.dumps({k:v for k,v in result.items() if k not in {"official_container_result","native","fixture_equivalence","controls","reference_pins"}}),flush=True)
raise SystemExit(result["acceptance_exit"])
