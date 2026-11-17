مقترح قراءة فقط؛ لم يُكتب أي قالب TOML ولم يُعدّل مصدر.

المسار الوحيد اللازم: deploy/router/bootstrap.example.toml. تُؤلَّف قيمه من parser والمواصفة العامة: data=/data/state، backups=/data/backups، logs=/data/logs، run=/run/trader-core؛ dashboard=172.31.0.2:8443؛ IPC=unix_socket، peers=[0,1002,1003]؛ release=0.0.0.dev0؛ shutdown_timeout_s=20. يُحذف socket_path الاختياري ليشتق parser /run/trader-core/core.sock. هذه قيم عقد، وليست ملف TOML بديلًا.

Dockerfile:127 ينسخ المثال إلى /etc/trader/bootstrap.toml بصلاحية0644. المستهلكان parser واختبار الراوتر يحكمان دلالات TOML ولا يشترطان بايتات القديم. بناء السياق يثبت كل البايتات الجديدة وSHA/size؛ لذلك تتغير هوية source/context ولا يجوز إعادة تسمية أدلة القديم.

المثال التعليمي bootstrap.example.toml في جذر المشروع ملف مختلف؛ اختبارات المثال الثلاثة تختبر قيمًا معلّقة عمدًا. fixture /data/run ليس مسار الراوتر الحالي؛ المصدر الفعلي يثبت /run/trader-core.

لا حاجة لتعديل parser أو Docker أو locks أو SOURCE3 لإصلاح غياب المدخل العام. companion اختبار اختياري محدد في P5_UPSTREAM_LEASE_SCOPE.json، ويتطلب lease منفصلًا إن طُلب. لا اختبار أو بناء أو تشغيل أُجري هنا. required-public-template والإقلاع وPAPER وdefaults وNative Root والمرحلة6 تبقى OPEN.

الـOID المحظور007735c8c2f6a76bc7e5788597dbf8b32228b47f باقٍ في سياسة المنع. لم نقرأ أو نفحص أو ننقل أو نحسب محتوى alias القديم. الاستبدال المستقبلي يجب أن يكون بملف جديد مستقل يستبدل الاسم atomically دون فتح القديم، ثم يُحسب OID البايتات الجديدة ويجب أن يختلف. كل التفاصيل والمراجع وهوية17 مصدرًا عامًا موجودة في الحزمة.
