import ast, hashlib, json, subprocess, sys
from pathlib import Path
R=Path("C:/Users/NSDAA/.codex/worktrees/p5-e2-cold-fixtures/CRYPTO")
Q=Path(__file__).parent.parent
OUT=Path(__file__).parent
paths=[p for p in json.loads((Q/"claim.json").read_text(encoding="utf-8"))["owned_exact_paths"] if p.endswith(".py")]
base=["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe","-I","-B","-X","utf8","-m","ruff"]
paths.append("src/trader_domain/rate_budget.py")
report={"attempt":sys.argv[1],"files":{},"native":0,"dependency_claim_sha256":hashlib.sha256((OUT/"dependency-claim.json").read_bytes()).hexdigest()}
for name in paths:
    p=R/name; src=p.read_text(encoding="utf-8"); ast.parse(src,filename=name)
    a=subprocess.run([*base,"check","--no-cache","--fix","--stdin-filename",name,"-"],cwd=R,input=src,capture_output=True,text=True,encoding="utf-8")
    if a.returncode not in (0,1): raise RuntimeError(a.stderr)
    b=subprocess.run([*base,"format","--no-cache","--stdin-filename",name,"-"],cwd=R,input=a.stdout,capture_output=True,text=True,encoding="utf-8")
    if b.returncode: raise RuntimeError(b.stderr)
    p.write_text(b.stdout,encoding="utf-8",newline="\n")
    report["files"][name]={"fix_exit":a.returncode,"fix_stderr":a.stderr,"format_exit":b.returncode,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
a=subprocess.run([*base,"check","--no-cache","--output-format","json",*paths],cwd=R,capture_output=True,text=True,encoding="utf-8")
report["ruff"]={"exit":a.returncode,"diagnostics":json.loads(a.stdout),"stderr":a.stderr}
print("RUFF",a.returncode,flush=True)
for d in report["ruff"]["diagnostics"]: print(Path(d["filename"]).name,d["location"]["row"],d["code"],d["message"],flush=True)
a=subprocess.run(["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe","-I","-B","-X","utf8","-m","mypy","--no-incremental","--cache-dir=nul",*paths],cwd=R,capture_output=True,text=True,encoding="utf-8")
report["mypy"]={"exit":a.returncode,"stdout":a.stdout,"stderr":a.stderr}
print("MYPY",a.returncode,flush=True);print(a.stdout,flush=True); print(a.stderr,flush=True)
(OUT/("static-"+sys.argv[1]+".json")).write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
sys.exit(0 if report["ruff"]["exit"]==a.returncode==0 else 1)
