import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_9d669769-6a3-9')
CACHE=Path(__file__).parent
FILES=['deploy/router/brain_startup_coordinator.py','tests/unit/deploy/test_brain_version_cold_start.py']
def run(item):
    name,command=item
    result=subprocess.run(command,cwd=ROOT,capture_output=True,check=False)
    output=result.stdout+result.stderr
    (CACHE/(name+'.log')).write_bytes(output)
    return {'name':name,'command':command,'exit_code':result.returncode,'output':output.decode('utf-8',errors='replace'),'log_sha256':hashlib.sha256(output).hexdigest()}
commands=[
 ('ruff',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','check','--cache-dir',str(CACHE/'ruff'),*FILES]),
 ('format',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--check',*FILES]),
 ('mypy',['C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe','-I','-m','mypy','--strict','--follow-imports=silent','--cache-dir',str(CACHE/'mypy'),*FILES]),
]
with ThreadPoolExecutor(max_workers=3) as pool:
    results=list(pool.map(run,commands))
(CACHE/'static.json').write_text(json.dumps({'source_pins':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in FILES},'results':results},indent=2)+'\n',encoding='utf-8',newline='\n')
for result in results:
    print(result['name'],result['exit_code'],result['output'].strip())
raise SystemExit(int(any(r['exit_code'] for r in results)))
