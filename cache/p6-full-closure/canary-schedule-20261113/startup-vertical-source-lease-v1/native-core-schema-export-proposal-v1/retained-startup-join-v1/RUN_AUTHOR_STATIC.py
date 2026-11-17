from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
J=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/retained-startup-join-v1'
A=J/'author-v1';T=A/'typed_inputs';O=A/sys.argv[1];O.mkdir()
names=json.loads((A/'LEASE.json').read_text(encoding='utf-8'))['exact_cache_paths_before_sha256']
rows=[]
for name in names:
    path=A/'target'/name;raw=path.read_bytes();before=O/'before'/name;before.parent.mkdir(parents=True,exist_ok=True);before.write_bytes(raw)
    config=['--config',str(T/'pyproject.toml'),'--stdin-filename',name,'-'];tool=[str(R/'.venv/Scripts/ruff.exe')]
    fmt=subprocess.run(tool+['format',*config],cwd=T,input=raw,capture_output=True);assert fmt.returncode==0
    path.write_bytes(fmt.stdout);(T/name).write_bytes(fmt.stdout)
    tree=ast.parse(fmt.stdout.decode('utf-8'));compile(tree,name,'exec',dont_inherit=True)
    run=subprocess.run(tool+['check',*config],cwd=T,input=fmt.stdout,capture_output=True);log=O/(name.replace('/','_')+'.log');log.write_bytes(run.stdout+run.stderr)
    rows.append({'path':name,'sha256':hashlib.sha256(fmt.stdout).hexdigest(),'AST':'PASS','format':fmt.returncode,'ruff':run.returncode,'log':str(log)})
result={'at':datetime.now(timezone.utc).isoformat(),'rows':rows,'all_pass':all(row['ruff']==0 for row in rows),'source_only':True}
(O/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(json.dumps(result,indent=2))
for row in rows:
    if row['ruff']:print(Path(row['log']).read_text(encoding='utf-8'))
if not result['all_pass']:raise SystemExit(1)
run=subprocess.run([str(R/'.venv/Scripts/python.exe'),'-I','-B','-X','utf8','-m','mypy','--strict','--config-file','pyproject.toml','--cache-dir',str(O/'mypy-cache'),*names],cwd=T,capture_output=True)
log=O/'mypy.log';log.write_bytes(run.stdout+run.stderr)
result['mypy']={'exit':run.returncode,'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest(),'log':str(log)}
(O/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');print(log.read_text(encoding='utf-8'));raise SystemExit(run.returncode)
