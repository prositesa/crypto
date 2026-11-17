from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,os,subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/wf_716d3a0b-6d1-1';TA=R/'.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113';D=TA/'pending-startup-fixture-claim-docs-20261117-v1'
HEAD='aec321affc12e3391a735763820bb9d924e2d699';TREE='b8063030d9bd561dd89c29b36cd15c4039c1e25b';PROTECTED='deploy/router/bootstrap.toml';env=dict(os.environ,GIT_OPTIONAL_LOCKS='0');sha=lambda b:hashlib.sha256(b).hexdigest()
def git(*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=W,env=env)
def check(path,pin):
    raw=path.read_bytes();assert sha(raw)==pin;return json.loads(raw)
def save(name,value):
    raw=json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8')
    with (D/name).open('xb') as f:f.write(raw)
    return sha(raw)
assert git('rev-parse','HEAD').decode().strip()==HEAD and git('rev-parse','HEAD^{tree}').decode().strip()==TREE
assert not git('status','--porcelain','--','.',':(exclude)'+PROTECTED).strip()
entries=[v.split(b'\t',1) for v in git('ls-files','-s','-z').split(b'\0') if v];assert len(entries)==2596
assert [n.decode() for m,n in entries if m.split()[1]==b'007735c8c2f6a76bc7e5788597dbf8b32228b47f']==[PROTECTED]
claim_path=TA/'P5_PENDING_STARTUP_FIXTURE_TEST1_CACHE_LEASE_20261117.json';claim=check(claim_path,'845152adfa407dd25b56b99ccc54fbda7bc1f299fe2e7df17684757566484784')
assert claim['status']=='PREPARED_PENDING_HANDOFF_COMMIT_BEFORE_AUTHOR_RELEASE'
check(R/'.cache/p5-native19cba-prelude-source-trace-v1/FACTS.json','2e91e61e6a68b21b8e086820884712fdfeba5a11bb5cc1a686d85d51feed631a')
check(R/'.cache/p5-pending-startup-fixture-proposal-v1/PROPOSAL.json','23e9ba6e9d707e655e18581a144d5394afe37965129534483eec07eae4303331')
paths=[W/'docs/HANDOFF.md',W/'docs/evidence/phase-5/report.md'];old={p:p.read_bytes() for p in paths};at=datetime.now(timezone.utc).isoformat()
lines=old[paths[0]].decode('utf-8').splitlines();ids=[i for i,s in enumerate(lines) if s.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in s];assert len(ids)==1;i=ids[0]
s=lines[i];s='ANSWER '+at+s[s.index(' TO ROOT /'):]
s+=' READONLYcausal2e91 clarifies19cba: originalpublicstart PENDINGtimeoutNone plusruntimeNone made oldNoneISNoneassertpass; ownerNoneassertthenfinallyclose sets_closedTRUE, explainingstored_current555firstarmwhenoriginalstartupresumes643. NoSettingssnapshot/identityfixorbranchprobejustified; prior5f93universeWHYstillUNKNOWN. R22Source3freeze0aa1 (Service1d851/Execution4097/Test8f60) independentSOURCEC0closed22699 andconfiguredstatic3PASS, old50+new6held; H_STRUCTURAL_SPLITdebtOPEN, actualtype/runtimeUNRUN. Priorf5/type293isHISTORICALnotR22credit. BEFOREEDITpermanentpendingfixture1claim845152adfa407dd25b56b99ccc54fbda7bc1f299fe2e7df17684757566484784 PREPARED: ONLY_owner_case awaitoriginalpublicstartONCE; ifNone awaitshieldSAMEgenuineoriginalstartupTask/localhold/holderIS; requireNONNULLruntime+publicidentity+originalowner. No secondstart/newTask/Clock/newtimeout/deadline; originalfinallyalreadyjoinswork. No localhardfixturetimeout, faulthandler120onlydumps; preserveoriginalgovernedbound/operationdeadlines. Producepermanentfrom574andseparatecompositeObserver2; laterretirementMUSTpreserveNEWpermanenthashnot574. RecoverycomposesONLYsamehelperintoR22TestafterC0; authornotreleaseduntilthisclaimcommitpublished. Rootactualusage94percentused/6remaining, threshold98/2NOTactivated/noclaimsreleased.'
lines[i]=s
updates={
'| P5 default Bootstrap full protected path |':'| P5 default Bootstrap full protected path | RootCodex01a1d35d / postcommit_controls permanentfixture1 +recovery_source R22 / win-naji; PR181 | 2e91explains19cbaPendingNoneISNone→ownerassert→closeclosedarm555, noSettingsfix. BEFOREEDITfixture1claim845152prepared: sameoriginalstartupTaskobservation/non-nullruntime; no retry/newtimeout. R22SourceC022699/static3PASS/old50+new6; H_STRUCTURAL_SPLIT/type/runtimeOPEN. Observer2retired574/map907f; futurecompositeretireMUSTkeepnewpermanentfixturehash. 5f93WHYunknown/2UNRUN/Factory6PASSheld. |',
'| P5 original pre-S9 recovery |':'| P5 original pre-S9 recovery | RootCodex01a1d35d / recovery_source / win-naji; PR181 | R22freeze0aa1 Service1d851/Execution4097/Test8f60 SOURCEC0closed22699/static3PASS, old50+new6held. H_STRUCTURAL_SPLITdebtOPEN/type/runtimeUNRUN; priorf5/type293onlyhistorical. Pendingfixture1claim845152prepared; exacthelpercompositionafterC0only, noSource3physicalintegration. |'}
for prefix,value in updates.items():
    ids=[i for i,s in enumerate(lines) if s.startswith(prefix)];assert len(ids)==1;lines[ids[0]]=value
