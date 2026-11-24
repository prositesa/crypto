# R6 — خاصية حسابات B6

إضافة مقترحة واحدة فقط: `tests/unit/brain/test_account_properties.py` فوق المصدر `e191dd12a31089c465ce56c54016e378a58c9b56`. الملف غير موجود في هذه اللقطة. لا تعديل لمنتج أو fixture مشتركة، ولا مساس بـ R234 أو R5 أو source lease الخاص بـ P6.

الخاصية الأولى تمرّر نتائج QUOTA / NOT_SIGNED_IN / ACCOUNT_BLOCKED الأصلية المعرّفة بالعقد إلى مالك الحالة `BrainRuntime._state`، وحدث OK التاريخي إلى `set_account_state`. أوامر USER_SWITCH تمرّ عبر `BrainAdmin.handle` من helper الأصلي. Journal فعلي و records/builders أصلية؛ هذه DATA ولا تثبت sign-in أو canary أو readiness أو Core أو هوية native. لا تدّعي الخاصية مرور receive/admission الكامل؛ مالك تأثير الحالة الأصلي هو حدودها المعلنة.

لكل تغيير current/pending يُحفظ hash سجل HUMAN الأصلي وهدفه وسببه ووقت تسجيله وتفعيله و generation. المؤجل ذو reset معروف لا يطبق مبكرًا إذا غادر الحساب QUOTA، وذو reset مجهول يطبق عند أول انتقال لاحق غير QUOTA؛ الأمر المعلّق الأحدث يحل محل السابق. BLOCKED استثناء فوري. الأثر الآلي لا ينشئ تفويضًا جديدًا، حتى عندما يسمح reset بتطبيق تفويض سابق.

الخاصية الثانية تستدعي `BrainRunner.run` بطلبات أصلية ونتائج typed DATA. تطلب الحساب المختلف فعلًا وتثبت `AdmissionRefusal(DISABLED, account_scope)` قبل port، وتتحقق من ثبات scope وعدد الطلبات وحساب كل طلب وصل. لا يملك الطلب العادي USER_SWITCH؛ الاسم في تسلسل هذه الخاصية يختبر طلب حساب مختلف، ويظل أمر HUMAN محصورًا في الخاصية الأولى.

الملف يحتوي خواص Hypothesis فقط، مع helpers محلية للحالات والقياس السببي. يستخدم profile المشروع دون settings/max_examples/HealthCheck overrides؛ factory جلسة pytest يولّد ملفات جديدة لكل example دون تحايل على صحة fixtures. حد 8 خطوات للحالة و 10 للـ runner يبقيان الكلفة محدودة. هدف نحو 3 ثوانٍ لم يُقَس؛ لا تشغيل لاختبارات أو imports للمنتج على Windows أو أي بيئة أخرى.

التحقق المنجز: AST و Ruff و format و Mypy الصارم الطبيعي على اعتماديات e191 كاملة، ثم apply و inverse-check وتطابق بايتات الملف. طفرتان سلوكيتان حقيقيتان جاهزتان فقط وغير مشغّلتين؛ لا ادعاء killed أو qualification أو قبول B6 / Phase7.

الدرس المثبت بقراءة العقد: عبارة «الحساب يتغير فقط عند USER_SWITCH» تحتاج حفظ سبب التفويض، لا اشتراط حدث USER_SWITCH جديد عند كل تغيير current؛ C13 يسمح بتفعيل أمر HUMAN سابق عند reset. اختبار العبارة الحرفية يمنع السلوك الصحيح. لا نتيجة runtime أو مدة منسوبة إلى هذا الدرس.

دليلا apply و patch-repository و static-context و mutant repositories محفوظة تحت CACHE. لا حذف أو reset أو sync bypass. يُسجّل رفض lock الأصلي كما ورد.
