from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO')
work=Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
packet=root/'.cache/p6-full-closure/sync-incremental-performance-20261104'
out=packet/'root-candidate'
out.mkdir(exist_ok=False)
runtime_temp=out/'runtime-temp'
runtime_temp.mkdir()
entry=packet/'root-baseline/host_pytest_entry.py'
names=['scripts/sync_state.py','tests/unit/scaffold/test_sync_state.py']
pins={name:hashlib.sha256((work/name).read_bytes()).hexdigest() for name in names}
assert pins[names[0]]=='fcc37fa81104e51088fb6c72307ea369fc82d46c855bba8e21929c326e69c341'
command=[sys.executable,'-I','-B',str(entry),'-q','--tb=short','--basetemp',str(out/'pytest-temp'),'-o','addopts=','tests/unit/scaffold/test_sync_state.py']
env=os.environ.copy()
env.update(TMP=str(runtime_temp),TEMP=str(runtime_temp),TMPDIR=str(runtime_temp))
result=subprocess.run(command,cwd=work,env=env,capture_output=True,text=True,encoding='utf-8',check=False)
log=result.stdout+result.stderr
(out/'WINDOWS-CURRENT-MODULE.log').write_text(log,encoding='utf-8')
held=all(hashlib.sha256((work/name).read_bytes()).hexdigest()==pin for name,pin in pins.items())
receipt={'state':'HOST_DEVELOPMENT_PASS_ONLY' if result.returncode==0 and held else 'HOST_RED_OR_UNQUALIFIED','exit':result.returncode,'source_held':held,'files':pins,'command':command,'tail':log[-3500:],'log_sha256':hashlib.sha256(log.encode()).hexdigest(),'linux_gate':False,'phase_acceptance':False}
(out/'WINDOWS-CURRENT-MODULE.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt))
assert result.returncode==0 and held
