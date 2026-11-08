from pathlib import Path
import hashlib
import json
import subprocess

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-issuer')
Q = Path(__file__).parent
p = W / 'docs/HANDOFF.md'
b = p.read_bytes()
(Q / 'BEFORE_SETUP2_OBSERVER_HANDOFF.md').write_bytes(b)
t = b.decode('utf-8')
prefixes = [
    '- E11: من الستة الباقية نجحت أربعة فعليًا:',
    'E11 / e11_takeover / win-naji CURRENT SAME149 REMAIN6',
    '| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 failed2setup cause |',
]
replacements = [
    '- E11: من الستة الباقية نجحت أربعة؛ مع الاختبار الأول صارت ٥ ضوابط مؤهلة. الفشلان في تهيئة GR1 قبل موضوعهما. يجري الآن تشخيص الاختبار فقط لوقت gate/drain/HTTP وشرط الساعة الأصلي، دون تغيير المنتج أو المهلة أو الجدولة. لا إعادة للخمسة الناجحة.',
    'E11 / e11_takeover / win-naji CURRENT SAME149 failed2SETUP observer CLAIM BEFORECODE, Root test-only release afterproposalV2 04ef25cd. Actual8084 4PASS2SETUPFAIL/CLEAN191.78s retained; FIRST1+new4=5distinct/no replay. OWN ONLY test_native_paper_initial_state.py imports/helper/startupwrap; exact9originalCodeObjects localSTART/RETURN plusLINEonly_point/cap256events32pointcalls. Original exactexception traceback only8storedbool/twosampleages, scalarframe/threadcorrelation; no Root/payload/genericlocals or repeatedCAPTURE/controller. localPY_UNWIND unsupportedHOST ValueError preserved; no globalprofiler. Missing/ambiguous/overflow UNKNOWN; noRETURN start-to-catch UPPERBOUND, sameerror bare-raise beforecleanup. Product/subjects/oracles/peerSchedule/READ1000/TOTAL6000/4s/30s unchanged; nativeUNRUN/Rootonly. Next wholeinverse/statics/currentPG/frozenRootreview thenFAILED2only; ACTIVE/current155 afterclosure. Historicalactual5PASS and allRED/PG/sourcefixes retained, no generalS9/ENTRY/default/phasegrade.',
    '| P5 MV20 native PAPER profile DATA | E11 / e11_takeover / win-naji; SAME149 failed2setup observer CLAIM | Root RELEASE TESTONLY fixed9codes/localSTART-RETURN+pointLINE, cap256/32 andexactexception allowlist/UNKNOWN. Actual5distinctPASS retained; 2SETUP subjectsUNEXECUTED. No product/schedule/deadline change or native. Next inverse/statics/currentPG/frozenRootreview, FAILED2only. FullS9/ACTIVE/ENTRY/default/phasesOPEN. |',
]
lines=t.splitlines()
for prefix,replacement in zip(prefixes,replacements,strict=True):
    matches=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches)==1,(prefix,matches)
    lines[matches[0]]=replacement
nl='\r\n' if b'\r\n' in b else '\n'
p.write_bytes((nl.join(lines)+nl).encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','docs: claim bounded failed S9 setup observer before code'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
print(json.dumps({'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip(),'before_sha256':hashlib.sha256(b).hexdigest()}))
