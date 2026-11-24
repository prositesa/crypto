"""Development static on exact CACHE shadows only; no product import/runtime/gate."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

area=Path(__file__).resolve().parent
repo=Path('C:/Users/NSDAA/CRYPTO')
ctx=repo/'.claude/worktrees/p6-phase-join-01a20b61'
head='10c663588a10c8424535e22e306e227dd985e49e'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
meta=json.loads((area/'PREPARATION.json').read_text())
paths=meta['paths']
python=[path for path in paths if path.endswith('.py')]
assert len(python)==10 and len(paths)==11
def source_context():
    changes=subprocess.check_output(['git','diff','--name-only',head,'--','src','tests','scripts','pyproject.toml'],cwd=ctx).decode().splitlines()
    assert not changes, ('static context source drift from pinned10c',changes)
    return subprocess.check_output(['git','rev-parse','HEAD'],cwd=ctx).decode().strip()
context_before=source_context()
checks=[]
ruff=str(repo/'.venv/Scripts/ruff.exe')
for path in python:
    raw=(area/'tree'/path).read_bytes()
    ast.parse(raw,filename=path)
    for kind,args in [('ruff',['check']),('format',['format','--check'])]:
        command=[ruff,*args,'--stdin-filename',str(ctx/path),'-']
        result=subprocess.run(command,cwd=ctx,input=raw,capture_output=True)
        name=kind+'-'+path.replace('/','__')+'.txt'
        (area/name).write_bytes(result.stdout+result.stderr)
        checks.append({'tool':kind,'path':path,'source_sha256':sha(raw),'exit':result.returncode,'log':name,'log_sha256':sha((area/name).read_bytes())})
command=[str(repo/'.venv/Scripts/mypy.exe'),'--cache-dir',str(area/'mypy-cache')]
for path in python:
    command+=['--shadow-file',str(ctx/path),str(area/'tree'/path)]
command+=[str(ctx/path) for path in python]
result=subprocess.run(command,cwd=ctx,capture_output=True)
(area/'mypy.txt').write_bytes(result.stdout+result.stderr)
checks.append({'tool':'normal-strict-Mypy10','exit':result.returncode,'log':'mypy.txt','log_sha256':sha((area/'mypy.txt').read_bytes()),'command':command})
context_after=source_context()
result={'status':'CACHE_STATIC_GREEN' if all(check['exit']==0 for check in checks) else 'CACHE_STATIC_OPEN','runtime':'UNRUN','AST10':'GREEN','Python_count':10,'Markdown_UTF8_count':1,'normal_strict_config':str(ctx/'pyproject.toml'),'normal_strict_config_sha256':sha((ctx/'pyproject.toml').read_bytes()),'context':str(ctx),'context_head_before':context_before,'context_head_after':context_after,'all_actual_context_source_tests_scripts_config_equal_pinned_10c_before_after':True,'checks':checks}
(area/'STATIC.json').write_bytes((json.dumps(result,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'status':result['status'],'AST':10,'Ruff':sum(c['exit']==0 for c in checks if c['tool']=='ruff'),'format':sum(c['exit']==0 for c in checks if c['tool']=='format'),'Mypy_exit':checks[-1]['exit'],'runtime':'UNRUN'}))
