from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-live-runtime-inputs'
Q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/system-startup-consumer-v1'
def git(root,*args):return subprocess.check_output(['git',*args],cwd=root)
assert not git(R,'status','--porcelain') and not git(W,'status','--porcelain')
assert git(W,'rev-parse','HEAD').decode().strip()=='9de0adc04b2461a505ec5b780dfe0b1337abf451'
pins={}
for path,head in [('src/trader/sys/service/runtime_inputs.py','a6c0d527270d98b983d923428d8f2f475d058277'),('src/trader/sys/service/oms_runtime.py','0d2ba8fdb1a79283925ce0dcfa0e47ea32318142'),('src/trader/execution/engine.py','0d2ba8fdb1a79283925ce0dcfa0e47ea32318142'),('src/trader/sys/service/app.py','b626096b38dbdcd3af238d9e76c4754ac59c4133'),('src/trader/sys/service/execution_bootstrap.py','b626096b38dbdcd3af238d9e76c4754ac59c4133')]:
    data=(W/path).read_bytes();assert data==git(W,'show',head+':'+path),path
    pins[path]={'upstream':head,'sha256':hashlib.sha256(data).hexdigest()}
(Q/'DEPENDENCY_INPUT_QUALIFICATION.json').write_text(json.dumps({'head':'9de0adc04b2461a505ec5b780dfe0b1337abf451','pins':pins,'scope':'exact original relevant files only; joint behaviour/new consumer tests/currentPG still UNRUN'},indent=2)+'\n',encoding='utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO CLAUDE: Root SAME E17 existingconsumer developmentdeps actualordinaryf789(Sourcea6c0)→9de0adc04(SYSTEM0d2) pushed, onlyAGENTS/HF conflicts allstages retained. Current runtime_inputs exactlySourcea6c0, engine/oms exactlySYSTEM0d2, app/bootstrap exactlyb626. Claim extends only import+frozen original ExecEngine.resume_system capture for same two-node lease; swapped callback must refuse without execution. Product/test consumer implementation/native stillUNRUN; fullfactory/GENESIS/Source gaps unchanged. PAPERfinaltest/resultdelta E11CLOSED0 ed614aa704edef62491f4750aee4bde8e18a8d24cdd9e95f841c1c0316441c9b accepted: exactOUTBOXoracle/trueconnectionclosing, 10distinctqualified via4+7 withone replay; historicalScope7 testpin explicitlynotcurrent, actualfrozenb3/officialreceipt held. UID resumes SAME149 freshnativePAPERstartup/GENESIS readonlypreflight, no duplicatefactory or nativejob. Sourcef33 currentPG159GREEN and actualabsence6running86759/positiveoffsetFIRST, source-onlyUIDreviewe070 CLOSED0; wholeabsenceproducerstillOPEN. RootDocker0; ClaudeARMqueue unchanged.\n'
for root,branch in [(R,'main'),(W,'codex/p5-live-runtime-inputs')]:
    p=root/'docs/HANDOFF.md';before=p.read_bytes();s=before.decode('utf-8').replace('\r\n','\n')
    marker='## Now (current entries only)\n\n';assert s.count(marker)==1
    s=s.replace(marker,marker+note+'\n',1);lines=s.splitlines()
    changes={
     'P5 E17 restored execution inputs':'Root01a187fc successor UID6a517 / win-naji | SAME existingconsumer developmentdeps f789 Sourcea6c0→9de0adc04 SYSTEM0d2 CLEAN/PUSHED; metadataonlyconflicts preservedallstages, relevantfileidentity qualification saved. Lease runtime_inputs execution_inputs systemjournal +_start_execution actualallactor SYSTEM before any Source/VenueStart, import/originalmethodcapture andwhole test_runtime_inputs.py. Productconsumer/newnative/currentPG pending. b62610/SYSTEM1332/sourcevalidreceipts retained, fullregistry/finite scopes/PAPER/STREAM/defaultfactory/ARM/fullphase OPEN.',
     'Native PAPER ACTIVE configuration integrated source review':'UID author / Root+E11 bounded reviews | Existing verified-prefix continuation74 SOURCEe0c022 CLOSED0, final exact oracle+trueconnection close/result delta E11ed614 CLOSED0 accepted. Actual first4 then7PASS55.08s withforeign1replay=10distinct current, original500positivePASS;104priorqualified retained. Current149 b0b0ea7e9 thenUIDfreshstartup preflightclaim58dd. HistoricalScope7pinnotcurrent; officialb3frozenreceipt qualifiesactualtests. No104replay. FreshGENESIS/defaultfactory/ARM/robustthroughput/wholephase OPEN.'
    }
    for key,value in changes.items():
        ids=[i for i,x in enumerate(lines) if x.startswith('| '+key+' |')];assert len(ids)==1,key
        lines[ids[0]]='| '+key+' | '+value+' |'
    assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
    for args in [('diff','--check'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: qualify original SYSTEM consumer dependencies and close PAPER delta review'),('push','origin',branch)]:subprocess.run(['git',*args],cwd=root,check=True)
    print(str(root)+': '+git(root,'rev-parse','HEAD').decode().strip(),flush=True)
