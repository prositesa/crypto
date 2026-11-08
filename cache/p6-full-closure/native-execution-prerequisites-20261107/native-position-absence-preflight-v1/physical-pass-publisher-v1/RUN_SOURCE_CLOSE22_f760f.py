from pathlib import Path
import json, subprocess, hashlib, ast, sys
ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/p5-native-reconciliation-runtime"
P=Path(__file__).parent
job=json.loads((P/"SOURCE_CLOSE22_f760f_PREPARED_JOB.json").read_text(encoding="utf-8"))
pg=json.loads((P/"SYSTEM921_PG_RECEIPT.json").read_text(encoding="utf-8"))
assert pg["exit_code"]==0 and pg["clean_unchanged"]
def git(*a):return subprocess.check_output(["git","-C",str(WT),*a]).decode("utf-8").strip()
assert git("rev-parse","HEAD")==job["source_head"] and not git("status","--porcelain=v1")
assert git("rev-parse","HEAD^{tree}")==job["source_tree"]
for n,h in job["inputs"].items():assert hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h,n
for n,h in {**job["tracked_receiver_pins"],**job["joint_dependency_pins"]}.items():assert hashlib.sha256((WT/n).read_bytes()).hexdigest()==h,n
for sel in job["selector_order"]:
    f,n=sel.split("::");n=n.split("[")[0]
    tree=ast.parse((WT/f).read_text(encoding="utf-8"))
    assert any(isinstance(x,ast.FunctionDef) and x.name==n for x in tree.body),sel
health=subprocess.check_output(["docker","version","--format","{{.Server.Version}}"]).decode().strip()
busy=subprocess.check_output(["docker","ps","-q"]).decode().splitlines();assert not busy,busy
before={"head":git("rev-parse","HEAD"),"tree":git("rev-parse","HEAD^{tree}"),"status":git("status","--porcelain=v1"),"docker":health,"busy":busy,"command":job["command"]}
(P/"SOURCE_CLOSE22_f760f_LAUNCH.json").write_text(json.dumps(before,indent=2)+"\n",encoding="utf-8")
with (P/"SOURCE_CLOSE22_f760f_OFFICIAL_WRAPPER.log").open("wb") as log:
    result=subprocess.run(job["command"],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
print("OFFICIAL_WRAPPER_EXIT",result.returncode,flush=True)
print((P/"SOURCE_CLOSE22_f760f_OFFICIAL_WRAPPER.log").read_text(encoding="utf-8",errors="replace")[-2200:],flush=True)
sys.exit(result.returncode)
