"""Finite native X13 direct witness and changed manifest/document controls only."""
import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ast,io,json,os,platform,stat,subprocess,traceback,zipfile
from si2_common import gate_module,inventory,load,qualify,require,sha,verify_pins,write_json,normalize_recorders,edit_bytes
HEAD="e415766b11ff31a06fe3bdf3ea5d2fbc76da4cea"
MSHA="beb682f7f4dfb8a61eacdf5f11e3eb6169abc52a988748873a31635fb0523e85"
ZSHA="cae35b02e19fdecd04c3fcc8148e10b941614b129df94a65e266cc25b78e73b9"
IMAGE="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
COMMON_SHA="43bf5ce02964bab216d9185575b69be664c0e39b14b23b81e31b9188d699b3cb"
PLUGIN_SHA="8a42906371acd644b6526c815ddc223e590b716e342adadc53c50708604477c5"
PAYLOAD_SHA="91225c58b77518bd855b44486e6b295ed499adba0faa89251d8b1a3328292f11"
BUNDLE=("run_direct_controls.py","si2_common.py","strict_plugin.py")
NODE="tests/safebox/test_deny_entry_casefold.py::test_permanent_deny_matches_uppercase_path"
TARGET="src/trader_safebox/venues/common.py"
MUTATED="425684406602f23557f93d65891a9e866614cff14912837102cc114a72221ee7"
LABEL="SI2-DIRECT-CASEFOLD-CONTROLS-V2-20261028"
def dirs(root,pruned):
 require(not root.is_symlink() and stat.S_ISDIR(root.lstat().st_mode),"root type")
 found={"."}
 for current,names,files in os.walk(root,followlinks=False):
  names[:]=sorted(set(names)-set(pruned))
  for n in names:require(not(Path(current)/n).is_symlink() and stat.S_ISDIR((Path(current)/n).lstat().st_mode),"directory type")
  found.add(Path(current).relative_to(root).as_posix())
 return found
def archive_identity(archive):
 b=(archive/"manifest.json").read_bytes();require(sha(b)==MSHA,"manifest identity");m=json.loads(b);require(m["head"]==HEAD and len(m["files"])==1531,"source head/files")
 b=(archive/"source.zip").read_bytes();require(sha(b)==ZSHA==m["archive_sha256"],"ZIP identity")
 with zipfile.ZipFile(io.BytesIO(b))as z:
  entries=[e for e in z.infolist()if not e.is_dir()];require(len(entries)==1531 and {e.filename for e in entries}==set(m["files"]),"ZIP member inventory")
  for e in entries:require(sha(z.read(e))==m["files"][e.filename],"ZIP member bytes")
 return m

