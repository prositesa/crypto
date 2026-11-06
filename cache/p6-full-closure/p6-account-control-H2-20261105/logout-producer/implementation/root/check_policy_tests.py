from pathlib import Path
import ast
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');HERE=Path(__file__).resolve().parent;WORK=ROOT/'.claude/worktrees/p6-attestd-runkinds'
PYTHON=ROOT/'.venv/Scripts/python.exe';NAME='tests/unit/deploy/test_account_operation_policy_projection.py'
records=[];path=HERE/'files'/NAME;data=path.read_bytes()
for action in (['check'],['format','--check']):
    r=subprocess.run([str(PYTHON),'-I','-m','ruff',*action,'--stdin-filename',NAME,'-'],cwd=ROOT,input=data,capture_output=True)
    records.append({'action':action,'exit':r.returncode,'output':(r.stdout+r.stderr).decode('utf-8')})
    print(records[-1],flush=True)
command=[str(PYTHON),'-I','-m','mypy','--config-file','pyproject.toml','--cache-dir',str(HERE/'mypy-cache-tests'),
 '--shadow-file','deploy/router/supervisor_image.py',str(HERE/'files/deploy/router/supervisor_image.py'),
 'deploy/router/supervisor_image.py',str(path)]
r=subprocess.run(command,cwd=WORK,capture_output=True,text=True,encoding='utf-8')
records.append({'action':'mypy','exit':r.returncode,'output':r.stdout+r.stderr});print(records[-1],flush=True)
out=HERE/('policy-tests-static-'+(sys.argv[1] if len(sys.argv)>1 else 'first')+'.json');assert not out.exists()
out.write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
ast.parse(data)
raise SystemExit(int(any(x['exit'] for x in records)))
