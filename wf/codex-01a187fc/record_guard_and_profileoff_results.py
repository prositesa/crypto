from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); C=R/'.cache/integration/receipts'
P=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1'
G=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/pre-p4-quality-v1/guard-triage-v1'
jobs=[('run-price-unprofiled-target2-native','DIAG-PRICE-NOPROFILE-T2-ARM-A',P/'unprofiled-native-baseline-v1/ROOT_ACTUAL_NATIVE_RESULT.json'),('run-guard-contract-target3-native','DIAG-GUARD-CONTRACTS-T3-ARM-A',G/'ROOT_ACTUAL_NATIVE_CONTRACT_RESULT.json')]
for name,label,out in jobs:
    source=R/'.claude/worktrees'/name/'.cache/linux-gate'/label/'run-0001'
    for filename,suffix in (('router-pytest-A.log','.raw.log'),('summary.json','.RESULT.json')):
        data=(source/filename).read_bytes(); target=C/(label+suffix)
        if target.exists(): assert target.read_bytes()==data
        else: target.write_bytes(data)
    receipt=json.loads((C/(label+'.json')).read_text(encoding='utf-8')); result=json.loads((C/(label+'.RESULT.json')).read_text(encoding='utf-8'))
    assert receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and receipt['scope']=='DIAGNOSTIC_NOT_QUALIFYING' and result['router']['removed'] is True
    text=(C/(label+'.raw.log')).read_text(encoding='utf-8'); observations={}
    for line in text.splitlines():
        if line.startswith('NATIVE_BOOK_WAIT_DIAG '): observations['book']=json.loads(line.split(' ',1)[1])
    doc={'grade':'ACTUAL_NATIVE_BOUNDED_DIAGNOSTIC_NOT_FULL_QUALIFICATION','label':label,'head':receipt['before']['head'],'source_held':True,'removed':True,'seconds':result['steps']['pytest-A']['seconds'],'outcomes':result['steps']['pytest-A']['report']['outcomes'],'verdict':result['verdict'],'raw_sha256':hashlib.sha256((C/(label+'.raw.log')).read_bytes()).hexdigest(),'observations':observations}
    if 'GUARD' in label:
        assert receipt['exit']==0 and doc['outcomes']=={'passed':8}; doc['limit']='actual new8 Linux contracts pass; full175 affected paths/integratedreview/phase acceptance remain open'
    else:
        assert receipt['exit']==1 and 'NATIVE_LOOP_CALLBACK_PROFILE ' not in text
        doc['limit']='callback cProfile disabled ONLY; weak transport diagnostics STILL active. Same connection failure persists, no sole cProfile cause; no fully uninstrumented baseline/performance/TCP remedy claim'
    absolute=out.resolve(); assert absolute.is_relative_to(R.resolve()); actual=Path('\\\\?\\'+str(absolute))
    assert actual.parent.is_dir(); rendered=json.dumps(doc,indent=2)+'\n'
    if actual.exists(): assert actual.read_text(encoding='utf-8')==rendered
    else: actual.write_text(rendered,encoding='utf-8')
assert not subprocess.check_output(['git','-c','core.fsmonitor=false','diff','--cached','--name-only'],cwd=R).strip()
p=R/'docs/HANDOFF.md'; before=p.read_bytes(); s=before.decode('utf-8'); stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry=f'ANSWER {stamp} TO CLAUDE/ROOT/RECON/E11/UID: ACTUAL DIAG-GUARD-CONTRACTS-T3-ARM-A8PASS/CLEAN/8.4s/ownedrunremoved/sourcea5aheld, allNEWrealbytes/check/UTF8/stdin+FD/UID/GID/groups/umask/sessiongrandchildtimeout controls executed. Canonicalraw+RESULT+ROOT_ACTUAL_NATIVE_CONTRACT_RESULT saved; full175/integratedreview/phaseacceptance stillOPEN, no replay8. ACTUAL DIAG-PRICE-NOPROFILE-T2-ARM-A REDcall+teardown/CLEAN94.1s/source54ccheld/runremoved: book119BUFFERING/0HTTPdepth/3connect2stimeouts/p99lag1494ms, Source.callbackcProfile OFF verified. CORRECTION terminology: weak _transport_diagnostics observer STILL ON, so thiswas cProfile-off only, notfullyobserver-free; itsreportUNKNOWN/overflow/noidentityjoin retained, cannot inferallocationcause. Next RootCLAIMS testONLY plain baseline from54cc: disable ONLYremaining testweaktransportobserver context, retainrawrun_async/strictwarnings/GC/everyoracle/product/peer/data/limits; one actualfailedcase/test2 measuresremainingobservereffect beforeanyTCPsourceassumption. Repeatedfullqualitycopy proposal3files SOURCEONLY/H1before-move required; Recon testbaseline+inputqualification progressing, no productcopy/clock/budget changes authorized yet. CurrentSourcePrimarytypedpublisher/CoreDATAprojection+E11S9/effect-receiverpreflight continue. .4/.5 queuefree max2/.3SI9retirementheld; furthestolder8d7P4 firstorderREFUSED/noacceptedorder/durableresult/restart/recovery/full5/6.\n'
s=s.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+entry,1)
lines=s.splitlines()
for i,line in enumerate(lines):
    if line.startswith('| P5 PRICE native target integration |'):
        lines[i]='| P5 PRICE native target integration | Root01a187fc / win-naji; temporary codex/p5-price-target-integration | Native54cc callbackprofile-OFF REDcall+teardown/CLEAN94.1s/runremoved;119BUFFERING/0HTTPdepth/3connecttimeouts/p99lag1494ms. Weaktransport observerstillON/UNKNOWN report; plainbaseline next removesONLYthatobserver, everyoracle/product/limitheld. No TCP/performance/fullphase acceptance. |'
s='\n'.join(lines)+'\n'; assert p.read_bytes()==before; p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','Record real process contracts and precise observer-off comparison'],cwd=R,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','main'],cwd=R,check=True)
