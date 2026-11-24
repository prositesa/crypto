import hashlib,json,subprocess
from pathlib import Path
source=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/public-process-owner-20261124');canonical=Path('C:/Users/NSDAA/CRYPTO')
output=canonical/'.cache/integration/public-process-owner-20261124/prelaunch-owner';output.mkdir(parents=True,exist_ok=True)
owned=['tests/support/owned_subprocess.py','tests/unit/scaffold/test_owned_subprocess.py','tests/unit/scaffold/test_public_market_startup.py']
files=[*owned,'tests/unit/scaffold/test_public_market_reconcile.py','tests/unit/scaffold/test_public_market_reconcile_loop.py']
ruff=canonical/'.venv/Scripts/ruff.exe';records=[];raw=[]
for file in owned:
    p=source/file
    result=subprocess.run([str(ruff),'format','--no-cache','--stdin-filename',file,'-'],input=p.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=source)
    assert result.returncode==0,result.stderr
    p.write_bytes(result.stdout)
for file in files:
    p=source/file
    for action in [['format','--check'],['check','--output-format','concise']]:
        command=[str(ruff),*action,'--no-cache','--stdin-filename',file,'-']
        result=subprocess.run(command,input=p.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=source)
        records.append({'command':command,'exit':result.returncode,'source':file,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
        raw.append(result.stdout.decode('utf-8',errors='replace')+result.stderr.decode('utf-8',errors='replace'))
command=[str(canonical/'.venv/Scripts/python.exe'),'-I','-m','mypy','--strict','--cache-dir',str(canonical/'.cache/integration/pregate-cache/process-prelaunch-ready-closure'),*files]
result=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=source)
records.append({'command':command,'exit':result.returncode})
(output/'ready-closure-static-ruff.txt').write_text('\n'.join(raw),encoding='utf-8')
(output/'ready-closure-static-mypy.txt').write_bytes(result.stdout+result.stderr)
(output/'ready-closure-static.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'ruff_exits':[x['exit'] for x in records[:-1]],'mypy_exit':result.returncode}))
print(result.stdout.decode('utf-8',errors='replace'));print(result.stderr.decode('utf-8',errors='replace'))
print('\n'.join(x for x in raw if not x.startswith('All checks passed!') and 'left unchanged' not in x))

