# حماية المشروع من الأخطاء أثناء البرمجة

مرجع مختصر للمطورين والوكلاء. القواعد التفصيلية الملزِمة في `AGENTS.md` ومنهجية التطوير M§84 وM§85. هذا الملف لا يستبدلها؛ يلخّصها بصيغة عملية.

---

## 1) المبادئ الأساسية

| المبدأ | الغرض |
|--------|--------|
| مهمة واحدة لكل فرع | عزل التغييرات ومنع اختلاط الأعمال غير المكتملة |
| الدمج مشروط ببوابة ناجحة | منع إدخال كود غير مُتحقق منه إلى الفرع الرئيسي |
| عدم إعادة الفحوص المكتملة دون مبرر | الحفاظ على نزاهة النتائج ومنع إخفاء الإخفاقات السابقة |
| الاحتفاظ بسجلات الإخفاق | تمكين التتبع ومنع تكرار الأخطاء بصمت |
| الرجوع إلى HANDOFF قبل أي تعديل | ضمان وضوح الملكية ونطاق العمل المفتوح |

---

## 2) قبل بدء التنفيذ

1. تحديد الملفات المسموح بتعديلها حصريًا ضمن نطاق المهمة.
2. الالتزام بالنطاق المعتمد وعدم توسيعه دون موافقة.
3. التمييز بين اكتمال مكوّن وبين قبول المرحلة كاملة.
4. إخضاع التعديلات على المخاطر أو التنفيذ أو الأسرار أو التخزين لمراجعة مشددة.

---

## 3) أثناء التنفيذ

- إرفاق الاختبارات مع التغيير، لا تأجيلها.
- عدم ابتلاع الاستثناءات أو إخفاء الأعطال.
- عدم افتراض حالات نجاح أو جاهزية دون مسار تحقق فعلي.
- عدم إدراج الأسرار في السجلات أو رسائل الخطأ.
- تفضيل التغييرات المحدودة والواضحة على الطلبات كبيرة الحجم.

---

## 4) قبل الدمج

- نجاح البوابة المطلوبة على نفس مصدر التغيير.
- إغلاق المراجعة المستقلة عند اشتراطها (المراجعة المجمّعة قبل الدمج وفق `AGENTS.md`).
- التأكد من عدم تضمين ملفات خارج نطاق المهمة.
- تحديث HANDOFF في نفس الالتزام عند تغيّر حالة العمل.
- الإبقاء على سجلات الإخفاق السابقة عند وجودها.

---

## 5) تنسيق العمل بين المطورين

- فصل النطاقات بين الفرق لتقليل التعارض.
- توحيد التكامل والدمج النهائي لدى جهة مسؤولة عن التحقق.
- منع التعديل المباشر على `main` لأعمال لم تُؤهَّل بعد.
- عدم تعديل نفس الملف من جلستين في وقت واحد.

---

## 6) مخاطر شائعة ومعالجاتها

| المخاطرة | المعالجة |
|----------|----------|
| دمج عمل غير مكتمل | البوابات، ورفض اعتبار اكتمال المكوّن قبولًا للمرحلة |
| كسر اختبارات سابقة | تشغيل الحالات المتأثرة والأرشيف المعتمد |
| تضارب مصادر الحالة | اعتماد GitHub وHANDOFF مصدرًا رسميًا واحدًا |
| إعلان اكتمال غير موثّق | الاشتراط: بوابة + مراجعة + دمج موثّق |
| تعارض على نفس الملفات | تنسيق الملكية قبل التعديل |

---

## الخلاصة

الانضباط أثناء البرمجة يقوم على: **نطاق محدد، تحقق فعلي، بوابة ناجحة، مراجعة عند الحاجة، دمج موثّق، وتحديث حالة العمل.**  
المعيار ليس سرعة الكتابة، بل جودة التحقق قبل الدمج.

تاريخ الإضافة: 2026-10-27 (بطلب المستخدم).

RouteB staged/frame test repair (2026-11-10): synthetic final transfers require the original parsed accepted-transfer DATA on the proper transition; a no-ACK fixture must retain exact ownership refusal and missing acceptance. Hostile log mutations must change exactly the original intended payload inside its unique complete frame, updating only the actual emitted line count for insertion. Never let empty-window mutation or a framing rejection stand in for the intended semantic guard. UTF8 is explicit even for ASCII-only fixture bytes. A forked functional daemon inherits the test runner descriptors: measure actual scalar soft/hard/open count and preserve owned stdout/stderr before attributing FD_HEADROOM; never relax selftest/limits or repin unreached state.

FD diagnostic closure: successful captured child values must be surfaced as exact typed bounded scalars (-rP in the focused diagnostic), not inferred from a fresh pass. An owned-pressure reproduction closes only its own descriptors; preserve original 1024/900, first-status/state-pin and physical cleanup assertions. No historical cause or full-gate claim from this bounded test.

Clean exec is test isolation, not transferred authority: use the existing own-session bounded runner and original verification of the SAME held inode/mode/canonical binding and existing SQLite/vault before original bootstrap. Same-byte inode replacement must refuse before the bootstrap helper; unexpected import/runtime errors cannot count as that refusal. Preserve parent-owned descriptors and all original assertions/deadlines.
