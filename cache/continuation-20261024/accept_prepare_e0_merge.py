from pathlib import Path
import subprocess,hashlib,json,re
R=Path('C:/Users/NSDAA/CRYPTO'); B=R/'.cache/continuation-20261024'; T=R/'.claude/worktrees/codex-p5-e0-guardrails'; A=B/'linux-archives/P5-E0-A3-FINAL-SOURCE'; O=B/'e0-final-acceptance-and-merge'; O.mkdir(exist_ok=False)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
def run(t,*a,check=True):return subprocess.run(['git','-c','core.fsmonitor=false',*a],cwd=t,check=check)
def save(n,v):(O/n).write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
S='f1cc6e6f79963991aa279737434a4f81d2a0a076'; L='P5-E0-A3-CORRECTED-ACCEPTANCE'
m=json.loads((A/'manifest.json').read_text(encoding='utf-8'));r=json.loads((A/f'gate-{L}-result.json').read_text(encoding='utf-8')); F=A/f'source/.cache/linux-gate/{L}/run-0001'; s=json.loads((F/'summary.json').read_text(encoding='utf-8'));ob=json.loads((F/'observed-results.json').read_text(encoding='utf-8'))
assert m['head']==r['head']==S and r['exit']==0 and r['source_unchanged']; assert r['log_sha256']==sha(A/f'gate-{L}.log')=='2755f4b4b11ba2ac0b1a2e61a052f2f932d38d75c949b56340a39c183a7a3245'
assert s['verdict']=='GREEN' and not s['findings'] and s['policy']=={'mode':'strict','allowed_nonwindows_skips':[]} and s['counts']=={'pytest-A':{'passed':35397},'pytest-B':{'passed':35397}}
assert ob['skips']=={'A':{},'B':{}} and all(v==0 for v in ob['step_exits'].values()); assert len(m['files'])==1312 and all(sha(A/'source'/n)==h for n,h in m['files'].items());assert sha(A/'source.zip')==m['archive_sha256']=='420b429abed8a71dd9e347cd62f4fca14dd1a7d7824fd006cb976e9b69d6fd97'
rev=B/'foundation-final-integrated-review/PR14-A3-signing-baseline-resolution.json'; mut=B/'phase5-continuation/E0/closure-obligations-audit/receipt.json'; assert sha(rev)=='d0d72c91e055caa4a727efc060fa82131d1203745d4cac7fdba24ab2e7b71896';assert sha(mut)=='56f6bb2d758a79f7a48fcea4c74fbaf7a6711009acefab44c1666be1458db821';assert not json.loads(rev.read_text(encoding='utf-8'))['findings']
accept={'status':'FORMAL_E0_ACCEPTED_READY_FOR_VERIFIED_PR14_MERGE','source':S,'allpins':1312,'archive_sha256':m['archive_sha256'],'raw_sha256':r['log_sha256'],'summary_sha256':sha(F/'summary.json'),'counts':s['counts'],'strict_zero_fail_error_skip':True,'tools':'Ruff/format992/mypy968/28contracts/locks GREEN','final_review_resolution':sha(rev),'five_causal_obligations':sha(mut),'new_mutation_executions':0,'new_gate_attempts':1,'preserved':'Original R12/nonreproduction and146ee286 RED historical; no causefix inference','remaining':'E1 campaign/finalgate and rest ofPhase5; S09/foundation/SF1/fullP6; productdeployment/LIVE readiness separate'};save('ROOT-acceptance.json',accept)
assert not git(R,'status','--porcelain');assert not git(T,'status','--porcelain');assert git(T,'diff','--name-only',S,'HEAD').splitlines()==['docs/HANDOFF.md'];main=git(R,'rev-parse','HEAD');run(T,'fetch','origin','main');assert git(T,'rev-parse','origin/main')==main;run(T,'merge','--no-ff','--no-commit','origin/main',check=False);assert set(git(T,'diff','--name-only','--diff-filter=U').splitlines())<={'docs/HANDOFF.md'}
raw=(R/'docs/HANDOFF.md').read_bytes();txt=raw.decode('utf-8');h=txt.index('## Historical Now checkpoint before');cur,tail=txt[:h],txt[h:]
def block(label,text):
 global cur
 pat=r'^- \*\*'+re.escape(label)+r':\*\*.*?(?=^- \*\*|^## |\Z)';cur,n=re.subn(pat,text+'\n',cur,count=1,flags=re.M|re.S);assert n==1,label