h=lines.index('## ملخص للمستخدم (Arabic summary for the user)');assert lines[h+1]==''
lines[h+2]='- فسّر تتبّع المصدر الفشل الأخير: أعاد البدء قيمة معلّقة None فاجتاز تحقق None بالخطأ، ثم أغلق الاختبار الخدمة وأحدث رفض العمر اللاحق. لا دليل على خلل هوية الإعدادات. ثُبّتت مطالبة إصلاح ضيق لمراقبة مهمة البدء الأصلية ثم اشتراط كائن فعلي، بلا إعادة بدء أو مهلة جديدة. مراجعة مصدر R22 مغلقة، لكن فحص النوع والتشغيل ودين التقسيم البنيوي ما زالت مفتوحة. الاستهلاك ٩٤٪ والعتبة ٩٨٪ لم تتحقق؛ ٥ و٦ مفتوحتان.'
handoff=('\n'.join(lines).rstrip()+'\n').encode('utf-8')
lines=old[paths[1]].decode('utf-8').splitlines();ids=[i for i,s in enumerate(lines) if s.startswith('Current checkpoint')];assert len(ids)==1
lines[ids[0]]=f'Current checkpoint ({at}): Phase5OPEN. Actual19cba causal2e91: pendingstartNoneISNone acceptedtooearly, ownerassertfails, finallyclose setsclosed beforestartup643 -> stored555closedarm; noSettingsfix/branchprobe. Universe5f93WHYstillUNKNOWN. R22Source3freeze0aa1(Service1d851/Execution4097/Test8f60) SOURCEC022699/static3PASS/old50+new6held, H_STRUCTURAL_SPLITdebtOPEN/type/runtimeUNRUN; priorf5/type293HISTORICALnotR22credit. BEFOREEDITpendingfixture1claim845152adfa407dd25b56b99ccc54fbda7bc1f299fe2e7df17684757566484784 preparedfromproposal23e9: originalstartONCE, ifpendingNoneawaitSAMEoriginalTaskshield/localholderIS, NONNULLruntime+publicidentity+owner; no newTask/retry/Clock/timeout/deadline. No localhardfixturetimeout/faulthandler120onlydumps; originalfinallyalreadyjoinsphysicalwork. Permanentfixfrom574+separatecompositeobserver, laterretirementmustkeepNEWpermanenthash; RecoveryexacthelpercompositionintoR22afterC0only. Observer2alreadyretired574/full2115==907f, no newruntime; old19cba/RED0d489/357PASS/2UNRUN/Factory6PASSheld. ActualRootusage94used/6remaining, conditional98/2handoverNOTactivated/no claimsreleased. Allfullphasegates/IR/merge/releaseOPEN;7-20PAUSED.'
report=('\n'.join(lines).rstrip()+'\n').encode('utf-8')
assert git('rev-parse','HEAD').decode().strip()==HEAD and all(p.read_bytes()==v for p,v in old.items())
assert not D.exists();D.mkdir(parents=True);save('PREWRITE.json',{'head':HEAD,'tree':TREE,'claim_sha256':sha(claim_path.read_bytes()),'source_unchanged':True,'old_docs':{str(p):sha(v) for p,v in old.items()}})
paths[0].write_bytes(handoff);paths[1].write_bytes(report);owned=['docs/HANDOFF.md','docs/evidence/phase-5/report.md']
assert set(v.decode() for v in git('diff','--name-only','-z','--','.',':(exclude)'+PROTECTED).split(b'\0') if v)==set(owned)
subprocess.run(['git','-c','core.fsmonitor=false','diff','--check','--',*owned],cwd=W,env=env,check=True)
subprocess.run(['git','-c','core.fsmonitor=false','commit','--only','-m','docs: record pending-start fixture claim and R22 source status','--',*owned],cwd=W,env=env,check=True)
head=git('rev-parse','HEAD').decode().strip();tree=git('rev-parse','HEAD^{tree}').decode().strip()
subprocess.run(['git','-c','core.fsmonitor=false','push','origin','HEAD:refs/heads/claude/p5-primary-receiver'],cwd=W,env=env,check=True)
assert git('ls-remote','origin','refs/heads/claude/p5-primary-receiver').decode().split()[0]==head
assert not git('status','--porcelain','--','.',':(exclude)'+PROTECTED).strip()
pin=save('DOCS_RECORD.json',{'head':head,'tree':tree,'owned_docs_only':owned,'claim_sha256':sha(claim_path.read_bytes()),'remote_verified':True,'R22':'SOURCEC0only/type-runtime-H_STRUCTURAL_SPLITOPEN','author_release':'Rootnextafterpublishedclaim','phase5':'OPEN'})
with (TA/'ACTIONS_01A1D35D.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at':at,'action':'recordPendingStartupFixtureClaimAndR22SourceOnlyStatus','head':head,'tree':tree,'receipt':pin,'phase5':'OPEN'})+'\n')
print(json.dumps({'head':head,'tree':tree,'receipt':str(D/'DOCS_RECORD.json'),'receipt_sha256':pin,'remote_verified':True}),flush=True)
