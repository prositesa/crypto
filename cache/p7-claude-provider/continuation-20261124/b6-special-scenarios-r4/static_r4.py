"""Development-only AST/Ruff/format/normal strict Mypy. No product imports/tests."""
import ast, hashlib, io, json, os, subprocess, tarfile
from pathlib import Path
ROOT=Path("C:/Users/NSDAA/CRYPTO")
HERE=ROOT/".cache/p7-claude-provider/continuation-20261124/b6-special-scenarios-r4"
BASE=HERE.parent/"b6-composed-acceptance"
R3=HERE.parent/"b6-call-scenarios-r3"
SHADOW=HERE/"shadow"
env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1")
def run(args,cwd,data=None):
    return subprocess.run([str(a) for a in args],cwd=cwd,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,check=False)
if not SHADOW.exists():
    r=run(["git","archive","--format=tar","f6f239c02184088cefeafcc9753ea1f789212484","src","tests","scripts","deploy","tools","pyproject.toml"],ROOT)
    assert r.returncode==0,r.stderr
    SHADOW.mkdir()
    with tarfile.open(fileobj=io.BytesIO(r.stdout),mode="r:") as a:
        for m in a:
            p=SHADOW/m.name;assert p.resolve().is_relative_to(SHADOW.resolve())
            if m.isdir():p.mkdir(parents=True,exist_ok=True)
            else:
                assert m.isfile();p.parent.mkdir(parents=True,exist_ok=True)
                f=a.extractfile(m);assert f is not None;p.write_bytes(f.read())
paths=sorted(p.relative_to(HERE/"source").as_posix() for p in (HERE/"source").rglob("*.py"))
ruff=ROOT/".venv/Scripts/ruff.exe"
for name in paths:
    p=HERE/"source"/name
    r=run([ruff,"format","--no-cache","--stdin-filename",name,"-"],ROOT,p.read_bytes())
    assert r.returncode==0,r.stderr;p.write_bytes(r.stdout)
# Keep the actual source fixture pin with its formatted bytes.
p=HERE/"source/scripts/linux_si9_root_control.py"
s=p.read_text(encoding="utf-8");tree=ast.parse(s)
n=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="B6_FIXTURE_SHA256" for t in n.targets))
lines=s.splitlines(keepends=True);pin=hashlib.sha256((HERE/"source/tests/unit/deploy/test_brain_spawn_helper.py").read_bytes()).hexdigest()
lines[n.lineno-1:n.end_lineno]=[f'B6_FIXTURE_SHA256 = "{pin}"\n'];p.write_text("".join(lines),encoding="utf-8",newline="\n")
overlay={}
for packet in (BASE,R3,HERE):
    for p in (packet/"source").rglob("*"):
        if p.is_file():overlay[p.relative_to(packet/"source").as_posix()]=p
for name,p in overlay.items():
    dest=SHADOW/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
checks=[];sources={}
for name in paths:
    data=(HERE/"source"/name).read_bytes();ast.parse(data)
    sources[name]={"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data),"AST":"PARSED"}
    for label,args in (("ruff-check",["check","--output-format","json"]),("ruff-format",["format","--check"])):
        r=run([ruff,*args,"--no-cache","--stdin-filename",name,"-"],ROOT,data)
        checks.append({"tool":label,"path":name,"exit":r.returncode,"stdout":r.stdout.decode("utf-8"),"stderr":r.stderr.decode("utf-8")})
r=run([ROOT/".venv/Scripts/mypy.exe","--config-file","pyproject.toml","--cache-dir",HERE/"mypy-cache",*paths],SHADOW)
checks.append({"tool":"normal-project-strict-mypy","sources":len(paths),"cwd":str(SHADOW),"exit":r.returncode,"stdout":r.stdout.decode("utf-8"),"stderr":r.stderr.decode("utf-8")})
report={"format":"p7.b6.special-eight.static.v1","base_product_context":"f6f239c02184088cefeafcc9753ea1f789212484","static_only":True,"product_imports_or_tests_executed":False,"source":sources,"checks":checks,"verdict":"GREEN" if all(c["exit"]==0 for c in checks) else "RED"}
(HERE/"STATIC.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
failures=[]
for c in checks:
    if c['exit']:
        if c['tool']=='ruff-check':
            issues=json.loads(c['stdout']);failures.extend({"path":c['path'],"code":d['code'],"line":d['location']['row'],"message":d['message']} for d in issues)
        else:failures.append(c)
print(json.dumps({"verdict":report["verdict"],"sources":len(paths),"checks":len(checks),"failures":failures},indent=2))
