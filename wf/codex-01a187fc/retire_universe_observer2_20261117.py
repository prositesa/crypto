from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';D=TA/'universe-observer2-test1-retirement-20261117-v1'
O=Path(r'\\?\C:\Users\NSDAA\CRYPTO\.cache\p6-full-closure\native-execution-prerequisites-20261107\native-paper-entry-preflight-v1\nonempty-recovery-v1\s0b-replay-index-v1\work-lifetime-refusal-v1\market-child\expiry-outcome\prewrite-stale-repair-v1\clock-publication-remedy-v1\genuine-native-paper-default-factory-r17-v1\default-bootstrap-b3-v1\constructive-birth4-v1\quote-statistics-route-preflight-v1\readiness-return-observer-r1-v1\integration-native-one-preparation-v1\ORIGINAL_AFTER_RETIRE.py')
NAME='tests/unit/service/test_default_paper_execution.py';ORIGINAL='5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b';OBS='8362a456b014b0d544c50f6ac7f5a95029b3f40717b39967fc01fa03441369eb';HEAD='8b083289ff9cde5b7044c06f1ad65eec7b60791d';PROTECTED='deploy/router/bootstrap.toml'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env)
def read(path,pin):
    raw=path.read_bytes();assert sha(raw)==pin;return json.loads(raw)
def save(name,obj):
    raw=json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8')
    with (D/name).open('xb') as f:f.write(raw)
    return sha(raw)
