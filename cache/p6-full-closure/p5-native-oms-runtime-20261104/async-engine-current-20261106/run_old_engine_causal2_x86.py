from pathlib import Path
import hashlib,json,subprocess,time
P=Path(__file__).parent
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-engine-async-composition")
T=P/"P5-ENGINE-OLD-COUNTERFACTUAL-fe147204c"
M=json.loads((T/"manifest.json").read_text(encoding="utf-8"))
LABEL="P5-ENGINE-OLD-CAUSAL2-FE147-X86"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(["git","-C",str(W),*a])
def identity():
 errors=[]
 for n,h in M["files"].items():
  for base in (W,T/"source"):
   if not (base/n).is_file() or sha(base/n)!=(M["worktree_files"][n] if base==W else h):errors.append(str(base/n))
 if sha(T/"frozen.zip")!=M["archive_sha256"]:errors.append("ZIP")
 if git("rev-parse","HEAD").decode().strip()!=M["head"]:errors.append("HEAD")
 if git("status","--porcelain").strip():errors.append("STATUS")
 return errors
def index():return hashlib.sha256(git("ls-files","--stage","-z")).hexdigest()
selectors=(T/"selectors.txt").read_text(encoding="utf-8").splitlines()
assert selectors==['tests/unit/execution/test_engine.py::test_actual_engine_async_settlement_keeps_timer_live_and_commits_before_reporting[ack]', 'tests/unit/execution/test_engine.py::test_actual_engine_async_settlement_keeps_timer_live_and_commits_before_reporting[rejected]']
assert selectors and not identity()
assert len(subprocess.check_output(["docker","ps","-q"],text=True).splitlines())<=6
image=subprocess.check_output(["docker","image","inspect","trader-linux-test:c4c2f8cdce5c","--format","{{.Id}}"],text=True).strip()
out=T/(LABEL+"-result.json");log=T/(LABEL+".log");assert not out.exists() and not log.exists()
r={"state":"RUNNING","before":[],"head":M["head"],"archive_sha256":M["archive_sha256"],"file_count":M["file_count"],"image_before":image,"index_before":index(),"selectors":selectors,"classification":"DIAGNOSTIC_COUNTERFACTUAL_NOT_PURE_GIT", "phase_accepted":False,"source_projection":"ALL committed Git blobs and ALL physical frozen/worktree bytes; .git intentionally absent in snapshot, innerheadunknown is not native Git evidence"}
out.write_text(json.dumps(r,indent=2),encoding="utf-8");print(json.dumps(r),flush=True)
with log.open("w",encoding="utf-8",newline="\n") as f:
 done=subprocess.run(["C:/Python314/python.exe","-I","-B",str(T/"source/scripts/linux_gate.py"),"pytest","--leg","A","--label",LABEL,"--",*selectors],cwd=T/"source",stdout=f,stderr=subprocess.STDOUT)
after=identity();summaries=sorted((T/"source/.cache/linux-gate"/LABEL).glob("run-*/summary.json"));summary=json.loads(summaries[-1].read_text(encoding="utf-8")) if summaries else {}
image_after=subprocess.check_output(["docker","image","inspect","trader-linux-test:c4c2f8cdce5c","--format","{{.Id}}"],text=True).strip()
r.update(state="TERMINAL",image_after=image_after,exit=done.returncode,after=after,index_after=index(),summary=summary,log_sha256=sha(log),qualified=done.returncode==0 and not after and index()==r["index_before"] and image_after==image)
out.write_text(json.dumps(r,indent=2),encoding="utf-8");print(json.dumps({k:v for k,v in r.items() if k!="summary"}),flush=True);raise SystemExit(0 if r["qualified"] else 1)
