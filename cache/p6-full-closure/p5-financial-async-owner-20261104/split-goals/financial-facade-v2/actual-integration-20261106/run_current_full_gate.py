from pathlib import Path
import hashlib,json,subprocess,time
R=Path("C:/Users/NSDAA/CRYPTO")
W=R/".claude/worktrees/p5-financial-owner-facade"
P=Path(__file__).parent
T=P/"P5-FACADE-FULL-CURRENT"
PRIOR=P/"P5-FACADE-ARCH-ARM-252679"
M=json.loads((T/"manifest.json").read_text(encoding="utf-8"))
LABEL="P5-FINANCIAL-FACADE-FULL-1356C"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(["git","-C",str(W),*args])
def identity():
    errors=[]
    for name,h in M["files"].items():
        for base in [W,T/"source"]:
            if not (base/name).is_file() or sha(base/name)!=h:errors.append(str(base/name))
    if sha(T/"frozen.zip")!=M["archive_sha256"]:errors.append("ZIP")
    if git("rev-parse","HEAD").decode().strip()!=M["head"]:errors.append("HEAD")
    if git("status","--porcelain").strip():errors.append("STATUS")
    return errors
def index():
    path=Path(git("rev-parse","--git-path","index").decode().strip())
    if not path.is_absolute():path=W/path
    return {"raw_sha256":sha(path),"entries_sha256":hashlib.sha256(git("ls-files","--stage","-z")).hexdigest()}
arch=json.loads((PRIOR/"P5-FACADE-ARCH20-252679-X86-result.json").read_text(encoding="utf-8"))
arm=json.loads((PRIOR/"P5-FACADE-FIRST7-252679-ARM-router-result.json").read_text(encoding="utf-8"))
assert arch["qualified"] and arch["summary"]["steps"]["pytest-A"]["report"]["outcomes"]=={"passed":20}
ack=P/"ROOT_ARM7_SOURCE_PROJECTION_DISPOSITION_20261106.json"
assert sha(ack)=="c527f68dc60e8726e4a527d253a206fd8180e98fa4d5ad727beefe34791228c8"
assert arm["after"]==[] and arm["summary"]["router"]["removed"] is True
assert arm["summary"]["steps"]["pytest-B"]["report"]["outcomes"]=={"passed":7}
assert sha(P/"INDEPENDENT_INTEGRATED_SOURCE_REVIEW_ROOT_20261106.json")=="ceddb80f87c7888431b3f6dad54a51bace35215ea04502eea7cf57f17e566467"
prior=json.loads((PRIOR/"manifest.json").read_text(encoding="utf-8"))
assert all(h==prior["files"][n] for n,h in M["files"].items() if n!="docs/HANDOFF.md")
assert set(M["files"])==set(prior["files"])
assert not identity()
active=subprocess.check_output(["docker","ps","-q"],text=True).splitlines();assert len(active)<=6,active
out=T/(LABEL+"-result.json");log=T/(LABEL+".log");assert not out.exists() and not log.exists()
image=subprocess.check_output(["docker","image","inspect","trader-linux-test:c4c2f8cdce5c","--format","{{.Id}}"],text=True).strip()
assert image=="sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba"
record={"state":"RUNNING","head":M["head"],"file_count":M["file_count"],"archive_sha256":M["archive_sha256"],"before":[],"index_before":index(),"image_before":image,"git_projection":"Frozen complete2111 committed blobs, no .git inside source; innerheadunknown never treated native Git receipt; outer HEAD/index/ALLphysical/ZIP checked beforeafter","phase_accepted":False}
out.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8");print(json.dumps(record),flush=True)
start=time.monotonic()
with log.open("w",encoding="utf-8",newline="\n") as stream:
    completed=subprocess.run(["C:/Python314/python.exe","-I","-B",str(T/"source/scripts/linux_gate.py"),"gate","--label",LABEL],cwd=T/"source",stdout=stream,stderr=subprocess.STDOUT,check=False)
after=identity();runs=sorted((T/"source/.cache/linux-gate"/LABEL).glob("run-*/summary.json"));summary=json.loads(runs[-1].read_text(encoding="utf-8")) if runs else {}
imageafter=subprocess.check_output(["docker","image","inspect","trader-linux-test:c4c2f8cdce5c","--format","{{.Id}}"],text=True).strip();ix=index()
qualified=completed.returncode==0 and not after and summary.get("verdict")=="GREEN" and image==imageafter and ix["entries_sha256"]==record["index_before"]["entries_sha256"]
record.update(state="GREEN_EXACT_CURRENT_GATE" if qualified else "RED_OR_UNQUALIFIED",exit=completed.returncode,after=after,index_after=ix,image_after=imageafter,summary=summary,log_sha256=sha(log),seconds=time.monotonic()-start,qualified=qualified)
out.write_text(json.dumps(record,indent=2)+"\n",encoding="utf-8");print(json.dumps({k:v for k,v in record.items() if k!="summary"}),flush=True);raise SystemExit(0 if qualified else 1)
