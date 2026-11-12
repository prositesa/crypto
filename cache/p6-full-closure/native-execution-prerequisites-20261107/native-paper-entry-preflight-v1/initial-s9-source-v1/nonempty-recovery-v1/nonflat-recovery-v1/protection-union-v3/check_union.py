"""Current changed-source static qualification; no imports of the product or runtime."""
from __future__ import annotations
import hashlib,json,subprocess,sys
from pathlib import Path
R=Path("C:/Users/NSDAA/CRYPTO")
W=R/".claude/worktrees/p5-native-paper-protection"
NW=R/".claude/worktrees/p5-paper-nonflat-recovery"
U=Path(__file__).parent; N=U.parent
SHA=lambda b:hashlib.sha256(b).hexdigest()
PROTECTED="deploy/router/bootstrap.toml"
prior=json.loads((N/"protection-union-v1/MYPY1.json").read_text(encoding="utf-8"))
v2=json.loads((N/"protection-union-v2/MYPY_SOURCE1.json").read_text(encoding="utf-8"))
assert v2["exit"]==0 and v2["unchanged"]
logical=prior["command"][-21:]
nonflat="tests/unit/service/test_native_paper_nonflat_recovery.py"
logical[-1]=nonflat
shared=list(json.loads((U/"SOURCE_PROOF.json").read_text(encoding="utf-8"))["files"])
shadow=shared+["src/trader/sys/service/paper_recovery.py"]
files={}
for name in logical:
 assert name!=PROTECTED and name.startswith(("src/","tests/"))
 files[name]=U/"candidate"/name if name in shadow else NW/name if name==nonflat else W/name
files["pyproject.toml"]=W/"pyproject.toml"
files["nonflat_pyproject.toml"]=NW/"pyproject.toml"
before={name:SHA(path.read_bytes()) for name,path in files.items()}
old={}
for raw,pin in v2["before"].items():
 assert not raw.replace("\\","/").endswith(PROTECTED)
 normalized=raw.replace("\\","/")
 if "/protection-union-v2/candidate/" in normalized:key=normalized.split("/protection-union-v2/candidate/",1)[1]
 elif "/p5-native-paper-protection/" in normalized:key=normalized.split("/p5-native-paper-protection/",1)[1]
 elif "/p5-paper-nonflat-recovery/" in normalized:
  key=normalized.split("/p5-paper-nonflat-recovery/",1)[1]
  if key=="pyproject.toml":key="nonflat_pyproject.toml"
 else:raise AssertionError(raw)
 old[key]=pin
assert set(old)==set(before)
changed=sorted(name for name in before if before[name]!=old[name])
expected=sorted(["src/trader/risk/native_paper.py","src/trader/store/repos/paper.py","src/trader/store/repos/paper_protection.py","tests/unit/service/test_native_paper_protection.py"])
assert changed==expected,(changed,expected)
proof={"before":before,"changed_from_previous21":changed,"unchanged_17_source_files":[name for name in logical if name not in changed],"original_v2_corrected_Source1_receipt_sha256":SHA((N/"protection-union-v2/MYPY_SOURCE1.json").read_bytes()),"original_full21_failure_preserved":SHA((N/"protection-union-v1/MYPY1.json").read_bytes()),"configurations_held":True,"qualification":"STATIC_ONLY_RUNTIME_UNRUN"}
p=U/"STATIC_INPUTS.json"
if p.exists():assert json.loads(p.read_text(encoding="utf-8"))==proof
else:p.write_text(json.dumps(proof,indent=2)+"\n",encoding="utf-8")
py=str(R/".venv/Scripts/python.exe")
def run(label,cmd,data=None):
 result=subprocess.run(cmd,cwd=W,input=data,capture_output=True)
 for suffix,b in (("stdout.log",result.stdout),("stderr.log",result.stderr)):
  out=U/(label+"."+suffix);assert not out.exists();out.write_bytes(b)
 after={name:SHA(path.read_bytes()) for name,path in files.items()}
 receipt={"command":cmd,"exit":result.returncode,"before":before,"after":after,"unchanged":before==after,"stdout_sha256":SHA(result.stdout),"stderr_sha256":SHA(result.stderr),"qualification":"STATIC_ONLY_RUNTIME_UNRUN"}
 out=U/(label+".json");assert not out.exists();out.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8")
 print(label,result.returncode,result.stdout.decode("utf-8"),result.stderr.decode("utf-8"))
 if result.returncode or before!=after:raise SystemExit(result.returncode or 1)
mode=sys.argv[1]
if mode=="ruff":
 for i,name in enumerate(shared,1):
  if name not in changed:continue
  data=files[name].read_bytes()
  run("RUFF"+str(i),[py,"-I","-B","-m","ruff","check","--config",str(W/"pyproject.toml"),"--stdin-filename",name,"-"],data)
  run("FORMAT"+str(i),[py,"-I","-B","-m","ruff","format","--check","--config",str(W/"pyproject.toml"),"--stdin-filename",name,"-"],data)
elif mode=="mypy":
 cmd=[py,"-I","-B","-m","mypy"]
 for name in shadow:cmd.extend(["--shadow-file",name,str(files[name])])
 cmd.extend(changed)
 run("MYPY_CHANGED4",cmd)
else:raise ValueError(mode)