def inner():
 require(len(sys.argv)==4,"inner controls/runtime required");controls=json.loads(sys.argv[2]);require(set(controls)==set(BUNDLE),"controls inventory")
 C=Path("/casefold-control");S=Path("/src");W=Path("/work");A=Path("/casefold-archive");O=Path("/casefold-evidence");P=Path("/casefold-payload/payload.json")
 verify_pins(C,controls);require(sha((C/"source-input-delta-proof.json").read_bytes())==sys.argv[3],"source proof pin");m=archive_identity(A);pins=m["files"]
 for n in ("scripts/linux_gate.py","src/trader_domain/clock.py"):require(sha((S/n).read_bytes())==pins[n],"pre-import source pin")
 g=gate_module(S);require(sys.platform=="linux" and sys.version.split()[0]=="3.14.8" and platform.machine()=="x86_64","native runtime")
 source_dirs=dirs(S,g.PRUNED_DIRECTORIES);require(inventory(S,g.PRUNED_DIRECTORIES)==pins,"initial SOURCE endpoint")
 require(sha(P.read_bytes())==PAYLOAD_SHA,"original payload");x=next(x for x in load(P)["mutations"]if x["id"]=="X13");require(len(x["edits"])==1 and x["edits"][0]["file"]==TARGET,"original X13")
 target=S/TARGET;require(all(not p.is_symlink()for p in (S,target,*list(target.parents)[:3])) and stat.S_ISREG(target.lstat().st_mode),"target path/type")
 captured=target.read_bytes();require(sha(captured)==pins[TARGET],"original target bytes");changed=edit_bytes(captured,x["edits"][0]);require(sha(changed)==MUTATED,"original X13 edit bytes")
 result={"status":"RUNNING","head":HEAD,"manifest_sha256":MSHA,"source_zip_sha256":ZSHA,"controls":controls,"python":platform.python_version(),"machine":platform.machine(),"platform":sys.platform,"trials":[]};code=1
 def identity(expected):
  verify_pins(C,controls);require(sha((C/"source-input-delta-proof.json").read_bytes())==sys.argv[3],"source proof drift");archive_identity(A);require(sha(P.read_bytes())==PAYLOAD_SHA,"payload drift");require(inventory(W,g.PRUNED_DIRECTORIES)==expected and dirs(W,g.PRUNED_DIRECTORIES)==source_dirs,"actual WORK full type/directory/inverse")
 def trial(name,selectors,ids,expected,kill=False,leg="B"):
  identity(expected);rp=O/(name+".official.json");op=O/(name+".observation.json");command=g.leg_command(str(rp),["-p","strict_plugin","--si2-observation="+str(op),*selectors]);command.insert(1,"-B")
  env=g.child_environment({**g.LEG_ENVIRONMENTS[leg],"PYTHONPATH":str(C),"PYTHONDONTWRITEBYTECODE":"1","PYTHONPYCACHEPREFIX":"/scratch/casefold-"+name})
  with(O/(name+".log")).open("wb")as f:a=subprocess.run(command,cwd=W,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=900,check=False)
  report,obs=normalize_recorders(load(rp),load(op),expected);write_json(O/(name+".canonical.official.json"),report);write_json(O/(name+".canonical.observation.json"),obs)
  problems=qualify(report,obs,a.returncode,ids,kill=kill,contract={"mode":"STRICT_NAMED_ASSERTION_ONLY" if kill else "BASELINE","require_complete_phases":True});identity(expected)
  record={"name":name,"leg":leg,"selectors":selectors,"expected_node_ids":ids,"pytest_exit":a.returncode,"outcomes":report["outcomes"],"problems":problems,"official_sha256":sha(rp.read_bytes()),"observation_sha256":sha(op.read_bytes()),"log_sha256":sha((O/(name+".log")).read_bytes())};result["trials"].append(record);write_json(O/(name+".qualified.json"),record);write_json(O/"result.json",result);require(not problems,name+str(problems));return record
 try:
  trial("pristine",[NODE],[NODE],pins)
  try:
   identity(pins);(W/TARGET).write_bytes(changed);trial("X13-r1",[NODE],[NODE],{**pins,TARGET:MUTATED},True)
  finally:
   (W/TARGET).write_bytes(captured);identity(pins)
  trial("restored",[NODE],[NODE],pins);result["X13_restored_all_source_exact"]=True
  proof=load(C/"source-input-delta-proof.json");selectors=proof["affected_manifest_selectors"]+[proof["readme_actual_consumer"]];ids=proof["affected_manifest_selectors"]+[proof["readme_actual_consumer"]+"["+n+"]"for n in proof["actual_answer_ids_first_regex_spans_exact"]]
  for leg in ("A","B"):trial("metadata-"+leg,selectors,sorted(ids),pins,leg=leg)
  result["status"]="DIRECT_X13_ASSERTION_AND_METADATA_GREEN";code=0
 except BaseException as e:
  result.update(status="RED_OR_UNQUALIFIED",failure_type=type(e).__name__,failure=str(e));(O/"failure.log").write_text(traceback.format_exc(),encoding="utf-8")
 finally:
  try:identity(pins);require(inventory(S,g.PRUNED_DIRECTORIES)==pins and dirs(S,g.PRUNED_DIRECTORIES)==source_dirs,"final SOURCE endpoint");result["full_source_work_zip_controls_before_after_exact"]=True
  except BaseException as e:result.update(status="RED_OR_UNQUALIFIED",identity_failure=str(e));code=1
  write_json(O/"result.json",result)
 return code

