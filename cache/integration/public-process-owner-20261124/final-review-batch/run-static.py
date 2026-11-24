import hashlib,json,subprocess
from pathlib import Path
source=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/public-process-owner-20261124');canonical=Path('C:/Users/NSDAA/CRYPTO')
output=canonical/'.cache/integration/public-process-owner-20261124/final-review-batch'
files=['tests/support/owned_subprocess.py','tests/unit/scaffold/test_owned_subprocess.py','tests/unit/scaffold/test_public_market_startup.py','tests/unit/scaffold/test_public_market_reconcile.py','tests/unit/scaffold/test_public_market_reconcile_loop.py']
rows=[];raw=[]
for file in files:
    data=(source/file).read_bytes()
    for action in [['format','--check'],['check','--output-format','concise']]:
        command=[str(canonical/'.venv/Scripts/ruff.exe'),*action,'--no-cache','--stdin-filename',file,'-']
        done=subprocess.run(command,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=source)
        rows.append({'command':command,'exit':done.returncode,'path':file,'sha256':hashlib.sha256(data).hexdigest()})
        raw.append(done.stdout.decode('utf-8',errors='replace')+done.stderr.decode('utf-8',errors='replace'))
command=[str(canonical/'.venv/Scripts/python.exe'),'-I','-m','mypy','--strict','--cache-dir',str(canonical/'.cache/integration/pregate-cache/process-review-final-readonly'),*files]
done=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=source)
rows.append({'command':command,'exit':done.returncode})
(output/'final-static.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
(output/'final-static-ruff.txt').write_text('\n'.join(raw),encoding='utf-8')
(output/'final-static-mypy.txt').write_bytes(done.stdout+done.stderr)
print(json.dumps({'ruff_exits':[x['exit'] for x in rows[:-1]],'mypy_exit':done.returncode}))
print('\n'.join(raw));print(done.stdout.decode('utf-8',errors='replace'));print(done.stderr.decode('utf-8',errors='replace'))
