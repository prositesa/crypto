from pathlib import Path
import json, subprocess, hashlib, ast, sys
ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/p5-native-reconciliation-runtime"
P=Path(__file__).parent
job=json.loads((P/"SOURCE_CLOSE22_b0d22_ARM_JOB.json").read_text(encoding="utf-8"))
pg=json.loads((P/"REPORTEDB0D_PG_RECEIPT.json").read_text(encoding="utf-8"))
qualification=json.loads((P/"REPORTEDB0D_BASELINE_QUALIFICATION.json").read_text(encoding="utf-8"))
assert pg["exit_code"]==0 and not pg["clean_unchanged"]
assert qualification["grade"]=="BASELINE_DOC_ONLY_INPUT_EQUIVALENCE" and qualification["source_head"]==job["source_head"]
def git(*a):return subprocess.check_output(["git","-C",str(WT),*a]).decode("utf-8").strip()
assert git("rev-parse","HEAD")==job["source_head"] and not git("status","--porcelain=v1")
assert git("rev-parse","HEAD^{tree}")==job["source_tree"]
assert hashlib.sha256(subprocess.check_output(["git","-C",str(WT),"ls-files","--stage"])).hexdigest()==job["index_sha256"]
for n,h in job["inputs"].items():assert hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==h,n
for n,h in {**job["tracked_receiver_pins"],**job["joint_dependency_pins"]}.items():assert hashlib.sha256((WT/n).read_bytes()).hexdigest()==h,n
for sel in job["selector_order"]:
    f,n=sel.split("::");n=n.split("[")[0]
    tree=ast.parse((WT/f).read_text(encoding="utf-8"))
    assert any(isinstance(x,ast.FunctionDef) and x.name==n for x in tree.body),sel
    node=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name==n)
    for dec in node.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=="parametrize":
            names=ast.literal_eval(dec.args[0]);assert "request" not in (names.split(",") if isinstance(names,str) else names)
ssh=[r"C:/Windows/System32/OpenSSH/ssh.exe","-o","BatchMode=yes","-o","ConnectTimeout=10","trader@172.31.0.3"]
arch=subprocess.check_output([*ssh,"uname -m"],timeout=25).decode().strip();assert arch=="aarch64",arch
version=subprocess.check_output([*ssh,"python3 --version"],timeout=25).decode().strip();assert version=="Python 3.14.8",version
before={"head":git("rev-parse","HEAD"),"tree":git("rev-parse","HEAD^{tree}"),"status":git("status","--porcelain=v1"),"router":"trader-test / 172.31.0.3","machine":arch,"python":version,"command":job["command"],"defaultPG_qualification":qualification["grade"]}
(P/"SOURCE_CLOSE22_b0d22_ARM_LAUNCH.json").write_text(json.dumps(before,indent=2)+"\n",encoding="utf-8")
with (P/"SOURCE_CLOSE22_b0d22_ARM_WRAPPER.log").open("wb") as log:
    result=subprocess.run(job["command"],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
print("OFFICIAL_WRAPPER_EXIT",result.returncode,flush=True)
print((P/"SOURCE_CLOSE22_b0d22_ARM_WRAPPER.log").read_text(encoding="utf-8",errors="replace")[-2400:],flush=True)
sys.exit(result.returncode)
