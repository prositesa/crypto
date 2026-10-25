from pathlib import Path
import hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base=root/'.cache/continuation-20261024/linux-runtime-reconciliation'
out=base/'focused-l6-integration-source-checkpoint-v2'
assert not (out/'actual-worktree-mypy.json').exists()
pins={}
for folder in ['core16-source-checkpoint','process-guard-checkpoint','cli15-v4-and-opaque-source-checkpoint','metadata8-and-cli-alias-checkpoint','focused-l6-integration-source-checkpoint-v2']:
    pins.update(json.loads((base/folder/'receipt.json').read_text())['files'])
pins={n:d for n,d in pins.items() if n.endswith('.py')}
assert len(pins)==47,len(pins)
assert all(hashlib.sha256((tree/n).read_bytes()).hexdigest()==d for n,d in pins.items())
done=subprocess.run([str(root/'.venv/Scripts/python.exe'),'-I','-m','mypy','--platform','linux','--cache-dir',str(out/'mypy-cache'),*pins],cwd=tree,capture_output=True,text=True,encoding='utf-8')
log=out/'actual-worktree-mypy.log'
log.write_text(done.stdout+done.stderr,encoding='utf-8',newline='\n')
assert all(hashlib.sha256((tree/n).read_bytes()).hexdigest()==d for n,d in pins.items())
result={'source':'74b613d9da0bf599b8462924914008a602a1db39','targets':list(pins),'exit':done.returncode,'source47_unchanged':True,'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest()}
(out/'actual-worktree-mypy.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(result),flush=True)
print(log.read_text(),flush=True)
raise SystemExit(done.returncode)