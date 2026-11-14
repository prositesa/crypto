from pathlib import Path
import ast,hashlib,json,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,UTC
W=Path("C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-portal-arabic-assets")
E=Path(__file__).parent/sys.argv[1]
E.mkdir(exist_ok=False)
paths=["src/trader_dash/app.py","src/trader_dash/security.py","tests/unit/dash/test_http_static.py","tests/architecture/test_tripwires.py"]
ruff="C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe"
for rel in paths:
    target=E/"preformat"/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes((W/rel).read_bytes())
fmt=subprocess.run([ruff,"format",*paths],cwd=W,capture_output=True)
(E/"format-write.stdout").write_bytes(fmt.stdout);(E/"format-write.stderr").write_bytes(fmt.stderr)
assert fmt.returncode==0
pins={p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths}
for p in paths:
    raw=(W/p).read_bytes();compile(ast.parse(raw.decode("utf-8"),filename=p),p,"exec")
    target=E/"source4"/p;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
commands={"ruff":[ruff,"check",*paths],"format":[ruff,"format","--check",*paths],"mypy":["C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe","-I","-B","-X","utf8","-m","mypy","--strict",*paths]}
def run(item):
    name,cmd=item;result=subprocess.run(cmd,cwd=W,capture_output=True)
    (E/(name+".stdout")).write_bytes(result.stdout);(E/(name+".stderr")).write_bytes(result.stderr)
    return {"tool":name,"exit":result.returncode,"command":cmd,"stdout_sha256":hashlib.sha256(result.stdout).hexdigest(),"stderr_sha256":hashlib.sha256(result.stderr).hexdigest(),"output":result.stdout.decode("utf-8")+result.stderr.decode("utf-8")}
with ThreadPoolExecutor(max_workers=3) as pool:
    results=list(pool.map(run,commands.items()))
assert pins=={p:hashlib.sha256((W/p).read_bytes()).hexdigest() for p in paths}
result={"at":datetime.now(UTC).isoformat(),"status":"SOURCE_ONLY_STATIC_PASS" if all(r["exit"]==0 for r in results) else "SOURCE_ONLY_STATIC_RED","paths":pins,"all4_AST_compile":True,"results":results,"runtime":"ALL103UNRUN; no product/test imports/pytest/Docker/native/build"}
(E/"RESULT.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
print(json.dumps({"sha256":hashlib.sha256((E/"RESULT.json").read_bytes()).hexdigest(),"results":results},indent=2))
sys.exit(0 if all(r["exit"]==0 for r in results) else 1)
