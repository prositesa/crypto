from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'; TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
E=Path(r'\\?\C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\native-execution-prerequisites-20261107\native-paper-entry-preflight-v1\nonempty-recovery-v1\s0b-replay-index-v1\work-lifetime-refusal-v1\market-child\expiry-outcome\prewrite-stale-repair-v1\clock-publication-remedy-v1\genuine-native-paper-default-factory-r17-v1\default-bootstrap-b3-v1\constructive-birth4-v1\original-universe-producer-observer2-test1-v1')
D=TA/'universe-observer2-test1-integration-20261117-v1'
NAME='tests/unit/service/test_default_paper_execution.py'; BEFORE='5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b'; AFTER='8362a456b014b0d544c50f6ac7f5a95029b3f40717b39967fc01fa03441369eb'
HEAD='842a4624fbd31072e0f6ebaa2a6705eefa80f5f6'; PROTECTED='deploy/router/bootstrap.toml'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0'); sha=lambda raw:hashlib.sha256(raw).hexdigest()
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env)
def check(path,pin):
    raw=path.read_bytes();assert sha(raw)==pin,str(path);return json.loads(raw)
def save(name,obj):
    raw=json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8')
    with (D/name).open('xb') as file:file.write(raw)
    return sha(raw)
assert git('rev-parse','HEAD').decode().strip()==HEAD
assert git('branch','--show-current').decode().strip()=='claude/p5-primary-receiver'
assert not git('status','--porcelain','--','.',':(exclude)'+PROTECTED).strip()
entries=[item.split(b'\t',1) for item in git('ls-files','-s','-z').split(b'\0') if item]
assert len(entries)==2596 and [name.decode('utf-8') for meta,name in entries if meta.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f']==[PROTECTED]
base=check(TA/'native-execution-birth8-factory20-integration-20261117-v1/STATIC_PHYSICAL2115_AFTER.json','907f89af99de0ebef77a916fbab91a4215f50e30a4a0c074d377d3595e501b6b')['physical2115']
assert len(base)==2115 and PROTECTED not in base
def capture():return {name:{'bytes':len(raw),'sha256':sha(raw)} for name in base for raw in [(W/name).read_bytes()]}
assert capture()==base
source=(E/'typing-r2-v1/candidate'/NAME).read_bytes();assert sha(source)==AFTER
check(E/'typing-r2-v1/SOURCE_FREEZE.json','1815b5e098cdd06f366fc47486ffb7afb36c9cb89862f402e371571dc913aa0b')
check(E/'typing-r2-v1/independent-typing-delta-review-v1/INDEPENDENT_TYPING_DELTA_REVIEW.json','6e1cd0b98520416c7d48082072debece4884dc4783744b0b42023261076fa2b6')
result=check(R/'.cache/p5-original-universe-producer-observer2-type2/RESULT.json','357355aab2f2df6a37e8853f50ea9cfbb30324b332a0f31f90d7108eec767718')
assert result['status']=='PASS' and result['process_exit']==0 and result['all_static2115_long_short_tools_metadata_identity']
claim_path=TA/'P5_FAILED_START_PHYSICAL_DRAIN_SOURCE3_CACHE_LEASE_20261117.json'
claim=check(claim_path,'537ba4ab4788e8067d3746cc8411a0f50dc1b41666efb133606e5764e9103bbe')
assert claim['status']=='CLAIM_PREPARED_PENDING_HANDOFF_COMMIT_BEFORE_AUTHOR_RELEASE'
paths=[W/'docs/HANDOFF.md',W/'docs/evidence/phase-5/report.md'];old={p:p.read_bytes() for p in paths};at=datetime.now(timezone.utc).isoformat()
lines=old[paths[0]].decode('utf-8').splitlines();indices=[i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s];assert len(indices)==1;i=indices[0]
s=lines[i];s='ANSWER '+at+s[s.index(' TO ROOT /'):]
s=s.replace('default574861RESTORED','default8362TEMPobserver2')
a=s.index('Observer2freeze d3d89/candidateb921');b=s.index('Source3SECONDfailed2strictMypy',a)
s=s[:a]+('Observer2R2freeze1815/candidate8362 PHYSICALLYINTEGRATEDONLYtest1; independentwholeSOURCEC05d09+finiteC06e1cd, SECONDfailedONEstrictPASS357355/full2115+longshort+tools1686/Rsrc704pthidentityf654c8held. OriginalRED10d489retained; fixednative-strguard+fiveactualinvalidheads only. NativeTaskidentityDATAonly/max4roles32rows+waitaux; original27/43/bodybudgetsheld. NEXTONLYsamefailedENTRYnative.3/maxfail1 withfullsource/cleanup, thenexactretire8362to574861afterarchive; no2UNRUN/Factory6replay. ') + s[b:]
s+=' PREPARED BEFOREEDITFAILED-STARTphysicaldrainSource3claim537ba4ab4788e8067d3746cc8411a0f50dc1b41666efb133606e5764e9103bbe/actualsource-log0005537f: finalExecutionretainedstartupgroup blocksServicebeforepreview/quote/context/clock/runtime; borrowedHub.stop belongsmarketcontextfinally, notExecutionHubretirement. OnlyNEWcache406a/9e4f/452dvariant, originalcenseddrain+genuineoriginalclosingTaskbinding existingmetadata, no flag/messagecompletion/newregistry/grant. RecoverySourceNOTreleaseduntilthisclaimcommitpublished; Rootreleasesauthorafterreceipt, noSource3physicaledit.'
lines[i]=s
updates={
'| P5 default Bootstrap full protected path |':'| P5 default Bootstrap full protected path | RootCodex01a1d35d / native_quote_integrated_review observer2 +recovery_source drain3 / win-naji; PR181 | Observer2R2 8362 physicallytest1only, wholeC05d09/deltaC06e1cd/typePASS357355; oldRED0d489held. Nextnative.3SAMEfailedENTRY1/maxfail1thenEXACTretire574 afterarchive. WHYlisting/markmissingunknown;2UNRUN/Factory6PASSheld. Source3f5/type293cacheonly; actualfailedstartdrainclaim537ba4preparedbeforeauthorrelease. |',
'| P5 original pre-S9 recovery |':'| P5 original pre-S9 recovery | RootCodex01a1d35d / recovery_source / win-naji; PR181 | Source3f5bdea/typePASS293/C0b597+9df8cacheonly. BEFOREEDITfailedstartphysicaldrainclaim537ba4 prepared: originalfinalExecutionstartupgroup blocksremainingServicecleanup; borrowedHub.stop iscontextfinally. ONLYNEWcache406a/9e4f/452d samecenseddrain+genuineclosingTaskmetadata, no fakecompletion/newregistry. AuthorreleaseAFTERthisclaimcommitpublished; noSource3W/runtime. |'}
for prefix,value in updates.items():
    ids=[i for i,s in enumerate(lines) if s.startswith(prefix)];assert len(ids)==1;lines[ids[0]]=value
h=lines.index('## ملخص للمستخدم (Arabic summary for the user)');assert lines[h+1]==''
lines[h+2]='- اجتاز المراقب الجديد المراجعة وفحص النوع ودُمج في الاختبار وحده؛ التالي حالة الراوتر الأصلية الواحدة، ثم إزالة المراقب كاملًا. سبب غياب القوائم وmark ما زال مجهولًا. ثُبّتت مطالبة إصلاح منفصلة في الكاش لتصريف الموارد بعد فشل الإقلاع دون إخفاء الخطأ الأصلي. نجاح Factory الست محفوظ؛ ٥ و٦ مفتوحتان.'
handoff=('\n'.join(lines).rstrip()+'\n').encode('utf-8')
lines=old[paths[1]].decode('utf-8').splitlines();ids=[i for i,s in enumerate(lines) if s.startswith('Current checkpoint')];assert len(ids)==1
lines[ids[0]]=f'Current checkpoint ({at}): Phase5OPEN. Observer2R2test8362 physicallyintegratedONLYtest1/freez1815/wholeSOURCEC05d09+delta6e1cd/SECONDfailedONEtypePASS357355/full2115longshort1686toolsRsrc704pthheld. OldRED10d489held; original27/43/bodybudgets unchanged. NEXTnative.3ONLYsamefailedENTRY/maxfail1/full2596meta2595RAW+cleanup, thenexactretire574861afterarchive. Native5f93missinglistingUSD_M+COIN_M+markheartbeatWHYunknown/2UNRUNheld, Factory6PASSfec notreplayed. Source3f5/type293cacheonly; BEFOREEDITfailedstartphysicaldrainclaim537ba4 preparedfromactual0005537f, originalExecutionretainedstartupgroup blocksServicecleanup beforeborrowedHubcontextfinally; onlyNEWcache406a/9e4f/452d originalcenseddrain/genuineclosingTaskexistingmetadata/nofakeflag/newregistry/grant. Authorreleaseafterthisclaimcommitpublished, noSource3physical. Allfullpath/gates/IR/merge/releaseOPEN. ConditionalClaudehandover14remainingnotactivated/syncUNSAFE207mirrorpending;7-20PAUSED.'
report=('\n'.join(lines).rstrip()+'\n').encode('utf-8')
assert git('rev-parse','HEAD').decode().strip()==HEAD and all(p.read_bytes()==v for p,v in old.items()) and capture()==base
assert not D.exists();D.mkdir(parents=True)
save('PREWRITE.json',{'head':HEAD,'old_docs':{str(p):sha(v) for p,v in old.items()},'claim':sha(claim_path.read_bytes()),'test_before':BEFORE,'test_after':AFTER})
(W/NAME).write_bytes(source);paths[0].write_bytes(handoff);paths[1].write_bytes(report)
after=capture();assert [n for n in base if base[n]!=after[n]]==[NAME]
owned=[NAME,'docs/HANDOFF.md','docs/evidence/phase-5/report.md'];assert set(n.decode() for n in git('diff','--name-only','-z','--','.',':(exclude)'+PROTECTED).split(b'\0') if n)==set(owned)
subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*owned],cwd=W,env=env,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','test: integrate bounded universe producer observer and record drain claim','--',*owned],cwd=W,env=env,check=True)
head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD:refs/heads/claude/p5-primary-receiver'],cwd=W,env=env,check=True)
assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
assert not git('status','--porcelain','--','.',':(exclude)'+PROTECTED).strip() and capture()==after
map_sha=save('STATIC_PHYSICAL2115_AFTER.json',{'physical2115':after,'prior2115_map_sha256':'907f89af99de0ebef77a916fbab91a4215f50e30a4a0c074d377d3595e501b6b','changed_only':[NAME],'physical_integration_source_only_not_a_whole_type_or_runtime_gate':True})
receipt={'source_head':head,'source_tree':tree,'path':NAME,'before_sha256':BEFORE,'after_sha256':AFTER,'source_freeze':'1815b5e098cdd06f366fc47486ffb7afb36c9cb89862f402e371571dc913aa0b','actual_type1':'357355aab2f2df6a37e8853f50ea9cfbb30324b332a0f31f90d7108eec767718','source_review':'6e1cd0b98520416c7d48082072debece4884dc4783744b0b42023261076fa2b6','prior_whole_review':'5d09d85ac22ffe2afec7767f992ce965dceee4073e3c38a959eeb2cfe169b74d','static2115_map_sha256':map_sha,'metadata_count':2596,'public_count':2595,'static_count':2115,'physical_integration_source_only':True,'temporary_observer_retirement_required':True,'drain_claim':'537ba4ab4788e8067d3746cc8411a0f50dc1b41666efb133606e5764e9103bbe','source3_integrated':False,'phase5':'OPEN','remote_verified':True}
pin=save('SOURCE_INTEGRATION.json',receipt)
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as file:file.write(json.dumps({'at':at,'action':'integrateUniverseObserver2_andRecordBeforeEditFailedStartDrainClaim','head':head,'tree':tree,'receipt':pin,'phase5':'OPEN'})+'\n')
print(json.dumps({'head':head,'tree':tree,'receipt':str(D/'SOURCE_INTEGRATION.json'),'receipt_sha256':pin,'map_sha256':map_sha,'remote_verified':True}),flush=True)
