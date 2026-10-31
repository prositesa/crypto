from pathlib import Path
import subprocess

WORK = Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=WORK, encoding='utf-8').strip()
assert not subprocess.check_output(['git', 'status', '--porcelain', 'docs/HANDOFF.md'], cwd=WORK, encoding='utf-8').strip()
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 R12 Core STATUS CURRENT'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT firstfrozen16function54 nativeB ->fullinputbridgeother9/oldqualifiedhelperconsumers ->sameintegratedreview; no readiness untilactualresult.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'FIRST16function54 actualnativePASS on77aae5ae/2029/ZIPe1bcdf50 resulte374e3ee/raw51399367/noother/skip/deselect/sourceZIPimageheld. Original63/202734 staysRED10P53F; fresh54includes1changedcanaryoverlap, other9 requiresactualinputbridge/review, neverfresh63/117. Samepeerp7 ACTIVE hasindependentlyconfirmed144oldasserts/defaulthelper/f658prefix/params/waitsheld andisqualifying actual54+prior9. NEXT reviewclosure/inputbridge +nativeHelper/Runner/SBox/factoryproducer work, no replaycompletednew10/old13/codecpackets. MainPR71Gate178b6c94 verifiedMERGED13db000fb needsordinarydependencyimport/affectedchecks beforewholegate/target/release; thisreceiptstays originalfc59source.')
prefix = '| P6 R12 protected Core STATUS intent |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT first54native (53failed+1strengthenedcanaryoverlap), other9actualbridge/samepeerreview.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'First54nativePASSe374/5139 on77aae/ZIPe1bc/2029, 1changedcanaryoverlap; prior9inputbridge/samepeerreviewp7ACTIVE, original63REDpreserved/notfresh63 or117. MainPR71Gateimport+affectedqualification remainsOPEN.')
prefix = '- 2026-10-30 (ROOT الحالي'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
lines[at[0]] = '- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): SI5 مندمجة؛ المتبقي من الخامسة للسادسة استكمال وربط الميثاق والأذونات SI7 والتصدير المؤكد وتسلسل قاعدة البيانات SI9. نجحت54حالة من اختبارات مستهلكي Core بعد تهيئتها بفحص الحساب المؤكد الحقيقي، مع حفظ الفشل63الأصلي ومراجعة مدخلات9نتائج سابقة؛ ليست جولة63جديدة. إصلاح مجلد السجل13نجاحًا مؤهل ضمن نطاقه. السادسة مفتوحة؛ ربط HelperClient والتشغيل الفعلي والبوابات وتقسيم SIZE والإصدار والنشر وقبول الراوتر متبقية.'
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): record native owned STATUS regression qualification'], ['push', 'origin', 'codex/p6-status-intent']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
