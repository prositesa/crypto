"""Update existing coordination files without replacing historical evidence."""
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
entry = '''- 2026-10-24, Codex 01a16a93 / win-naji, bounded parallel close-out:
  MV8 source deb3ae4bd is published in DRAFT PR6 (https://github.com/prositesa/crypto/pull/6),
  dependent on PR4; user merges main. Root independent source review found no concrete extra
  defect in endpoint windows/refunds, contract values, tiers, timestamps or stream routing.
  Linux B1199 PASS/0fail/0skip on the same immutable1233-file source, source hashes unchanged.
  Two earlier selections named nonexistent test files and ran ZERO tests; RED logs retained,
  zero credit, corrected runner now validates selected paths before starting. Existing successful
  Windows checks remain reused; no source reconstruction. Full unchanged MV8 gate started on
  deb3ae4bd: PID24844, exec30726, tools+pytestA/B, labelMV8/run-0001. Logs/manifests under
  continuation-20261024/linux-archives/MV8-FOCUSED-r2; stdout inside cache only. Gate still RUNNING;
  ARM and later verifier campaigns remain OPEN. Rich union adoption belongs to MV12.
  KR1 gate deliberately NOT started on bfd937098: independent review found typed-flow SET-1
  omissions (try/match/destructuring/nested helpers/sum start/known outer aliases); owner fixes
  only this declared contract before final pin + independent required mutants. Financial source
  review found no concrete new arithmetic defect. Old archives untouched, no duplicate full gate.
  R12 real native command now has PAPER and SIMULATION approval plus actual4-position refusal
  on measured offline fixtures. Production missing24h volume/last trade/independent funding stays
  UNKNOWN and refuses honestly; final scoped checks/source freeze and Linux are next.
  User asked why progress was slow/repeated: ROADMAP's old2026-10-15 R2/5%/ETA/single-lane summary
  is historical, not current acceptance. Close these existing slices before opening further work;
  reuse valid saved evidence, rerun only affected source/new failures or explicit verifier rows.

'''

for tree in (root, root / '.claude/worktrees/codex-mv8-public'):
    path = tree / 'docs/HANDOFF.md'
    before = path.read_bytes()
    marker = b'## Now ('
    start = before.index(marker)
    point = before.index(b'\n\n', start) + 2
    assert 'bounded parallel close-out' not in before.decode('utf-8')
    after = before[:point] + entry.encode('utf-8') + before[point:]
    assert path.read_bytes() == before
    path.write_bytes(after)

roadmap = root / '.cache/ROADMAP.md'
before = roadmap.read_bytes()
marker = '## ملخص للمستخدم'.encode('utf-8')
note = '''## ملخص الحالة الحالي — 2026-10-24

هذا التحديث يقرأ أحدث HANDOFF والأدلة المحفوظة، ولا يعيد فتح الأعمال المقبولة.

- المراحل1-3 منجزة حسب الخطة؛ العمل الجاري محرك المخاطر (المرحلة4) وتوسعات المنصات بالتوازي.
- R8 وR9 وR10 اجتازت بواباتها المسجلة. لا تعاد من الصفر؛ تبقى فحوص التكامل المطلوبة عند تغير المستهلك.
- R11: آخر بوابة شاملة RED محفوظة؛ إصلاحات الربط العامة نجحت في47 حالة Linux مركزة.
  R12: أمر الفحص الأصلي نجح على بيانات اختبار مقاسة؛ الفحص المركّز النهائي ثم البوابة المشتركة باقِيان.
- KR1: الحسابات والاختبارات والتحويرات محفوظة؛ إصلاح فحص خلط وحدات العملات هو المتبقي قبل بوابته.
- MV8: التنفيذ محفوظ في PR6؛1199 اختبارًا مركزًا على Linux نجحت، وبوابته الشاملة جارية.
- KR5: التنفيذ محفوظ في PR5؛174 حالة نجحت على Windows وLinux. البوابة وARM وشرط الأرشيف
  الأصلي46960رسالة غير متاحة ما زالت ديونًا، فلا يُسجل اكتمال المهمة.
- PR4 وPR5 وPR6 مسودات/مراجعات غير مدمجة؛ دمج main للمستخدم. NEXT الدقيق في HANDOFF كل فرع.

الملخص التالي وإحصاءات القسم1 وتقديراته تعود إلى2026-10-15، وهي تاريخية. R2 RUNNING و5% والمواعيد
والطابور الواحد المذكورة هناك لا تصف الحالة الحالية، ولا تصلح لقياسها أو لإعادة مهام منجزة.
لا نسبة إنجاز أو موعد بديل بلا تدقيق كامل. تعديلات FV اللاحقة وجداول الاعتماد تظل نافذة.

## ملخص للمستخدم — تاريخي 2026-10-15'''.encode('utf-8')
assert before.count(marker) == 1
assert roadmap.read_bytes() == before
roadmap.write_bytes(before.replace(marker, note, 1))
print('Updated existing HANDOFF files and ROADMAP current summary; history preserved.')
