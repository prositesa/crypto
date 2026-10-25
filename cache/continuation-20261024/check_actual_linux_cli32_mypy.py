from pathlib import Path
import hashlib,json,subprocess
root=Path('C:/Users/NSDAA/CRYPTO')
tree=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
base=root/'.cache/continuation-20261024'
out=base/'linux-runtime-reconciliation/cli15-v4-and-opaque-source-checkpoint'
assert not (out/'actual-worktree-mypy.json').exists()
core=json.loads((base/'linux-runtime-reconciliation/core16-source-checkpoint/receipt.json').read_text())
cli=json.loads((out/'receipt.json').read_text())
guard=json.loads((base/'linux-runtime-reconciliation/process-guard-checkpoint/receipt.json').read_text())
pins={**core['files'],**guard['files'],**cli['files']}
pins={n:d for n,d in pins.items() if n.endswith('.py')}
assert len(pins)==32,len(pins)
assert all(hashlib.sha256((tree/n).read_bytes()).hexdigest()==d for n,d in pins.items())
command=[str(root/'.venv/Scripts/python.exe'),'-I','-m','mypy','--platform','linux','--cache-dir',str(out/'mypy-cache'),*pins]
done=subprocess.run(command,cwd=tree,capture_output=True,text=True,encoding='utf-8')
log=out/'actual-worktree-mypy.log'
log.write_text(done.stdout+done.stderr,encoding='utf-8',newline='\n')
assert all(hashlib.sha256((tree/n).read_bytes()).hexdigest()==d for n,d in pins.items())
record={'head':cli['updates'][0]['head'],'targets':list(pins),'exit':done.returncode,'source32_unchanged':True,'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest()}
(out/'actual-worktree-mypy.json').write_text(json.dumps(record,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(record),flush=True)
print(log.read_text(),flush=True)
raise SystemExit(done.returncode)