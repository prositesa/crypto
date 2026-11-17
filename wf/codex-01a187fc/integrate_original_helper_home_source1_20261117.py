from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';sha=lambda b:hashlib.sha256(b).hexdigest();xp=lambda p:Path(str(p) if str(p).startswith('\\\\?\\') else '\\\\?\\'+str(p));env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=W,env=env)
def save(p,j):
    with xp(p).open('xb') as f:f.write(json.dumps(j,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8'))
    return sha(xp(p).read_bytes())
assert git('rev-parse','HEAD').decode().strip()=='06df2260cb226aef3ccda8058334c2e7f65a040b'
meta=git('ls-files','-s','-z');names=[];aliases=[]
for v in meta.split(b'\0'):
    if not v:continue
    f,n=v.split(b'\t',1);n=n.decode('utf-8');assert f.split()[2]==b'0'
    if f.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f':aliases.append(n)
    if n.endswith('.py') or n.endswith('/py.typed') or n in ('pyproject.toml','requirements.lock','requirements-dev.lock'):names.append(n)
assert aliases==['deploy/router/bootstrap.toml'] and len(names)==2112
raw=(TA/'candle-observer-r4-test1-integration-20261117-v1/STATIC_PHYSICAL2112_AFTER.json').read_bytes();assert sha(raw)=='3e8cf62d77ddfffdc79bf7c7cb821c42c60952391c4838e6c8eedd02232a3cd1';base=json.loads(raw)['physical2112'];before={}
for n in names:
    assert n!='deploy/router/bootstrap.toml';b=(W/n).read_bytes();before[n]={'sha256':sha(b),'bytes':len(b)}
assert before==base
j=json.loads((R/'.cache/p5-source-imported-helper-home-r1-type/JOB.json').read_bytes());n='src/trader/admin/ctl/market_source.py';row=j['shadows'][n];p=Path(row['original_delivery_path']);D=p.parents[5];assert D.name=='source-remedy-home-r1-v1';source=xp(p).read_bytes();assert sha(source)=='a07cf40e0deb6d82af7a1d2aee6c8d1b6a233a3796169796e8329e9d49ba026b'
C=next(p for p in p.parents if p.name=='clock-publication-remedy-v1');O=C/'genuine-native-paper-default-factory-r17-v1/default-bootstrap-b3-v1'
for p,h in [(D/'SOURCE_FREEZE.json','38502f0d4a88eb59fdaf32480eb59548358b763a30845ac54e29a18849d9896c'),(D/'independent-source-home-review-r1-v1/INDEPENDENT_SOURCE_HOME_REVIEW.json','4b93fe0373b290b9445bd860d9f05aedc0a86a405a4fc710222a623db36f34e1'),(R/'.cache/p5-source-imported-helper-home-r1-type/RESULT.json','8681ba138c5e84112270bd9c8a00faf079ae9c1adea45c2702c91b1bc890e431')]:assert sha(xp(p).read_bytes())==h
v=json.loads((R/'.cache/p5-source-imported-helper-home-r1-type/RESULT.json').read_bytes());assert v['process_exit']==0 and v['all_static2112_long_short_tools_metadata_identity']
birthreview=list(xp(O).rglob('independent-residual-review-r4/RESULT.json'));assert len(birthreview)==1;assert sha(birthreview[0].read_bytes())=='b5b6cdf0e1d65cc9f3507d979bf0b59d071277e713ce08b6fa4724645375fa0e'
at=datetime.now(timezone.utc).isoformat();out=TA/'source-imported-helper-home1-integration-20261117-v1';out.mkdir(exist_ok=False)
assert before[n]['sha256']=='f2ff92b46ea4c376096ca627e5ffe9b31a38ee47528a483030e850585d5d75da';(W/n).write_bytes(source);after={}
for name in names:
    b=(W/name).read_bytes();after[name]={'sha256':sha(b),'bytes':len(b)}
assert {k:v for k,v in after.items() if k!=n}=={k:v for k,v in before.items() if k!=n}
mapsha=save(out/'STATIC_PHYSICAL2112_AFTER.json',{'physical2112':after,'changed_only':[n],'physical_integration_source_only_not_a_whole_type_or_runtime_gate':True,'prior_map':'3e8cf62d77ddfffdc79bf7c7cb821c42c60952391c4838e6c8eedd02232a3cd1','actual_type1':'8681ba138c5e84112270bd9c8a00faf079ae9c1adea45c2702c91b1bc890e431'})
p=W/'docs/HANDOFF.md';old=p.read_bytes();ls=old.decode('utf-8').splitlines();ix=[i for i,s in enumerate(ls) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s];assert len(ix)==1;s=ls[ix[0]];a=s.index('CURRENT FINITE REPAIRS');b=s.index('DEFAULT EXECUTION A4:',a)
s=s[:a]+f'CURRENT FINITE REPAIRS: exactimported-helperhome Source1 physicallya07cf40e/freez38502/independent4b93CLOSED0/strictSource1PASS8681(all2112+longshadow+tools+Githeld). Newstatic2112map{mapsha}; StageA97493/47oldfunctions101cases/observeroutputheld. Fixretainsall20SourcealiasIS+codeIS andeachoriginaldefiningglobalsISatgenuinecompletion, full8 sibling/allotherguards/publicABIsunchanged. OriginalR4ONE0P1F/CLEAN66e85/actualarm14trace12d45/FACTS0e129 andprior54historyfailures retained. NEXT actualONEsameoriginalhealthyLinux FIRST toqualifycure, no54/68replay or wholepass yet. '+s[b:]
s=s.replace('integratedIRab046 OPEN3 (newlen/any/zipbeforeprimitivefence; postoriginalinit child_row dispatchbeforeexternalFncheck; positive-selectorarity). NativeQuoteownerrepairsame4;','historicalIRab046OPEN3 fixedincrementally; currentBirth4R4freeze644582/currentpacketb13e88 residualIRb5b6OPEN1: postinitnative_any/len/zip rereadmutableclosurecells beforechecking, actualnative_anycell donorcanrun. Sameownerfixmustholdnatives+expectedroles inFASTlocals beforectorcallbacks andguardownfullcellvaluesbeforepostdispatch; oldprimitiveorder/arityclosed. ')
s=s.replace('NEXTfixprovenSourceimporteddefininghome thenONEoriginalprobe','NEXTONEoriginalhealthyprobeonphysicalSourcea07cf')
ls[ix[0]]=s
rows={
'| Phase 5 full closure |':f'| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. PhysicalSourcea07cf/homefix38502/sourceIR4b93/typePASS8681/currentmap{mapsha[:12]}; actualONEhealthyLinux NEXT. SYSTEMR8IR0264CLOSED0/typesruntimeUNRUN; Birth4R4IRb5b6OPEN1 mutableclosureprimitivepostctor; preS9/normalstrategy/nonflat/CREATED/SENT/all17exits/HYG82+5/defaultC/finalgates/review/merges/releaseOPEN. |',
'| P5 original candle observation producer |':f'| P5 original candle observation producer | RootCodex01a1d35d / postcommit_controls / win-naji; PR181 | PhysicalSourcea07cf/freez38502/IR4b93/typePASS8681/newmap{mapsha[:12]}, StageA97493held. Correctoriginalimporteddefininghome withSourcealias/Code/full8guards20names; actualfailedtrace66e85/FACTS0e129 preserved. ONEsamehealthyLinux FIRST; notcureduntilactualresult/no54replayyet. |',
'| P5 default Bootstrap full protected path |':'| P5 default Bootstrap full protected path | RootCodex01a1d35d / native_quote_integrated_review / win-naji; PR181 | CurrentBirth4R4freeze644582/packetb13e88, residualIRb5b6OPEN1 sameboundary: nativeprimitiveclosurecellreadafterctor beforeguard. Copyauthnatives/expectedroles toactualframebeforecallback+postcellguard; initialIRab0463olderclosedpartly/retained. ServicecustodyexclusiveNativeQuote; types/runtimeUNRUN, preS9fullrecoveryOPEN. |',
}
for prefix,v in rows.items():
    found=[i for i,s in enumerate(ls) if s.startswith(prefix)];assert len(found)==1,prefix;ls[found[0]]=v
h=ls.index('## ملخص للمستخدم (Arabic summary for the user)');summary='- أُصلح خطأ موطن الدالة المستوردة في المصدر الفعلي، واجتاز مراجعة المصدر وفحص الأنواع؛ التالي اختبار الإقلاع الصحي الواحد أولًا. ربط SYSTEM اجتاز مراجعة المصدر، وبقيت ملاحظة واحدة محددة في ربط Bootstrap قيد الإصلاح. الحاويات الثلاث جُرّبت بنجاح٩ اختبارات؛ دمج المحدِّد والطريق الكامل والمرحلة٥ ما زالا مفتوحين.'
for i in range(h+1,min(h+8,len(ls))):
    if ls[i].startswith('- ثبت خطأ المصدر'):ls[i]=summary;break
else:ls.insert(h+2,summary)
assert p.read_bytes()==old;p.write_bytes(('\n'.join(ls).rstrip()+'\n').encode('utf-8'))
p=W/'docs/evidence/phase-5/report.md';old=p.read_bytes();ls=old.decode('utf-8').splitlines();ix=[i for i,s in enumerate(ls) if s.startswith('Current checkpoint')];assert len(ix)==1;ls[ix[0]]=f'Current checkpoint ({at}): Phase5OPEN. Physical Source1a07cf correcthelddefininghome/freez38502/IR4b93/typePASS8681/all2112held/newmap{mapsha}; all20aliasIS+codeIS+globalsIShome/full8/publicABI retained, StageA97493RAWheld. FirstactualhealthyLinux NEXT/no old54or68replay yet; prior66e85+arm14FACTS0e129 retained, no behavioralcureclaim. SYSTEMR8IR0264CLOSED0/currenttypesruntimeUNRUN. Birth4R4residualIRb5b6OPEN1 mutableclosed-native primitiveafterconstructorreturn (oldab046preserved); sameownerfixnext. PreS9read-onlya713 noimplementation/normalstrategy+nonflat+CREATED+SENT/all17exits/HYG82+5/defaultC/finalgates/review/merges/releaseOPEN. Native9PASScleanup;203PGsactive/206formalqualificationandverifiedmergepending;7-20PAUSED.';assert p.read_bytes()==old;p.write_bytes(('\n'.join(ls).rstrip()+'\n').encode('utf-8'))
p=W/'docs/spec/mistakes-ledger.md';old=p.read_bytes();s=old.decode('utf-8').rstrip();lesson='2026-11-17 imported helper defining home: actualSource4241/CLEAN66e85 branch14 plus staticFACTS0e129 proved SourceR2 added original imported _market_blocked to a local-helper census, then demanded its __globals__ be the importing Source namespace. That rejects the genuine function unconditionally. Capture each original defininghome at the same originalcompletion; retain separate importingnamespace aliasIS, originalCodeIS andglobalsIShome/full8 checks. Sourcea07cf/sourceIR4b93/typePASS8681; runtimecureUNRUN untilonehealthyoriginalprobe. Neverdropimportedhelpers or relaxglobal/Code checks tofixthis mismatch. Sourcepathscome fromexisting frozenJOB/rg, not memoryguesses.';assert lesson not in s;assert p.read_bytes()==old;p.write_bytes((s+'\n\n'+lesson+'\n').encode('utf-8'))
owned=[n,'docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md'];subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*owned],cwd=W,env=env,check=True);subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','fix: retain the original defining home of imported market helpers','--',*owned],cwd=W,env=env,check=True);head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
receipt={'source_head':head,'source_tree':tree,'path':n,'before_sha256':'f2ff92b46ea4c376096ca627e5ffe9b31a38ee47528a483030e850585d5d75da','after_sha256':sha(source),'source_freeze':'38502f0d4a88eb59fdaf32480eb59548358b763a30845ac54e29a18849d9896c','actual_type1':'8681ba138c5e84112270bd9c8a00faf079ae9c1adea45c2702c91b1bc890e431','independent_review':'4b93fe0373b290b9445bd860d9f05aedc0a86a405a4fc710222a623db36f34e1','static2112_map_sha256':mapsha,'physical_integration_source_only':True,'actualhealthy1':'UNRUN','canonical_publication_hold':True};rh=save(out/'SOURCE_INTEGRATION.json',receipt)
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD:refs/heads/claude/p5-primary-receiver'],cwd=W,env=env,check=True);assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'integrateactualSourceimportedhomefix1_independentC0_typePASS_recordBirth4residualopen','source':head,'receipt':rh,'phase5':'OPEN'})+'\n')
print(json.dumps({'source_head':head,'source_tree':tree,'receipt':str(out/'SOURCE_INTEGRATION.json'),'receipt_sha256':rh,'static2112_map':mapsha,'remote_verified':True}),flush=True)
