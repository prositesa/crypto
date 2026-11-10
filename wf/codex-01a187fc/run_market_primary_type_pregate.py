from pathlib import Path
import ast,hashlib,json,subprocess,sys,datetime
sys.stdout.reconfigure(encoding="utf-8")
R=Path("C:/Users/NSDAA/CRYPTO")
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/first-primary-market-union-v1/type-cofactor-v1"
Q=Path("\\\\?\\"+str(Q.resolve()))
raw=(Q/"FROZEN.json").read_bytes();assert hashlib.sha256(raw).hexdigest()=="e164b5b909e13ef43b4173b92a7269b8beebd5e9fdc2d0d58b4a34046c219202"
packet=json.loads(raw);head=packet["head"];assert head=="befdc034c2df5e541b57918e0b67669fcde9e7b7"
def git(*a,cwd=R):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=cwd)
actual={}
for row in git("ls-tree","-r","-z",head).split(b"\0"):
 if row:
  m,p=row.split(b"\t",1);mode,kind,blob=m.decode("ascii").split();assert kind=="blob";actual[p.decode("utf-8")]={"mode":mode,"git_blob":blob}
assert actual==packet["all_tracked_git_blobs"] and len(actual)==2564
F=R/".claude/worktrees/run-market-primary-befdc034-arm";assert not F.exists();subprocess.run(["git","-c","core.fsmonitor=false","worktree","add","--detach",str(F),head],cwd=R,check=True,stdout=subprocess.DEVNULL)
assert not git("status","--porcelain",cwd=F)
for rel,proof in packet["source_hashes_by_selected_file"].items():assert hashlib.sha256((F/rel).read_bytes()).hexdigest()==proof["sha256"]
assert [x["expected_cases"] for x in packet["ordered_separate_scopes"]]==[18,1]
for scope in packet["ordered_separate_scopes"]:
 for selector in scope["selectors"]:
  rel,separator,name=selector.partition("::");t=ast.parse((F/rel).read_text(encoding="utf-8"))
  if separator:assert sum(isinstance(n,ast.FunctionDef) and n.name==name for n in t.body)==1
  else:assert sum(isinstance(n,ast.FunctionDef) and n.name.startswith("test_") for n in t.body)==7
T=R/"_wf/claude-85437152/pregate.py";digest="3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7";assert hashlib.sha256(T.read_bytes()).hexdigest()==digest
start={"head":head,"tree":packet["tree"],"worktree":str(F),"packet_sha256":hashlib.sha256(raw).hexdigest(),"tool_sha256":digest,"native_started":False,"status":"CURRENT_DEFAULT_PG_RUNNING"};assert not (Q/"PG_START.json").exists();(Q/"PG_START.json").write_text(json.dumps(start,indent=2)+"\n",encoding="utf-8")
print("MARKET_PRIMARY_TYPE_PG_START",json.dumps(start),flush=True)
p=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(T),str(F)],cwd=R,capture_output=True)
(Q/"PG.stdout.log").write_bytes(p.stdout);(Q/"PG.stderr.log").write_bytes(p.stderr)
clean=not git("status","--porcelain",cwd=F);held=git("rev-parse","HEAD",cwd=F).decode().strip()==head and hashlib.sha256(T.read_bytes()).hexdigest()==digest
result={"head":head,"tree":packet["tree"],"worktree":str(F),"exit":p.returncode,"identity_clean_and_unchanged":bool(clean and held),"tool_sha256":digest,"stdout_sha256":hashlib.sha256(p.stdout).hexdigest(),"stderr_sha256":hashlib.sha256(p.stderr).hexdigest(),"native_started":False}
(Q/"PG.RESULT.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8");print(p.stdout.decode("utf-8")[-1800:]);print(p.stderr.decode("utf-8")[-1200:]);print("MARKET_PRIMARY_TYPE_PG_RESULT",json.dumps(result),flush=True)
assert clean and held
raise SystemExit(p.returncode)
