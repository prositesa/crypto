from pathlib import Path
import ast,hashlib,json,subprocess,sys,datetime
sys.stdout.reconfigure(encoding="utf-8")
R=Path("C:/Users/NSDAA/CRYPTO")
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/first-primary-market-union-v1/cost-only-off-v1/owned-cleanup-v1"
Q=Path("\\\\?\\"+str(Q.resolve()))
raw=(Q/"FROZEN.json").read_bytes();assert hashlib.sha256(raw).hexdigest()=="6c130ceb0d80319644cd1d9affc82c2168b56f0621a888b490b5420a9389952b"
packet=json.loads(raw);head=packet["head"];assert head=="748c1b2e65d766e2bfc430f0338cf8c9346f3976"
def git(*a,cwd=R):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=cwd)
actual={}
for row in git("ls-tree","-r","-z",head).split(b"\0"):
 if row:
  m,p=row.split(b"\t",1);mode,kind,blob=m.decode("ascii").split();assert kind=="blob";actual[p.decode("utf-8")]={"mode":mode,"git_blob":blob}
assert actual==packet["all_tracked_git_blobs"] and len(actual)==2564
F=R/".claude/worktrees/run-cost-owned-off-748c1b2e-arm";assert not F.exists();subprocess.run(["git","-c","core.fsmonitor=false","worktree","add","--detach",str(F),head],cwd=R,check=True,stdout=subprocess.DEVNULL)
assert not git("status","--porcelain",cwd=F)
for rel,proof in packet["selected_scope"]["source_hashes_by_selected_file"].items():assert hashlib.sha256((F/rel).read_bytes()).hexdigest()==proof["sha256"]
for selector in packet["selected_scope"]["selectors"]:
 rel,name=selector.split("::");name=name.split("[",1)[0];t=ast.parse((F/rel).read_text(encoding="utf-8"));assert sum(isinstance(n,ast.FunctionDef) and n.name==name for n in t.body)==1
T=R/"_wf/claude-85437152/pregate.py";digest="3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7";assert hashlib.sha256(T.read_bytes()).hexdigest()==digest
start={"head":head,"tree":packet["tree"],"worktree":str(F),"packet_sha256":hashlib.sha256(raw).hexdigest(),"tool_sha256":digest,"native_started":False,"status":"CURRENT_DEFAULT_PG_RUNNING"};assert not (Q/"PG_START.json").exists();(Q/"PG_START.json").write_text(json.dumps(start,indent=2)+"\n",encoding="utf-8")
print("COST_ONLY_OFF_PG_START",json.dumps(start),flush=True)
p=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(T),str(F)],cwd=R,capture_output=True)
(Q/"PG.stdout.log").write_bytes(p.stdout);(Q/"PG.stderr.log").write_bytes(p.stderr)
clean=not git("status","--porcelain",cwd=F);held=git("rev-parse","HEAD",cwd=F).decode().strip()==head and hashlib.sha256(T.read_bytes()).hexdigest()==digest
result={"head":head,"tree":packet["tree"],"worktree":str(F),"exit":p.returncode,"identity_clean_and_unchanged":bool(clean and held),"tool_sha256":digest,"stdout_sha256":hashlib.sha256(p.stdout).hexdigest(),"stderr_sha256":hashlib.sha256(p.stderr).hexdigest(),"native_started":False}
(Q/"PG.RESULT.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(p.stdout.decode("utf-8")[-1800:]);print(p.stderr.decode("utf-8")[-1200:]);print("COST_ONLY_OFF_PG_RESULT",json.dumps(result),flush=True)
assert clean and held
raise SystemExit(p.returncode)