cur=cur.replace('صُححت قائمة خزنة A3 ونجحت حالاتها الخمس وبقيت بوابته الكاملة،','اكتملت بوابة E0 كاملة ونجحت35397 حالة بكل مسار مع أدلة التحويرات الخمسة؛',1)
cur=cur.replace('SF1 والتوثيق السلطوي والتوصيل وبقية المرحلة مفتوحة؛ الحسابات والاشتراكات مؤجلة.','SF1 والتوثيق السلطوي والتوصيل وبقية المرحلة مفتوحة؛ حالة الحسابات تُفحص بطلب المستخدم دون طلبات مدفوعة.',1)
cur=cur.replace('بوابة E0 انتهت بإخفاقين في حارس التوقيع بعد انتقال Linux؛','بوابة E0 المصححة GREEN بعد حفظ الإخفاقين السابقين كتاريخ؛',1).replace('PR14 لديه إصلاح محدد،','PR14 استوفى قبول E0 وجارٍ دمجه،',1)
cur=cur.replace('No LIVE/paidcalls/currentaccountactivation/fakecaptures/attest/pins.','Userrequests actualaccountstatusverificationwithoutsecrets/modelinference. LIVE/paidcalls\n  waitrequiredphasegates; nofakecaptures/attest/pins.',1)
block('Final source reviews','''- **Final source reviews:** PR10 merged/source50924602 closed0. PR14 SAMEfinalbatch original
  2bf6 preserved; namespace19407040 and A3d0d72c91 closeallsourcefindings onf1cc. Actual18+5
  affectedproofs retained; correctedwholegate2755GREEN35397each now acceptsE0, no replay.
  PR13 source59e2 closedoriginalscope; newobserverneedsbatchreview, actualS09 gateaa41RED.''')
block('E0 actual full gate TERMINAL RED','''- **E0 prior gate HISTORICAL RED:** 1f90/raw146ee286 had2signerbaselinefailures each,
  session52643 consumed. Correctedsourcef1cc hasactualwholeGREEN below. OriginalR12 cause
  remainsUNKNOWN/nonreproductiononly; stopped55029 didnotlaunchd744gate. Preserveallreceipts.''')
block('E0 A3 sourcefinal+actualaffectedCLOSED','''- **E0 FORMALLY ACCEPTED / PR14 READY:** sourcef1cc/all1312/ZIP420b, actualstrictfullgate
  raw2755f4b4 A35397PASS+B35397PASS/0failerrorSkip; Ruff/format992/mypy968/28contracts/locks
  GREEN; session53776 CONSUMED. SAMEfinalbatchd0d72c91 CLOSED0. Native18+5 alreadyqualified.
  ROOT e0-final-acceptance-and-merge/ROOT-acceptance.json; no repeatedtests. ActualGitHubmerge
  notyetrequested; currentmainintegration changesdocsONLY; expectednewheadmustbeverified.
  NextacceptedE0->PR15dependency/8causalE1trials/finalgate; P6takeaccepteddependencybeforefullgate.''')
block('Formal E0 remainingobligations AUDIT CLAIMED','''- **Formal E0 five obligations CLOSED:** readonlyaudit56f6bb2d/matrixcb298bee/qualification
  290c8c9a validatesall5savedbaseline-mutant-restoredtrials oncurrentf1cc/1312/ZIP420b.
  135rawfiles verified; designatedCALLassertions only, nativeprofile/image/locksqualified;
  originalindependentee1ec823 closedall5. Newtrials0, no missingkillsorblanketphaseacceptance.''')
block('Workflow / NEXT','''- **Workflow / NEXT:** userdirectscontinuethroughallremainingstages, documentingeachmeaningful
  result inthisoneHANDOFF/currentrow/sharedmemory. Routineclaimedfixesadvancewithoutmicroreview;
  oneintegratedbatch+requiredauthoritativegates beforeeachverifiedmerge. PR14acceptedreadyfor
  expectedheadmerge; thenPR15E0dependency/campaign/finalgate. ParallelP6observerROOTowns
  narrowtests/architecture/rules/scope_sb.py socket-importrow plus2manifestFILErows; workerowns
  NEWtool_watch.py/testonly. Claimpublishedbeforemetadataedit/native. NoS09fixtureyet.
  ActualCodex loginstatus confirmedroutertrader+Windows; Claude authstatusloggedInfalseboth
  contexts; otherprovidersunderreadonlyofficialstatusaudit. InstalledCLIisnotauthproof.
  No credentialfiles/modelrequests/accountswitches. LIVEtemporaryrealmoneyreadinesshold,
  paidcallquotahelduntilrequiredgates. AutomationPAUSED; preservewatcher/lock/refused7697deletions.
  HomeSSHreachable/all12deployfilesmatch, futurewritesonlysync_state.py deploy.''')
