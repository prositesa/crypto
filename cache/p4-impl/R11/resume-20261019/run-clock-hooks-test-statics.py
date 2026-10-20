"""Owned16 test syntax/history/statics only; no product import or pytest."""
import ast
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[4]
CACHE=Path(__file__).resolve().parent
owned=json.loads((CACHE/"runtime-clock-hooks-test-migration-plan.json").read_bytes())["proposed_exact_tracked_test_ownership"]
assert len(owned)==16
freeze=json.loads((CACHE/"runtime-clock-hooks-source-freeze.json").read_bytes())
phase=sys.argv[1]
stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
prefix=CACHE/f"runtime-clock-hook-tests-{phase}-{stamp}"
def pin(path):
    raw=path.read_bytes()
    return {"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw)}
def pins():return {name:pin(ROOT/name) for name in owned}
before=pins()
assert pin(ROOT/"tests/unit/ctl/test_clock_service.py")["sha256"]=="af664b5b3a4f15abd57198cefac506addda8bf848a99a1cfdb14c9192a687d4a"
history=CACHE/"runtime-clock-hooks-test-history"/f"{phase}-{stamp}"
functions={}
for name in owned:
    raw=(ROOT/name).read_bytes()
    tree=ast.parse(raw,filename=name)
    functions[name]=[n.name for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))]
    target=history/name
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open("xb") as handle:handle.write(raw)
result={"status":"OWNED16_STATIC_ONLY_NO_IMPORTS_OR_TEST_RUNTIME","phase":phase,"before":before,
    "history":str(history.relative_to(ROOT)),"functions":functions,"source_freeze":pin(CACHE/"runtime-clock-hooks-source-freeze.json"),"runs":[]}
python=str(ROOT/".venv/Scripts/python.exe")
if phase=="syntax":commands=[]
elif phase=="repair":commands=[[python,"-I","-m","ruff","check","--fix",*owned],[python,"-I","-m","ruff","format",*owned]]
else:commands=[[python,"-I","-m","ruff","check",*owned],[python,"-I","-m","ruff","format","--check",*owned],
    [python,"-I","-m","mypy","--strict","--no-incremental",*(["--follow-imports=silent"] if phase=="scoped" else []),*owned]]
for i,argv in enumerate(commands):
    try:
        p=subprocess.run(argv,cwd=ROOT,capture_output=True,timeout=240)
        code,out,err,infra=p.returncode,p.stdout,p.stderr,None
    except subprocess.TimeoutExpired as exc:
        code,out,err,infra=None,exc.stdout or b"",exc.stderr or b"","TIMEOUT_240S"
    paths=[]
    for kind,raw in (("stdout",out),("stderr",err)):
        path=Path(f"{prefix}-{i}.{kind}.txt")
        with path.open("xb") as handle:handle.write(raw)
        paths.append(str(path.relative_to(ROOT)))
    result["runs"].append({"argv":argv,"exit":code,"infra":infra,"stdout":out.decode("utf8","replace"),"stderr":err.decode("utf8","replace"),"stdout_path":paths[0],"stderr_path":paths[1]})
result["after"]=pins()
result["stable"]=result["before"]==result["after"]
result["all_pass"]=bool(commands) and all(r["exit"]==0 for r in result["runs"])
path=prefix.with_suffix(".json")
with path.open("xb") as handle:handle.write((json.dumps(result,indent=2)+"\n").encode())
print(json.dumps({"receipt":str(path.relative_to(ROOT)),"history":str(history.relative_to(ROOT)),"before":before,"after":result["after"],"all_pass":result["all_pass"],"runs":[{"exit":r["exit"],"stdout":r["stdout"],"stderr":r["stderr"]} for r in result["runs"]]}))
