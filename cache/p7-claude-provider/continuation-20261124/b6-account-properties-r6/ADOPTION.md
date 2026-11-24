# التسليم إلى Root / مالك P6

المسار الجديد الوحيد المطلوب تبنيه بعد فحص الملكية و claim/sync من Root في branch معزول من P6 الحالي هو `tests/unit/brain/test_account_properties.py`. `source/` هو المصدر الكامل؛ `account-properties.patch` إضافة full-index؛ ملف inverse مستقل موجود للفحص فقط، ولم يُطبّق لأنه يحذف الملف. لا تُنسخ context أو mutants إلى المصدر المتتبع.

كل الاعتماديات الفعلية من e191 مثبتة في `CONSUMER_PINS.json` مع anchors و hashes. يلزم الاحتفاظ بعقود C13 الحالية عند الدمج السياقي مع P6. لا تصلح أي نسخة قديمة كاملة من accounts/runtime/admin بديلًا عن المصدر الحالي. الملف منفصل عن مسارات R234 و R5 ولا يغير controller أو gate أو fixtures الخاصة بهما.

التحقق اللاحق بعد التبني: تشغيل الملف عبر أدوات Linux الرسمية ضمن scope الحقيقي، مع profile المشروع، وقياس المدة الحالية أولًا؛ ثم تشغيل الطفرتين بالمسار الرسمي عند تجميد المصدر. أي أثر غير متوقع أو كلفة تزيد عن الهدف يُصلح بعد أول قياس فعلي؛ لا خفض لعدد أمثلة profile ولا إسقاط لعقد C13. يغطي هذا ملف property 4 فقط، وتبقى بقية obligations المرحلة مع مالكيها.

سطر HANDOFF مقترح، لا تعديل canonical هنا: R6 CACHE-only adds original B6 account property file4: real state/admin/journal causal HUMAN authorization with C13 deferred/reset/supersession + actual BrainRunner fixed-account refusal; AST/Ruff/format/normal strict Mypy GREEN, full-index apply/inverse and source bytes verified; mutants 2 UNRUN, runtime/timing/phase acceptance OPEN; exact manifest hash accompanies delivery; Root to check ownership and claim/sync only the new test path; no product-source lease implied.
