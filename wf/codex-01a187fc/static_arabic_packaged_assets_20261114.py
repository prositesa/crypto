from __future__ import annotations
import ast,hashlib,json,subprocess,sys
from pathlib import Path
r=Path("C:/Users/NSDAA/CRYPTO")
w=r/".claude/worktrees/p6-portal-arabic-assets"
e=r/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1/packaged-assets-author-v1"
destination=e/sys.argv[1]
destination.mkdir()
targets=sys.argv[2:]
def digest(raw:bytes)->str:return hashlib.sha256(raw).hexdigest()
before={path:digest((w/path).read_bytes()) for path in targets}
for path in targets:
    raw=(w/path).read_bytes()
    compile(raw.decode("utf-8"),path,"exec")
    ast.parse(raw.decode("utf-8"))
ruff=r/".venv/Scripts/ruff.exe"
mypy=r/".venv/Scripts/mypy.exe"
commands={
"ruff":[str(ruff),"check","--no-cache",*targets],
"format":[str(ruff),"format","--check",*targets],
"mypy":[str(mypy),"--strict","--cache-dir","\\\\?\\"+str(destination/"mypy-cache"),*targets],
}
results={}
for name,argv in commands.items():
    p=subprocess.run(argv,cwd=w,capture_output=True,timeout=120)
    (destination/(name+".stdout.bin")).write_bytes(p.stdout)
    (destination/(name+".stderr.bin")).write_bytes(p.stderr)
    results[name]={"argv":argv,"exit":p.returncode,"stdout_sha256":digest(p.stdout),"stderr_sha256":digest(p.stderr)}
after={path:digest((w/path).read_bytes()) for path in targets}
assert before==after
result={"before":before,"after":after,"checks":results,"status":"STATIC_PASS" if all(v["exit"]==0 for v in results.values()) else "STATIC_REFUSAL","limits":"AST/compile/static tools only; no product/test import or execution/build/native/gate."}
raw=(json.dumps(result,indent=2)+"\n").encode("utf-8")
(destination/"RESULT.json").write_bytes(raw)
print(json.dumps({"result":str(destination/"RESULT.json"),"sha256":digest(raw),"exits":{k:v["exit"] for k,v in results.items()}},indent=2))

