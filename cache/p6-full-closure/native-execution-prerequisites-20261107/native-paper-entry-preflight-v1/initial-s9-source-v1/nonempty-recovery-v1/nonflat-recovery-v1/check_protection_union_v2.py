"""Changed union checks only, original Mypy21 failure preserved."""
from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
R=Path("C:/Users/NSDAA/CRYPTO"); W=R/".claude/worktrees/p5-native-paper-protection"
N=Path(__file__).parent; U1=N/"protection-union-v1"; U2=N/"protection-union-v2"
SHA=lambda b:hashlib.sha256(b).hexdigest()
source="src/trader/sys/service/paper_financial_source.py"
prior=json.loads((U1/"MYPY1.json").read_text(encoding="utf-8"))
repair=json.loads((U2/"REPAIR_INPUTS.json").read_text(encoding="utf-8"))
files=[]
for path,pin in prior["before"].items():
 p=Path(path)
 assert SHA(p.read_bytes())==pin
 if p.is_relative_to(U1/"candidate"):
  p=U2/"candidate"/p.relative_to(U1/"candidate")
  logical=p.relative_to(U2/"candidate").as_posix()
  assert SHA(p.read_bytes())==repair["union"][logical]["current_sha256"]
 files.append(p)
before={str(p):SHA(p.read_bytes()) for p in files}
def run(label,cmd,stdin=None):
 result=subprocess.run(cmd,cwd=W,input=stdin,capture_output=True)
 for suffix,value in [("stdout.log",result.stdout),("stderr.log",result.stderr)]:
  f=U2/(label+"."+suffix); assert not f.exists(); f.write_bytes(value)
 after={str(p):SHA(p.read_bytes()) for p in files}
 receipt={"command":cmd,"exit":result.returncode,"before":before,"after":after,"unchanged":before==after,"stdout_sha256":SHA(result.stdout),"stderr_sha256":SHA(result.stderr),"qualification":"STATIC_ONLY_RUNTIME_UNRUN"}
 f=U2/(label+".json"); assert not f.exists(); f.write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n",encoding="utf-8")
 print(label,result.returncode,result.stdout.decode("utf-8"),result.stderr.decode("utf-8"))
 if result.returncode or before!=after:raise SystemExit(result.returncode or 1)
py=str(R/".venv/Scripts/python.exe")
for i,logical in enumerate(["src/trader/store/repos/paper.py",source],1):
 data=(U2/"candidate"/logical).read_bytes()
 run(f"RUFF{i}",[py,"-I","-B","-m","ruff","check","--config",str(W/"pyproject.toml"),"--stdin-filename",logical,"-"],data)
 run(f"FORMAT{i}",[py,"-I","-B","-m","ruff","format","--check","--config",str(W/"pyproject.toml"),"--stdin-filename",logical,"-"],data)
# Original complete21 found errors solely in this Source; unchanged20 are retained.
cmd=[v.replace(str(U1/"candidate"),str(U2/"candidate")) for v in prior["command"][:-21]]+[source]
assert cmd[-1]==source
run("MYPY_SOURCE1",cmd)
print("REUSED_UNCHANGED20_FROM_FIRST21; CHANGED_SOURCE1_CHECKED")
