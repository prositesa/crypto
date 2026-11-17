from pathlib import Path
from datetime import datetime,timezone
import ast,hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
sha=lambda b:hashlib.sha256(b).hexdigest();env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');at=datetime.now(timezone.utc).isoformat()
def git(root,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=root,env=env)
def save(p,j):
    with p.open('xb') as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
    return sha(p.read_bytes())
assert git(W,'rev-parse','HEAD').decode().strip()=='64bb21de9bcaa71cb00da435800fa416cf7ac7bf'
D=TA/'history-value-test1-integration-20261117-v1';assert not D.exists();D.mkdir()
J=json.loads((R/'.cache/p5-history-value-test1-type/JOB.json').read_bytes());n=J['targets'][0];row=J['shadows'][n]
b=(R/'.cache/p5-history-value-test1-type/RESULT.json').read_bytes();th=sha(b);assert th=='8c0194e587b0f31ea15f98272bbc30e24804bbdf778fa597a82066daa1779835';r=json.loads(b);assert r['process_exit']==0 and r['all_static2112_long_short_tools_metadata_identity']
b=(R/'.cache/p5-candle-r7-failed2-type/RESULT.json').read_bytes();ch=sha(b);assert ch=='366c723e32dd67d6706220479cf9768355ccc78ad8cba69c9e85b02ab204ec92';cr=json.loads(b);assert cr['process_exit']==1 and cr['all_static2112_long_short_tools_metadata_identity']
p=Path(row['original_delivery_path']);F=next(p for p in p.parents if p.name=='genuine-native-paper-default-factory-r17-v1');proof=p.parents[4]/'SOURCE_PROOF_SELECTORS.json'
# Locate the immutable freeze by its named ancestor, avoiding assumed path depths.
freeze_dir=next(p for p in p.parents if p.name=='freeze-r1');proof=freeze_dir/'SOURCE_PROOF_SELECTORS.json';pb=proof.read_bytes();assert sha(pb)=='8095417af111ab2eb6a03cb1b2ce91dd6b818772c9cb73f2fc005ea67e52ecae'
pr=json.loads(pb);assert pr['whole_module_AST_inverse_only_two_triples'] and pr['whole_RAW_inverse_only_two_blocks'] and pr['fields']==['scopes','latest','financial','risk','fingerprint']
old=(W/n).read_bytes();new=p.read_bytes();assert sha(old)==row['before_sha256']=='35a22dfe7a8da42c11f7652c3b524b57aac434c635d659a80ff027ac6c0dbeaf';assert sha(new)==row['after_sha256']=='e93bc2b5ae7d7d305e3ccefba747afbd5267663a7f0862775d567d0c7fc2655a';assert new==Path(row['short_shadow_path']).read_bytes()
assert not git(W,'status','--porcelain','--',n,'docs/HANDOFF.md','docs/evidence/phase-5/report.md').strip()
(D/'BEFORE_test_native_paper_inputs.py').write_bytes(old);tmp=W/(n+'.codex-value-tmp');assert not tmp.exists();tmp.write_bytes(new);os.replace(tmp,W/n)
base=TA/'service-absence1-integration-20261117-v1/STATIC_PHYSICAL2112_AFTER.json';b=base.read_bytes();assert sha(b)=='ec1be4c8f69f8bf57e5378698d84b294f3780881094716af4922c137a9bab7ae';expected=json.loads(b)['physical2112'];expected[n]={'sha256':sha(new),'bytes':len(new)}
meta=git(W,'ls-files','-s','-z');names=[];aliases=[]
for v in meta.split(b'\0'):
    if not v:continue
    a,name=v.split(b'\t',1);name=name.decode('utf-8')
    if a.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f':aliases.append(name)
    if name.endswith('.py') or name.endswith('/py.typed') or name in ('pyproject.toml','requirements.lock','requirements-dev.lock'):names.append(name)
assert aliases==['deploy/router/bootstrap.toml'] and len(names)==2112
actual={}
for name in sorted(names):
    raw=(W/name).read_bytes();actual[name]={'sha256':sha(raw),'bytes':len(raw)}
