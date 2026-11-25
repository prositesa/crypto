"""Actual-path development static on one CACHE shadow, never a product import."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

O=Path(__file__).resolve().parent
C=Path('C:/Users/NSDAA/CRYPTO')
P=C/'.claude/worktrees/p6-phase-join-01a20b61'
HEAD='12d6da1f6a40f5e0253dfb8dfb8ce9b19b30ea77'
PATH='src/trader/sys/service/paper_runtime.py'
candidate=O/'candidate'/PATH
sha=lambda raw:hashlib.sha256(raw).hexdigest()
def context():
    delta=subprocess.check_output(['git','diff','--name-only',HEAD,'--',PATH,'src/trader/sys/service/retained_job.py','pyproject.toml'],cwd=P).decode().splitlines()
    assert not delta,delta
    return subprocess.check_output(['git','rev-parse','HEAD'],cwd=P).decode().strip()
before=context()
source=candidate.read_bytes();ast.parse(source,filename=PATH)
checks=[]
for kind,args in [('ruff',['check']),('format',['format','--check'])]:
    command=[str(C/'.venv/Scripts/ruff.exe'),*args,'--stdin-filename',str(P/PATH),'-']
    result=subprocess.run(command,cwd=P,input=source,capture_output=True)
    log=O/(kind+'.txt');log.write_bytes(result.stdout+result.stderr)
    checks.append({'tool':kind,'command':command,'exit':result.returncode,'log_sha256':sha(log.read_bytes()),'log':str(log)})
command=[str(C/'.venv/Scripts/mypy.exe'),'--cache-dir',str(O/'mypy-cache'),'--shadow-file',str(P/PATH),str(candidate),str(P/PATH)]
result=subprocess.run(command,cwd=P,capture_output=True)
log=O/'mypy.txt';log.write_bytes(result.stdout+result.stderr)
checks.append({'tool':'normal-strict-mypy1','command':command,'exit':result.returncode,'log_sha256':sha(log.read_bytes()),'log':str(log)})
after=context()
proof={'status':'CACHE_DEVELOPMENT_STATIC_GREEN' if all(c['exit']==0 for c in checks) else 'CACHE_STATIC_OPEN','AST1':'GREEN','target_path':PATH,'candidate_sha256':sha(source),'context':str(P),'head_before':before,'head_after':after,'normal_config':str(P/'pyproject.toml'),'normal_config_sha256':sha((P/'pyproject.toml').read_bytes()),'Runtime_RetainedJob_config_context_equal_pinned12d6_before_after':True,'checks':checks,'runtime_tests_Docker_native_SSH':False}
(O/'STATIC.json').write_bytes((json.dumps(proof,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'status':proof['status'],'checks':[(c['tool'],c['exit']) for c in checks],'runtime':'UNRUN'}))
