"""Run only the four owned-file static tools; never execute a project test."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import time

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/codex-p5-e1-vocabulary"
PYTHON=ROOT/".venv/Scripts/python.exe"
HERE=Path(__file__).resolve().parent
files=["src/trader_domain/venue_models.py","src/trader_domain/venue_ports.py","tests/unit/execution/test_venue_models.py","tests/unit/execution/test_venue_ports.py"]
if len(sys.argv)>2:
    selected=sys.argv[2:]
    assert selected and set(selected)<=set(files)
    files=selected
folder=HERE/(sys.argv[1] if len(sys.argv)>1 else "static-r1")
folder.mkdir(exist_ok=False)
pin=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
before={p:pin(WT/p) for p in files}
commands=[
    ("format",[str(PYTHON),"-I","-m","ruff","format",*files]),
    ("ruff",[str(PYTHON),"-I","-m","ruff","check",*files]),
    ("mypy",[str(PYTHON),"-I","-m","mypy","--strict","--cache-dir",str(folder/"mypy-cache"),*files]),
]
results=[]
for name,argv in commands:
    started=time.monotonic()
    result=subprocess.run(argv,cwd=WT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    raw=folder/f"{name}.log"
    raw.write_bytes(result.stdout)
    results.append({"tool":name,"argv":argv,"returncode":result.returncode,"seconds":round(time.monotonic()-started,3),"raw":str(raw),"sha256":pin(raw)})
    print(name,result.returncode,result.stdout.decode("utf-8",errors="replace"),flush=True)
receipt={"status":"STATIC_PASS" if all(row["returncode"]==0 for row in results) else "STATIC_RED","before":before,"after":{p:pin(WT/p) for p in files},"results":results,"pytest_runs":0,"native_runs":0}
(folder/"receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n",encoding="utf-8")
print("receipt",pin(folder/"receipt.json"),flush=True)
