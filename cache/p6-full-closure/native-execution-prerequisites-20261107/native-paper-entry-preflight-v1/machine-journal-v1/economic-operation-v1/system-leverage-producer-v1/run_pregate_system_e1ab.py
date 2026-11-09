import hashlib,json,os,subprocess,sys,time
from pathlib import Path
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p5-native-paper-system-settings"
Q=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1"
TOOL=R/"_wf/claude-85437152/pregate.py"
def git(*args):return subprocess.run(["git",*args],cwd=W,capture_output=True,check=True).stdout.decode("utf-8").strip()
def identity():
    return {"head":git("rev-parse","HEAD"),"tree":git("rev-parse","HEAD^{tree}"),"index_tree":git("write-tree"),
            "tracked_status":git("status","--porcelain","--untracked-files=no"),"origin_main":git("rev-parse","origin/main"),
            "tool_sha256":hashlib.sha256(TOOL.read_bytes()).hexdigest(),
            "inputs":{str(p.relative_to(R)):hashlib.sha256(p.read_bytes()).hexdigest() for p in
                      [R/".cache/p5-design/PLAN.md",R/".cache/brain-design/PLAN.md",R/".cache/mv-design/PLAN.md",R/"docs/spec/readme-answers.md",R/"docs/spec/RULES-PRECEDENCE.md"]}}
before=identity()
assert before["head"]=="e1ab5eacc27d9c675dcf4860b953e3be76599515" and not before["tracked_status"]
started=time.time();argv=["C:/Python314/python.exe","-I",str(TOOL),str(W)]
env=dict(os.environ,MYPYPATH=str(W/"src"),PYTHONIOENCODING="utf-8")
with (Q/"PG_SYSTEM_E1AB.log").open("wb") as log:
    proc=subprocess.run(argv,cwd=R,env=env,stdout=log,stderr=subprocess.STDOUT)
after=identity();raw=(Q/"PG_SYSTEM_E1AB.log").read_bytes()
result={"grade":"DEFAULT_CURRENT_PREGATE_ONLY_NOT_NATIVE_ACCEPTANCE","argv":argv,"exit":proc.returncode,"elapsed_s":time.time()-started,
        "before":before,"after":after,"identity_stable":before==after,"log_sha256":hashlib.sha256(raw).hexdigest(),
        "printed_affected_scope":[line for line in raw.decode("utf-8","replace").splitlines() if "run_with_receipt.py" in line],
        "native":0}
(Q/"PG_SYSTEM_E1AB.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"exit":proc.returncode,"identity_stable":before==after,"receipt":str(Q/"PG_SYSTEM_E1AB.json"),"log_sha256":result["log_sha256"]}))
sys.exit(proc.returncode if before==after else 3)

