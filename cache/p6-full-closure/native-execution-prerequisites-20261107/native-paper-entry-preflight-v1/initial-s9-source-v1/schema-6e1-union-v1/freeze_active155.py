from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer'
A=Path(__file__).parent/'active-current155-v1'
proof=json.loads((A/'GENUINE_ACTIVE_SOURCE_PROOF.json').read_text(encoding='utf-8'))
test='tests/unit/service/test_native_paper_initial_state.py'
assert hashlib.sha256((W/test).read_bytes()).hexdigest()==proof['test_sha256']
assert subprocess.check_output(['git','diff','--name-only'],cwd=W,text=True).splitlines()==[test]
p=W/'docs/HANDOFF.md';b=p.read_bytes();lines=b.decode('utf-8').splitlines()
changes=[
('- E11: ضوابط S9 الأولية السبعة ناجحة فعليًا؛', '- E11: دُمجت إصلاحات الساعة155 مع حفظ التمويل وS9 الأحدث. أُضيف اختبار حقيقي واحد للتسلسل GR1→S9→تفعيل FULL→ساعة ومصدر سوق PAPER الحاليين؛ فحوص الملفات السبعة الساكنة ناجحة، وفحص ما قبل التشغيل ثم مراجعة Root والفحص الفعلي هي التالية. الضوابط السبعة السابقة محفوظة؛ لا ادعاء بإغلاق ACTIVE أو التشغيل الافتراضي أو المرحلتين قبل القبول الفعلي.'),
('E11 / e11_takeover / win-naji CURRENT SAME149 ACTIVE_CURRENT155 CLAIM', 'E11 / e11_takeover / win-naji CURRENT SAME149 ACTIVE_CURRENT155 SOURCE_FROZEN/native1UNRUN. Claim1ea21 beforeordinarymerge exact1551f21 ->cc9baff5a (HFonlyconflict/all3stages retained; bothsides historical pluscurrent42, ownclaim preserved). Actual5incomingprod+clocktest BYTEEXACT1f21; FundingWHOLE_AST_except2privateoriginalimports EXACTours/fa9, allRuntime/Store/FinancialSource/NativeRisk/Prepared/Domain byteexactours; proofdde47144. NEWONE genuinefreshcase+helper exposedactualWiring/publicSource/WarmFunding/peerDATAcontrols defaultFalse. Wholemoduleinverse exact: allold6testfunctions=7cases ASTsame/defaultscheduleunchanged; actualpublishednewmarkbeforequiet/drain, originalGR1/S9->actualConfigOwner.activate_initial_async FULL/audit/event/digest/selectedfee/conservation/sameTaskSource thenoriginalpaper_runtime NativeRiskRoot/Clock/HTTPWS/funding/lifetime. Product/no fees/ACTIVEflag/state/clock/age/deadlinechanges; READ1000/TOTAL6000/4s/30s preserved. Newpointobserver anchors explicitlyfollow sameoriginalbody4lineimportshift usingoriginalcodefirstline+fixed14..23/25, no globalmonitor/newguardreads. Proofe8ec4bb0/testce3fd35b; Ruff/format/strictmypy7GREEN. CurrentdefaultPG NEXT frozen; Rootcoherentreview/nativeONE only/no104legacyreplay. RootmeasuredH2GapReplay36a independentfix/nativefirst inprogress, NOTadoptedyet/no unauthorizedvenue_gap edit. Prior7S9/42clock/48funding boundedpasses andallhistoricalReds retainedwithinputlimits; fullACTIVE/default500/ENTRY/wholegates/merge/deploy/5-6OPEN.'),
('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 ACTIVE/current155 CLAIM BEFOREMERGE |','| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 genuineACTIVE/current155 SOURCE_FROZEN | Ordinary155mergecc9/5prodexact1f21+fa9guards/maths intact; NEWONE actualGR1/S9/ACTIVEFULL/nativeClock-market funding/lifetime caseUNRUN. Old7bodies/defaultschedule exact; opt-in actualpeernewreception+quiet/drain no stamps/age/budgetrelax. Wholeinverse/proofe8ec/strictstatics7GREEN. NextcurrentPG/Rootreview/ONE genuinepositive; Gap36aNOTadopteduntilRootnativehandback. Full/default500/ENTRY/generalS9/phasesOPEN. |'),
]
for prefix,replacement in changes:
    hits=[i for i,s in enumerate(lines) if s.startswith(prefix)]
    assert len(hits)==1,(prefix,hits)
    lines[hits[0]]=replacement
nl='\r\n' if b'\r\n' in b else '\n'
p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
subprocess.run(['git','add',test,'docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','test: compose genuine fresh PAPER restoration ACTIVE and native market owners'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip()
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
frozen={'head':head,'test_sha256':proof['test_sha256'],'source_proof_sha256':hashlib.sha256((A/'GENUINE_ACTIVE_SOURCE_PROOF.json').read_bytes()).hexdigest(),'dependency_merge':'cc9baff5aa135a9a0403d09f28178ef29b1e98b8','dependency_source_proof':'dde47144e86b26dded2813dbdf086562deca16e2b999a69d27ce4ae14318c7ce','selector':proof['literal_selector'],'statics':'ruff/format/mypy7GREEN/taskMYPYPATH','currentPG':'NOT_STARTED','native':'UNRUN/Rootonly/coherentreviewfirst/no104replay','Gap36a':'Rootnativefirstinprogress; notadopted','source_changes_after_merge':'NONE/testonly'}
out=A/'GENUINE_ACTIVE_FROZEN.json';out.write_text(json.dumps(frozen,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'frozen_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'test_sha256':proof['test_sha256']}))
