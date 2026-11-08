from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer';Q=Path(__file__).parent
proof=json.loads((Q/'DIAGNOSTIC_SOURCE_PROOF.json').read_text(encoding='utf-8'))
test='tests/unit/service/test_native_paper_initial_state.py'
assert hashlib.sha256((W/test).read_bytes()).hexdigest()==proof['test_sha256']
p=W/'docs/HANDOFF.md';b=p.read_bytes();lines=b.decode('utf-8').splitlines()
changes=[
('- E11: الاختبار الحقيقي ACTIVE107 توقف في القراءة الأخيرة', '- E11: تشخيص رفض القراءة الأخيرة صار محفوظًا، والاختبارات الأصلية والمال والمهل والحراسة كما هي. فحوصه الساكنة ناجحة؛ فحص التحضير ثم مراجعة التعديل والفحص الحقيقي الواحد يتبعان. اختبار الدخول الجديد محفوظ على فرعه المعزول؛ لم تُغلق ACTIVE أو المرحلتان بعد.'),
('E11 / e11_takeover / win-naji CURRENT SAME149 ACTUAL_ACTIVE107_RED1 FINAL_CURRENT_READ diagnosticCLAIM', 'E11 / e11_takeover / win-naji CURRENT SAME149 ACTIVE_CURRENT_READ_DIAGNOSTIC SOURCE_FROZEN/nativeONE_UNRUN. Actual107RED1/CLEAN72.41s atfinalcurrent_readafterrealGR1/S9/ACTIVEFULL/nativewire/funding/moneyoracles, no casePASS; beforeREDresult2bb11bed/proposale402487c/claimdfeaa preserved. AddedONLY3testnodes/imports+onewithitem aroundunchangedfinalread; wholeoriginalmoduleinverse EXACT/allACTIVEoracles/old7/defaultfixture/schedule/READ1000TOTAL6000/4s/30s unchanged/allproducts BYTEEXACT107. Fixed2Code localcheckSTART-LINE/rootRETURN only; actualoriginaldirectcallercheck returnedimmutableRoot->storedexpectedRoot 8identitybools, no Root/frame/object retained/printed/recapture. Exactraise8directlifetimebools+caller/taskinapplicable; cap64calls/256scalarevents/overflowUNKNOWN/sameexceptionbare-raise beforecleanup/toolownershipretired. HOST3.14.6 directreturnprobe1cc8 metadataonly/notnativecause. Proof8ae3249d/test06f3f190; Ruff/format/strictmypy1GREEN (initial191charliteralprepE501 correctedbeforecommit). CurrentdefaultPG NEXT/Rootsame-delta review/failedONEonly. No native_paper/Runtime/UID3/Rootunion5a2/genuineentryc6 edit orroot/lifetime/task/clock/budgetwaiver; ifnofire causeUNKNOWN. FullACTIVE/default500/ENTRY/gates/merge/deploy/phasesOPEN.'),
('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 actualACTIVE107_RED1 diagnosticCLAIM |','| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 CURRENT_READ diagnosticSOURCE_FROZEN | Actual107RED1/CLEAN preserved; newfixed2Code testonlyhelper/originalreturnbools+failurefacts, cap64/256/UNKNOWN; wholemoduleinverse/allproducts107/oracles/defaults/budgets exact. Proof8ae3/test06f3/Ruff-format-mypy1GREEN. NextcurrentPG/samedeltaRootreview/failedONEonly/noold7-104replay/guardwaiver/ACTIVE500phaseupgrade. |'),
]
for prefix,replacement in changes:
    ids=[i for i,s in enumerate(lines) if s.startswith(prefix)];assert len(ids)==1,(prefix,ids)
    lines[ids[0]]=replacement
nl='\r\n' if b'\r\n' in b else '\n';p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
subprocess.run(['git','add',test,'docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','test: observe original PAPER current-read root and lifetime refusal'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip()
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
d={'head':head,'test_sha256':proof['test_sha256'],'proof_sha256':hashlib.sha256((Q/'DIAGNOSTIC_SOURCE_PROOF.json').read_bytes()).hexdigest(),'selector':proof['literal_selector'],'statics':'ruff/format/mypy1GREEN/taskMYPYPATH','currentPG':'NEXT/frozenHEAD-HF','native':'UNRUN/Rootonly failedONEaftercurrentPG/samedeltareview','products':'ALL_BYTE_EXACT107','cause':'UNKNOWN untilactualexactexception/directreturn/frameevents; noRootrecapture/guardrelax/newperformanceclaim'}
p=Q/'FROZEN.json';p.write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'frozen_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'test_sha256':proof['test_sha256']}))
