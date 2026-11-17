from pathlib import Path
from datetime import datetime,timezone
import subprocess,json,hashlib,ast
R=Path('C:/Users/NSDAA/CRYPTO');P=R/'.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal';T=P/'typed_inputs';O=P/'static-repaired3-final';O.mkdir(exist_ok=False)
paths=['src/trader/store/runtime.py','tests/unit/service/test_admin_composition.py','tests/architecture/test_tripwires.py'];rows=[]
assert hashlib.sha256((T/'pyproject.toml').read_bytes()).hexdigest()=='ce02eb06e15eae0fc13ccdeddf2e5b074dcd758a3b50f54a63b60c698d5673fe'
for name in paths:
    p=P/'target'/name;raw=p.read_bytes();before=O/'before'/name;before.parent.mkdir(parents=True,exist_ok=True);before.write_bytes(raw)
    args=['--config',str(T/'pyproject.toml'),'--stdin-filename',str(T/name),'-'];prefix=[str(R/'.venv/Scripts/ruff.exe')]
    fmt=subprocess.run(prefix+['format',*args],cwd=T,input=raw,capture_output=True);assert fmt.returncode==0,fmt.stderr.decode()
    source=fmt.stdout.decode('utf-8');compile(ast.parse(source),name,'exec',dont_inherit=True);p.write_bytes(fmt.stdout)
    check=subprocess.run(prefix+['check',*args],cwd=T,input=fmt.stdout,capture_output=True)
    log=O/(name.replace('/','_')+'.log');log.write_bytes(check.stdout+check.stderr)
    rows.append({'path':name,'format_exit':fmt.returncode,'ruff_exit':check.returncode,'ASTcompile':'PASS','sha256':hashlib.sha256(fmt.stdout).hexdigest(),'log_sha256':hashlib.sha256(log.read_bytes()).hexdigest()})
out={'at':datetime.now(timezone.utc).isoformat(),'status':'BOUNDED_REPAIRED3_STATIC_ONLY','rows':rows,'reuse':'Unchanged changed-r1 passed3 and composition source/wire2 prior configured passes retained by exactsha. No product imports/pytest/runtime.'}
(O/'RESULT.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,indent=2));print('\n'.join((O/(n.replace('/','_')+'.log')).read_text(encoding='utf-8') for n in paths));raise SystemExit(any(r['ruff_exit'] for r in rows))
