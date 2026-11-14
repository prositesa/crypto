
from pathlib import Path
import ast,json,subprocess,hashlib
R=Path(r'C:\Users\NSDAA\CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'
D=Path('\\\\?\\'+str(R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/genuine-quote-statistics-producer-r14-v1'))
plan=json.loads((D/'PLAN_BEFORE_SOURCE.json').read_text(encoding='utf-8'))
child={x['logical'] for x in json.loads((D/'ADAPTER_SOURCE_FREEZE_R1.json').read_text(encoding='utf-8'))['files']}
rows=[];fail=False
for rel in plan['source_files']:
 if rel in child:continue
 p=D/'candidate'/rel;b=p.read_bytes()
 snap=D/'before-static5'/rel;snap.parent.mkdir(parents=True,exist_ok=True);snap.write_bytes(b)
 cmd=[str(R/'.venv/Scripts/python.exe'),'-I','-B','-m','ruff','format','--config',str(W/'pyproject.toml'),'--stdin-filename',rel,'-']
 f=subprocess.run(cmd,input=b,capture_output=True,cwd=W);assert f.returncode==0,(rel,f.stderr)
 ast.parse(f.stdout.decode('utf-8'));p.write_bytes(f.stdout)
 cmd=[str(R/'.venv/Scripts/python.exe'),'-I','-B','-m','ruff','check','--config',str(W/'pyproject.toml'),'--output-format','json','--stdin-filename',rel,'-']
 c=subprocess.run(cmd,input=f.stdout,capture_output=True,cwd=W)
 (D/('STATIC5_FINAL_PRETYPE_'+Path(rel).stem+'.json')).write_bytes(c.stdout)
 errors=json.loads(c.stdout.decode('utf-8'))
 rows.append({'logical':rel,'before':hashlib.sha256(b).hexdigest(),'sha256':hashlib.sha256(f.stdout).hexdigest(),'ruff_exit':c.returncode,'errors':[(x['code'],x['location'],x['message']) for x in errors]})
 if c.returncode:fail=True
(D/'STATIC5_FINAL_PRETYPE.json').write_bytes((json.dumps({'files':rows,'runtime':'UNRUN'},indent=2)+'\n').encode('utf-8'))
for row in rows:print(row['logical'],json.dumps(row['errors']))
raise SystemExit(1 if fail else 0)
