"""File-backed static-only runner; never imports project product modules."""
from pathlib import Path
import argparse, ast, hashlib, json, subprocess, datetime
R=Path(r"C:/Users/NSDAA/CRYPTO")
W=R/".claude/worktrees/p6-version-durable-status"
E=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/version-runtime-next-v1/author-v1"
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=argparse.ArgumentParser();p.add_argument("name");p.add_argument("paths",nargs="+");args=p.parse_args()
out=E/args.name;out.mkdir(parents=True,exist_ok=False)
before={n:digest(W/n) for n in args.paths}
for n in args.paths:
    raw=(W/n).read_bytes();src=raw.decode("utf-8");ast.parse(src);compile(src,n,"exec")
checks={}
for key,cmd in {
 "ruff":[str(R/".venv/Scripts/ruff.exe"),"check","--no-cache",*args.paths],
 "format":[str(R/".venv/Scripts/ruff.exe"),"format","--check",*args.paths],
 "mypy":[str(R/".venv/Scripts/mypy.exe"),"--strict","--cache-dir",str(out/"mypy-cache"),*args.paths],
}.items():
    result=subprocess.run(cmd,cwd=W,capture_output=True)
    for suffix,data in [("stdout",result.stdout),("stderr",result.stderr)]:
        (out/(key+"."+suffix+".log")).write_bytes(data)
    checks[key]={"argv":cmd,"exit":result.returncode,"stdout_sha256":hashlib.sha256(result.stdout).hexdigest(),"stderr_sha256":hashlib.sha256(result.stderr).hexdigest()}
    print(key,result.returncode,flush=True)
after={n:digest(W/n) for n in args.paths}
assert after==before
result={"utc":datetime.datetime.now(datetime.UTC).isoformat(),"before":before,"after":after,"checks":checks,"compile_AST":True,"status":"STATIC_PASS" if all(row["exit"]==0 for row in checks.values()) else "STATIC_REFUSAL","product_imports_tests_native":False}
raw=(json.dumps(result,indent=2)+"\n").encode("utf-8");(out/"RESULT.json").write_bytes(raw)
print("RESULT",str(out/"RESULT.json"),hashlib.sha256(raw).hexdigest(),flush=True)
raise SystemExit(0 if result["status"]=="STATIC_PASS" else 1)