assert actual==expected,'unowned static input changed'
mh=save(D/'STATIC_PHYSICAL2112_AFTER.json',{'physical2112':actual,'prior_source_map_sha256':'ec1be4c8f69f8bf57e5378698d84b294f3780881094716af4922c137a9bab7ae','physical_integration_source_only_not_a_whole_type_or_runtime_gate':True,'protected':'NAME/OIDmetadataonly; unread/no byte credit'})
ih=save(D/'SOURCE_INTEGRATION.json',{'at':at,'path':n,'before_sha256':sha(old),'after_sha256':sha(new),'source_freeze':'3f97769f3d2e6ab5f7c4c8c00ba351e544b0dc744e5208e0b0d135d7eaaac829','source_proof':sha(pb),'review':'Root read explicit all5 tuple/independentwrapper comparison and inverseproof; final independentintegratedbatch beforemerge remainsOPEN','actual_type1':th,'actual_healthy1_prior_RED':'8b5fb229671917fd774dd5fc0210153631204c0c38c5b3d8f49be34fff78c6b3','static2112_map_sha256':mh,'status':'WIP_TEST_ORACLE_ONLY_INTEGRATED_ACTUAL_FAILED16_FAILFAST_PENDING','phase5':'OPEN'})
proposal=F/'default-native-consumer-prerequisites-v1/current-r16-before-edit-v2/DEFAULT_NATIVE_PAPER_EXECUTION_SEQUENCE_R2.json';b=proposal.read_bytes();assert sha(b)=='52acff5d64f78ff05dfbfdb20d88a6fba71fef6f4018265b923b8a4a16900cd5';proposal_j=json.loads(b)
plan=Path(proposal_j['effective_plan']['P5']['path']);assert sha(plan.read_bytes())==proposal_j['effective_plan']['P5']['sha256']=='d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'
scope=proposal_j['literal_proposed_lease_batches']['A_minimum_primary_and_market'];assert len(scope['existing'])==2 and len(scope['new'])==2
pins={}
for name in scope['existing']:
    raw=(W/name).read_bytes();assert sha(raw)==proposal_j['source_pins'][name]['sha256'];pins[name]=sha(raw)
