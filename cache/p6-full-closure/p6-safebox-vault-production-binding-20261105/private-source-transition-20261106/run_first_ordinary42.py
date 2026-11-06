from pathlib import Path
import hashlib,json,subprocess,time,sys
W=Path(r"C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-private-vault-migration-source")
D=Path(__file__).parent/"first-ordinary-42-v2"
f=json.loads((D/"FREEZE.json").read_text(encoding="utf-8"));plan=json.loads((D/"PLAN.json").read_text(encoding="utf-8"));source=Path(f["source"])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def identity():
 failures=[]
 if subprocess.check_output(["git","rev-parse","HEAD"],cwd=W).decode().strip()!=f["head"]:failures.append("head")
 if subprocess.check_output(["git","status","--porcelain"],cwd=W):failures.append("dirty")
 if sha(Path(f["index_path"]))!=f["index_sha256"]:failures.append("index")
 if sha(D/"source.zip")!=f["zip_sha256"]:failures.append("zip")
 for p,h in f["manifest"].items():
  if sha(source/p)!=h:failures.append("source:"+p)
 for p,h in f["physical"].items():
  if sha(W/p)!=h:failures.append("physical:"+p)
 return failures
before=identity();assert not before,before
started=time.time()
with (D/"run.log").open("wb") as log:
 run=subprocess.run(plan["command"],cwd=source,stdout=log,stderr=subprocess.STDOUT)
after=identity();result={"head":f["head"],"returncode":run.returncode,"before":before,"after":after,"source_qualified":not before and not after,"zip_sha256":f["zip_sha256"],"source_count":f["tracked_count"],"scope":"ordinary first42; actual Root/1001 and factory proof excluded","phase_accepted":False,"duration_seconds":time.time()-started,"inner_git_projection":f["git_metadata_projection"]}
(D/"RESULT.json").write_bytes((json.dumps(result,indent=2)+"\n").encode())
print(json.dumps(result),flush=True)
sys.exit(run.returncode or bool(after))
