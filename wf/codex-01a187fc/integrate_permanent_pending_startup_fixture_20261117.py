from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';E=R/'.cache/p5-pending-startup-fixture1-remedy-v1';D=TA/'permanent-pending-startup-fixture1-integration-20261117-v1'
HEAD='e0ed5afb27a5ee3806b4add1ab02f10f81f0dc14';TREE='6a85ea99d70dca2faa86b2828e79db8f31577918';NAME='tests/unit/service/test_default_paper_execution.py';BEFORE='5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b';AFTER='62c77f3169d9beead5e8c23821b82a409c60edc52a3f0fbae2adeaa1d9182681';PROTECTED='deploy/router/bootstrap.toml';env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env)
def read(p,h):
    b=p.read_bytes();assert sha(b)==h;return json.loads(b)
def save(n,v):
    b=json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8')
    with (D/n).open('xb') as f:f.write(b)
    return sha(b)
assert git('rev-parse','HEAD').decode().strip()==HEAD and git('rev-parse','HEAD^{tree}').decode().strip()==TREE
assert not git('status','--porcelain','--','.',':(exclude)'+PROTECTED).strip()
entries=[v.split(b'\t',1) for v in git('ls-files','-s','-z').split(b'\0') if v];assert len(entries)==2596
assert [n.decode() for m,n in entries if m.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f']==[PROTECTED]
base=read(TA/'native-execution-birth8-factory20-integration-20261117-v1/STATIC_PHYSICAL2115_AFTER.json','907f89af99de0ebef77a916fbab91a4215f50e30a4a0c074d377d3595e501b6b')['physical2115'];assert len(base)==2115 and PROTECTED not in base
def capture():return {n:{'bytes':len(b),'sha256':sha(b)} for n in base for b in [(W/n).read_bytes()]}
assert capture()==base
source=(E/'permanent/candidate'/NAME).read_bytes();assert sha(source)==AFTER and sha((W/NAME).read_bytes())==BEFORE
read(E/'SOURCE_FREEZE.json','2360f01c38536a9dffef9736ec0d505fa02478a774e82aafe24ae9df72dde895')
read(E/'independent-source-review-v1/RESULT.json','f45663837edde7607f2ea28c2006b47023fd8631af0efeb54cc0dc0682b78c42')
read(E/'WHOLE_AST_AND_RETIREMENT_PROOF.json','4c43e3823aa01dada222cac46373569c5ed462a3047c8645a9aeb2ad23f37aa5')
typed=read(R/'.cache/p5-pending-startup-composite-type1/RESULT.json','609c1501a550a04b8af26e21b34db8a39cb53c3fb1ad51c17e1b540671e2bf2a');assert typed['status']=='PASS' and typed['all_static2115_long_short_tools_metadata_identity']
assert b'_OriginalUniverseProducerObservation' not in source and b'_observe_original_universe_producers' not in source
paths=[W/'docs/HANDOFF.md',W/'docs/evidence/phase-5/report.md'];old={p:p.read_bytes() for p in paths};at=datetime.now(timezone.utc).isoformat();lines=old[paths[0]].decode('utf-8').splitlines();ids=[i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s];assert len(ids)==1;i=ids[0];s=lines[i];s='ANSWER '+at+s[s.index(' TO ROOT /'):]
s=s.replace('default574861RESTORED','default62c77PERMANENTFIX')
s+=' PERMANENTfixture62c77NOWPHYSICALONLYtest1 from574/freez2360/sourceC0f456/RuffformatcompilePASS. SameoriginalstartTaskobservation fixes19cbaNoneISNone; original27/43/owner/finallyheld, NOtemporaryobserveronW. Actualstrict609PASS appliesCOMPOSITEbd82(allinputsheld), notfreshstandaloneMypy62; current62derivedbyEXACTobserver-removalproof4c43/6851, no whole-gateclaim. QualifiedCOMPOSITEbd82 remainscacheREADY/NATIVEUNRUN; futureONEproducerdiagnosticrequiresRootnewobserverintegration/receipt/sourcepins/admission, no runtime now. R22f983 SourceC0de749+22699/latestService1d851+Execution4097+Testb278/56cases cacheonly, TYPE3UNRUN/H_STRUCTURAL_SPLITDEBTOPEN; priorf5/type293notR22credit. Old5f93universeWHYunknown/19cbaactualpendingfixturecause2e91/Factory6PASSretained/no replay. ActualRootusage97percentused3remaining, threshold98/2NOTactivated/no claimsreleased. No newlongjobs or edits afterthischeckpoint.'
lines[i]=s
for prefix,value in {
'| P5 default Bootstrap full protected path |':'| P5 default Bootstrap full protected path | RootCodex01a1d35d / postcommit_controls fixture1 +recovery_source R22 / win-naji; PR181 | PERMANENTfixture62c77physicallyintegratedONLYtest1/noobserver. C0f456/staticPASS; strict609qualifiesCOMPOSITEbd82, current62derivedexactremoval4c43/6851/notstandalonetypeclaim. CompositecacheREADY/NATIVEUNRUNrequiresfutureRootobserverintegration/admission. 19cbaNoneISNonecause2e91fixedsourceonly,5f93WHYunknown. R22f983C0de749+22699/type3UNRUN/HdebtOPEN/56casescacheonly. |',
'| P5 original pre-S9 recovery |':'| P5 original pre-S9 recovery | RootCodex01a1d35d / recovery_source / win-naji; PR181 | R22f983 Service1d851/Execution4097/Testb278/56cases SOURCEC0de749+22699cacheonly, TYPE3UNRUN/H_STRUCTURAL_SPLITDEBTOPEN. No priorf5/type293retag. Samefixturehelpercomposedseparately; Source3notphysical. |'}.items():
    ids=[i for i,s in enumerate(lines) if s.startswith(prefix)];assert len(ids)==1;lines[ids[0]]=value
h=lines.index('## ملخص للمستخدم (Arabic summary for the user)');assert lines[h+1]=='';lines[h+2]='- دُمج إصلاح تجهيز الاختبار الدائم وحده، دون المراقب المؤقت: ينتظر مهمة البدء الأصلية عند النتيجة المعلّقة ويشترط كائنًا فعليًا. نجح فحص النوع للنسخة المركّبة، والنسخة الدائمة مشتقة منها بإزالة مثبتة؛ لا ادعاء بفحص مستقل أو تشغيل جديد. نسخة R22 ما زالت في الكاش وفحصها ودين التقسيم مفتوحان. الاستهلاك ٩٧٪، لم تتحقق عتبة التوقف ٩٨٪، ولا تشغيل طويل جديد.'
handoff=('\n'.join(lines).rstrip()+'\n').encode('utf-8');lines=old[paths[1]].decode('utf-8').splitlines();ids=[i for i,s in enumerate(lines) if s.startswith('Current checkpoint')];assert len(ids)==1
lines[ids[0]]=f'Current checkpoint ({at}): Phase5OPEN. PERMANENTfixture62c77PHYSICALONLYtest1 from574/freez2360/C0f456/configuredRuffformatcompilePASS; noobserveronW. Actualstrict609PASS isCOMPOSITEbd82/all2115+longshort+tools1686/Rsrc704pthheld; permanent62derivedEXACTobserverremoval4c43/6851, no standaloneMypy62/wholegateclaim. COMPOSITEbd82cacheREADY/NATIVEUNRUN; nextONEoriginalproducerdiagnosticneedsRootfutureobserverintegration/receipt/admission, NOnewruntime. Actual19cbaPendingNoneISNonecause2e91 fixedfixtureSOURCEonly; original5f93listing/markWHYunknown,Factory6PASSretained/no replay. R22f983SourceC0de749+22699/Service1d851+Execution4097+Testb278/56casescacheonly/TYPE3UNRUN/H_STRUCTURAL_SPLITDEBTOPEN; no priorf5/type293retag. Usage97used3remaining threshold98/2NOTactivated/no claimsreleased. AllP5/P6gates/IR/merge/releaseOPEN;7-20PAUSED.'
report=('\n'.join(lines).rstrip()+'\n').encode('utf-8');assert git('rev-parse','HEAD').decode().strip()==HEAD and all(p.read_bytes()==b for p,b in old.items()) and capture()==base
assert not D.exists();D.mkdir(parents=True);save('PREWRITE.json',{'head':HEAD,'tree':TREE,'old_docs':{str(p):sha(b) for p,b in old.items()},'test_before':BEFORE,'test_after':AFTER,'type_scope':'COMPOSITEbd82ONLY; exactretirementproofcurrent62'})
(W/NAME).write_bytes(source);paths[0].write_bytes(handoff);paths[1].write_bytes(report);after=capture();assert [n for n in base if base[n]!=after[n]]==[NAME]
owned=[NAME,'docs/HANDOFF.md','docs/evidence/phase-5/report.md'];assert set(v.decode() for v in git('diff','--name-only','-z','--','.',':(exclude)'+PROTECTED).split(b'\0') if v)==set(owned)
subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*owned],cwd=W,env=env,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','test: retain original pending startup before requiring ready owner','--',*owned],cwd=W,env=env,check=True)
head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip();subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD:refs/heads/claude/p5-primary-receiver'],cwd=W,env=env,check=True);assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
assert not git('status','--porcelain','--','.',':(exclude)'+PROTECTED).strip() and capture()==after
map_sha=save('STATIC_PHYSICAL2115_AFTER.json',{'physical2115':after,'prior_map_sha256':'907f89af99de0ebef77a916fbab91a4215f50e30a4a0c074d377d3595e501b6b','changed_only':[NAME],'type_scope':'strict609COMPOSITEbd82; currentpermanent62derivedexactobserverremoval4c43/6851; no freshstandaloneMypy62'})
pin=save('SOURCE_INTEGRATION.json',{'source_head':head,'source_tree':tree,'path':NAME,'before_sha256':BEFORE,'after_sha256':AFTER,'static2115_map_sha256':map_sha,'metadata_count':2596,'public_count':2595,'static_count':2115,'temporary_observer_present':False,'source_review':'f45663837edde7607f2ea28c2006b47023fd8631af0efeb54cc0dc0682b78c42','actual_type_composite_only':'609c1501a550a04b8af26e21b34db8a39cb53c3fb1ad51c17e1b540671e2bf2a','type_candidate':'bd82ad7962a9fdc0841e05de42762233ccf7c4f025421505add157bdb0745e0b','exact_observer_removal':'4c43e3823aa01dada222cac46373569c5ed462a3047c8645a9aeb2ad23f37aa5','physical_integration_source_only':True,'runtime':'UNRUN','remote_verified':True,'phase5':'OPEN'})
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'integratePermanentPendingStartupFixtureNoObserver','head':head,'tree':tree,'receipt':pin,'phase5':'OPEN'})+'\n')
print(json.dumps({'head':head,'tree':tree,'receipt':str(D/'SOURCE_INTEGRATION.json'),'receipt_sha256':pin,'map_sha256':map_sha,'remote_verified':True}),flush=True)