rows={'P5 E0 five formal mutation obligations source-qualification audit':'CLOSED56f6bb2d/matrixcb298bee/qualification290c8c9a; all5savedcausaltrials qualifiedsamef1cc,135rawfiles exact,0missing/0newnative. ActualfullGREEN35397each/2755 completesE0obligations.', 'P5 E0 Linux CORE A3 signer baseline reconciliation':'CLOSEDsource9aa3/finald0d72c91/actual5PASS5c9a; correctedwholegate53776 CONSUMED GREEN35397each/2755; formalE0accepted, verifiedPR14merge next.', 'P5 E0 native phase-gate identity repair':'CLOSED5bea/final19407040/actual18PASS1d1a; A3exactbaselinecorrectionacceptedf1cc withstrictfull35397eachGREEN2755. Originalfailureshistorical/causeUNKNOWN; no replay.', 'PR10+PR14 final independent integrated reviews':'PR10MERGEDa63. PR14SAMEbatch2bf6/19407/d0d72c91 zeroopenf1cc +fullGREEN35397each/2755+all5mutants56f6; formalE0accepted, expectedhead/actualmerge next.', 'Phase6 Grok tool observer and owned-pipe kernel':'SOURCE_READY96d8 NEW2tool_watch00c381/test4d781 frozen; ROOTCLAIMED narrowexisting scope_sb.py socketimportrow+2FILEmanifestrows/docs/Git/native. NoS09fixture/111closure; protocol/authclientbridge separate.', 'P5 E0 independent guardrail preparation':'FORMAL E0ACCEPTED f1cc/all1312/ZIP420b/strict35397eachGREEN2755/reviewd0d72c91/mutations56f6. OldV3/V4/originalR12RED/V5NONREPRODUCTION preservedhistorical; no causefixinference.'}
lines=cur.splitlines()
for task,state in rows.items():
 ix=[i for i,x in enumerate(lines) if x.startswith('| '+task+' |')];assert len(ix)==1,task;v=lines[ix[0]].split('|');v[3]=' '+state+' ';lines[ix[0]]='|'.join(v)
cur='\n'.join(lines)+'\n';assert (R/'docs/HANDOFF.md').read_bytes()==raw;(T/'docs/HANDOFF.md').write_bytes((cur+tail).encode('utf-8'))
p=T/'docs/spec/readme-answers.md';p.write_text(p.read_text(encoding='utf-8')+'''\n\n## 2026-10-25 — Continue all remaining stages and verify linked accounts\n\nUser directs continuation beyond phases5/6 through the remaining project plan, with each\ncompleted result, exact evidence, owner, remaining debt and next step recorded in the existing\nHANDOFF/shared memory so successors do not repeat completed work. User reports linking AI\naccounts and requests verification even though the sign-in location is unknown. Check official\nCLI status on router and development host without reading credential files, changing accounts\nor sending model requests. An installed CLI or provider catalogue is not authentication proof.\nLIVE means real-money trading and its hold is temporary until required readiness/phase gates;\npaid inference consumes subscription quota or credit and also waits its required gates.\nThis is not a permanent ban on the planned trading or provider capabilities.\n''',encoding='utf-8')
run(T,'add','--','docs/HANDOFF.md','docs/spec/readme-answers.md','docs/spec/RULES-PRECEDENCE.md');assert not git(T,'diff','--name-only','--diff-filter=U');run(T,'diff','--check','--cached');run(T,'commit','-m','Accept full E0 gate and merge current project decisions');head=git(T,'rev-parse','HEAD');changed=git(T,'diff','--name-only',S,head).splitlines();assert set(changed)<={'docs/HANDOFF.md','docs/spec/readme-answers.md','docs/spec/RULES-PRECEDENCE.md'};assert not git(T,'status','--porcelain');run(T,'push','origin','codex/p5-e0-guardrails');save('premerge.json',{'expected_pr_head':head,'accepted_source':S,'accepted_main_parent':main,'diff_from_accepted_source':changed,'all_non_doc_bytes_unchanged':True,'acceptance_sha256':sha(O/'ROOT-acceptance.json'),'github_merge':'NOT_YET_REQUESTED'})
(O/'pr-body.md').write_text('Execution and reconciliation paths gain independent static guardrails, including native LIVE-gate identity checks and the exact accepted Linux CORE vault signing baseline. Formal E0 scope is complete; E1 and the rest of Phase5 continue separately.\n\nValidation: the strict Linux gate passed 35,397 tests in each leg with zero failures, errors or skips, plus Ruff, formatting, mypy (968 files), 28 import contracts and lock verification. The final independent review has zero open findings; all five original causal mutation obligations remain source-qualified. Accepted code source f1cc6e6f is unchanged by the final documentation merge. Historical failures and nonreproduction receipts are preserved.\n',encoding='utf-8');print(json.dumps({'expected_head':head,'changed':changed,'acceptance':sha(O/'ROOT-acceptance.json')}))
