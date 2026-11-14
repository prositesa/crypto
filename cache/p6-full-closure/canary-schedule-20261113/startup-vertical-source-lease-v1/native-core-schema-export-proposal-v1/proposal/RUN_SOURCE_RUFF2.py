from pathlib import Path
from datetime import datetime,timezone
import subprocess,json,hashlib,ast
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal');W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1');R=Path('C:/Users/NSDAA/CRYPTO');O=P/'static-source-r2';O.mkdir(exist_ok=False)
paths=['src/trader/store/runtime.py','src/trader/sys/service/admin_reads.py','src/trader/sys/service/admin_composition.py'];rows=[]
for path in paths:
    target=P/'target'/path;raw=target.read_bytes();old=O/'before'/path;old.parent.mkdir(parents=True,exist_ok=True);old.write_bytes(raw)
    prefix=[str(R/'.venv/Scripts/ruff.exe')];config=['--config',str(W/'pyproject.toml'),'--stdin-filename',str(W/path),'-']
    fix=subprocess.run(prefix+['check','--select','I','--fix',*config],cwd=W,input=raw,capture_output=True)
    (O/(Path(path).name+'.import-fix.log')).write_bytes(fix.stderr);assert fix.returncode==0,fix.stderr.decode()
    fmt=subprocess.run(prefix+['format',*config],cwd=W,input=fix.stdout,capture_output=True);assert fmt.returncode==0,fmt.stderr.decode()
    ast.parse(fmt.stdout.decode('utf-8'));target.write_bytes(fmt.stdout)
    run=subprocess.run(prefix+['check',*config],cwd=W,input=fmt.stdout,capture_output=True)
    log=O/(Path(path).name+'.ruff.log');log.write_bytes(run.stdout+run.stderr)
    rows.append({'path':path,'format_exit':fmt.returncode,'ruff_exit':run.returncode,'sha256':hashlib.sha256(fmt.stdout).hexdigest(),'log':str(log)})
result={'at':datetime.now(timezone.utc).isoformat(),'status':'CONFIGURED_SOURCE3_RUFF_FORMAT_STATIC_ONLY','rows':rows,'no_imports_pytest_runtime':True}
(O/'RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2));print('\n'.join((O/(Path(p).name+'.ruff.log')).read_text(encoding='utf-8') for p in paths));raise SystemExit(any(r['ruff_exit'] for r in rows))
