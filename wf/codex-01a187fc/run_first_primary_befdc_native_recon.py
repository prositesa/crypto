from pathlib import Path
import ast,hashlib,json,subprocess,sys,os,datetime
sys.stdout.reconfigure(encoding="utf-8")
R=Path("C:/Users/NSDAA/CRYPTO")
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1/first-primary-market-union-v1/type-cofactor-v1"
Q=Path("\\\\?\\"+str(Q.resolve()))
HEAD="befdc034c2df5e541b57918e0b67669fcde9e7b7"
LABEL="DIAG-FIRST-PRIMARY-BEFDC034-ARM-A"
F=R/".claude/worktrees/run-market-primary-befdc034-arm"
WRAPPER=R/"_wf/claude-85437152/run_with_receipt.py"
PGTOOL=R/"_wf/claude-85437152/pregate.py"
WSHA="845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db"
PSHA="3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7"
def sha(b):return hashlib.sha256(b).hexdigest()
def git(*a):return subprocess.check_output(["git","-c","core.fsmonitor=false",*a],cwd=F)
def write_once(name,data):
 p=Q/name;assert not p.exists(),name;p.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
raw=(Q/"FROZEN.json").read_bytes();assert sha(raw)=="e164b5b909e13ef43b4173b92a7269b8beebd5e9fdc2d0d58b4a34046c219202";packet=json.loads(raw);assert packet["head"]==HEAD
pg=json.loads((Q/"PG.RESULT.json").read_bytes());assert pg["exit"]==0 and pg["identity_clean_and_unchanged"] and pg["head"]==HEAD and pg["tool_sha256"]==PSHA
assert sha(WRAPPER.read_bytes())==WSHA and sha(PGTOOL.read_bytes())==PSHA
assert git("rev-parse","HEAD").decode().strip()==HEAD and not git("status","--porcelain") and not git("branch","--show-current").strip()
blobs={}
for row in git("ls-tree","-r","-z",HEAD).split(b"\0"):
 if row:
  m,p=row.split(b"\t",1);mode,kind,blob=m.decode("ascii").split();assert kind=="blob";blobs[p.decode("utf-8")]={"mode":mode,"git_blob":blob}
assert blobs==packet["all_tracked_git_blobs"] and len(blobs)==2564
prior_label="DIAG-PRE-PRIMARY18-BEFDC034-ARM-A"
prior_summary=json.loads((F/".cache/linux-gate"/prior_label/"run-0001/summary.json").read_bytes())
prior_receipt=json.loads((R/".cache/integration/receipts"/(prior_label+".json")).read_bytes())
assert prior_summary["complete"] and prior_summary["router"]["removed"] and prior_summary["findings"]==[]
assert prior_summary["steps"]["pytest-A"]["report"]["outcomes"]=={"passed":18}
assert prior_receipt["exit"]==0 and prior_receipt["identity"]=="PROVEN_CLEAN_AND_UNCHANGED" and prior_receipt["before"]["head"]==HEAD==prior_receipt["after"]["head"]
scope=packet["ordered_separate_scopes"][1];assert scope["expected_cases"]==1 and len(scope["selectors"])==1
for rel,proof in packet["source_hashes_by_selected_file"].items():assert sha((F/rel).read_bytes())==proof["sha256"]
rel,name=scope["selectors"][0].split("::");t=ast.parse((F/rel).read_text(encoding="utf-8"));assert sum(isinstance(n,ast.FunctionDef) and n.name==name for n in t.body)==1
for call in ast.walk(t):
 if isinstance(call,ast.Call) and isinstance(call.func,ast.Attribute) and call.func.attr=="parametrize" and call.args and isinstance(call.args[0],ast.Constant):assert "request" not in str(call.args[0].value).replace(" ","").split(",")
poll=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(R/"_wf/codex-01a187fc/watch_inbox.py"),"--once"],cwd=R,capture_output=True)
(Q/"FIRST_PRIMARY_INBOX_BEFORE.stdout.log").write_bytes(poll.stdout);(Q/"FIRST_PRIMARY_INBOX_BEFORE.stderr.log").write_bytes(poll.stderr)
assert poll.returncode==1 and b"nothing new" in poll.stdout+poll.stderr,"NEW_INBOX_OR_WATCH_FAILURE: route Root before native; no ACK"
assert not (F/".cache/linux-gate"/LABEL).exists() and not (R/".cache/integration/receipts"/(LABEL+".json")).exists()
command=["router-pytest","--leg","A","--label",LABEL,"--",*scope["selectors"]]
argv=[sys.executable,"-I","-B","-X","utf8",str(WRAPPER),str(F),LABEL,"--diagnostic",*command]
write_once("FIRST_PRIMARY_NATIVE_START.json",{"head":HEAD,"tree":packet["tree"],"label":LABEL,"worktree":str(F),"command":command,"wrapper_sha256":WSHA,"tool_sha256":PSHA,"packet_sha256":sha(raw),"pg_result_sha256":sha((Q/"PG.RESULT.json").read_bytes()),"scope_cases":1,"scope_argv":1,"target":"original root@172.31.0.3:int22","status":"STARTING_AFTER_ROOT_QUEUE_RELEASE","grade":"DIAGNOSTIC_NOT_QUALIFYING; strict warnings/oracles held; no19/84 replay/no phase,clock,performance claim"})
stdout=Q/"FIRST_PRIMARY_NATIVE_OUTER.stdout.log";stderr=Q/"FIRST_PRIMARY_NATIVE_OUTER.stderr.log"
with stdout.open("xb") as out,stderr.open("xb") as err:
 child=subprocess.Popen(argv,cwd=R,stdout=out,stderr=err)
 write_once("FIRST_PRIMARY_NATIVE_PROCESS.json",{"workflow_pid":os.getpid(),"wrapper_pid":child.pid,"head":HEAD,"label":LABEL,"argv":argv,"status":"RUNNING"})
 print("FIRST_PRIMARY_NATIVE_RUNNING",child.pid,LABEL,flush=True);code=child.wait()
clean=not git("status","--porcelain");held=git("rev-parse","HEAD").decode().strip()==HEAD and sha(WRAPPER.read_bytes())==WSHA and sha(PGTOOL.read_bytes())==PSHA
write_once("FIRST_PRIMARY_NATIVE_OUTER_RESULT.json",{"exit":code,"head":HEAD,"label":LABEL,"stdout_sha256":sha(stdout.read_bytes()),"stderr_sha256":sha(stderr.read_bytes()),"source_clean_after":clean,"inputs_held_after":held,"task":"OUTER_TERMINAL; archive actual full native log/report next"})
print("FIRST_PRIMARY_NATIVE_OUTER_TERMINAL",code,flush=True);assert clean and held
raise SystemExit(code)
