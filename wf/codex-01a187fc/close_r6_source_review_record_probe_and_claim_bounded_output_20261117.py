from pathlib import Path
from datetime import datetime,timezone
import difflib,hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
sha=lambda b:hashlib.sha256(b).hexdigest();xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p));env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=W,env=env)
def save(p,j):
    with xp(p).open('xb') as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
    return sha(xp(p).read_bytes())
assert git('rev-parse','HEAD').decode().strip()=='2ec649940bca41f840fb336254210510e9834ec1'
aliases=[]
for v in git('ls-files','-s','-z').split(b'\0'):
    if not v:continue
    fields,n=v.split(b'\t',1);assert fields.split()[2]==b'0'
    if fields.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f':aliases.append(n.decode('utf-8'))
assert aliases==['deploy/router/bootstrap.toml']
j=json.loads((R/'.cache/p5-candle-r8-failed2-type/JOB.json').read_bytes());p=Path(j['shadows']['src/trader/marketdata/candle_store.py']['original_delivery_path']);C=next(p for p in p.parents if p.name=='clock-publication-remedy-v1');G=C/'genuine-quote-statistics-producer-r14-v1/default-native-primary-market-execution-a-v1'
frozen={}
for rev,h in [('r5','fab6544cbffa26eccfd8ae70c9197f1c9967f7511acc4b5da905707b520e6e89'),('r6','12f5a13f1126339367ed4030227ef5c2d4181f04b3b89d5d353fe1215112a026')]:
    b=xp(G/f'final-{rev}/SOURCE_FREEZE.json').read_bytes();assert sha(b)==h
    f=json.loads(b);rows={}
    for row in f['files']:
        n=row['logical_path'];b=xp(Path(f['delivery'])/n).read_bytes();assert sha(b)==row['sha256'];rows[n]=b
    assert len(rows)==4;frozen[rev]=rows
assert set(frozen['r5'])==set(frozen['r6'])
targets=['src/trader/sys/service/paper_execution.py','src/trader/sys/service/paper_service.py','tests/unit/service/test_default_paper_execution.py']
patch=''
for n in targets:
    patch+=''.join(difflib.unified_diff(frozen['r5'][n].decode('utf-8').splitlines(keepends=True),frozen['r6'][n].decode('utf-8').splitlines(keepends=True),fromfile='a/'+n,tofile='b/'+n))
