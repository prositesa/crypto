"""First exact supplier/consumer static union. No tests or product imports."""
from __future__ import annotations
import ast, hashlib, json, subprocess
from pathlib import Path
R=Path("C:/Users/NSDAA/CRYPTO")
W=R/".claude/worktrees/p5-native-paper-protection"
OW=R/".claude/worktrees/p5-paper-nonflat-recovery"
E=R/".cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1"
N=E/"initial-s9-source-v1/nonempty-recovery-v1/nonflat-recovery-v1"
P=E/"native-protection-v1"
U=N/"protection-union-v1"
SOURCE="8ba16f241c27131a38611abfebe32203955d3132"
OWN="471a58ea99a94656cd22c52fc9463d6fe157b66c"
BASE="04e44aca2cf5d8800bfcb067523dabd0cea14058"
SHA=lambda b:hashlib.sha256(b).hexdigest()
def blob(commit, path):
 return subprocess.run(["git","show",commit+":"+path],cwd=R,capture_output=True,check=True).stdout
def write(path,value):
 path.parent.mkdir(parents=True,exist_ok=True)
 if path.exists():
  assert path.read_bytes()==value, str(path)
 else:
  path.write_bytes(value)
original=json.loads((P/"PREP_R14_mypy.json").read_text(encoding="utf-8"))
shared=json.loads((U/"MERGE_PREPARATION.json").read_text(encoding="utf-8"))["files"]
# Exact thirteen real supplier source files, not invented dependencies.
owned=[]
for physical,pin in original["before"].items():
 path=Path(physical)
 if path.is_relative_to(W):
  rel=path.relative_to(W).as_posix()
  assert SHA(path.read_bytes())==pin
  assert SHA(blob(SOURCE,rel))==pin
  owned.append(rel)
assert len(owned)==13
assert SHA((P/"integration.patch").read_bytes())=="21668fdabaa13d935bd5e1c535af38cd328e2fbabe6fa206f6a2546f3cf8cb0f"
assert SHA((N/"claude-integration-v4/integration.patch").read_bytes())=="f4a5b2726fac9e0909116dbe0c22e272317824b4f01fcdc411b4deef40dea6be"
recovery="src/trader/sys/service/paper_recovery.py"
test="tests/unit/service/test_native_paper_nonflat_recovery.py"
assert (OW/recovery).read_bytes()==blob(OWN,recovery)
assert (OW/test).read_bytes()==blob(OWN,test)
recovery_copy=U/"candidate"/recovery
write(recovery_copy,blob(OWN,recovery))
# Original module definitions must be the exact union; no removed or changed foreign method.
def definitions(data):
 out={}
 counts={}
 def visit(body,prefix=""):
  for node in body:
   if isinstance(node,ast.ClassDef):
    visit(node.body,prefix+node.name+".")
   elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
    stem=prefix+node.name
    ordinal=counts.get(stem,0)
    counts[stem]=ordinal+1
    key=f"{stem}#{ordinal}"
    out[key]=ast.dump(node,include_attributes=False)
 visit(ast.parse(data).body)
 return out
inverse={}
for rel,row in shared.items():
 candidate=(U/"candidate"/rel).read_bytes()
 assert SHA(candidate)==row["merged_sha256"]
 supplier=(U/"supplier"/rel).read_bytes()
 assert SHA(supplier)==row["supplier_sha256"]
 if "own_sha256" in row:
  base=definitions((U/"base"/rel).read_bytes())
  sup=definitions(supplier); own=definitions((U/"own"/rel).read_bytes()); union=definitions(candidate)
  sup_changed={k for k in sup if sup[k]!=base.get(k)}
  own_changed={k for k in own if own[k]!=base.get(k)}
  assert not sup_changed & own_changed
  expected={**base,**{k:sup[k] for k in sup_changed},**{k:own[k] for k in own_changed}}
  assert union==expected
  inverse[rel]={"supplier_changed":sorted(sup_changed),"consumer_changed":sorted(own_changed),"union_definitions_exact":True}
 else:
  assert candidate==supplier
files=[W/rel for rel in owned]+[U/"candidate"/rel for rel in shared]+[recovery_copy,OW/test,W/"pyproject.toml",OW/"pyproject.toml"]
before={str(f):SHA(f.read_bytes()) for f in files}
command=[str(R/".venv/Scripts/python.exe"),"-I","-B","-m","mypy"]
for rel in shared:
 command += ["--shadow-file",rel,str(U/"candidate"/rel)]
command += ["--shadow-file",recovery,str(recovery_copy)]
command += owned+list(shared)+[recovery,str(OW/test)]
assert len(owned)+len(shared)+2==21
inputs={"status":"FROZEN_PROPOSED_UNION_STATIC_ONLY","source":SOURCE,"own_source":OWN,"supplier_patch":"21668fdabaa13d935bd5e1c535af38cd328e2fbabe6fa206f6a2546f3cf8cb0f","own_patch":"f4a5b2726fac9e0909116dbe0c22e272317824b4f01fcdc411b4deef40dea6be","inputs":before,"inverse":inverse,"command":command,"runtime":"UNRUN","supplier_open":["Original startup constructor replay physical deadline","Genuine issued-origin positive"]}
write(U/"UNION_INPUTS.json",(json.dumps(inputs,indent=2,sort_keys=True)+"\n").encode("utf-8"))
result=subprocess.run(command,cwd=W,capture_output=True)
write(U/"MYPY1.stdout.log",result.stdout)
write(U/"MYPY1.stderr.log",result.stderr)
after={str(f):SHA(f.read_bytes()) for f in files}
proof={"command":command,"exit":result.returncode,"before":before,"after":after,"unchanged":before==after,"scope":21,"stdout_sha256":SHA(result.stdout),"stderr_sha256":SHA(result.stderr),"no_runtime":True,"source":SOURCE,"own_source":OWN}
write(U/"MYPY1.json",(json.dumps(proof,indent=2,sort_keys=True)+"\n").encode("utf-8"))
print(result.stdout.decode("utf-8")); print(result.stderr.decode("utf-8")); print("MYPY_EXIT",result.returncode,"IDENTITY_HELD",before==after)
raise SystemExit(result.returncode or (0 if before==after else 1))
