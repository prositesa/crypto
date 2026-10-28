from pathlib import Path
import hashlib,json,os,stat,subprocess,sys,zipfile
Q=Path(__file__).parent
ready=json.loads((Q/"source-ready.json").read_text(encoding="utf-8")); A=Path(ready["archive"])
read=lambda p:Path("//?/"+p.resolve().as_posix()).read_bytes()
sha=lambda p:hashlib.sha256(read(p)).hexdigest()
m=json.loads(read(A/"manifest.json")); files=m["files"]; spec=json.loads(read(Q/"native-spec.json"))
controls={p:sha(Q/p) for p in ("source-ready.json","source-proof.json","native-spec.json","run_affected.py","claim.json","static-r9.json")}
TAG="trader-linux-test:c4c2f8cdce5c"; IMAGE="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"

def proof():
 assert A.is_dir() and not A.is_symlink() and (A/"source").is_dir() and not (A/"source").is_symlink()
 assert sha(A/"manifest.json")==ready["manifest_sha256"] and sha(A/"source.zip")==ready["ZIP"]
 seen=set()
 for root,dirs,names in os.walk(A/"source"):
  for name in dirs:assert not (Path(root)/name).is_symlink(),str(Path(root)/name)
  dirs[:]=[d for d in dirs if d not in {".cache","__pycache__",".pytest_cache",".mypy_cache",".ruff_cache"}]
  for name in names:
   p=Path(root)/name; rel=p.relative_to(A/"source").as_posix(); assert p.is_file() and not p.is_symlink() and rel in files and sha(p)==files[rel],rel;seen.add(rel)
 assert seen==set(files)
 with zipfile.ZipFile(A/"source.zip") as z:
  members=[i for i in z.infolist() if not i.is_dir()];assert len(members)==len(files) and {i.filename for i in members}==set(files)
  for i in members:assert not stat.S_ISLNK(i.external_attr>>16) and hashlib.sha256(z.read(i)).hexdigest()==files[i.filename]
 assert all(sha(Q/p)==h for p,h in controls.items())
 return True

def image():
 return subprocess.run(["docker","image","inspect",TAG,"--format","{{.Id}}"],check=True,capture_output=True,text=True,encoding="utf-8").stdout.strip()

assert image()==IMAGE; assert proof(); results=[]
for leg in ("A","B"):
 selectors=spec["selectors"] if leg=="A" else [x for x in spec["selectors"] if x!="tests/unit/execution/test_oms_properties.py"]
 label="P5-E10-VENUE-SIM-"+leg+"-20261028"
 argv=[sys.executable,"-I","-B","-X","utf8",str(A/"source/scripts/linux_gate.py"),"pytest","--leg",leg,"--label",label,"--","-c","pyproject.toml",*selectors]
 assert image()==IMAGE and proof()
 with (Q/("native-"+leg+".log")).open("xb") as log: process=subprocess.run(argv,cwd=A/"source",stdout=log,stderr=subprocess.STDOUT,check=False)
 held=proof(); assert image()==IMAGE
 summary=A/"source/.cache/linux-gate"/label/"run-0001/summary.json"
 verdict=json.loads(read(summary)); report=verdict["steps"]["pytest-"+leg]["report"];passed=report["outcomes"].get("passed",0);problems=[]
 if process.returncode or verdict["verdict"]!="GREEN" or verdict["findings"]:problems.append("official process/verdict/findings")
 if report["exit_status"] or report["outcomes"]!={"passed":passed} or passed<sum(spec["literal_test_functions"][x] for x in selectors) or report["deselected"] or report["failures"] or report["skips"]:problems.append("nonpassing/missing cases")
 row={"leg":leg,"source_head":m["head"],"source_files":len(files),"ZIP":ready["ZIP"],"image_tag":TAG,"image_full_id":IMAGE,"process_exit":process.returncode,"actual_passed":passed,"outcomes":report["outcomes"],"problems":problems,"source_archive_controls_before_after_held":held,"argv":argv,"summary_sha256":sha(summary),"raw_sha256":sha(Q/("native-"+leg+".log")),"Pfile_B8_held_for_Root_official_cold":leg=="B","whole_E10_or_phase_acceptance":False};results.append(row)
 (Q/("native-"+leg+"-qualified.json")).write_text(json.dumps(row,indent=2)+"\n",encoding="utf-8");print(json.dumps(row),flush=True)
 if problems:sys.exit(1)
(Q/"native-qualified.json").write_text(json.dumps({"status":"GREEN_AFFECTED_ONLY_B8_PENDING_ROOT_COLD","source_head":m["head"],"source_files":len(files),"ZIP":ready["ZIP"],"source_ready_sha256":controls["source-ready.json"],"helper_sha256":controls["run_affected.py"],"spec_sha256":controls["native-spec.json"],"results":results,"whole_E10_or_phase_acceptance":False},indent=2)+"\n",encoding="utf-8")
