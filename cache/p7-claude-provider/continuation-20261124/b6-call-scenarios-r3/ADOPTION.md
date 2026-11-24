# R3 — توصيل 18 نداءً عاديًا في الحالة الأصلية

مقترح CACHE فقط فوق الحزمة الثابتة d833af9424d2fcff733771436a54714d7bbe8019546030241daa7491006793e6، أساسها4c2399027f0b965601146b8a547e6bbeddbb40fd. لا تعديل متتبع، ولا استيراد/تشغيل منتج أو pytest على Windows، ولا Linux/SSH/native/provider/sign-in/RouterOS. ملفات source الخمسة هي الفرق؛ baseline source السبعة لم تتغير. لا قبول B6/Phase7 ولا review grant.

مسار التنفيذ المقترح موصول كاملًا: finite `brain-b6-composed` الأصلي → `run_brain_composed_fixture` → fixture IMAGE الأصلية مرة واحدة → حلقة18 حالة → UID1120 AttestServer/SlotPool/HelperExecution/HelperClient مع UID1131 AttestCallClient/_WorkPort/BrainRunner → helper IMAGE الأصلي وfake/corpus الأصليين. لا مدخل Root آخر ولا authority للـargv/UID/command من المستخدم. يبقى مؤقت Root180s وDataWindow/source/image/OS/cleanup كما هما.

الحالات المقترحة: S01,S02,S03,S04,S05,S06,S07,S08,S09,S10,S12,S13,S14,S15,S17,S23,S24,S26. يصدر `_b6_export` كل ملفات corpus الحقيقية مع module التحقق الجديد، ويطلبها Gate في original source closure. كل حالة تملك طلبًا بموعد fresh من الساعة الحقيقية ونافذة FUNCTIONAL_JOURNAL_WAIT_MS. لا افتراض بأن18 تنتهي داخل180s دون قياس Linux/native فعلي.

تُقرأ توقعات corpus/MATRIX مرة واحدة عند تجهيز الحالة ثم تمر DATA المجمدة ذاتها إلى العمال؛ لا `evaluate()` أو استنتاج oracle من المنتج. يحتفظ التقرير بنوع الإرجاع الحقيقي. `BrainCallResult` يثبت reason/detail/output digest/process end/time fields الفعلية؛ `AdmissionRefusal` يبقى بلا outcome أو exit مصطنع، ومسموح فقط لمسار S12 المحدد VERSION_MISMATCH/response_version. أي رفض آخر يفشل.

S13 يبقي reset الأصلي 2026-10-15T21:00:00Z. تحفظ قراءتا الساعة مباشرة حول `await runner.run`؛ تصنيف reset المنتهي يجب أن يعطي quota=None. إذا عبرت القراءتان وقت reset تفشل الحالة بدل تخمين لحظة التصنيف. الفرع المستقبلي غير مثبت في قبول بتوقيت اليوم. S23 يستعمل `_die_by(4)` في generic fake الأصلي؛ التقرير يحمل `helper.Exit.wait_status` الحقيقي ويطابق إشارة النتيجة الفعلية. S09 وحدها تسمح بانتهاء طبيعي أو إلغاء helper نتيجة live lockdown؛ لا فرض لرقم exit0 على الحالات كلها.

pipepairs وsockets ضمن try بعد sentinels، حتى فشل constructor الثاني لا يسرّب الأول. إغلاق كل socket وFD مستقل ومرة واحدة مع حفظ الفشل الأصلي. تقاعد الأبناء والـprefixes يبقى تحت Root الأصلي؛ فشل الطفل لا يُمحى ببيانات cleanup مكتوبة مسبقًا. لا عملية حذف أو container/worktree runtime خلال إنشاء هذه الحزمة؛ مجلدا apply-proof وpatch-build باقيان.

OPEN صراحة: S11,S16,S18,S19,S20,S21,S22,S25؛ وبقية B6/security/sign-in/orphan/account-authority/actual SafeBox ACK، كامل Phase7/project17/whole gates/review/merge/release/deploy. الاختبارات المضافة هي grammar DATA فقط ولم تُشغّل؛ لا تُعد بدل العملية الأصلية.

التسليم full-index delta فوق d833، مع static8/17 وapply5/5 بايتًا. الدمج contextual فقط في مصدر المالك الحالي؛ لا whole-file copy من4c ولا إعادة Role17 أو snapshots المتقاعدة بدل Role22/إصلاحات scaffold. راجع INTEGRATION.md لدمج R2/إصلاح R1 الحقيقي. يحتاج المالك actual source lease/review ثم workflow Linux الرسمي full pre-gate/tool-selected B وكل required file-I/O A/importer؛ native الأصلي فقط على Phase7 test2 بعد جاهزية المصدر وGREEN، مع الحمل الحقيقي. لا إعادة537/55 غير المتأثرة.