b=xp(G/'final-r6/TYPING_R6.patch').read_bytes();assert sha(b)=='d0d5c7cc9e0090774e650068325aff303b8a365a660d5b0b592e87e30d28eb76' and patch.encode('utf-8')==b
oldtest='tests/unit/service/test_native_paper_service.py';assert frozen['r5'][oldtest]==frozen['r6'][oldtest]
at=datetime.now(timezone.utc).isoformat();review=G/'independent-root-typing-r6-review-v1';xp(review).mkdir(exist_ok=False)
review_sha=save(review/'RESULT.json',{'at':at,'reviewer':'RootCodex01a1d35d independent of A4author','status':'CLOSED0_SOURCE_TYPING_DELTA_ONLY','source_freeze':'12f5a13f1126339367ed4030227ef5c2d4181f04b3b89d5d353fe1215112a026','whole_RAW_diff_independently_regenerated_exact':True,'patch_sha256':sha(b),'findings':[],'reason':['Native list literal retains SAME cleanup_guard; all5 live code/globals/closure/default/kwdefaults reads and short-circuit order remain. No new global callable lookup or product callback.','Service checker_candidate rename changes no value/lookup/flow.','Test fresh native ownmapping read after actual successful restore retains all original type/identity/preview asserts; no earlier None inference reused.','Clean fourth test RAW held; changes are finite typing repair only, not restart implementation.'],'prior_review':'R5residual6cee9fd8 and independentR4testbde6c2e6 retained for unchangedcode','actual_types':'UNRUN onR6; R5RED5 019ff and original102 preserved','runtime':False,'phase5':'OPEN'})
N=R/'.cache/p5-candle-observer-r3-healthy1/DIAG-P5-CANDLE-OBSERVER-R3-HEALTHY1-A'
for name,h in [('ROOT_ACTUAL_RESULT.json','a1afb668ab9db808faa187a49142606d57db01b7d221266b0fa7f58ecad385c6'),('OBSERVER_DIAGNOSTIC_LIMIT.json','a8c173faff27db9d98bd30afdfad38292f2cc36d64729ad2b50f06fd47e113e1')]:assert sha((N/name).read_bytes())==h
claim=TA/'P5_CANDLE_OBSERVER_BOUNDED_OUTPUT_TEST1_CACHE_ADDENDUM_20261117.json'
claim_sha=save(claim,{'at':at,'before_edit':True,'owner':'RootCodex01a1d35d / postcommit_controls / win-naji samePR181','path':'tests/unit/ctl/test_stage_a_wiring.py','physical_before':'24f5528f42e64967fa2f2acfefd8ecc728342b743bc71a754c75367934ddc89d','base_cache_freeze':'3ed00c2cc254c7a4823e3f813a8fc806873429e621b5a4c280985dab32af07e0','actual_diagnostic':'a1afb668ab9db808faa187a49142606d57db01b7d221266b0fa7f58ecad385c6','actual_output_limit':'a8c173faff27db9d98bd30afdfad38292f2cc36d64729ad2b50f06fd47e113e1','reason':'Actual original Linux failed1/CLEAN; pytest rewrites assertion tuple to six rows plus literal ellipsis, hiding later sameCode branches. Full underlying logfile cannot recover unprintedrows. Exact18-arm predicate remainsUNKNOWN; no Sourceguard repair is yet justified.','allowed':'CACHEONLY observation output fix: emit atmost32 already-collected primitive metadata rows through one explicit bounded diagnostic line AFTER monitoring masks/callbacks/tool restoration. Capture native emitter/representation functions before subject await. No new Source/Store/Root/getter/clock/work/Task calls, no frame/locals or subject-value re-evaluation. Preserve original subject exception/assertions/firstdeadline/await/task even if diagnostic emission fails; failure to emit is UNKNOWN, never pass. Keep conditional later-sameCode branch semantics and current event controls. No new files outside cache/test1 scope.','checks':'Ruffformatcompile/RAW inverse/all47oldtestAST/selectors/request0 then RootchangedONE stricttypes and ONE meaningful original Linuxprobe after output fix; no54/68replay or acceptanceupgrade','phase5':'OPEN'})
p=W/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines();ix=[i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s];assert len(ix)==1;s=lines[ix[0]]
a=s.index('CURRENT FINITE REPAIRS');b=s.index('DEFAULT EXECUTION A4:',a)
s=s[:a]+f'CURRENT FINITE REPAIRS: observer R3physical24f552/typePASSb6abb/IRab3 actualONEhealthyLinux=0PASS1FAIL/CLEAN a1afb668, source2ec649/tree8db2/2593metadata+2592publicRAW held/cleanupcorrect. ExactSource.context4241 originalrefusal confirmed. Pytest rewrites bounded32trace tofirst6rows+ellipsis; allshownfirst-propagationbranchNone, exact18-armcause UNKNOWN. Output-limit a8c173fa preserved. Before-edit test1cache outputaddendum{claim_sha}: samecollected≤32primitive rows emit aftercomplete monitoring restoration, preserve actualsubjecterror/oracles, no product/getter/frame/re-eval; samepostcommitowner nextthenONEmeaningfulprobe/no54/68replay. '+s[b:]
a=s.index('SameownerR6 narrow repair next');b=s.index('Fullpath Bootstrap3',a)
s=s[:a]+f'R6typingrepair cache12f5a13f/execution508ed65f/Serviceb99a6cb5/newtest49e536d9/heldold4a81 now independentRootCLOSED0{review_sha}, full4RAW/sourcepatch regeneratedexact/42casesheld; failed3types NEXT oncurrentphysical2112map6f2d (StageAdiagonlychanged). No runtime/physical A4 acceptance. Genuine defaultrestart ordering OPEN: after-S9 engine.resume proposal62a67 may be too late because original paper_recovery rejects unresolved flat rows before A4ownerexists; author must prove originalgenuine sequencing, no S9guardwaiver/fake completion or privateengine extraction. '+s[b:]
s=s.replace('implementation notyetstarted','implementationcacheWIPcheckpoint3ab1d511e/5controls (IOCterminal-only notfullnormalpath), originalconstructorfirst-caller custody andactualCREATED/SENT/nonflat restart remainunqualified')
s=s.replace('NEXT launch ONE original healthy Source diagnostic on physicalR3, preserveactualRED5 and fixexactfailed3, implement actual Bootstrap path','NEXT fix proven diagnostic-output truncation thenONEoriginalprobe; R6failed3types; finish genuine full default path/restore order')
lines[ix[0]]=s
rows={
'| P5 original candle observation producer |':f'| P5 original candle observation producer | RootCodex01a1d35d / postcommit_controls / win-naji; PR181 | R3physical24f552/typeb6abb/IRab3 actualONE0P1F/CLEANa1afb668; full2593/2592held/cleanup. Source4241 confirmed, first6trace rowsNone/pytestellipsis hides laterbranch; causeUNKNOWN/outputlimita8c173fa. Beforeedit output-onlytest1claim{claim_sha[:12]} thenONEprobe; no sourceguardwaiver or54replay. |',
'| P5 default native primary and MARKET execution |':f'| P5 default native primary and MARKET execution | RootCodex01a1d35d / maintenance_recovery / win-naji; PR181 | R5actualRED5 019ff+prior102 retained. R6cache12f5/508ed65f/b99a6cb5/49e536d9/held4a81,42cases, RootindependentCLOSED0{review_sha[:12]}; strictfailed3 NEXT/newbase6f2d. Restartproposal62a67 afterS9 orderingUNPROVEN (unresolvedrows canrefuseearlier); no resume implementation or physicalacceptance. |',
'| P5 default Bootstrap full protected path |':'| P5 default Bootstrap full protected path | RootCodex01a1d35d / native_quote_integrated_review cache author / win-naji; PR181 | Cache3checkpoint-r3ab1d511e, actualBootstrapstart_execution beforeREADY/fixedfirstdeadline/5controls (IOC-expiry terminalrestart only). Oldteste4beheld; noMypy/runtime/normalGTC orfilled/working/CREATED/SENT fullrecoveryacceptance. Original earlycaller/childcustody remains WIP; no fakeRoot/newregistry/privateengineextract. |',
}
for prefix,replacement in rows.items():
    found=[i for i,s in enumerate(lines) if s.startswith(prefix)];assert len(found)==1,prefix;lines[found[0]]=replacement