def host():
 require(len(sys.argv)==3,"host ARCHIVE");H=Path(__file__).resolve().parent;A=Path(sys.argv[2]).resolve();S=A/"source";O=H/"native-controls-v2";require(not O.exists(),"never overwrite run")
 require(sha((H.parent.parent/"payload.json").read_bytes())==PAYLOAD_SHA,"payload mount pin before Docker");controls={n:sha((H/n).read_bytes())for n in BUNDLE};require(controls["si2_common.py"]==COMMON_SHA and controls["strict_plugin.py"]==PLUGIN_SHA,"strict qualifier/observer changed");proof_sha=sha((H/"source-input-delta-proof.json").read_bytes());m=archive_identity(A)
 for n in ("scripts/linux_gate.py","src/trader_domain/clock.py"):require(sha((S/n).read_bytes())==m["files"][n],"pre-import source pin")
 g=gate_module(S);require(inventory(S,g.PRUNED_DIRECTORIES)==m["files"],"initial SOURCE");sd=dirs(S,g.PRUNED_DIRECTORIES)
 for selector in [NODE,*load(H/"source-input-delta-proof.json")["affected_manifest_selectors"],load(H/"source-input-delta-proof.json")["readme_actual_consumer"]]:
  file,func=selector.split("::");tree=ast.parse((S/file).read_text(encoding="utf-8"));require(any(isinstance(n,ast.FunctionDef) and n.name==func for n in tree.body),"literal selector AST")
 tag,key=g.runner_tag("amd64",S);require(g._image_id(tag)==IMAGE,"qualified image drift");O.mkdir()
 spec=g.ContainerSpec(image=IMAGE,command=g.inner_command("run",rest=(g.VENV_PYTHON,"-I","-B","-X","pycache_prefix=/scratch/casefold-inner","/casefold-control/run_direct_controls.py","inner",json.dumps(controls,sort_keys=True),proof_sha)),platform="linux/amd64",mounts=(g.source_mount(S),g.Mount(target=g.SCRATCH),g.Mount(target="/casefold-control",source=str(H),kind="bind",readonly=True),g.Mount(target="/casefold-archive",source=str(A),kind="bind",readonly=True),g.Mount(target="/casefold-payload",source=str(H.parent.parent),kind="bind",readonly=True),g.Mount(target="/casefold-evidence",source=str(O),kind="bind")),labels=((g.LABEL_KEY,"1"),(g.LABEL_KEY+".label",LABEL),(g.LABEL_KEY+".step","SI2-direct-X13")))
 result={"status":"RUNNING","head":HEAD,"manifest_sha256":MSHA,"source_zip_sha256":ZSHA,"image_id":IMAGE,"image_tag":tag,"controls":controls,"source_proof_sha256":proof_sha,"acceptance_exit":1}
 try:
  a=g.run_container(spec,O/"container.log",timeout_s=3600,echo=False);result.update(container_exit=a.exit_code,timed_out=a.timed_out,official_result=a.result);native=load(O/"result.json")
  require(not a.timed_out and a.exit_code==0 and a.result is not None,"official runner failed");require(a.result["python"]=="3.14.8" and a.result["machine"]=="x86_64" and set(a.result["steps"])=={"snapshot","install","run"} and all(s["exit"]==0 for s in a.result["steps"].values()) and a.result["steps"]["snapshot"]["files"]==1531 and a.result["steps"]["snapshot"]["skipped"]==0,"official runtime/prepare differs")
  require(native["status"]=="DIRECT_X13_ASSERTION_AND_METADATA_GREEN" and native["full_source_work_zip_controls_before_after_exact"]is True and native["X13_restored_all_source_exact"]is True,"native finite controls not qualified");result.update(status=native["status"],acceptance_exit=0)
 except BaseException as e:result.update(status="RED_OR_UNQUALIFIED",failure=str(e));(O/"host-failure.log").write_text(traceback.format_exc(),encoding="utf-8")
 finally:
  try:archive_identity(A);verify_pins(H,controls);require(sha((H/"source-input-delta-proof.json").read_bytes())==proof_sha and inventory(S,g.PRUNED_DIRECTORIES)==m["files"] and dirs(S,g.PRUNED_DIRECTORIES)==sd and g._image_id(tag)==IMAGE,"host identity");result["host_source_archive_controls_image_before_after_exact"]=True
  except BaseException as e:result.update(status="RED_OR_UNQUALIFIED",identity_failure=str(e),acceptance_exit=1)
  write_json(O/"qualified.json",result);print(json.dumps(result),flush=True)
 return result["acceptance_exit"]
if __name__=="__main__":raise SystemExit(inner()if sys.argv[1]=="inner"else host())
