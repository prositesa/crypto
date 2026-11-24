# درس مقاس من حدود المصدر

قراءة corpus الفعلية وجدت18 call عاديًا بلا stop، وS23 signal4، وS13 reset ثابتًا في الماضي. S11/S16/S18–S22/S25 تحتاج مسارات status/admission/owner-stop/spawn مميزة؛ replay JSON ليس إثباتها. لذلك يوصل التوسيع العملية الأصلية18 مرة ويسجل helper.Exit الفعلي، ويبقي8 OPEN.

وجد الفحص الساكن الأول خطأين Mypy في projection/wait-status و6 مواضع Ruff في imports/types/format؛ أصلحت الحدود نفسها بلا ignore أو Any إضافي في التحقق الجديد. الفحص النهائي AST8 وRuff/format16 وMypy طبيعي strict8 GREEN؛ لا يُستنتج منه runtime.

تنبيه المالك أثبت موضع pipe/socket acquisition خارج try في R1؛ يتضمن R3 sentinels وpartial-acquisition cleanup مستقلًا ويحفظ الفشل الأساسي. تحقق AST يحصر التغيير، وapply proof يُبقي الملفات ولا يحاول حذف مجلدات سبق أن رفضت الأداة حذف نظيرها. لا تشخيص لسياسة الرفض أو مؤلفها من دون دليل.
