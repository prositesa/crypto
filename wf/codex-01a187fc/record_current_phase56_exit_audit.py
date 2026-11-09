from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
matrix = R / '.cache/external-components-20261107/current-phase56/RECON_CURRENT56_EXIT_MATRIX.json'
b = matrix.read_bytes()
assert hashlib.sha256(b).hexdigest() == '5f1b121e2f5289ab5170a8bd223261298e9fe34d545a90df8ba7ddc2c7876ddc'
d = json.loads(b)
assert d['phase5_complete'] is False and d['phase6_complete'] is False
assert len(d['all17_project_phase_matrix']) == 17 and len(d['current_exit_requirement_matrix']) == 10
assert d['effective_input_snapshot']['.cache/p5-design/PLAN.md']['sha256'] == 'd89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2'
assert d['effective_input_snapshot']['.cache/brain-design/PLAN.md']['sha256'] == '0b990ed7e9893675b4855a37992e328b795a8c2efad1e03d796a7762717dd216'
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--name-only'], cwd=R).strip()
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
old = '- SYSTEM: خطأ تحميل التعريف انصلح؛ التشغيل الحقيقي وصل لتهيئة GENESIS وكشف أن ربط المالك الأصلي يأتي بعد محاولة تثبيت حالته. E11 يصلح ترتيب الربط مع بقاء ضوابط الصلاحية؛ نتيجة SYSTEM الكاملة والاستعادة لم تنجح بعد.'
new = '- ربط التهيئة الأولية انصلح في المصدر الحالي. نسخة تجمع إصلاحات الاختبارات وناشر نتيجة الأمر محفوظة وفحصها الساكن ناجح؛ المراجعة كشفت خلط بصمة المخاطر برقم سجل الحفظ، وفقدان أنواع حقول الطلب عند تحويله. UID يصلح العيبين، وE11 يجمع المصدر ويراجع ربط بدء التشغيل الفعلي؛ الأمر والحفظ والاستعادة المتكاملة لم تثبت بعد.'
assert s.count(old) == 1
s = s.replace(old, new, 1)
first = '- آخر مسار أصلي وصل لموافقةP4 في المصدر8d7 ثم رفض أول أمر قبل قبوله. المصدر الحالي9a اشتغل على الراوتر ووصل لاستعادة الحالة الأولية وتفعيل إعداداتPAPER، ثم تعثر اتصال REST قبلP4؛ لم يثبت أمر محفوظ ثم إعادة تشغيل واستعادة. الحاويتان الجديدتان تعملان للفحص الفعلي؛ التالي معالجة العائق المقاس، وإكمال ناشر نتيجة الأمر واستعادة البيانات الموجودة. المرحلتان مفتوحتان.'
replacement = '- آخر مسار أصلي وصل لموافقة P4 في المصدر8d7 ثم رفض أول أمر قبل قبوله. المصدر الحالي9a وصل على الراوتر للتهيئة وتفعيل PAPER، ثم تعثر اتصال REST قبل P4؛ لم يثبت أمر محفوظ ثم إعادة تشغيل واستعادة. تنظيف بقايا فحص SI9 اكتمل وتأكد على الراوتر، والحاويات الثلاث متاحة بحد فحصين متزامنين. معالجة الاتصال وربط النتيجة والاستعادة والقبول النهائي ما زالت مفتوحة.'
assert s.count(first) == 1
s = s.replace(first, replacement, 1)
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: Current effective Phase5/6 exit/additions audit READ in full, RECON_CURRENT56_EXIT_MATRIX.json sha5f1b121e. PlansP5d89bdc11/brain0b990ed7 and actual amendments mapped to17 candidates/10 exit rows. Existing current references complete in bounded scope: CCXT60/Hummingbot14/Nautilus39/OpenMaus14+28retainedprefixes, Cryptofeed20channels12cases; reuse, no new comparison/download/install. Twelve later allocations, productionAAL Phase9 and React17 are NOT new5/6 blockers. Actual own native/default consumer/recovery/custody/gates/release remain OPEN; references cannot supply them. Root production-startup wiring preflight delegated read-only E11 while UID repairs leased physicalIDs+typed projection; no hidden tasktakeover/Source change. Current Arabic summary corrected from superseded GENESIS order issue to actual source blockers and actual8768 completed retirement. Full5/6 open.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record effective phase exit audit and current Arabic status'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('Current exit obligations and bounded additions recorded; both phases remain open.')
