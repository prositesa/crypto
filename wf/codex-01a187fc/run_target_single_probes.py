from pathlib import Path
import datetime
import json
import subprocess
import sys
R=Path('C:/Users/NSDAA/CRYPTO');Q=R/'.cache/claude-85437152/router-test-containers'
ack=json.loads((Q/'ROOT_796B_SINGLE_PROBE_SOURCE_ACK.json').read_text(encoding='utf-8'))
head=ack['head'];assert head=='796b83292e8fdc401f3b106502b0e57e21330803'
for target in ('test2','test3'):
    W=R/f'.claude/worktrees/run-targets-796b-{target}-single'
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W).decode().strip()==head
    assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
    assert subprocess.run(['git','symbolic-ref','-q','HEAD'],cwd=W,capture_output=True).returncode==1
    label='ROOT-PROBE1-'+('T2' if target=='test2' else 'T3')+'-796B-ARM-A'
    p=R/'docs/HANDOFF.md';before=p.read_bytes();s=before.decode('utf-8');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
    entry='ANSWER '+stamp+' TO CLAUDE/ROOT: STARTONLY '+label+' singlecapacityprobe onliteral'+target+' '+('root@172.31.0.4/trader-test2' if target=='test2' else 'root@172.31.0.5/trader-test3')+' port22 fromOWN DETACHEDclean '+str(W).replace('\\','/')+' exact796b83292e8fdc401f3b106502b0e57e21330803, tests/unit/config. Source/literalguards+HostDATAreview ACK/affectedx86A/B2023+approvedskip retained; currentOFFICIALsharedreceiptwrapper AUTO-GUARDS used, no bypass/privategate. Beforecopy physicalhostname/root/testscratch/noproduct check viaoriginaltool; ownvenv/lock measuredbyactualfirstuse. NO concurrentnativejob/.3run; ifGREENverifytargetsummary/sourceidentity/runremoved before nextsingle. Not2wayACK/PAPERorder/nativeE2Eprogress; pathfurtheststillolder8d7startup/P4→firstorderREFUSED. CurrentSourcequalityfeed61/60remedy +PRIMARYactualaccountpublisher/S9existingstate producer remainonpath.'
    s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry+'\n',1)
    assert p.read_bytes()==before;p.write_bytes(s.encode('utf-8'))
    subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m',f'Start governed single hardware probe on {target}'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True)
    args=[sys.executable,'-I','-B','-X','utf8',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'router-pytest','--leg','A','--target',target,'--label',label,'--','tests/unit/config']
    outcome=subprocess.run(args,cwd=R)
    if outcome.returncode:raise SystemExit(outcome.returncode)
    receipt=json.loads((R/'.cache/integration/receipts'/(label+'.json')).read_text(encoding='utf-8'))
    assert receipt['exit']==0 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
    summary=W/'.cache/linux-gate'/label/'run-0001/summary.json'
    d=json.loads(summary.read_text(encoding='utf-8'))
    # Stop for a concrete schema review before any second target if it differs.
    assert d['verdict']=='GREEN' and d['router']['removed'] is True
    text=json.dumps(d)
    assert ('trader-test2' if target=='test2' else 'trader-test3') in text
    raw=W/'.cache/linux-gate'/label/'run-0001/router-pytest-A.log'
    (R/'.cache/integration/receipts'/(label+'.raw.log')).write_bytes(raw.read_bytes())
    (Q/(label+'.summary.json')).write_bytes(summary.read_bytes())
    p=R/'docs/HANDOFF.md';before=p.read_bytes();s=before.decode('utf-8');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
    old=next(x for x in s.splitlines() if x.startswith('ANSWER ') and 'STARTONLY '+label in x)
    entry='ANSWER '+stamp+' TO CLAUDE/ROOT: ACTUAL '+label+' GREEN/CLEAN target'+target+'/selectedhostname held, originalownedrunremoved. Canonicalraw/receipt .cache/integration/receipts/LABEL.raw.log+.json, exactsummary .cache/claude-85437152/router-test-containers/'+label+'.summary.json. ThisacceptsONLYsingleconfigprobe source796b onthatphysicaltestcontainer, noPAPERpath/order/fullphase or2wayacceptance. Sourcehandler/bodyunchanged; nextsingle sequentialONLY, thenreviewmeasuredStore baseline+2wayresources plan. NativefurthestE2E remainsolderstartup/P4 beforefirstrefusedorder.'
    s=s.replace(old,entry,1);assert p.read_bytes()==before;p.write_bytes(s.encode('utf-8'))
    subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m',f'Record exact single hardware probe result for {target}'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True)