h=lines.index('## ملخص للمستخدم (Arabic summary for the user)')
summary='- استُخدمت الحاويات الثلاث ونجحت٩ اختبارات مع تنظيف كامل؛ دمج محددها لم يكتمل. بقيت٥ ملاحظات أنواع في تنفيذ PAPER وإصلاحها المحدود اجتاز مراجعة المصدر وينتظر الفحص. اختبار المصدر أثبت رفض٤٢٤١، لكن pytest اختصر تفاصيل التشخيص؛ يُصلح إخراجها فقط. اختبار إعادة التشغيل الأولي محدود بأمر IOC منتهي، فلا يُعد قبولًا للطريق الكامل أو استعادة الأوامر المفتوحة.'
for i in range(h+1,min(h+8,len(lines))):
    if lines[i].startswith('- استُخدمت الحاويات الثلاث'):lines[i]=summary;break
else:lines.insert(h+2,summary)
assert p.read_bytes()==old;p.write_bytes(('\n'.join(lines).rstrip()+'\n').encode('utf-8'))
p=W/'docs/evidence/phase-5/report.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines();ix=[i for i,s in enumerate(lines) if s.startswith('Current checkpoint')];assert len(ix)==1
lines[ix[0]]=f'Current checkpoint ({at}): Phase5 OPEN/fullnormaldefaultpath priority. R3ONEhealthyLinux0P1F/CLEANa1afb668 source2ec649/full2593metadata2592publicRAWheld/cleanup; originalSource4241refusal, exact18-armcauseUNKNOWN because pytest truncatescollectedrowsa8c173fa. Output-onlybeforeeditclaim{claim_sha} thenONEmeaningfulprobe, no guardrelaxation/replay54. A4actualR5RED5 019ff/prior102 retained; R6typing12f5 sourceRootIR{review_sha} CLOSED0/fullRAWdiffexact/42cases, failed3types nextcurrentbase6f2d. BootstrapcacheWIPab1d5/5controlsIOC-expiryterminal-only notnormal/filled/working/CREATED/SENT recovery; originalS9/resumeordering andearlyconstructorchildcustodyOPEN. Native3target9PASS/cleanup/OOM0; strict3waybodyoverlapUNPROVEN. PR203gateGREEN/PGactive/mainhold;206currentPG/affectedA+B/IR/dependency+verifiedmergeOPEN. 7-20PAUSED; all17exits/HYG82+5/defaultC/finalgates/review/merges/releaseOPEN.'
assert p.read_bytes()==old;p.write_bytes(('\n'.join(lines).rstrip()+'\n').encode('utf-8'))
owned=['docs/HANDOFF.md','docs/evidence/phase-5/report.md'];subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*owned],cwd=W,env=env,check=True);subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','docs: preserve the original probe and qualify the finite typing repair','--',*owned],cwd=W,env=env,check=True)
head=git('rev-parse','HEAD').decode().strip();subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD:refs/heads/claude/p5-primary-receiver'],cwd=W,env=env,check=True);assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'record_actual1_sourceprobe_ellipsis_limit_independentR6review_output1claim','source':head,'review':review_sha,'output_claim':claim_sha,'phase5':'OPEN'})+'\n')
print(json.dumps({'head':head,'review':review_sha,'output_claim':claim_sha,'remote_verified':True}),flush=True)
