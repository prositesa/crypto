# وصف تشغيل واحد — غير منفذ

الحالة: تشخيص x86 غير مؤهل للقبول، للحالة الأصلية وحدها:

`tests/unit/service/test_native_paper_receiver_reads.py::test_genuine_receiver_owned_read_lifetime[quiesce]`

الملف المقصود بالتعديل فقط: `tests/unit/service/test_native_paper_initial_state.py`، الدالة `_stored_point_flags` مع استيراد `ClockBracketRead`.

- قبل: `2171ac3931b26bf797424fcc6b2c7660cdb2bf5c7eea1878ab86594eff466362`
- بعد: `a214d6bc217322c8caf19301fe38e35b38d3de393e5015feb5cba578b339edfe`
- patch: `9744225a789466f7adf92266044968717743cd08e14c4ece0f53d572fd855547`

يطالب Root بالملكية المحدودة ويسجّلها قبل التعديل، ويتحقق من المصدر الحالي، ثم يدمج hunks فقط. إذا اختلف before تُحفظ الحالة وتُراجع السياقات؛ لا يُنسخ الملف القديم كاملًا. يربط Root رأس المصدر النظيف بعد التبني، ويفحص البوابة الساكنة المناسبة دون إعادة wholeB أو native/invalidation.

ينشئ Root لقطة نظيفة منفصلة واحدة، ويستخدم `qualify.receipt.run_receipted(..., diagnostic=True, expected=before)` بالقائمة المحددة في EXECUTION_PLAN.json مرة واحدة. هذا المسار من الأداة المشتركة يحفظ قفل التشغيل والإيصال؛ لا يُطلق `qualify --diagnostic` ثم تشغيلًا ثانيًا.

بعد انتهاء الطفل الأصلي، تُطابق هوية المصدر والإيصال والملخص، ويُثبت غياب حاوية هذا label. تُحفظ الملاحظات كاملة، ثم يُستخدم `qualify.archive_logs` للتحقق من الأرشيف و`qualify.cleanup` لتنظيف اللقطة المملوكة فقط. أي غموض أو رفض يُحفظ دون تجاوز أو إعادة تلقائية.

مراجعة الخصوصية/JSON: الإضافات أرقام ساعة محفوظة، حالات وأسباب enum نصية، وتراكيب int/bool/None/list/dict فقط؛ لا أسرار أو أجسام HTTP أو بيانات حساب أو كائنات Root/Source. لا توجد قراءة ساعة أو إعادة التقاط أو تغيير مهل. إذا نجحت الحالة دون ملاحظة فشل، تظل علة الفشل القديم UNKNOWN.

لم يُطلق أي تشغيل، ولم يُعدّل أي مصدر.
