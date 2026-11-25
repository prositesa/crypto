يربط فحص الحساب الحالي عند الإقلاع بمسار Core والمشغّل والخزنة وRoot الأصلي، باستخدام STATUS version2 دون إنشاء جلسة دخول صورية. يشارك مسارات السعة والديون والإنهاء القائمة، ولا يمنح جاهزية أو يطلق طلب مزوّد مدفوع.

**المسودة قيد الإكمال.** تُستكمل إشارات الرفض الموثقة، وحالات الانشغال والتعافي وعمر إثباتات المصدر. تغييرات Core الجارية لم تُقبل بعد، والفحوص الفعلية والربط الافتراضي والتأهيل الأصلي والمراجعة المتكاملة والإصدار باقية.

- يحفظ الرأس الحالي نسخة Core9 الثابتة: Ruff والتنسيق وMypy ناجحة؛ 60 حالة غير مشغّلة. هذه نسخة محفوظة، وليست تأهيلًا للتعديلات الجارية.
- مصدر الخزنة12 محفوظ مع 100 حالة غير مشغّلة؛ فحوصه الساكنة ناجحة على مدخلاتها المسجلة، ويحتاج تأهيل المدخلات المشتركة الأخيرة.
- MANIFEST يبقي 321 صفًا وأنواع PIN/INVARIANT وملفات القفل؛ تحديث البصمات لا يمنح قبول تشغيل.
- الأدلة والخطوات والمالكون في docs/HANDOFF.md و.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/.

يعتمد هذا الفرع على العمل المحفوظ في #185 و#189 و#191 و#192؛ تُحسم تبعياته والمراجعة والبوابات على المصدر النهائي قبل الدمج. نجاح نطاق التوقيت المستقل في 7755 اختبارًا يخص مصدره الأصلي، ولا يرقّي هذا المسار أو المرحلة6 إلى مكتملة.

Superseded by [#217](https://github.com/prositesa/crypto/pull/217). The complete PR head `bbe787f1ffe384455d391f2b46cf012115073607` is an ancestor of the preserved coherent candidate `5cdea2aeada31db43c075ac6bb3cbe732872edf9`. Its commits and branch remain retained. This closes the superseded review lane; whole Phase 6 tests, native acceptance and release/deployment remain open in #217. No merge to main or acceptance is implied.
