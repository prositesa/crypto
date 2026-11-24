import hashlib,json,subprocess
from pathlib import Path
source=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-fixture-production-20261124');canonical=Path('C:/Users/NSDAA/CRYPTO');out=canonical/'.cache/integration/p5-fixture-production-20261124'
files=['tests/unit/service/test_native_paper_order_records.py','tests/unit/service/test_native_paper_system_journal.py'];rows=[];raw=[]
for file in files:
    data=(source/file).read_bytes()
    for action in [['format','--check'],['check','--output-format','concise']]:
        command=[str(canonical/'.venv/Scripts/ruff.exe'),*action,'--no-cache','--stdin-filename',file,'-'];done=subprocess.run(command,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=source)
        rows.append({'command':command,'exit':done.returncode,'path':file,'sha256':hashlib.sha256(data).hexdigest()});raw.append(done.stdout.decode('utf-8',errors='replace')+done.stderr.decode('utf-8',errors='replace'))
command=[str(canonical/'.venv/Scripts/python.exe'),'-I','-m','mypy','--strict','--cache-dir',str(canonical/'.cache/integration/pregate-cache/p5-fixture-production-final'),*files]
done=subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=source);rows.append({'command':command,'exit':done.returncode})
(out/'final-static.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8');(out/'final-ruff.txt').write_text('\n'.join(raw),encoding='utf-8');(out/'final-mypy.txt').write_bytes(done.stdout+done.stderr)
print(json.dumps({'ruff_exits':[r['exit'] for r in rows[:-1]],'mypy_exit':done.returncode}));print('\n'.join(raw));print(done.stdout.decode('utf-8',errors='replace'))
