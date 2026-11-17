from pathlib import Path
from datetime import datetime, timezone
import hashlib, json, os, subprocess, sys
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/wf_716d3a0b-6d1-1'; TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'; H=lambda b:hashlib.sha256(b).hexdigest(); xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p)); env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
assert len(sys.argv)==2 and len(sys.argv[1])==64
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env)
def checked(p,h):
    b=xp(p).read_bytes(); assert H(b)==h,str(p); return b
def save(p,j):
    with p.open('xb') as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
    return H(p.read_bytes())
assert git('rev-parse','HEAD').decode().strip()=='8899073bd9e86095c0e6e196b3206f73801101d0'
assert git('diff','--cached','--name-only')==b''
metadata=git('ls-files','-s','-z'); entries=[e.split(b'\t',1) for e in metadata.split(b'\0') if e]; assert len(entries)==2593
assert [n.decode('utf-8') for f,n in entries if f.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f']==['deploy/router/bootstrap.toml']
names=[]
for f,n in entries:
    assert f.split()[2]==b'0'; name=n.decode('utf-8')
    if name.endswith('.py') or name.endswith('/py.typed') or name in ('pyproject.toml','requirements.lock','requirements-dev.lock'):names.append(name)
assert len(names)==2112
plan_raw=checked(R/'.cache/p5-birth8-factory20-type3-preparation/INPUT_JOIN_FINAL.json','271fc21a5e238f92a4b99e9dbb93288d7150e052b1f8b0ec1d8738fefac16c64'); plan=json.loads(plan_raw)
raw=checked(R/'.cache/p5-birth8-factory20-type3/RESULT.json',sys.argv[1]); types=json.loads(raw)
assert types['status']=='PASS' and types['process_exit']==0 and types['all_public_archive2115_physical2112_long8_tools_identity'] and types['overlay_count']==8
assert types['before_sha256']==types['after_sha256'] and types['input_join_sha256']==H(plan_raw) and types['source_head_at_copy']==plan['expected_head']
assert len(types['targets'])==3 and len(types['context_only'])==5
review=checked(TA/'typing2-factory-codekind1-root-review-20261117-v1/SOURCE_REVIEW.json','fe81921ea80054f04b0ecf61b9d2e5bb00a0fe3023923e0838b446d7cf263291'); assert json.loads(review)['status']=='CLOSED0_SOURCE_DELTA_REVIEW_ONLY'
base=json.loads(checked(plan['base_map_path'],plan['base_map_sha256']))['physical2112']; before={}
for name in names:
    b=(W/name).read_bytes(); before[name]={'sha256':H(b),'bytes':len(b)}
assert before==base
sources={}; new=[]
for name,row in plan['rows'].items():
    b=checked(row['path'],row['sha256']); assert len(b)==row['bytes']; sources[name]=b
    if row['before'] is None:
        try:(W/name).lstat()
        except FileNotFoundError:pass
        else:raise AssertionError('new source path already exists: '+name)
        new.append(name)
    else:assert before[name]==row['before'],name
assert len(sources)==8 and len(new)==3
for p,h in plan['evidence_inputs'].items():checked(p,h)
at=datetime.now(timezone.utc).isoformat(); out=TA/'native-execution-birth8-factory20-integration-20261117-v1'; out.mkdir(exist_ok=False)
for name,b in sources.items():(W/name).write_bytes(b)
after={}
for name in sorted(set(names)|set(new)):
    b=(W/name).read_bytes(); after[name]={'sha256':H(b),'bytes':len(b)}
assert len(after)==2115 and {n:r for n,r in after.items() if n not in sources}=={n:r for n,r in before.items() if n not in sources}
changed=[n for n in sources if before.get(n)!=after[n]]; assert len(changed)==7
mapsha=save(out/'STATIC_PHYSICAL2115_AFTER.json',{'physical2115':after,'changed_only':sorted(changed),'prior2112_map':plan['base_map_sha256'],'actual_type3':sys.argv[1],'source_c0':'fe81921ea80054f04b0ecf61b9d2e5bb00a0fe3023923e0838b446d7cf263291','physical_integration_source_only_not_a_whole_type_or_runtime_gate':True})
claim=TA/'P5_ORIGINAL_PRE_S9_RECOVERY_SOURCE3_CACHE_LEASE_20261117.json'
scope=['src/trader/sys/service/paper_service.py','src/trader/sys/service/paper_execution.py','tests/unit/service/test_default_paper_execution.py']
claimsha=save(claim,{'at':at,'before_edit':True,'owner':'RootCodex01a1d35d / recovery_source successor / win-naji SAMEPR181','custody_transfer':'NativeQuote Source4 now frozen/integrated; Root transfers only Service of those4 to recovery_source for same unfinished P5 pre-S9 task. No concurrent Service author.','scope':scope,'base_sha256':{n:after[n]['sha256'] for n in scope},'effective_scope':'SAME current P5 protected fullstartup/recovery, AMENDMENT5 E17/E19 and unchanged S9; reuse existing unchanged phaseplan/supersedingamendment preflight; no new capability/lane/Root/vault/Corewrite','proposal':'a71362591e410eb616ad22211f96f8a7c0f89459c9b744cd6de9c2e64a45d9aa','allowed':'Cache-only same genuine original quote/preview.risk/actors staged once after runtime.start+calibration+marketcontext BEFORE original unchanged S9. Original SAMEEngine.resume and actualrecords/settlementTask physically finish before restore_startup_risk; no operationalHub/admission/pairedMARKET/collect/evaluate before unchanged S9+configactivation. Retain same preview/Engine afterward; no replacementRisk/Engine/Root/Source. CREATED recovery through genuineTX1/cancellation seam, SENT remainsUNKNOWN/HELD withoutsend/release. Preservephysicalretirement/failedstart debt/clock/deadline/refusal.','held':'All Source/native/Store/financialfacts/ABIs/normalGENESISnoHubIO/fullbindings/cells/Code custody/authguards and originaloracles unchanged except minimum reviewed sequencing hooks. Source8cache/physical W frozen for actualpositive3, so author writes ONLYnewcache paths.','checks':'Sourcefreeze/wholeRAW+AST inverse of unaffected bodies/new genuinecontrols/payload selectorrequest0/Ruffformatcompile; independentintegratedbatchreview/Rootstrictnewscope thenactualLinux/native. No authorW/Git/docs/imports/runtime/type jobs.','phase5':'OPEN'})
p=W/'docs/HANDOFF.md'; old=p.read_bytes(); lines=old.decode('utf-8').splitlines(); idx=[i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s]; assert len(idx)==1
previous=lines[idx[0]]; lines[idx[0]]=f'ANSWER {at} TO ROOT / CODEX-P6 / CLAUDE: Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji. USER PRIORITY full genuine protected startup -> actual PAPER ENTRY -> durable state -> physical close -> samefilesrestart/correct recovery FIRST. Phase6 serves prerequisites;7-20PAUSED saved/actual7-9IDLE, doNOTwake. Threecontainersactuallyused9PASS/CLEAN22e/1dbf; threeheavy-bodyoverlapUNPROVEN, no retesttinycapacity. Native.3 firstfullP5turn reserved;206uses.4/.5 afteractualgates. MERGEQUEUE203DONEca17/canonicalc187 ->206activequalification ->173 ->188 ->181. Main/Rsrc/tools fencedunderP6; RootisolatedWonly. Currentphysical A4+SYSTEMR8+BirthR8+FactoryR20 SOURCE integrated fromexactoverlay8/plan271fc, map2115{mapsha}. Product Servicefd076/Execution01b7/Bootstrap247f; testsNative0fad/default574861/fullpath3c94/oldB3e4beheld/Factory6e528; originalSourcea07+StageAfd2held. SourceC0f52+0264+0756+test6d80+finiteRootfe819 retained; actualstrict3PASS{sys.argv[1]} targetsONLYlastfailedBootstrap+NativeTest+changedFactorytest, ALL8context/2115mirror+physical2112+1686tools+separateRsrc704/pth beforeafterheld. Notfreshwhole7/orgateGREEN; previousRED16be29/RED2da718 retained. ActualSourcehealthy1PASSa870, Candle52PASSd54eowncut, restoredcold1PASS/CLEANe038 on4aeb/full2593-2592held. Factoryprevious7=1PASS1FAIL5UNRUN/CLEAN3b5e: fundingPASS, coreguardfixtureCodekind warningbeforeguard; nowONLYsyncdonor6e528/sourceRootfe819/type3PASS, actualfailed6NOTRUN; nofundingreplay. NEXT actualnative.3positive3(plan73b24 actualENTRY+settingsSYSTEM+B3IOC samefilesreopen), original845/f108/public2596meta2595RAW and originalcleanup/sourceidentity; Factoryfailed6 LinuxAinparallel onlyifresourcesallow. RouteBTCETHpreflightf765 present; teardownlifetimecaveat sourceonly/noHTTPfailureclaim. PRE-S9 recovery stillUNIMPLEMENTED: proposal a713 after-S9resumeiswrong(2d63); BEFOREEDITsource3claim{claimsha} transfersServicecustodytoRecoverySource newcacheonly: SAMEgenuinepreview/risk/actors stagedonce, originalEngine.resume physicallyBEFOREunchangedS9+configACTIVATION, no earlycollect/admission/newEngine/Root/facts. RootWsource/cache8frozenforruntime. ThisIOCpositive3isbounded, normalstrategy/filled/nonflat/CREATED/SENT/midnight/all17exitobligations andHYG82+mutable5RED/defaultAdminC/pairedMARKETSource4/actualphysicalretirement remainOPEN. Fullaffected+authoritativeLinux/nativegates/integratedreview/exactmainmerges/requiredrelease+deploy/currentsharedmemory stillOPEN, no firstacceptedfullPAPER/no full5or6closure. Phase6exit11audited36aef; Core19proposal218f cache-only/notnewP5prereq, App/testAppheldunchanged. SYNCprivacyblockexplicit: normalCLIwouldGit-status1912treesincludingknown007735aliases beforefilter, NOTinvoked/noinventedLOCK_HELD;207C0970eunderP6notmerged. Roottrackedcommitsordinarypushed, ignoredcache/sharedmemorymirrorPENDING; no lockbreak/secretbody/production.2tests/RouterOS/LIVE. Nextownercontinuesactualpositive3+failed6 andpreS9implementation, thenrealremaining5/6gates/review/merge/release; no routineuserhandover.'
lines.insert(idx[0]+1,'HISTORICAL detailed checkpoint before Source8 physical integration (failures/evidence retained; current status is the ANSWER above): '+previous)
updates={
'| Phase 5 full closure |':f'| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. PhysicalA4/SYSTEM/BirthR8+FactoryR20 integrated/type3PASS{sys.argv[1][:12]}/map{mapsha[:12]}; actualnativepositive3+Factoryfailed6NEXT. PreS9source3claim{claimsha[:12]} cacheonly/SAMEEnginebeforeunchangedS9. Normalstrategy/CREATED/SENT/nonflat/all17exits/HYG/gates/IR/merges/releaseOPEN. |',
'| P5 genuine native PAPER input factory |':'| P5 genuine native PAPER input factory | RootCodex01a1d35d / postcommit_controls / win-naji; PR181 | PhysicalFactory6e528/sourceC0fe819/strict3PASS; syncdonorONLYcore_guard, external20b620peerthroughcloseheld. Actualprevious3b5e1PASS1FAIL5UNRUN preserved; ONLYfailed6/maxfail1next/nofundingreplay. |',
'| P5 default Bootstrap full protected path |':'| P5 default Bootstrap full protected path | RootCodex01a1d35d / native_quote_integrated_review / win-naji; PR181 | PhysicalBirthR8 Servicefd076/Bootstrap247f/NativeTest0fad/Fulltest3c94 +Execution01b7/Test574861; sourceC0f52/0264/0756/fe819, strictfailed2+fixture1PASS onall8context. ActualnativeENTRY/settings/B3IOCpositive3NEXT/plan73b24. ServicecustodytransferredRecoverySourceforpreS9cache3only; fullnormalstrategy/recoveryOPEN. |',
}
for prefix,value in updates.items():
    ids=[i for i,s in enumerate(lines) if s.startswith(prefix)]; assert len(ids)==1; lines[ids[0]]=value
ids=[i for i,s in enumerate(lines) if s.startswith('| P5 original pre-S9 recovery |')]; assert len(ids)<=1
row='| P5 original pre-S9 recovery | RootCodex01a1d35d / recovery_source / win-naji; PR181 | BEFOREEDITsource3claim'+claimsha[:12]+' onphysicalSource8; proposal a713 samegenuinepreview/actors+originalEngine.resume BEFOREunchangedS9, CREATEDactualTX1 andSENTUNKNOWNheld controls. Cache-onlyimplementationUNSTARTED; no earlyHub/admission/facts/newEngine. |'
if ids:lines[ids[0]]=row
else:
    anchor=next(i for i,s in enumerate(lines) if s.startswith('| P5 default Bootstrap full protected path |')); lines.insert(anchor+1,row)
h=lines.index('## ملخص للمستخدم (Arabic summary for the user)'); lines.insert(h+2,'- دُمج ربط تنفيذ PAPER وBootstrap وإصلاح الاختبار في فرع العمل بعد نجاح الفحص المحدد. التالي ثلاث حالات فعلية على حاوية الراوتر وست حالات سابقة فاشلة/غير مشغلة؛ ترتيب الاستعادة قبل S9 قيد التنفيذ. لا إغلاق لـ٥ أو٦ حتى ينجح الطريق الكامل وبقية شروط القبول.')
assert p.read_bytes()==old; p.write_bytes(('\n'.join(lines).rstrip()+'\n').encode('utf-8'))
p=W/'docs/evidence/phase-5/report.md'; old=p.read_bytes(); lines=old.decode('utf-8').splitlines(); ids=[i for i,s in enumerate(lines) if s.startswith('Current checkpoint')]; assert len(ids)==1
lines[ids[0]]=f'Current checkpoint ({at}): Phase5OPEN/noacceptedfullPAPER. PhysicalSource8integrated/plan271fc/currentmap2115{mapsha}; priorSourceC0f52/0264/0756/6d80+Rootfinitefe819 retained. Strict3PASS{sys.argv[1]} ONLY2lastfailedtypes+fixture1/all8context/2115mirror+physical2112+tools1686+separateRsrc704/pthstable; nofreshwholegate/7filePASS. OldRED16be29/RED2da718/factory3b5e1P1F5UNRUNretained; cold1e038PASS. Actualnative.3positive3+Factoryfailed6NEXT, no passedfundingreplay. PRE-S9source3beforeeditclaim{claimsha}/proposal a713 samegenuinepreview+actors/Engine.resumeBEFOREunchangedS9, newcacheonly/unimplemented. Normalstrategy/CREATED/SENT/nonflat/all17exits/HYG/authoritativegates/IR/verifiedmerges/release/deployOPEN.203MERGEDca17/206qualificationactive/207syncprivacyC0notmerged/unrestrictedSyncNOTinvoked/mirrorpending/7-20PAUSED.'
assert p.read_bytes()==old; p.write_bytes(('\n'.join(lines).rstrip()+'\n').encode('utf-8'))
p=W/'docs/spec/mistakes-ledger.md'; old=p.read_bytes(); lesson='2026-11-17 matching code kind at the original quote-return mutation: actual3b5e core_guard failed because the async donorCode was assigned to a synchronous function under Python3.14 warnings-as-errors, before the intended guard/donor0 assertions. Choose same-raise synchronous donor ONLYfor literalcore_guard; retain original asyncfunding/storealias/freevars/PY_RETURN/counter/assertions/finally/externalpeerthroughclose. No warningfilter/raiseswidening/productguardwaiver. Source6e528/Rootfinitefe819/strict3PASS; failed6runtimepending. Redundant typeguard and identityassert Optional typing repairs preserve exactnative-typeFIRST and sameactualservice close reference; oldREDsretained.'; assert lesson not in old.decode('utf-8'); assert p.read_bytes()==old; p.write_bytes((old.decode('utf-8').rstrip()+'\n\n'+lesson+'\n').encode('utf-8'))
owned=sorted(changed)+['docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md']; subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*owned],cwd=W,env=env,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*new],cwd=W,env=env,check=True)
newmeta=git('ls-files','-s','-z'); entries=[e.split(b'\t',1) for e in newmeta.split(b'\0') if e]; assert len(entries)==2596 and [n.decode('utf-8') for f,n in entries if f.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f']==['deploy/router/bootstrap.toml']
subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','feat: connect native PAPER execution and the original bootstrap child','--',*owned],cwd=W,env=env,check=True); head=git('rev-parse','HEAD').decode().strip(); tree=git('rev-parse','HEAD^{tree}').decode().strip()
receiptsha=save(out/'SOURCE_INTEGRATION.json',{'source_head':head,'source_tree':tree,'metadata_count':2596,'public_count':2595,'static_count':2115,'static2115_map_sha256':mapsha,'changed_only':sorted(changed),'files':{n:{'before':before.get(n),'after':after[n]} for n in sources},'input_join_sha256':H(plan_raw),'source_review':'fe81921ea80054f04b0ecf61b9d2e5bb00a0fe3023923e0838b446d7cf263291','actual_type3':sys.argv[1],'type_scope':'ONLYBootstrap+NativeServiceTest+changedFactorytest; all8overlays/context5; notfreshwhole7file/orgateGREEN','pre_s9_claim':claimsha,'physical_integration_source_only':True,'runtime_on_new_source':'UNRUN','phase5':'OPEN'})
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD:refs/heads/claude/p5-primary-receiver'],cwd=W,env=env,check=True); assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'integrateNativeExecutionBirthR8FactoryR20_afterStrict3PASS_claimSamePreS9Source3','source':head,'receipt':receiptsha,'claim':claimsha,'phase5':'OPEN'})+'\n')
print(json.dumps({'head':head,'tree':tree,'receipt':str(out/'SOURCE_INTEGRATION.json'),'receipt_sha256':receiptsha,'map_path':str(out/'STATIC_PHYSICAL2115_AFTER.json'),'map_sha256':mapsha,'pre_s9_claim':str(claim),'pre_s9_claim_sha256':claimsha,'remote_verified':True}),flush=True)
