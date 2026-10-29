from pathlib import Path
import argparse, ast, hashlib, json, os, stat, subprocess, sys, zipfile

D=Path(__file__).resolve().parent
read=lambda p:Path("//?/"+p.resolve().as_posix()).read_bytes()
sha=lambda p:hashlib.sha256(read(p)).hexdigest()
ready=json.loads(read(D/"source-ready.json")); A=Path(ready["archive"])
m=json.loads(read(A/"manifest.json")); files=m["files"]; spec=json.loads(read(D/"native-spec.json"))
TAG=ready["image_tag"]; IMAGE=ready["image_full_id"]
EXCLUDED={".cache","__pycache__",".pytest_cache",".mypy_cache",".ruff_cache"}

def write(p,x):
 assert not p.exists(),str(p)
 p.write_bytes((json.dumps(x,indent=2)+"\n").encode("utf-8"))

def regular_directory(p):
 mode=p.lstat().st_mode
 assert stat.S_ISDIR(mode) and not stat.S_ISLNK(mode) and not p.is_symlink() and not p.is_junction(),str(p)

def regular_file(p):
 mode=p.lstat().st_mode
 assert stat.S_ISREG(mode) and not stat.S_ISLNK(mode) and not p.is_symlink(),str(p)

def proof():
 regular_directory(D); regular_directory(A); regular_directory(A/"source")
 regular_file(A/"manifest.json"); regular_file(A/"source.zip")
 assert sha(A/"manifest.json")==ready["manifest_sha256"] and sha(A/"source.zip")==ready["ZIP"]
 assert m["head"]==ready["head"] and len(files)==ready["files"]
 seen=set(); dirs_seen=set()
 expected_dirs={str(Path(k).parent).replace("\\","/") for k in files}
 expected_dirs|={"/".join(k.split("/")[:i]) for k in files for i in range(1,len(k.split("/")))}
 expected_dirs.discard(".")
 for root,dirs,names in os.walk(A/"source"):
  for name in dirs:regular_directory(Path(root)/name)
  dirs[:]=[d for d in dirs if d not in EXCLUDED]
  for name in dirs:dirs_seen.add((Path(root)/name).relative_to(A/"source").as_posix())
  for name in names:
   p=Path(root)/name; rel=p.relative_to(A/"source").as_posix(); regular_file(p)
   assert rel in files and sha(p)==files[rel],rel
   seen.add(rel)
 assert seen==set(files) and dirs_seen==expected_dirs
 with zipfile.ZipFile(A/"source.zip") as z:
  members=[i for i in z.infolist() if not i.is_dir()]
  assert len(members)==len(files) and {i.filename for i in members}==set(files)
  for i in members:assert not stat.S_ISLNK(i.external_attr>>16) and hashlib.sha256(z.read(i)).hexdigest()==files[i.filename]
 prepared=json.loads(read(D/"prepared-for-review.json"))
 for p,h in prepared["controls"].items():regular_file(Path(p)); assert sha(Path(p))==h,p
 assert hashlib.sha256(json.dumps(prepared["controls"],sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest()==prepared["bundle_sha256"]
 return True

def verify_inputs():
 q=json.loads(read(D/"effective-input-qualification.json"))
 claim_path=Path(q["original_claim_path"]); assert sha(claim_path)==q["original_claim_sha256"]
 claim=json.loads(read(claim_path)); assert claim["effective_inputs"]==q["claimed_inputs"]
 for p,h in q["effective_current_inputs"].items():regular_file(Path(p)); assert sha(Path(p))==h,p
 b=q["canonical_answers_only_bridge"]; base=read(D/b["base_preimage_file"])
 assert hashlib.sha256(base).hexdigest()==b["old_sha256"] and len(base)==b["old_byte_length"]
 canonical=next(Path(p) for p in q["effective_current_inputs"] if p.replace("\\","/").endswith("/docs/spec/readme-answers.md"))
 current=read(canonical); branch=read(A/"source/docs/spec/readme-answers.md")
 assert hashlib.sha256(current).hexdigest()==b["new_sha256"] and current.startswith(base)
 assert hashlib.sha256(branch).hexdigest()==b["frozen_branch_answers_sha256"] and branch.startswith(base) and current.startswith(branch)
 assert hashlib.sha256(current[len(base):]).hexdigest()==b["append_sha256"]
 assert hashlib.sha256(current[len(branch):]).hexdigest()==b["append_after_branch_sha256"]
 union=Path(b["Root_union_receipt_path"]); assert sha(union)==b["Root_union_receipt_sha256"]
 u=json.loads(read(union)); assert u["canonical_union_sha256"]==b["new_sha256"] and u["base_e148_prefix_exact"] is True
 for p,h in claim["effective_inputs"].items():
  normalized=p.replace("\\","/")
  if normalized.endswith("/docs/spec/readme-answers.md"):
   expected=b["frozen_branch_answers_sha256"] if "/.codex/worktrees/" in normalized else b["old_sha256"]
   assert h==expected,p
  else:assert q["effective_current_inputs"][p]==h and sha(Path(p))==h,p
 return True

def selectors():
 rows=json.loads(read(D/"selector-proof.json")); counted=0; defs=0
 for p in spec["selectors_by_leg"]["B"]:
  tree=ast.parse(read(A/"source"/p).decode("utf-8"))
  for n in tree.body:
   if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or not n.name.startswith("test_"):continue
   defs+=1; count=1
   for d in n.decorator_list:
    if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=="parametrize":
     names=ast.literal_eval(d.args[0]); names=[x.strip() for x in names.split(",")] if isinstance(names,str) else names
     assert "request" not in names and len(names)==len(set(names)); assert isinstance(d.args[1],(ast.List,ast.Tuple)); count*=len(d.args[1].elts)
   row=next(v for v in rows["rows"] if v["path"]==p and v["function"]==n.name)
   assert count==row["cases"] and hashlib.sha256(ast.dump(n,include_attributes=False).encode("utf-8")).hexdigest()==row["function_AST_sha256"]
   counted+=count
 assert counted==56 and defs==42 and rows["new_cases"]==56 and rows["new_defs"]==42
 for row in rows["affected_A_only"]:
  path,name=row["selector"].split("::"); name,param=(name.split("[",1)+[None])[:2]
  tree=ast.parse(read(A/"source"/path).decode("utf-8")); n=next(v for v in tree.body if isinstance(v,ast.FunctionDef) and v.name==name)
  assert sha(A/"source"/path)==row["file_sha256"]
  if param:
   assert param=="src/trader_domain/venue_gap.py]"
   d=n.decorator_list[0]; assert ast.literal_eval(d.args[0])=="label" and param[:-1] in ast.literal_eval(d.args[1])
 assert spec["selectors_by_leg"]["A"]==spec["selectors_by_leg"]["B"]+[v["selector"] for v in rows["affected_A_only"]]
 assert spec["expected_passed_by_leg"]=={"A":64,"B":56}
 return True

def preflight():
 assert proof() and verify_inputs() and selectors()
 return {"status":"PURE_HOST_PREFLIGHT_GREEN_NATIVE0","source_head":m["head"],"source_files":len(files),"ZIP":ready["ZIP"],"manifest_sha256":ready["manifest_sha256"],"expected":spec["expected_passed_by_leg"],"test_or_source_imports":0,"Docker_calls":0}

def release_expected():
 p=json.loads(read(D/"prepared-for-review.json"))
 return {"status":"ROOT_RELEASED_EXACT_P5_GAP56_FIRST_A_B","prepared_sha256":sha(D/"prepared-for-review.json"),"bundle_sha256":p["bundle_sha256"],"helper_sha256":sha(D/"run_gap56.py"),"spec_sha256":sha(D/"native-spec.json"),"source_proof_sha256":sha(D/"source-proof.json"),"input_qualification_sha256":sha(D/"effective-input-qualification.json"),"source_head":m["head"],"source_files":len(files),"source_zip_sha256":ready["ZIP"],"source_manifest_sha256":ready["manifest_sha256"],"image_tag":TAG,"image_full_id":IMAGE,"expected_passed_by_leg":spec["expected_passed_by_leg"],"review_path":str(D/"ROOT-integrated-review.json")}

def validate_release_object(release,expected,review,review_sha):
 for key,value in expected.items():assert release[key]==value,key
 assert release["review_sha256"]==review_sha
 assert review["status"]=="CLOSED0"
 for key in ("prepared_sha256","bundle_sha256","source_head","source_zip_sha256"):
  assert review[key]==expected[key],key
 return True

def authorize(release_sha):
 assert len(release_sha)==64 and all(c in "0123456789abcdef" for c in release_sha)
 path=D/"ROOT-release.json"; regular_file(path); assert sha(path)==release_sha
 release=json.loads(read(path)); expected=release_expected(); review_path=Path(expected["review_path"]); regular_file(review_path)
 return validate_release_object(release,expected,json.loads(read(review_path)),sha(review_path))

def image():
 return subprocess.run(["docker","image","inspect",TAG,"--format","{{.Id}}"],check=True,capture_output=True,text=True,encoding="utf-8").stdout.strip()

def execute(release_sha):
 assert preflight() and authorize(release_sha)
 assert not (D/"launch.json").exists()
 for leg in ("A","B"):
  assert not (D/("native-"+leg+".log")).exists() and not (A/"source/.cache/linux-gate"/spec["labels"][leg]).exists()
 assert image()==IMAGE and proof(); results=[]
 write(D/"launch.json",{"source_head":m["head"],"files":len(files),"ZIP":ready["ZIP"],"controls":json.loads(read(D/"prepared-for-review.json"))["controls"],"release_sha256":release_sha,"image_tag":TAG,"image_full_id":IMAGE,"legs":["A","B"],"expected_each":spec["expected_passed_by_leg"],"fail_fast":True,"whole_phase_acceptance":False})
 for leg in ("A","B"):
  label=spec["labels"][leg]
  argv=[sys.executable,"-I","-B","-X","utf8",str(A/"source/scripts/linux_gate.py"),"pytest","--leg",leg,"--label",label,"--","-c","pyproject.toml",*spec["selectors_by_leg"][leg]]
  assert preflight() and authorize(release_sha) and image()==IMAGE and proof()
  with (D/("native-"+leg+".log")).open("xb") as log: process=subprocess.run(argv,cwd=A/"source",stdout=log,stderr=subprocess.STDOUT,check=False)
  held=proof(); assert preflight() and authorize(release_sha) and image()==IMAGE
  summary=A/"source/.cache/linux-gate"/label/"run-0001/summary.json"
  verdict=json.loads(read(summary)); report=verdict["steps"]["pytest-"+leg]["report"]; passed=report["outcomes"].get("passed",0); problems=[]
  if process.returncode or verdict["verdict"]!="GREEN" or verdict["findings"]:problems.append("official process/verdict/findings")
  if verdict["machine"]!="x86_64" or verdict["python"]!="3.14.8":problems.append("native runtime")
  snapshot=verdict["steps"]["snapshot"]
  if snapshot["exit"] or snapshot["files"]!=len(files) or snapshot["skipped"] or verdict["steps"]["install"]["exit"]:problems.append("snapshot/install")
  if report["exit_status"] or report["outcomes"]!={"passed":spec["expected_passed_by_leg"][leg]} or report["deselected"] or report["failures"] or report["skips"]:problems.append("nonpassing/missing cases")
  row={"leg":leg,"source_head":m["head"],"source_files":len(files),"ZIP":ready["ZIP"],"image_tag":TAG,"image_full_id":IMAGE,"process_exit":process.returncode,"actual_passed":passed,"outcomes":report["outcomes"],"problems":problems,"source_archive_controls_before_after_held":held,"Root_release_sha256":release_sha,"argv":argv,"summary_path":str(summary),"summary_sha256":sha(summary),"raw_sha256":sha(D/("native-"+leg+".log")),"whole_E15_or_PAPER_financial_restored":False}; results.append(row)
  write(D/("native-"+leg+"-qualified.json"),row); print(json.dumps(row),flush=True)
  if problems:sys.exit(1)
 assert preflight() and authorize(release_sha)
 write(D/"native-qualified.json",{"status":"GREEN_FIRST_GAP56_A64_B56","source_head":m["head"],"source_files":len(files),"ZIP":ready["ZIP"],"Root_release_sha256":release_sha,"results":results,"whole_E15_or_PAPER_financial_restored":False,"broader_open":spec["broader_open"]})

if __name__=="__main__":
 parser=argparse.ArgumentParser(); parser.add_argument("--preflight",action="store_true"); parser.add_argument("--execute",action="store_true"); parser.add_argument("--release-sha256")
 args=parser.parse_args(); assert args.preflight != args.execute
 if args.preflight:assert args.release_sha256 is None; print(json.dumps(preflight()),flush=True)
 else:assert args.release_sha256; execute(args.release_sha256)
