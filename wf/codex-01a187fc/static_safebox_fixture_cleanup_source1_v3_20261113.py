from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,subprocess
R=Path("C:/Users/NSDAA/CRYPTO");W=R/".claude/worktrees/p6-current-status-startup"
E=R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/safebox-author-v1/actual-remaining243-diagnosis-v1/repair-v1"
name="tests/safebox/attestd/test_current_status_native_execution.py";p=W/name
raw=p.read_bytes();sha=lambda r:hashlib.sha256(r).hexdigest()
out=E/"static-003";assert not out.exists();out.mkdir();(E/"AFTER_FORMAT_003.py").write_bytes(raw)
dep_packet=json.loads((R/".cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/safebox-author-v1/rpc2-denied-implementation-v1/final-source-v1/FROZEN.json").read_bytes())
dep_names=[n for n in dep_packet["sources"] if n!=name]+["tests/unit/service/test_brain_current_status.py"]
dep_pins={n:sha((W/n).read_bytes()) for n in dep_names}
commands={
 "ruff":[str(R/".venv/Scripts/ruff.exe"),"check","--no-cache",name],
 "format":[str(R/".venv/Scripts/ruff.exe"),"format","--check",name],
 "mypy":[str(R/".venv/Scripts/mypy.exe"),"--strict","--cache-dir",str(E/"mypy"),name]}
def run(item):
 key,args=item;r=subprocess.run(args,cwd=W,capture_output=True)
 (out/(key+".stdout")).write_bytes(r.stdout);(out/(key+".stderr")).write_bytes(r.stderr)
 return key,{"command":args,"exit":r.returncode,"stdout_sha256":sha(r.stdout),"stderr_sha256":sha(r.stderr),"output":r.stdout.decode("utf-8",errors="replace")+r.stderr.decode("utf-8",errors="replace")}
with ThreadPoolExecutor(max_workers=3) as pool:
 results=dict(pool.map(run,commands.items()))
assert p.read_bytes()==raw
assert {n:sha((W/n).read_bytes()) for n in dep_names}==dep_pins
result={"source_sha256":sha(raw),"source_before_after_held":True,"dependency_pins_before_after_held":dep_pins,"checks":results}
(out/"RESULT.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps(result,indent=2))
raise SystemExit(1 if any(r["exit"] for r in results.values()) else 0)
