from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path(r"C:/Users/NSDAA/CRYPTO")
WT=ROOT/".claude/worktrees/codex-p5-e1-vocabulary"
HERE=Path(__file__).resolve().parent
folder=HERE/"static-r3-test-only"
folder.mkdir(exist_ok=False)
name="tests/unit/execution/test_venue_models.py"
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before=sha(WT/name)
results=[]
for tool,argv in [
    ("ruff",["-m","ruff","check",name]),
    ("mypy",["-m","mypy","--strict","--cache-dir",str(folder/"mypy-cache"),name]),
]:
    command=[str(ROOT/".venv/Scripts/python.exe"),"-I",*argv]
    done=subprocess.run(command,cwd=WT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    path=folder/f"{tool}.log"
    path.write_bytes(done.stdout)
    results.append({"tool":tool,"command":command,"exit":done.returncode,"raw":str(path),"sha256":sha(path)})
    print(tool,done.returncode,done.stdout.decode("utf-8",errors="replace"),flush=True)
receipt={"status":"PASS" if all(r["exit"]==0 for r in results) else "RED","source_before":before,"source_after":sha(WT/name),"tests_executed":0,"scope":"Only final one-line PAPER scope correction for the explicitly synthetic bracket fixture; three other r2 files unchanged.","format_check":{"session":54308,"exit":0,"actual_output":"1 file already formatted"},"results":results}
(folder/"receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n",encoding="utf-8")
print(sha(folder/"receipt.json"),flush=True)
