from pathlib import Path
import hashlib
import json
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
out = root/'.cache/continuation-20261024/linux-runtime-reconciliation/core16-source-checkpoint'
receipt = json.loads((out/'receipt.json').read_text())
paths = [n for n in receipt['files'] if n.endswith('.py')]
assert len(paths)==15
before = {p:hashlib.sha256((tree/p).read_bytes()).hexdigest() for p in paths}
assert all(before[p]==receipt['files'][p] for p in paths)
command = [str(root/'.venv/Scripts/python.exe'),'-I','-m','mypy','--platform','linux','--cache-dir',str(out/'mypy-cache'),*paths]
done = subprocess.run(command,cwd=tree,capture_output=True,text=True,encoding='utf-8')
log = out/'actual-worktree-mypy.log'
assert not log.exists()
log.write_text(done.stdout+done.stderr,encoding='utf-8',newline='\n')
assert all(hashlib.sha256((tree/p).read_bytes()).hexdigest()==digest for p,digest in before.items())
result = {'head':receipt['updates'][0]['head'],'targets':paths,'exit':done.returncode,'source15_unchanged':True,'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest()}
(out/'actual-worktree-mypy.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(result),flush=True)
print(log.read_text(),flush=True)
raise SystemExit(done.returncode)
