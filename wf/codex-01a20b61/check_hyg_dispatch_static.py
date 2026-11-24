from __future__ import annotations
import ast
import difflib
import hashlib
import json
from pathlib import Path
import subprocess

REPO=Path('C:/Users/NSDAA/CRYPTO')
OUT=REPO/'.cache/integration/p6-hyg-owner-repair-01a20b61/dispatch'
meta=json.loads((OUT/'PREPARATION.json').read_bytes())
CONTEXTS={'root':REPO/'.claude/worktrees/p6-phase-join-01a20b61','p5':Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO/.cache/p5-workers/system-source-reuse')}
SHA=lambda raw:hashlib.sha256(raw).hexdigest()
records={}
for label,variant in meta['variants'].items():
    root=CONTEXTS[label];source=OUT/label/'source';logs=OUT/label/'static';logs.mkdir(exist_ok=True)
    checks=[]
    for path in variant['files']:
        candidate=source/path
        fmt=subprocess.run(['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe','format','--stdin-filename',path,'-'],cwd=root,input=candidate.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
        ast.parse(fmt.stdout,filename=path);candidate.write_bytes(fmt.stdout)
        for tool,args in [('ruff',['check']),('format',['format','--check'])]:
            command=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/ruff.exe',*args,'--stdin-filename',path,'-']
            result=subprocess.run(command,cwd=root,input=candidate.read_bytes(),stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            log=tool+'-'+path.replace('/','__')+'.txt';(logs/log).write_bytes(result.stdout)
            checks.append({'path':path,'tool':tool,'exit':result.returncode,'log':log,'sha256':SHA(result.stdout)})
        variant['files'][path]['after_sha256']=SHA(candidate.read_bytes())
    command=['C:/Users/NSDAA/CRYPTO/.venv/Scripts/mypy.exe','--cache-dir',str(logs/'mypy-cache')]
    for path in variant['files']:
        command.extend(['--shadow-file',str(root/path),str(source/path)])
    command.extend(str(root/path) for path in variant['files'])
    result=subprocess.run(command,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (logs/'mypy.txt').write_bytes(result.stdout)
    head=subprocess.run(['git','rev-parse','HEAD'],cwd=root,check=True,stdout=subprocess.PIPE).stdout.decode().strip()
    records[label]={'actual_static_context_head':head,'base_source':variant['head'],'context_worktree':str(root),'checks':checks,'mypy':{'exit':result.returncode,'command':command,'log':'mypy.txt','sha256':SHA(result.stdout)},'runtime':'UNRUN'}
    patch=[]
    for path in variant['files']:
        old=(OUT/label/'before'/path).read_text(encoding='utf-8');new=(source/path).read_text(encoding='utf-8')
        patch.append(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/'+path,tofile='b/'+path)))
    patch_path=Path(variant['patch']);patch_path.write_bytes(''.join(patch).encode());variant['patch_sha256']=SHA(patch_path.read_bytes())
(OUT/'STATIC-v1.json').write_bytes((json.dumps(records,indent=2,sort_keys=True)+'\n').encode())
(OUT/'PREPARATION.json').write_bytes((json.dumps(meta,indent=2,sort_keys=True)+'\n').encode())
print(json.dumps({label:{'Ruff':sum(row['tool']=='ruff' and row['exit']==0 for row in record['checks']),'format':sum(row['tool']=='format' and row['exit']==0 for row in record['checks']),'mypy_exit':record['mypy']['exit']} for label,record in records.items()}))
