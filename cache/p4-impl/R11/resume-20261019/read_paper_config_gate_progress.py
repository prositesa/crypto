"""Read only this task's already-running gate containers and percentage lines."""
import json,re,subprocess
from datetime import datetime,timezone
from pathlib import Path
label='R11-PAPER-CONFIG-CUSTODY'
def call(args):return subprocess.run(['docker',*args],capture_output=True,check=False,timeout=15)
listed=call(['ps','-q','--filter','label=trader.linux-gate.label='+label]);assert listed.returncode==0,listed.stderr.decode(errors='replace')
ids=listed.stdout.decode().split();rows=[]
for cid in ids:
 r=call(['inspect',cid])
 if r.returncode:continue
 item=json.loads(r.stdout)[0];assert item['Config']['Labels']['trader.linux-gate.label']==label
 log=call(['logs','--tail','120',cid]);lines=(log.stdout+log.stderr).decode('utf8',errors='replace').splitlines()
 progress=[line.strip() for line in lines if re.fullmatch(r'[.FEExXsSpP \[\]0-9%]+',line.strip()) and '%' in line]
 rows.append({'step':item['Config']['Labels']['trader.linux-gate.step'],'id':cid,'image':item['Image'],'running':item['State']['Running'],'progress':progress[-1:]})
result={'at':datetime.now(timezone.utc).isoformat(),'label':label,'containers':rows}
HERE=Path(__file__).resolve().parent
with (HERE/('paper-config-gate-progress-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'.json')).open('x',encoding='utf8') as out:json.dump(result,out,indent=2);out.write('\n')
print(json.dumps(result))
