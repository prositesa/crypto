from pathlib import Path
import json
import hashlib
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-genuine-entry'
Q=Path(__file__).parent/'genuine-entry-test-v1';Q.mkdir(exist_ok=True)
base='107ecadb28527d1484d083fe0ec6e4ff4c544c40'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==base
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip()
p=W/'docs/HANDOFF.md';b=p.read_bytes();t=b.decode('utf-8')
claim='E11 / e11_takeover / win-naji CURRENT GENUINE_ENTRY_TEST CLAIM BEFORE SOURCE READ/TEST. Root RELEASE temporaryclaimed codex/p5-native-paper-genuine-entry from107, feedsSAME149/164/notnewPR/memory; original149107 remainsFROZENforRootACTIVE native. OWN ONLY newwhole tests/unit/service/test_native_paper_genuine_entry.py plusownHF/ignoredcanonicalproof. First trace actualRiskCollector/runtime_inputs/market_source/Engine/IntentIntake+NativePaperPlans originalconstruction/inputs/retainedapprovedprepare; useactualnativeRoot/Source/Clock/config/settings/GR1/S9/ACTIVE, onlyexistingexternalpeerDATA. NOUnavailablePreview/Memoryowner/copiedapproval/fakeoperatingREADY/construct-success substitute. If actualproductionport missing, exactproducer/caller report BEFORE anysourceexpansion; Rootadmission/machine/journal +UID3READ/preplan paths disjoint/noedit. Currentplans/sourcepin preflight beforetestauthor; nativeUNRUN/Rootonly/noold7/104replay.'
assert 'CURRENT GENUINE_ENTRY_TEST CLAIM' not in t
assert t.count('## Now (current entries only)')==1
t=t.replace('## Now (current entries only)\n','## Now (current entries only)\n\n'+claim+'\n',1)
assert t.count('## ملخص للمستخدم (Arabic summary for the user)')==1
t=t.replace('## ملخص للمستخدم (Arabic summary for the user)\n','## ملخص للمستخدم (Arabic summary for the user)\n\n- E11: يعمل على اختبار الدخول الحقيقي في فرع مؤقت معزول، بينما يبقى مصدر ACTIVE مثبتًا لفحص Root. يستخدم المالكين الأصليين وقرار المخاطر الأصلي دون تمثيل الجاهزية؛ أي منفذ إنتاج ناقص يُسجل قبل التوسع، ولا يوجد فحص فعلي أو ENTRY مقبول بعد.\n',1)
lines=t.splitlines();hits=[i for i,s in enumerate(lines) if s.startswith('| P5 MV20 native PAPER profile DATA |')]
assert len(hits)==1
lines.insert(hits[0]+1,'| P5 genuine native PAPER ENTRY test | E11 / e11_takeover / win-naji; temporaryclaimedfrom107 feeding149/164 | CLAIM beforebodies; ONEnewwhole genuineentrytest only, realGR1/S9/ACTIVE/market RiskCollector/Engine/Intake/NativePlans retainedapprovedprepare; nofakeowner/READY/approval/preview. Actualsourceport preflightFIRST, missingproducer reportedbeforeexpansion. Original149frozen/no overlapRootadmission-machine-journal/UID3READ. NativeUNRUN/Rootonly/noold7-104replay. |')
nl='\r\n' if b'\r\n' in b else '\n';p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
evidence={'base':base,'branch':'codex/p5-native-paper-genuine-entry','worktree':str(W),'owner':'E11/e11_takeover/win-naji','Rootrelease':'temporaryclaimed testonlyfrom107 feedingexisting149/164; originalWfrozen','owned':['tests/unit/service/test_native_paper_genuine_entry.py (NEW WHOLE)','ownbranchdocs/HANDOFF.md'],'currentplans':{f:hashlib.sha256((R/f).read_bytes()).hexdigest() for f in ['.cache/p5-design/PLAN.md','.cache/brain-design/PLAN.md']},'producer_reference':'PR164 clean33a889fa2e5cc26dab8f65933392667fa8deed47 (immutable read, no dependency/sourcelease assumed)','scope':'Actualnative PAPER ENTRY original producerflow/P5 AM5; no LIVE/Coreexchange writes or fakeoperatorflags; actualmissingport held/report before sourceexpansion','native':'UNRUN; no imports/runtimeonWindows/source edits untilsourcepreflight'}
(Q/'CLAIM_BEFORE_SOURCE.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','docs: claim genuine native PAPER entry composition test'],cwd=W,check=True)
subprocess.run(['git','push','-u','origin','HEAD'],cwd=W,check=True)
print(json.dumps({'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip(),'claim_sha256':hashlib.sha256((Q/'CLAIM_BEFORE_SOURCE.json').read_bytes()).hexdigest()}))
