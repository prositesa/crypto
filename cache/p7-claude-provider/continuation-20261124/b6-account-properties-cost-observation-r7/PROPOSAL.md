اقتراح CACHE فقط — لا تنفيذ ولا تبنٍّ ولا فرع runtime جديد.

الأصل محفوظ: source6996b77cc8 أعطى 2PASS في54.10s (step56.4s/wall182.0239s)، و dev100 مستنتج من عقد Gate المنفذ وconftest. التقرير الأصلي لا يحتوي مددًا منفصلة للخاصية1/2 أو collection. لا يمكن تسمية سبب البطء من هذه البيانات؛ لا نسبة إلى وظيفة أو I/O أو CPU قبل المراقبة.

التغيير المقترح الوحيد module جديد `tests/unit/brain/account_property_cost_probe.py` على فرع تشخيصي منفصل never-merge إذا فوّض Root ذلك لاحقًا. ملف `test_account_properties.py` نفسه يبقى byte64b487e0 وAST كاملًا؛ نسخة context للقراءة فقط وليست payload للتبني. لا تعديل Gate أو shared fixture أو conftest أو منتج أو profile أو max_examples أو healthchecks أو durability أو أوامر HUMAN أو state owners أو أي Clock/deadline.

التوصيل عبر original receipt API نفسه المستخدم في R6 مع args تبدأ `pytest`، وداخل pytest الخيار الأصلي `-p tests.unit.brain.account_property_cost_probe` ثم selector الملف الأصلي فقط. لا `linux_gate run` ولا wrapper يستبدل pytest. صيغة الأمر والـAPI في FUTURE_DIAGNOSTIC_PROPOSAL.json هي اقتراح لم تُنفّذ؛ qualifier CLI العادي لا يقبل خيارات `-p` كـselectors، ولذلك هذا سياق API التشخيصي الأصلي الذي استُخدم بالفعل مع R6، دون تعديل أدوات مشتركة.

المراقبة تستخدم cProfile الافتراضي في thread الرئيسي لثلاث نوافذ: collection من sessionstart حتى collection_finish؛ وsetup/call/teardown الأصلي لكل خاصية. yield يعيد نتيجة hook أو استثناءه الأصلي؛ profiler يُعطّل ويُمسح في finally، وأخطاء المراقبة تُسجّل بنوعها فقط دون إخفاء نتيجة الخاصية. لا يوجد ملف profile خام أو قيمة fixture أو arguments أو locals أو أسرار في الإخراج. الإخراج JSON واحد بإحصاءات وظائف عامة: اسم الملف المختصر/اسم الوظيفة/السطر/أعداد الاستدعاءات/ثواني self وcumulative. أعلى12 لكل ترتيب لكل نافذة؛ أقصى72 صفًا ضمن الأمر المحدد. البنى والأسماء ثابتة، ولا API لسيناريوهات أو أوامر إضافية.

cProfile الافتراضي يقيس elapsed بما فيه انتظار، وليس CPU خالصًا. cumulative شامل وغير قابل للجمع. startup السابق لـsessionstart والـthreads/processes الأخرى خارج الرصد. overhead المراقبة غير معزول؛ لا يجوز منح speed credit أو extrapolation من زمن هذا التشخيص. الهدف هو تحديد وظيفة/مسار يستحق القياس اللاحق قبل أي إصلاح.

في أي تشغيل لاحق مفوض: تبقى original source freeze/receipt/identity/archive/cleanup كما هي. يقرأ المنسق frame JSON الكامل من pytest log الرسمي المحفوظ، لا tail الشاشة؛ يطلب observer_complete=true وerrors=[] وثلاث نوافذ بالضبط. غياب/فساد الإحصاء يجعل نتيجة المراقبة code3 ويحفظ الأدلة ولو كانت اختبارات المنتج GREEN. لا إعادة تلقائية، ولا تشغيل الآن، والطفرتان الأصليتان تبقيان UNRUN.

التحقق الحالي فقط: AST/Ruff/format/normal strict Mypy مع config الفعلي واعتماديات pytest المثبتة، 13 API anchors أصلية، full-index apply/inverse-check وbyte proof. module لم يُستورد أو يُشغّل؛ source الفعلي أعيد سابقًا إلى Root/P6 في clean pushed6c332aaca1. لا تحرير tracked بعد RETURN. آخر normal finish sync للـRETURN انتهى LOCK_HELD محفوظًا؛ لا bypass أو حذف/إعادة محاولة.
