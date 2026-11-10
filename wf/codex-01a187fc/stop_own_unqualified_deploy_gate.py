"""Stop only the two positively identified containers of Root's premature whole run."""
from pathlib import Path
from datetime import datetime, timezone
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
N=R/'.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/deploy-manifest-v1/link-remedy-v1/lock-fixture-v1/GATE-P6-DEPLOY6E9E'
p=N/'ROOT_PROCESS_QUALIFICATION_AND_STOP.json'
assert not p.exists()
label='GATE-P6-DEPLOY6E9E'
known={'9139b118ac7f59762510caf9c20064b2ad2b6c9abf8eeb90ca54489c41ab90c9',
       'eebb46612dc4923efe77da4478eafb41f91ac9f6d7d5485527cad108dcfbf060'}
argv=['docker','ps','-aq','--no-trunc','--filter','label=trader.linux-gate.label='+label]
ids=set(subprocess.check_output(argv).decode().split())
assert ids <= known,ids
template='{{json .Id}}|{{json .Config.Labels}}|{{json .Mounts}}|{{json .State.Running}}|{{json .State.StartedAt}}'
owned=[]
for cid in sorted(ids):
    raw=subprocess.check_output(['docker','inspect','--format',template,cid]).decode().strip()
    identity,labels,mounts,running,started=map(json.loads,raw.split('|'))
    assert identity==cid and labels['trader.linux-gate']=='1'
    assert labels['trader.linux-gate.label']==label
    assert labels['trader.linux-gate.step'] in {'pytest-A','pytest-B'}
    sources=[m['Source'].replace('\\','/').lower() for m in mounts]
    assert any(s.endswith('/users/nsdaa/crypto/.claude/worktrees/run-p6-deploy6e9e-gate') for s in sources),sources
    owned.append({'id':cid,'labels':labels,'mounts':mounts,'running':running,'started':started})
d={'utc':datetime.now(timezone.utc).isoformat(),'label':label,
   'status':'UNQUALIFIED_PROCESS_NO_GATE_OR_MERGE_ACCEPTANCE',
   'reason':'Whole gate started before current scope-qualified affected receipt; composed diagnostic receipts were not a qualifying current affected leg. Do not promote partial/diagnostic passes into required pre-gate acceptance.',
   'stop_scope':'Only exact Root-owned container IDs with matching original label/step/source mount; no process/router/service/laptop-power operation',
   'identified_owned':owned,'retained':'All partial logs, source receipt, tools and tests remain historical unqualified evidence; original1893 and repaired1 facts preserved'}
p.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
if ids:
    done=subprocess.run(['docker','stop','--time','15',*sorted(ids)],capture_output=True,timeout=45)
    d['stop']={'exit':done.returncode,'stdout':done.stdout.decode(),'stderr':done.stderr.decode()}
else:
    d['stop']={'exit':0,'status':'no owned container remaining at observation'}
d['remaining_owned']=subprocess.check_output(argv).decode().split()
p.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
print(json.dumps({k:d[k] for k in ['status','stop','remaining_owned']}),flush=True)
assert d['stop']['exit']==0 and not d['remaining_owned']
