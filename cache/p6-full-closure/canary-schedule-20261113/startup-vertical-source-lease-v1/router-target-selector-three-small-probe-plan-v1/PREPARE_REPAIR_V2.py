from pathlib import Path
import ast,hashlib,json,re,subprocess
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/router-target-selector-three-small-probe-plan-v1');V=P/'repair-v2';V.mkdir(exist_ok=False)
for old,new in [('batch_driver.py','batch_driver.py'),('REMOTE_METRICS.py','REMOTE_METRICS.py')]:
 raw=(P/old).read_bytes();(V/new).write_bytes(raw)
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/c85-targets-standalone')
run=subprocess.run(['git','-C',str(W),'ls-tree','-r','-z','HEAD'],capture_output=True,check=True)
rows=run.stdout.split(b'\0');bad=[]
for row in rows:
 if not row:continue
 name=row.split(b'\t',1)[1].decode('utf-8')
 if any(not re.fullmatch(r'[A-Za-z0-9_.-]+',p) for p in name.split('/')):bad.append(name)
out={'old_driver_sha256':hashlib.sha256((P/'batch_driver.py').read_bytes()).hexdigest(),'old_metrics_sha256':hashlib.sha256((P/'REMOTE_METRICS.py').read_bytes()).hexdigest(),'metadata_rows':len(rows)-1,'non_ascii_closed_components':bad}
(V/'BEFORE.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(json.dumps(out,indent=2))