# Metadata only establishes that new public source names are untracked, without touching arbitrary paths.
all_names={v.split(b'\t',1)[1].decode('utf-8') for v in meta.split(b'\0') if v}
assert not set(scope['new']) & all_names
lh=save(TA/'P5_DEFAULT_NATIVE_PRIMARY_MARKET_EXECUTION4_CACHE_LEASE_20261117.json',{'at':at,'owner':'RootCodex01a1d35d / maintenance_recovery cache author / win-naji samePR181','proposal':sha(b),'plan':proposal_j['effective_plan'],'effective_scope':'Existing P5 E17/E19 defaultgaps D1/D2/D3; AMENDMENT5 E15/E18 keyless/allactualkeys, no public manual verb untilP17; same product contract, no independent capability expansion','before_edit':True,'cache_only_until_Root_qualification':True,'existing':pins,'new':scope['new'],'allowed':'Implement proposal52ac steps1-3 plus Service own execution lifetime/property, single nativeMarketHub/watch actual selected keys, SAME preview.risk actorchain and paired financial MARKET outsidecollect beforeadmission/eventcoalesced serialowner. Thin real occupancy/actual configured clock uncertainty, all original actors/guards/custody and close debt. Native unavailable statuses truthful. No test adapters/fakeACK/timestamprepair/refpairnarrowing/newTTL/caller root. New execution constructor in genuineService defining custody beforefirstuse, no late nomination.','deferred':'Bootstrap/testdefault after P6 cachejoin3freeze; Admin paperreads separatelaterclaim; do not edit store/runtime,paper_runtime,PFS,Native3932,Source4 owner5,Engine/intake/domain,App,clock,existingInputs tests,shared docs/index/Git. Any genuine necessary extra source hunk must be named beforeedit.','checks':'configuredRuff/format/compile and literalASTrequest0 controls for actualnative Hub/primary+MARKET/cancel+retire/foreigndonation/allkeys; Rootstrictcurrentcontext and originalLinux only. Sourceauthorship isnotruntimeacceptance; preserve all existingasserts/sourcefailures; finalintegratedreview andwholegates beforemerge.','phase5':'OPEN'})
for root in (W,R):
    p=root/'docs/HANDOFF.md';oldb=p.read_bytes();ls=oldb.decode('utf-8').splitlines();ix=[i for i,s in enumerate(ls) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s];assert len(ix)==1
    line=ls[ix[0]];line=line.replace('Rootclaims TEST1 explicitall5valueno-write+distinctwrapper repair 7ef0560873488c53bfa7713dcf4b05496e7780e2b94c7ff3b4959e2f1751716f cacheonly at234+same885; Store identity/copyrefusal unchanged.','TEST1 valueoracle e93bc2 physicallyINTEGRATED_THIS_COMMIT receipt'+ih[:12]+'/map'+mh[:12]+'/typePASS8c0194, sourcefreeze3f977/proof8095; exacttwoasserts/all5fields+distinctwrappers/Storeidentityheld; finalintegratedreviewdebtOPEN.')
    line=line.replace('R7typed2freeze37da/allother3held ready; Rootfailed2strictnext thenphysical5/actual68.','ActualR7failed2strictRED4/2files '+ch[:12]+' allcontextheld; R8authorfixesONLY typedrefinement/capturedcallable andnativeclasscomparison, other3held; producerphysical/runtime68pending.')
    line+=' DEFAULT IMPLEMENTATION BEFOREEDIT '+at+': Root/maintenance_recovery owns CACHE4 executionlease'+lh+' from actualreadproposal52ac/P5planCURRENTd89bdc11 AMENDMENT5 E17/E19. ExistingServiceb197+test23bce, newpaper_execution.py+test_default_paper_execution.py; implement SAMEpreview.risk nativehub/primary/pairedMARKET seriallifetime now. No BootstrapuntilP6freeze/Adminuntilclaim/no PFS/Store/Runtime/Native/App changes. NEXT actualpreviousfailed16failfast healthyfirst then15 onnewfrozenSource; no originalpassed7replay. CandleR8typesnext; RootP5Docker0beforeSTART.'
    ls[ix[0]]=line
    for i,s in enumerate(ls):
        if s.startswith('| P5 genuine native PAPER input factory |'):ls[i]='| P5 genuine native PAPER input factory | RootCodex01a1d35d / win-naji; PR181 | Factory9/fixture35a22/Serviceb197 held; TEST1all5DATA+distinctwrapperse93bc PHYSICALLY_INTEGRATED_THIS_COMMIT receipt'+ih[:12]+'/type8c0194/map'+mh[:12]+'. Latestactualhealthy1RED8b5f preserved; nextpreviousfailed16 healthyfirst failfast, nooldpassed7replay/wholeGREEN. |'
        elif s.startswith('| P5 original candle observation producer |'):ls[i]='| P5 original candle observation producer | RootCodex01a1d35d / postcommit_controls / win-naji; PR181 | ActualR7failed2 RED4/2files366c723e/all2112contextheld, priorR6RED7 retained. R8cachetypingonly authorRUNNING/currentfull8/sourceC01c949; held3fd2/0a65/504 andall68selectors. Physical/runtime68pending/fullacceptanceOPEN. |'
        elif s.startswith('| Phase 5 full closure |'):ls[i]='| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. TEST1valueoraclee93bc/type8c0194 integrated, previousfailed16actualpending. CandleR8typingfix/68runtimepending; HYGactual82+mutable5RED. Defaultprimary+MARKET CACHE4 implementationclaimed'+lh[:12]+' now; BootstrapP6join/Adminread/firstPAPER/Source4/union19/all17exits/fullgates/ARM/batch/merges/releaseOPEN. |'
    row='| P5 default native primary and MARKET execution | RootCodex01a1d35d / maintenance_recovery cache author / win-naji; PR181 | CACHE4 BEFOREEDIT lease'+lh[:12]+' proposal52ac/currentplan d89 AMENDMENT5. ExistingServiceb197+test23bce/newexecution+test only; samepreview.risk actors, originalhub/allkeys, pairedMARKET outsidecollect/serialcancelretire. Bootstrap waitsP6freeze/Adminseparate; no product/runtime acceptance yet. |'
    rows=[i for i,s in enumerate(ls) if s.startswith('| P5 default native primary and MARKET execution |')]
    if rows:assert len(rows)==1;ls[rows[0]]=row
    else:ls.insert(next(i for i,s in enumerate(ls) if s.startswith('| P5 genuine native PAPER input factory |'))+1,row)
    # Replace Root's immediately superseded summary, preserving other owners' updates.
    for i,s in enumerate(ls):
        if s.startswith('- المرحلة٥: تجاوز الاختبار رفض التهيئة'):ls[i]='- المرحلة٥: دُمج تصحيح مقارنة السجلات بعد نجاح فحص الأنواع؛ تشغيل الحالات الفاشلة هو التالي. بدأ تنفيذ ربط PAPER الافتراضي بمصدره ومحرك قراره وMARKET الأصلي. إصلاح أنواع مصدر الشموع مستمر، والقبول الكامل باقٍ.';break
    assert p.read_bytes()==oldb;p.write_bytes(('\n'.join(ls)+'\n').encode('utf-8'))
    p=root/'docs/evidence/phase-5/report.md';oldb=p.read_bytes();ls=oldb.decode('utf-8').splitlines();ix=[i for i,s in enumerate(ls) if s.startswith('Current checkpoint')];assert len(ix)==1;ls[ix[0]]='Current checkpoint ('+at+'): Phase5 OPEN. TEST1all5DATA+distinctwrapper e93bc/typePASS8c0194 physicallyintegratedTHIS_COMMIT receipt'+ih+'/2112map'+mh+'; Store/custodyunchanged; actualRED8b5f preserved/nextfailed16failfast healthyfirst. CandleR7strictRED4/2files366c723e/currentcontextheld; R8cachetypingonlyfixing/other3+68selectorsheld, no physical/runtimeacceptance. Defaultnativeprimary+MARKET CACHE4lease'+lh+' nowfromproposal52ac/currentP5pland89 AMENDMENT5; samepreview.risk/originalhub/allkeys/serialfinancialowner beforeadmission outsidecollect, no BootstrapuntilP6freeze/no StorePFSNative edits. HYGactual82+mutable5/defaultBootstrap/Admin/firstPAPER/Source4/union19/all17exits/fullLinux+ARMgates/batch/merges/releaseOPEN.';assert p.read_bytes()==oldb;p.write_bytes(('\n'.join(ls)+'\n').encode('utf-8'))
    files=[n,'docs/HANDOFF.md','docs/evidence/phase-5/report.md'] if root==W else ['docs/HANDOFF.md','docs/evidence/phase-5/report.md']
    subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*files],cwd=root,env=env,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','test: compare native read values and start default PAPER composition','--',*files],cwd=root,env=env,check=True)
    print('COMMIT',root,git(root,'rev-parse','HEAD').decode().strip(),flush=True)
save(D/'COMMITTED_SOURCE.json',{'source_head':git(W,'rev-parse','HEAD').decode().strip(),'source_tree':git(W,'rev-parse','HEAD^{tree}').decode().strip(),'main_pointer_commit':git(R,'rev-parse','HEAD').decode().strip(),'integration_receipt':ih,'static_map_sha256':mh,'defaultexecution4lease':lh})
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'integrate_valueoracle1_preserveCandleR7RED_claimdefaultnativeexecution4','integration':ih,'type1':th,'candleR7RED':ch,'defaultlease':lh,'phase5':'OPEN'})+'\n')
print('INTEGRATION',ih,'MAP',mh,'DEFAULTLEASE',lh,flush=True)
