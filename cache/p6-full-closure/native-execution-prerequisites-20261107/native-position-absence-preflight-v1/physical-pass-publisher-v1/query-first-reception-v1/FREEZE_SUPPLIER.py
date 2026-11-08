import hashlib
import json
import os
import subprocess
from pathlib import Path

WT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
files=['src/trader/store/repos/execution.py','tests/unit/execution/test_ownership_supplier.py']
venv=Path('C:/Users/NSDAA/CRYPTO/.venv/Scripts')
commands=[([str(venv/'ruff.exe'),'check',*files],'SUP_RUFF.log'),
 ([str(venv/'ruff.exe'),'format','--check',*files],'SUP_FORMAT.log'),
 ([str(venv/'python.exe'),'-m','mypy','--strict',*files],'SUP_MYPY.log'),
 ([str(venv/'lint-imports.exe'),'--no-cache'],'SUP_IMPORTS.log')]
env=dict(os.environ,PYTHONPATH=str(WT/'src'))
results=[]
for command,name in commands:
    r=subprocess.run(command,cwd=WT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (Q/name).write_bytes(r.stdout)
    results.append({'command':command,'exit_code':r.returncode,'log':name,'sha256':hashlib.sha256(r.stdout).hexdigest()})
    print(name,r.returncode,r.stdout.decode('utf-8',errors='replace')[-180:])
    (Q/'SUP_CHECKS.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf-8')
    if r.returncode: raise SystemExit(r.returncode)
