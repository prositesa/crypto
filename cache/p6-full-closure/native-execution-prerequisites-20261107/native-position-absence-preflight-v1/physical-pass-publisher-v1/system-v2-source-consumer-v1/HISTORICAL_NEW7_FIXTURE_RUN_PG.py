import hashlib,json,subprocess,sys,time
from pathlib import Path
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime")
CANON=Path("C:/Users/NSDAA/CRYPTO")
Q=Path(__file__).parent/"historical-new7-fixture-pg"
Q.mkdir(exist_ok=True)
def git(*args):return subprocess.check_output(["git","-C",str(W),*args]).decode("utf-8").strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def identity():
 return {"head":git("rev-parse","HEAD"),"tree":git("rev-parse","HEAD^{tree}"),"status":git("status","--porcelain"),"origin_main":git("rev-parse","origin/main"),"mergebase":git("merge-base","HEAD","origin/main"),"index":hashlib.sha256(git("ls-files","-s").encode()).hexdigest(),"source_blobs":hashlib.sha256(git("ls-files","-s","src","tests").encode()).hexdigest(),"tools":{n:sha(CANON/n) for n in ["_wf/claude-85437152/pregate.py","_wf/claude-85437152/run_with_receipt.py"]},"canonical_plans":{n:sha(CANON/n) for n in [".cache/p5-design/PLAN.md",".cache/brain-design/PLAN.md","docs/spec/RULES-PRECEDENCE.md","docs/spec/readme-answers.md"]},"worktree_decisions":{n:sha(W/n) for n in ["AGENTS.md","docs/spec/RULES-PRECEDENCE.md","docs/spec/readme-answers.md"]}}
before=identity()
assert before["head"]=="0b3d9e74371abb1ace0b57001efc09d0c847dd17" and not before["status"]
(Q/"BEFORE.json").write_text(json.dumps(before,indent=2),encoding="utf-8")
argv=["C:/Python314/python.exe","-I","-B","-X","utf8",str(CANON/"_wf/claude-85437152/pregate.py"),str(W)]
with (Q/"PREGATE.log").open("wb") as out:r=subprocess.run(argv,cwd=W,stdout=out,stderr=subprocess.STDOUT)
after=identity()
receipt={"argv":argv,"no_overrides":True,"before":before,"after":after,"exit":r.returncode,"identity_exact":before==after,"log_sha256":sha(Q/"PREGATE.log"),"grade":"DEFAULT_STATIC_ONLY_NATIVE_UNRUN","utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())}
(Q/"PG_RECEIPT.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
print(json.dumps(receipt,indent=2))
sys.exit(r.returncode if r.returncode else (0 if before==after else 3))
