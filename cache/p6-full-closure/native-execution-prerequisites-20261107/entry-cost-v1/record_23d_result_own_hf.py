from pathlib import Path
import subprocess
import json
import hashlib

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-issuer'
expected = '23d70e68f3470812bf4e931bc4deda4de823d760'
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == expected
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=W, text=True)
p = W / 'docs/HANDOFF.md'
before = p.read_bytes()
lines = before.decode('utf-8').splitlines()
changes = 0
for i, line in enumerate(lines):
    if line.startswith('- E11: تصحيح المراقب'):
        lines[i] = '- E11: التشخيص الأصلي23d انتهى بإخفاق واحد مؤهل ونظيف؛ أثبت أن جزء السوق تغيّر أثناء القراءة وباقي الملكية والجذر ثابتة، فرفض الحارس صحيح. هدوء الرسائل لا يوقف الناشر الداخلي. Root يحفظ النتيجة؛ E11 يقيس كلفة المخططات الفعلية قبل أي إصلاح أداء، ولا تغيير للحماية أو المال أو المهل.'
        changes += 1
    elif line.startswith('- PAPER: الساعة الحالية مؤهلة'):
        lines[i] = '- PAPER: الساعة الحالية مؤهلة بـ٤٢ ضبطًا فعليًا مختلفًا، وضوابط S9 الأولية٧ ناجحة. اختبار ACTIVE الحقيقي يصل للتفعيل ثم يرفض القراءة النهائية بسبب تغيّر السوق أثناءها؛ لم ينجح بعد. رأس المال التجريبي١٠٬٠٠٠دولار معتمد، والتشخيص المحدود للكلفة جارٍ دون إعفاءات.'
        changes += 1
    elif line.startswith('E11 / e11_takeover / win-naji CURRENT SAME149 LINE_COALESCED_DIAGNOSTIC '):
        lines[i] = ('E11 / e11_takeover / win-naji CURRENT SAME149 ACTUAL23D_TERMINAL_RED1/CLEAN71.48s/source23d exactbeforeafter. '
                    'BOUNDED/no call-eventoverflow, actualfailedoriginalWork.check4 returnedRoot differsONLYmarket; other7Rootparts+ALLowner/store/config/controller/current/notconsumed flagsTRUE/callerfalse taskinapplicable. '
                    'Originalchangedmarketrefusal correct; FE4UNKNOWN/observerrepeat4387 retained, correctedobserver/Rootreview/currentPG171qualified23d ONLY. '
                    'Actualreceipt ROOT-ACTIVE-READ-23D-DIAG-ARM, raw and marker preserved; exactcausalpreflight3cdfe209. '
                    'Peerquiet suppressesexternalframesONLY; originalHub publisher/internaljobs continue, but WHICHactualwriter remainsUNMEASURED. '
                    'Three-controllerattributionproposal SAVED/HOLD perRoot; NOthirdmarketdiagnostic/guard waiver/Rootrefresh/schedulefix orretry. '
                    'Root releases149freeze, allproduct/testremain23d; next measurablecost priority: SAMEignoredcostWannotationdiagnostic underclaimf2f91/Root-onlynative; no productoptimizationbeforeactualtargethistogram. '
                    'S9actual7/G1/schema25/clock42 retainedseparately; actualACTIVE/ENTRY/default500/fullphaseOPEN. This isresult-onlyHFcarrier, allotherbytesexactexecuted23d.')
        changes += 1
    elif line.startswith('| P5 native PAPER issuer producer |'):
        lines[i] = ('| P5 native PAPER issuer producer | UID originalproducer / Root integration+native / E11 same149 ACTIVE | '
                    'CURRENT actual23d failedONE/CLEAN71.48s provesONLYmarketRoot changed duringread; originalrefusalcorrect/otherownershipTRUE. '
                    'SpecificpublisherUNKNOWN/3-controllerproposalHELD; nextactualannotationcostdiagnostic SAMEe896W/claimf2f91 underRoot. '
                    'No product/schedule/age/strictRoot waiver; oldinitialS9actual7/G1+schema25/clock42 retained, ACTIVE/ENTRY/default/fullgates/verifiedmerge/deploy/5-6OPEN. |')
        changes += 1
assert changes == 4, changes
assert p.read_bytes() == before
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
proof = {'kind': 'RESULT_ONLY_HF_CARRIER', 'executed_head': expected,
         'native_result': 'ROOT-ACTIVE-READ-23D-DIAG-ARM RED1/CLEAN/complete71.48s',
         'qualified_scope': 'matched source frame lifetime/root identity diagnosis only; not ACTIVE success',
         'hf_before_sha256': hashlib.sha256(before).hexdigest(),
         'hf_after_sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
         'asserted_non_hf_delta': subprocess.check_output(['git', 'diff', '--name-only', expected], cwd=W, text=True).splitlines()}
assert proof['asserted_non_hf_delta'] == ['docs/HANDOFF.md']
q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/schema-6e1-union-v1/active-current155-v1/current-read-frontier-v1'
(q / 'RESULT_ONLY_23D_CARRIER_PROOF.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
