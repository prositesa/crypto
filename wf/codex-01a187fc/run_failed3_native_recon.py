from pathlib import Path
import ast,hashlib,json,subprocess,sys,os,datetime
sys.stdout.reconfigure(encoding="utf-8")
R=Path("C:/Users/NSDAA/CRYPTO")
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/default-consumer-v1/reaper-watch-v1"
Q=Path("\\\\?\\"+str(Q.resolve()))
HEAD="958526d80b1ac9a82407d5151d96028432e99b54"
LABEL="DIAG-REMAINING3-958526D8-ARM-A"
F=R/".claude/worktrees/run-failed3-958526d8-arm"
WRAPPER=R/"_wf/claude-85437152/run_with_receipt.py"
PGTOOL=R/"_wf/claude-85437152/pregate.py"
WSHA="845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db"
PSHA="3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7"
def sha(b):return hashlib.sha256(b).hexdigest()
def git(*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=F)
def write_once(name,data):
 p=Q/name;assert not p.exists(),name;p.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
raw=(Q/"FROZEN.json").read_bytes();assert sha(raw)=="dba915680d0b2e5c6206e2715eca4f2355a801b3399d9b63a50ed7d562053445";packet=json.loads(raw);assert packet["head"]==HEAD
pg=json.loads((Q/"PG.RESULT.json").read_bytes());assert pg["exit"]==0 and pg["identity_clean_and_unchanged"] and pg["head"]==HEAD and pg["tool_sha256"]==PSHA
assert sha(WRAPPER.read_bytes())==WSHA and sha(PGTOOL.read_bytes())==PSHA
assert git("rev-parse","HEAD").decode().strip()==HEAD and not git("status","--porcelain") and not git("branch","--show-current").strip()
blobs={}
for row in git("ls-tree","-r","-z",HEAD).split(b"\0"):
 if row:
  m,p=row.split(b"\t",1);mode,kind,blob=m.decode("ascii").split();assert kind=="blob";blobs[p.decode("utf-8")]={"mode":mode,"git_blob":blob}
assert blobs==packet["all_tracked_git_blobs"] and len(blobs)==2563
scope=packet["selected_scope"];assert scope["actual_cases"]==3 and len(scope["selectors"])==3
for rel,proof in scope["source_hashes_by_selected_file"].items():assert sha((F/rel).read_bytes())==proof["sha256"]
for selector in scope["selectors"]:
 rel,name=selector.split("::");name=name.split("[",1)[0];t=ast.parse((F/rel).read_text(encoding="utf-8"));assert sum(isinstance(n,ast.FunctionDef) and n.name==name for n in t.body)==1
poll=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(R/"_wf/codex-01a187fc/watch_inbox.py"),"--once"],cwd=R,capture_output=True)
(Q/"INBOX_BEFORE.stdout.log").write_bytes(poll.stdout);(Q/"INBOX_BEFORE.stderr.log").write_bytes(poll.stderr)
assert poll.returncode==1 and b"nothing new" in poll.stdout+poll.stderr,"NEW_INBOX_OR_WATCH_FAILURE: route Root before native; no ACK"
assert not (F/".cache/linux-gate"/LABEL).exists() and not (R/".cache/integration/receipts"/(LABEL+".json")).exists()
command=["router-pytest","--leg","A","--label",LABEL,"--",*scope["selectors"]]
argv=[sys.executable,"-I","-B","-X","utf8",str(WRAPPER),str(F),LABEL,"--diagnostic",*command]
write_once("NATIVE_START.json",{"head":HEAD,"tree":packet["tree"],"label":LABEL,"worktree":str(F),"command":command,"wrapper_sha256":WSHA,"tool_sha256":PSHA,"packet_sha256":sha(raw),"pg_result_sha256":sha((Q/"PG.RESULT.json").read_bytes()),"scope_cases":3,"scope_argv":3,"target":"original root@172.31.0.3:int22","status":"STARTING_AFTER_ROOT_QUEUE_RELEASE","grade":"DIAGNOSTIC_NOT_QUALIFYING; strict warnings/oracles held; no19/84 replay/no phase,clock,performance claim"})
stdout=Q/"NATIVE_OUTER.stdout.log";stderr=Q/"NATIVE_OUTER.stderr.log"
with stdout.open("xb") as out,stderr.open("xb") as err:
 child=subprocess.Popen(argv,cwd=R,stdout=out,stderr=err)
 write_once("NATIVE_PROCESS.json",{"workflow_pid":os.getpid(),"wrapper_pid":child.pid,"head":HEAD,"label":LABEL,"argv":argv,"status":"RUNNING"})
 print("FAILED3_NATIVE_RUNNING",child.pid,LABEL,flush=True);code=child.wait()
clean=not git("status","--porcelain");held=git("rev-parse","HEAD").decode().strip()==HEAD and sha(WRAPPER.read_bytes())==WSHA and sha(PGTOOL.read_bytes())==PSHA
write_once("NATIVE_OUTER_RESULT.json",{"exit":code,"head":HEAD,"label":LABEL,"stdout_sha256":sha(stdout.read_bytes()),"stderr_sha256":sha(stderr.read_bytes()),"source_clean_after":clean,"inputs_held_after":held,"task":"OUTER_TERMINAL; archive actual full native log/report next"})
print("FAILED3_NATIVE_OUTER_TERMINAL",code,flush=True);assert clean and held
raise SystemExit(code)
