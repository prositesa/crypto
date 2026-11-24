from __future__ import annotations
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess

REPO=Path('C:/Users/NSDAA/CRYPTO')
ROOT=REPO/'.claude/worktrees/p6-phase-join-01a20b61'
OUT=REPO/'.cache/integration/p6-risk-config-cycle-context-01a20b61/candidate-v1'
TREE=OUT/'tree'
manifest=json.loads((OUT/'MANIFEST.json').read_bytes());paths=manifest['present_candidate_files']
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
records=[]
for rel in paths:
    raw=(TREE/rel).read_bytes();ast.parse(raw,filename=rel)
    for name,args in [('ruff',['check']),('format',['format','--check'])]:
        command=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe',*args,'--stdin-filename',rel,'-']
        result=subprocess.run(command,cwd=ROOT,input=raw,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        log=name+'-'+rel.replace('/','__')+'.txt';(OUT/log).write_bytes(result.stdout)
        records.append({'path':rel,'tool':name,'exit':result.returncode,'log':log,'sha256':SHA(result.stdout)})
command=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe','--cache-dir',str(OUT/'mypy-cache-v1')]
targets=[]
for rel in paths:
    original=ROOT/rel
    if original.is_file():
        command.extend(['--shadow-file',str(original),str(TREE/rel)])
        targets.append(str(original))
    else:targets.append(str(TREE/rel))
command.extend(targets)
env=os.environ.copy();env['MYPYPATH']=str(TREE/'src')+os.pathsep+str(ROOT/'src')
result=subprocess.run(command,cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
(OUT/'strict-mypy-v1.txt').write_bytes(result.stdout)
record={'kind':'CACHE_STATIC_ONLY_NO_PRODUCT_RUNTIME_IMPORTS_TESTS','root_context_head':manifest['root_base_head'],'candidate_paths':paths,'ruff_format':records,'mypy':{'command':command,'MYPYPATH':env['MYPYPATH'],'exit':result.returncode,'log':'strict-mypy-v1.txt','sha256':SHA(result.stdout)},'counts':{'AST':len(paths),'Ruff':sum(r['tool']=='ruff' and r['exit']==0 for r in records),'format':sum(r['tool']=='format' and r['exit']==0 for r in records)},'runtime':'UNRUN'}
(OUT/'STATIC-v1.json').write_bytes((json.dumps(record,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({'counts':record['counts'],'mypy_exit':result.returncode,'mypy_bytes':len(result.stdout)}))