assert git('rev-parse','HEAD').decode().strip()==HEAD
assert not git('status','--porcelain','--','.',':(exclude)'+PROTECTED).strip()
entries=[v.split(b'\t',1) for v in git('ls-files','-s','-z').split(b'\0') if v];assert len(entries)==2596
assert [n.decode() for m,n in entries if m.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f']==[PROTECTED]
base=read(TA/'native-execution-birth8-factory20-integration-20261117-v1/STATIC_PHYSICAL2115_AFTER.json','907f89af99de0ebef77a916fbab91a4215f50e30a4a0c074d377d3595e501b6b')['physical2115']
prior=read(TA/'universe-observer2-test1-integration-20261117-v1/STATIC_PHYSICAL2115_AFTER.json','e5ba96208d5a6c3ad20fb2b8961addf4f2654945c8fba5c6999928e578a90476')['physical2115']
assert len(base)==2115 and PROTECTED not in base
def capture():return {name:{'bytes':len(raw),'sha256':sha(raw)} for name in base for raw in [(W/name).read_bytes()]}
assert capture()==prior
result=read(R/'.cache/p5-native-universe-producer-one/DIAG-P5-NATIVE-UNIVERSE-PRODUCER-ONE-A/ROOT_ACTUAL_RESULT.json','19cba99fe40eb0e01d5628944774f3265bd4e927ff44bd211b88e2dc862c92dc')
assert result['source2596meta2595RAWexact'] and result['cleanup_proven'] and result['original_cleanup_removed']
assert result['outcomes']=={'failed':1} and result['producer_packets']==[] and result['producer_marker_count']==0 and result['producer_parse_errors']==[]
assert result['head']==HEAD and result['wrapper_exit']==result['pytest_step_exit']==1
original=O.read_bytes();assert sha(original)==ORIGINAL and sha((W/NAME).read_bytes())==OBS
at=datetime.now(timezone.utc).isoformat();paths=[W/'docs/HANDOFF.md',W/'docs/evidence/phase-5/report.md'];old={p:p.read_bytes() for p in paths}
lines=old[paths[0]].decode('utf-8').splitlines();ids=[i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s];assert len(ids)==1;i=ids[0];s=lines[i];s='ANSWER '+at+s[s.index(' TO ROOT /'):]
s=s.replace('default8362TEMPobserver2','default574861RESTORED')
a=s.index('Observer2R2freeze1815/candidate8362');b=s.index('Source3SECONDfailed2strictMypy',a)
s=s[:a]+('Observer2nativeONE19cba99f on8b083289 completed1FAIL/0other/69.4s/aarch643.14.8/cleanuptrue/full2596metadata2595RAWheld. Original_owner_case477 ownerisNoneAFTERservice.start returns, BEFOREobservercontext/ENTRYawait; close thenretainsPAPER_SERVICE_LIFETIME_CHANGEDatService555/643. Producerpacketcount0/parseerrors0, observationnotentered, soWHYmissing3stillUNKNOWN/no causeguess. Observer2NOWRETIRED8362toBYTEEXACT574861/full2115==907f; sourceC05d09+6e1cd/typePASS357355/oldRED0d489/rawarchivesheld. NEXT Rootreviewsactualstartup-prelude/draincause; no more native/fix/observerautomatically. Original2UNRUN andFactory6PASSfec remainnotreplayed. ') + s[b:]
lines[i]=s
prefix='| P5 default Bootstrap full protected path |';ids=[i for i,s in enumerate(lines) if s.startswith(prefix)];assert len(ids)==1
lines[ids[0]]='| P5 default Bootstrap full protected path | RootCodex01a1d35d / native_quote_integrated_review observer2 +recovery_source drain3 / win-naji; PR181 | Observer2nativeONE19cba99f1FAIL/CLEANbeforeobserver: originalownerNone477, thenretainedServiceLIFETIME_CHANGED555/643;0producerpackets/WHYmissingstillUNKNOWN. EXACTretired8362→574/full2115==907f; C0/type357355/RED0d489held. No2UNRUN/Factory6replay. Source3cache/drainclaim537ba4unchanged; nextRootcausaldisposition/noautorerun. |'
h=lines.index('## ملخص للمستخدم (Arabic summary for the user)');assert lines[h+1]==''
lines[h+2]='- فشل الاختبار الواحد قبل دخول المراقب: عاد بدء الخدمة دون كائن التنفيذ، ثم ظهر خطأ عمر الخدمة أثناء الإغلاق. لم تُنتج بيانات جديدة عن سبب غياب القوائم. حُفظت النتيجة والتنظيف وثبات المصدر، وأُزيل المراقب إلى الأصل كاملًا. نجاح Factory الست والحالتان غير المشغلتين محفوظة؛ لا إعادة تلقائية، و٥ و٦ مفتوحتان.'
handoff=('\n'.join(lines).rstrip()+'\n').encode('utf-8')
lines=old[paths[1]].decode('utf-8').splitlines();ids=[i for i,s in enumerate(lines) if s.startswith('Current checkpoint')];assert len(ids)==1
lines[ids[0]]=f'Current checkpoint ({at}): Phase5OPEN. Observer2nativeONE19cba99fe40eb0e01d5628944774f3265bd4e927ff44bd211b88e2dc862c92dc on8b083289:1FAIL/0other/69.4s/aarch643.14.8,source2596metadata2595RAWunchanged/originalcleanuptrue. FailureBEFOREobservercontext: ownerNone atoriginal_owner_case477afterservice.start; close retainsServicePAPER_SERVICE_LIFETIME_CHANGED555/643. Producerpackets0/parseerrors0/no observation, WHYpreviousmissinglistingUSD_M+COIN_M+markheartbeatstillUNKNOWN. Observer2EXACTretired8362→574861/full2115==907f; all27/43originals/sourcebudgetsheld. C05d09+6e1cd/typePASS357355/oldRED0d489/fullarchivespreserved. No newnative/fix/observerafterresult;2originalUNRUN/Factory6PASSfec not­replayed. Source3f5/type293cacheonly andpreparedpublishedfailedstartdrainclaim537ba4/actual0005537f unchanged. Fullnormalstrategy/recovery/17exits/HYG/gates/IR/merge/releaseOPEN. Conditionalhandoverthresholdnotactivated/no claimsreleased; syncUNSAFE207mirrorpending;7-20PAUSED.'
report=('\n'.join(lines).rstrip()+'\n').encode('utf-8')
assert git('rev-parse','HEAD').decode().strip()==HEAD and all(p.read_bytes()==v for p,v in old.items()) and capture()==prior
assert not D.exists();D.mkdir(parents=True)
save('PREWRITE.json',{'head':HEAD,'native_result':'19cba99fe40eb0e01d5628944774f3265bd4e927ff44bd211b88e2dc862c92dc','from':OBS,'to':ORIGINAL,'old_docs':{str(p):sha(v) for p,v in old.items()},'conditional_retirement_authorization':'Root release after archive/source identity/cleanup; all proven; marker absent due prelude, cause UNKNOWN'})
(W/NAME).write_bytes(original);paths[0].write_bytes(handoff);paths[1].write_bytes(report);assert capture()==base
owned=[NAME,'docs/HANDOFF.md','docs/evidence/phase-5/report.md'];assert set(x.decode() for x in git('diff','--name-only','-z','--','.',':(exclude)'+PROTECTED).split(b'\0') if x)==set(owned)
subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*owned],cwd=W,env=env,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','test: retire producer observer and preserve native prelude failure','--',*owned],cwd=W,env=env,check=True)
head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD:refs/heads/claude/p5-primary-receiver'],cwd=W,env=env,check=True)
assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
assert capture()==base and not git('status','--porcelain','--','.',':(exclude)'+PROTECTED).strip()
map_pin=save('STATIC_PHYSICAL2115_AFTER.json',{'physical2115':base,'equals_source8_map907f':True,'type_runtime_not_replayed':True})
pin=save('SOURCE_RETIREMENT.json',{'source_head':head,'source_tree':tree,'path':NAME,'before_sha256':OBS,'after_sha256':ORIGINAL,'byte_exact_retirement':True,'full2115_equals907f':True,'static2115_map_sha256':map_pin,'metadata_count':2596,'public_count':2595,'native_result':'19cba99fe40eb0e01d5628944774f3265bd4e927ff44bd211b88e2dc862c92dc','producer_packets':0,'cause':'UNKNOWN; pre-observer ownerNone then retainedServiceLIFETIME_CHANGED','source3_integrated':False,'remote_verified':True,'phase5':'OPEN'})
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'retireUniverseObserver2AfterNativePreludeFailure','head':head,'tree':tree,'receipt':pin,'phase5':'OPEN'})+'\n')
print(json.dumps({'head':head,'tree':tree,'receipt':str(D/'SOURCE_RETIREMENT.json'),'receipt_sha256':pin,'map_sha256':map_pin,'remote_verified':True}),flush=True)
