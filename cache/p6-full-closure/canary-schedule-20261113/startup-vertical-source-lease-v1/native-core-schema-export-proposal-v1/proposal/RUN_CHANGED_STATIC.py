from pathlib import Path
from datetime import datetime,timezone
import subprocess,json,hashlib,ast
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal');W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_716d3a0b-6d1-1');R=Path('C:/Users/NSDAA/CRYPTO');O=P/'static-changed-r1';O.mkdir(exist_ok=False)
paths=['src/trader/store/runtime.py','src/trader/sys/service/admin_reads.py','tests/unit/service/test_admin_reads.py','tests/unit/service/test_admin_composition.py','tests/unit/service/test_server_admin.py','tests/architecture/test_tripwires.py'];rows=[]
for name in paths:
    p=P/'target'/name;raw=p.read_bytes();out=O/'before'/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(raw)
    config=['--config',str(W/'pyproject.toml'),'--stdin-filename',str(W/name),'-'];prefix=[str(R/'.venv/Scripts/ruff.exe')]
    fix=subprocess.run(prefix+['check','--select','I','--fix',*config],cwd=W,input=raw,capture_output=True);assert fix.returncode==0,fix.stderr.decode()
    fmt=subprocess.run(prefix+['format',*config],cwd=W,input=fix.stdout,capture_output=True);assert fmt.returncode==0,fmt.stderr.decode()
    text=fmt.stdout.decode('utf-8');tree=ast.parse(text);compile(tree,str(p),'exec',dont_inherit=True);p.write_bytes(fmt.stdout)
    run=subprocess.run(prefix+['check',*config],cwd=W,input=fmt.stdout,capture_output=True);log=O/(name.replace('/','_')+'.log');log.write_bytes(run.stdout+run.stderr)
    rows.append({'path':name,'format_exit':fmt.returncode,'ruff_exit':run.returncode,'ASTcompile':'PASS','sha256':hashlib.sha256(fmt.stdout).hexdigest(),'log':str(log)})
out={'at':datetime.now(timezone.utc).isoformat(),'status':'CACHE_CONFIGURED_CHANGED6_STATIC_ONLY','rows':rows,'unchanged_reuse':'Composition source0e863 SOURCE-Ruff2PASS; wire2 frozen agentAST/Ruff/format PASS exactpins; all other unchanged or separate dependencyoverlayUNQUALIFIED, no wholegate claim','no_product_imports_or_pytest':True}
(O/'RESULT.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,indent=2));print('\n'.join(Path(row['log']).read_text(encoding='utf-8') for row in rows if row['ruff_exit']));raise SystemExit(any(row['ruff_exit'] for row in rows))
