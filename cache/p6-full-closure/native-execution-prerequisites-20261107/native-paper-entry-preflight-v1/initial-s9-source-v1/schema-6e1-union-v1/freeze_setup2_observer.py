from pathlib import Path
import json
import hashlib
import subprocess

W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q=Path(__file__).parent
proof=json.loads((Q/'SETUP2_OBSERVER_SOURCE_PROOF.json').read_text(encoding='utf-8'))
test=W/'tests/unit/service/test_native_paper_initial_state.py'
assert hashlib.sha256(test.read_bytes()).hexdigest()==proof['test_sha256']
p=W/'docs/HANDOFF.md'
b=p.read_bytes()
lines=b.decode('utf-8').splitlines()
changes=[
('- E11: من الستة الباقية نجحت أربعة؛', '- E11: تشخيص تهيئة S9 جاهز من المصدر: الاختبارات السبعة وحماية المنتج والمهل والجدولة كما هي، والفحوص الساكنة ناجحة. يقيس الفاشلين فقط؛ خمسة ضوابط ناجحة محفوظة دون إعادة. فحص ما قبل التشغيل والمراجعة والتشخيص الفعلي التالي عند Root، ولا تزال S9 العامة وACTIVE والربط الكامل مفتوحة.'),
('E11 / e11_takeover / win-naji CURRENT SAME149 failed2SETUP observer CLAIM', 'E11 / e11_takeover / win-naji CURRENT SAME149 failed2SETUP OBSERVER SOURCE_FROZEN/PRE_NATIVE. Claim439c beforecode; V2proposal04ef/rootrelease exact9fixedCodes localSTART/RETURN +LINEonly_point, caps256events/32pointcalls. WholemoduleASTinverse EXACT removing2newhelpers/imports+ONEwithitem; 11oldnamednodes/all6testfunctions=7cases ASTexact; ALLproduct/fresh-bootstrap fixture BYTEEXACT34b/d038, originalREAD1000/TOTAL6000/4s/30s/peerSchedule unchanged. Ruff/check/format/strictmypy1 GREEN; SETUP2_OBSERVER_SOURCE_PROOF.json3dbd2a9b testd766cc11. Exacterrortraceback only8bool/twooriginalsampleages; failedclause mustcorrelate exactcode/frame/thread/originalerror+contiguousLINE, elseUNKNOWN. NoCAPTURE/controllerreexecution/globalprofiler; unsupportedlocalPY_UNWIND preparationRED retained. noRETURN start-to-catch UPPERBOUND; sameerrorbare-raise beforecleanup, toolownerretired. HOST3.14.6stdmetadata line/frame probes only/notNative3.14.8guardproof. CurrentdefaultPG NEXT oncleanfreeze, thenRootONEreview/nativeFAILED2only; actual8084CLEAN4PASS2SETUPFAIL preserved+FIRST1=5distinctqualified/no replay/no wholeS9. ACTIVE/current155 afterfailed2; allfull/ENTRY/default/phase debtsOPEN.'),
('| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 failed2setup observer CLAIM |','| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 failed2setup observer SOURCE_FROZEN | Exact9fixedCode TESTONLY localSTART/RETURN+pointLINE; wholemoduleinverse/product+schedule+budgets exact; Ruff/format/mypy1GREEN, proof3dbd2a9b/testd766cc11. CurrentPG+Rootreview thenFAILED2nativeONLY pending. Original5distinctPASS retained/no replay; 2subjectsUNEXECUTED. No root/payload dumps/capture reread/guardwaiver. FullS9/ACTIVE/ENTRY/default/phasesOPEN. |'),
]
for prefix,replacement in changes:
    indices=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(indices)==1,(prefix,indices)
    lines[indices[0]]=replacement
nl='\r\n' if b'\r\n' in b else '\n'
p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md','tests/unit/service/test_native_paper_initial_state.py'],cwd=W,check=True)
subprocess.run(['git','commit','-m','test: observe original failed PAPER startup setup without altering budgets'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W).strip()
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
frozen={'head':head,'test_sha256':proof['test_sha256'],'source_proof_sha256':hashlib.sha256((Q/'SETUP2_OBSERVER_SOURCE_PROOF.json').read_bytes()).hexdigest(),'selectors':proof['selectors'],'native':'UNRUN; Root alone dispatch aftercurrentPG/integratedreview; no replay5actualPASS','currentPG':'NOT_STARTED','source_changes':'NONE34b/d038; oldtestgoals/schedule/deadlines exact'}
out=Q/'SETUP2_OBSERVER_FROZEN.json'
out.write_text(json.dumps(frozen,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'frozen_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'test_sha256':proof['test_sha256']}))
