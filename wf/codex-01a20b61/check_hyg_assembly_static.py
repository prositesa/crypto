from __future__ import annotations
import ast
import hashlib
import json
from pathlib import Path
import subprocess

REPO=Path('C:/Users/NSDAA/CRYPTO');AREA=REPO/'.cache/integration/p6-hyg-owner-repair-01a20b61';OUT=AREA/'assembly-v1'
meta=json.loads((OUT/'PREPARATION.json').read_bytes())
contexts={'root':REPO/'.claude/worktrees/p6-phase-join-01a20b61','p5':Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-workers/system-source-reuse')}
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
records={}
for label,info in meta['variants'].items():
    context=contexts[label];tree=OUT/label/'tree';paths=list(info['exact8_paths']);checks=[]
    for path in paths:
        raw=(tree/path).read_bytes();ast.parse(raw,filename=path)
        for tool,args in [('ruff',['check']),('format',['format','--check'])]:
            command=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe',*args,'--stdin-filename',path,'-']
            result=subprocess.run(command,cwd=context,input=raw,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            log=tool+'-'+path.replace('/','__')+'.txt';(OUT/label/log).write_bytes(result.stdout)
            checks.append({'path':path,'tool':tool,'exit':result.returncode,'log':log,'sha256':SHA(result.stdout)})
    command=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe','--cache-dir',str(OUT/label/'mypy-cache')]
    for path in paths:command.extend(['--shadow-file',str(context/path),str(tree/path)])
    command.extend(str(context/path) for path in paths)
    result=subprocess.run(command,cwd=context,stdout=subprocess.PIPE,stderr=subprocess.STDOUT);(OUT/label/'mypy.txt').write_bytes(result.stdout)
    records[label]={'context':str(context),'pinned_source':info['base_head'],'actual_context_HEAD':subprocess.run(['git','rev-parse','HEAD'],cwd=context,stdout=subprocess.PIPE,check=True).stdout.decode().strip(),'AST_count':len(paths),'checks':checks,'mypy':{'exit':result.returncode,'log':'mypy.txt','command':command,'sha256':SHA(result.stdout)},'runtime':'UNRUN'}
(OUT/'STATIC-v1.json').write_bytes((json.dumps(records,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({label:{'AST':record['AST_count'],'Ruff':sum(r['tool']=='ruff' and r['exit']==0 for r in record['checks']),'format':sum(r['tool']=='format' and r['exit']==0 for r in record['checks']),'mypy_exit':record['mypy']['exit']} for label,record in records.items()}))
