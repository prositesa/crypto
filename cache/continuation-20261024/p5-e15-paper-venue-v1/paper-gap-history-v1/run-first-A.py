from pathlib import Path
import ast,hashlib,json,os,stat,subprocess,sys,zipfile
Q=Path(__file__).parent
read=lambda p:Path("//?/"+p.resolve().as_posix()).read_bytes()
sha=lambda p:hashlib.sha256(read(p)).hexdigest()
ready=json.loads(read(Q/"source-ready.json"));A=Path(ready["archive"]);S=A/"source"
manifest=json.loads(read(A/"manifest.json"));pins=manifest["files"]
CONTROL={str(p):sha(p) for p in [Q/"source-ready.json",Q/"source-static-qualified.json",Path(__file__),Q/"ROOT-first-A-release.json"]}
TAG="trader-linux-test:c4c2f8cdce5c";IMAGE="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
def proof():
 assert sha(A/"manifest.json")==ready["manifest_sha256"] and sha(A/"source.zip")==ready["ZIP"]
 found={}
 for current,children,names in os.walk(S):
  children[:]=[d for d in children if d not in {".git",".venv",".cache","_wf",".pytest_cache",".hypothesis",".import_linter_cache","__pycache__",".mypy_cache",".ruff_cache"}]
  for name in children:
   p=Path(current)/name;assert p.is_dir() and not p.is_symlink() and not p.is_junction()
  for name in names:
   p=Path(current)/name;rel=p.relative_to(S).as_posix();assert stat.S_ISREG(p.lstat().st_mode) and not p.is_symlink();found[rel]=sha(p)
 assert found==pins
 with zipfile.ZipFile(A/"source.zip") as z:
  members=[i for i in z.infolist() if not i.is_dir()]
  assert len(members)==len(set(i.filename for i in members))==len(pins)
  assert {i.filename for i in members}==set(pins)
  for i in members:assert hashlib.sha256(z.read(i)).hexdigest()==pins[i.filename]
 assert all(sha(Path(p))==h for p,h in CONTROL.items())
 assert subprocess.run(["docker","image","inspect",TAG,"--format","{{.Id}}"],check=True,capture_output=True,text=True).stdout.strip()==IMAGE
 return True
def write(name,value):
 p=Q/name;assert not p.exists();p.write_bytes((json.dumps(value,indent=2)+"\n").encode("utf-8"))
assert proof()
spec=json.loads(read(Q/"source-static-qualified.json"))
test="tests/unit/paper/test_gap_replay.py"
tree=ast.parse(read(S/test).decode("utf-8"))
assert sum(row["cases"] for row in spec["selectors"])==12
for row in spec["selectors"]:
 name=row["selector"].split("::")[1];nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name];assert len(nodes)==1
 assert hashlib.sha256(ast.dump(nodes[0],include_attributes=False).encode("utf-8")).hexdigest()==row["AST_sha256"]
 for d in nodes[0].decorator_list:
  if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize":
   names=ast.literal_eval(d.args[0]);names=[n.strip() for n in names.split(",")] if isinstance(names,str) else names;assert "request" not in names
label="P5-E15-GAP-HISTORY-FIRST-A-20261029"
argv=[sys.executable,"-I","-B","-X","utf8",str(S/"scripts/linux_gate.py"),"pytest","--leg","A","--label",label,"--","-c","pyproject.toml",test]
write("launch.json",{"source_head":ready["head"],"files":ready["files"],"ZIP":ready["ZIP"],"controls":CONTROL,"argv":argv,"expected":12,"image":IMAGE,"native_runs_requested":1})
with (Q/"native-A.log").open("xb") as log:process=subprocess.run(argv,cwd=S,stdout=log,stderr=subprocess.STDOUT,check=False)
held=proof()
summary=S/".cache/linux-gate"/label/"run-0001/summary.json"
result=json.loads(read(summary));report=result["steps"]["pytest-A"]["report"];problems=[]
if process.returncode or result["verdict"]!="GREEN" or result["findings"]:problems.append("official process/verdict/findings")
if result["python"]!="3.14.8" or result["machine"]!="x86_64":problems.append("native runtime")
if report["exit_status"] or report["outcomes"]!={"passed":12} or report["deselected"] or report["failures"] or report["skips"]:problems.append("not all12 exact cases passed")
if result["steps"]["snapshot"]["files"]!=ready["files"] or result["steps"]["snapshot"]["skipped"] or result["steps"]["snapshot"]["exit"] or result["steps"]["install"]["exit"]:problems.append("snapshot/install")
write("native-A-qualified.json",{"source_head":ready["head"],"files":ready["files"],"ZIP":ready["ZIP"],"controls":CONTROL,"process_exit":process.returncode,"report":report,"problems":problems,"source_ZIP_image_controls_before_after":held,"raw_sha256":sha(Q/"native-A.log"),"summary":str(summary),"summary_sha256":sha(summary),"wholeE15_or_financial_RESTORED":False})
print(json.dumps({"actual_outcomes":report["outcomes"],"problems":problems,"raw_sha256":sha(Q/"native-A.log"),"source_identity":held}),flush=True)
sys.exit(1 if problems else 0)
