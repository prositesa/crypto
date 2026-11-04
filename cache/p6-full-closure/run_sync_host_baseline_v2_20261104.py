from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

root=Path('C:/Users/NSDAA/CRYPTO')
work=Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
packet=root/'.cache/p6-full-closure/sync-incremental-performance-20261104'
out=packet/'root-baseline'
runtime_temp=out/'explicit-runtime-temp'
runtime_temp.mkdir(exist_ok=False)
entry=out/'host_pytest_entry.py'
entry.write_text("from pathlib import Path\nimport sys\nsys.path.insert(0,'C:/Users/NSDAA/CRYPTO/.venv/Lib/site-packages')\nsys.path.insert(0,'C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')\nfrom scripts import sync_state\nassert Path(sync_state.__file__).resolve()==Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO/scripts/sync_state.py').resolve()\nimport pytest\nraise SystemExit(pytest.main(sys.argv[1:]))\n",encoding='utf-8')
names=['scripts/sync_state.py','tests/unit/scaffold/test_sync_state.py']
pins={name:hashlib.sha256((work/name).read_bytes()).hexdigest() for name in names}
assert pins[names[0]]=='58d7b0e59f3f14091cb9e254d3c94dfb0aecd9c8d331778b0096569079bacd8e'
selectors=json.loads((packet/'selectors.json').read_text(encoding='utf-8'))['selectors']
command=[sys.executable,'-I','-B',str(entry),'-q','--tb=short','--basetemp',str(out/'pytest-temp-v2'),'-o','addopts=',*selectors]
env=os.environ.copy()
env.update(TMP=str(runtime_temp),TEMP=str(runtime_temp),TMPDIR=str(runtime_temp))
result=subprocess.run(command,cwd=work,env=env,capture_output=True,text=True,encoding='utf-8',check=False)
log=result.stdout+result.stderr
(out/'WINDOWS-CAUSAL-BASELINE-v2.log').write_text(log,encoding='utf-8')
held=all(hashlib.sha256((work/name).read_bytes()).hexdigest()==pin for name,pin in pins.items())
receipt={'state':'HOST_DEVELOPMENT_CAUSAL_BASELINE_ONLY','prior_first_attempt':'Temporary directory unavailable before collection; preserved Windows original log/no test ran','explicit_runtime':'Python314 actual old WT source + existing locked venv packages and task-owned TEMP','exit':result.returncode,'source_held':held,'files':pins,'command':command,'tail':log[-3200:],'linux_gate':False,'phase_acceptance':False}
(out/'WINDOWS-CAUSAL-BASELINE-v2.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt))
assert held
assert result.returncode==1 and '4 failed' in log,'Expected original four causal failures; inspect result before candidate'
