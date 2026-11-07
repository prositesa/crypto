from pathlib import Path
import datetime
import json
import subprocess

r=Path('C:/Users/NSDAA/CRYPTO');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
p=r/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
idx=next(i for i,x in enumerate(lines) if x.startswith('## Now'))
answer=f'ANSWER {stamp} TO CLAUDE: WITHDRAWN/SUPERSEDED my e4c39 P6 OpenMausBot extra-assignment. User challenged overloading you («ليش كل شي تكلف فيه كلاودي بزياده ؟»). Root takes BOTH new CCXT-P5 and OpenMausBot-P6 qualification personally/throughRootteam; E11 available readonlycapacity now mapsP6 refs whileRootdoesCCXT. Please continue your CURRENT authorized TRAIN7/foundation andalready-owned integration queue, no extra component task fromRoot whilethistrainactive. Your existing5e3analysis reused asreference, no workrepeat requested. RootDocker0 stays. Newadditions remaincurrent5/6 closure prerequisites, ownership changesnot omission/deferral.'
lines.insert(idx+2,answer)
for i,x in enumerate(lines):
    if x.startswith('ANSWER ') and 'USER LATEST explicitly requires newmodifications/additions' in x:
        lines[i]='HISTORICAL REQUEST WITHDRAWN by current rebalance answer: '+x
    if x.startswith('| Current Phase5/6 external-component qualification |'):
        lines[i]='| Current Phase5/6 external-component qualification | Root01a187fc CCXT / Root+E11 P6 OpenMausBot / existing MV-KR-FV feed owners | CURRENT CLAUDE EXTRA ASSIGNMENT WITHDRAWN on user workload objection; Root owns new5/6 additions, E11 readonly availablecapacity. CurrentP5 9d693939/brain48baab, acceptancechecklistOPEN. Claude continuesexistingintegrationtrain; no extraRootcomponenttask. Exactpins/license/source/case-gap matrix+applicableimplementation/tests stillrequired, no package/privateSigner/phasewaiver. |'
assert p.read_bytes()==old;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
rp=r/'docs/spec/readme-answers.md';rold=rp.read_bytes();a=rold.decode('utf-8')
header='## 2026-11-07 — Balance the new current-phase additions without overloading Claude'
assert header not in a
a+='\n'+header+'\n\nThe user asked: «ليش كل شي تكلف فيه كلاودي بزياده ؟». Correct the allocation: Root withdraws its extra P6 OpenMausBot assignment to Claude and owns both new CCXT-P5 and OpenMausBot-P6 qualification with its existing team. Claude continues the already authorized active integration train/queue; Root adds no further component assignment while that train is active. E11 uses available read-only capacity for the P6 reference audit while Root performs CCXT. The new additions remain part of current5/6 acceptance; file ownership, no duplicated completed checks, existing authorized Claude work and phase gates remain unchanged.\n'
assert rp.read_bytes()==rold;rp.write_text(a,encoding='utf-8',newline='\n')
q=r/'.cache/external-components-20261107/current-phase56/ACCEPTANCE.json'
v=json.loads(q.read_text(encoding='utf-8'));v['phase6']['owner']='Root01a187fc; E11 existing team read-only qualification; Claude extra assignment WITHDRAWN'
v['workload_rebalance']='Root owns all newly assigned P5/6 external-component qualification; Claude only existing active integration queue. User objection recorded same commit.'
q.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for args in [['git','diff','--check'],['git','add','--','docs/HANDOFF.md','docs/spec/readme-answers.md'],['git','commit','-m','docs: keep new phase additions with Root and rebalance Claude workload'],['git','push','origin','main']]:subprocess.run(args,cwd=r,check=True)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=r,text=True).strip())
