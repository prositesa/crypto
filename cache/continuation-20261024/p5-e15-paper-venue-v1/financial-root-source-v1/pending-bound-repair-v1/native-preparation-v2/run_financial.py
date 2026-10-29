from pathlib import Path
import argparse,hashlib,json,os,stat,subprocess,sys,zipfile
D=Path(__file__).parent; Q=D.parent
parser=argparse.ArgumentParser();parser.add_argument("--release",required=True);args=parser.parse_args()
release_path=Path(args.release).resolve(); assert release_path==(D/"ROOT-native-release-v2.json").resolve()
read=lambda p:Path("//?/"+p.resolve().as_posix()).read_bytes()
sha=lambda p:hashlib.sha256(read(p)).hexdigest()
ready=json.loads(read(D/"source-ready.json")); A=Path(ready["archive"])
release=json.loads(read(release_path))
assert release["status"]=="RELEASED_ONE_A43_THEN_FIRST_B31_FAIL_FAST"
assert release["source_head"]==ready["head"] and release["source_zip_sha256"]==ready["ZIP"]
assert release["manifest_sha256"]==ready["manifest_sha256"]
assert release["prepared_sha256"]==sha(D/"prepared-for-review.json")
assert release["helper_sha256"]==sha(Path(__file__)) and release["native_spec_sha256"]==sha(D/"native-spec.json")
assert release["source_review_sha256"]==sha(D/"ROOT-integrated-financial-review-v2.json")
m=json.loads(read(A/"manifest.json")); files=m["files"]; spec=json.loads(read(D/"native-spec.json"))
control_paths=[D/n for n in ("source-ready.json","native-spec.json","run_financial.py","prepared-for-review.json","doc-successor-proof.json","ROOT-integrated-financial-review-v2.json","ROOT-native-release-v2.json")]+[Q/n for n in ("bounded-source-ready-proof.json","cash-parts-source-qualified.json","cash-parts-static-second.json","source-fix-static-qualified-v1.json","inverse-cash-numeric-boundary.json","exact-cash-api-proposal.json","claim.json")]+[Q.parent.parent/"paper-financial-root-claim-20261029.json"]
controls={str(p):sha(p) for p in control_paths}
TAG=ready["image_tag"]; IMAGE=ready["image_full_id"]
def write(p,x):
 assert not p.exists(),str(p)
 p.write_bytes((json.dumps(x,indent=2)+"\n").encode("utf-8"))
def proof():
 assert m["head"]==ready["head"] and len(files)==ready["files"] and m["archive_sha256"]==ready["ZIP"]
 assert A.is_dir() and not A.is_symlink() and (A/"source").is_dir() and not (A/"source").is_symlink()
 assert sha(A/"manifest.json")==ready["manifest_sha256"] and sha(A/"source.zip")==ready["ZIP"]
 seen=set()
 for root,dirs,names in os.walk(A/"source"):
  for name in dirs:assert not (Path(root)/name).is_symlink(),str(Path(root)/name)
  dirs[:]=[d for d in dirs if d not in {".cache","__pycache__",".pytest_cache",".mypy_cache",".ruff_cache"}]
  for name in names:
   p=Path(root)/name; rel=p.relative_to(A/"source").as_posix()
   assert p.is_file() and not p.is_symlink() and rel in files and sha(p)==files[rel],rel
   seen.add(rel)
 assert seen==set(files)
 with zipfile.ZipFile(A/"source.zip") as z:
  members=[i for i in z.infolist() if not i.is_dir()]
  assert len(members)==len(files) and {i.filename for i in members}==set(files)
  for i in members:assert not stat.S_ISLNK(i.external_attr>>16) and hashlib.sha256(z.read(i)).hexdigest()==files[i.filename]
 assert all(sha(Path(p))==h for p,h in controls.items())
 return True
def image():
 return subprocess.run(["docker","image","inspect",TAG,"--format","{{.Id}}"],check=True,capture_output=True,text=True,encoding="utf-8").stdout.strip()
assert image()==IMAGE and proof(); results=[]
write(D/"launch.json",{"source_head":m["head"],"files":len(files),"ZIP":ready["ZIP"],"controls":controls,"image_tag":TAG,"image_full_id":IMAGE,"legs":["A","B"],"expected_each":spec["expected_passed_by_leg"],"fail_fast":True,"whole_phase_acceptance":False})
for leg in ("A","B"):
 label=spec["labels"][leg]
 argv=[sys.executable,"-I","-B","-X","utf8",str(A/"source/scripts/linux_gate.py"),"pytest","--leg",leg,"--label",label,"--","-c","pyproject.toml",*spec["selectors_by_leg"][leg]]
 assert image()==IMAGE and proof()
 with (D/("native-"+leg+".log")).open("xb") as log: process=subprocess.run(argv,cwd=A/"source",stdout=log,stderr=subprocess.STDOUT,check=False)
 held=proof(); assert image()==IMAGE
 summary=A/"source/.cache/linux-gate"/label/"run-0001/summary.json"
 verdict=json.loads(read(summary)); report=verdict["steps"]["pytest-"+leg]["report"]; passed=report["outcomes"].get("passed",0); problems=[]
 if process.returncode or verdict["verdict"]!="GREEN" or verdict["findings"]:problems.append("official process/verdict/findings")
 if verdict["machine"]!=ready["expected_runtime"]["machine"] or verdict["python"]!=ready["expected_runtime"]["python"]:problems.append("native runtime")
 snapshot=verdict["steps"]["snapshot"]
 if snapshot["exit"] or snapshot["files"]!=len(files) or snapshot["skipped"] or verdict["steps"]["install"]["exit"]:problems.append("snapshot/install")
 if report["exit_status"] or report["outcomes"]!={"passed":spec["expected_passed_by_leg"][leg]} or report["deselected"] or report["failures"] or report["skips"]:problems.append("nonpassing/missing cases")
 row={"leg":leg,"source_head":m["head"],"source_files":len(files),"ZIP":ready["ZIP"],"image_tag":TAG,"image_full_id":IMAGE,"process_exit":process.returncode,"actual_passed":passed,"outcomes":report["outcomes"],"problems":problems,"source_archive_controls_before_after_held":held,"argv":argv,"summary_path":str(summary),"summary_sha256":sha(summary),"raw_sha256":sha(D/("native-"+leg+".log")),"whole_E15_or_native_PAPER_financial_restored":False}; results.append(row)
 write(D/("native-"+leg+"-qualified.json"),row); print(json.dumps(row),flush=True)
 if problems:sys.exit(1)
write(D/"native-qualified.json",{"status":"GREEN_BOUNDED_FINANCIAL_NEW_A31_B31_PLUS_A12_AFFECTED_ARCHITECTURE","source_head":m["head"],"source_files":len(files),"ZIP":ready["ZIP"],"controls":controls,"results":results,"whole_E15_or_native_PAPER_financial_restored":False})
