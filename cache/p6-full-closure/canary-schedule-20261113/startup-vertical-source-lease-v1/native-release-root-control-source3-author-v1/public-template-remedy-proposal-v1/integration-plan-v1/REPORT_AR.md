الخطة جاهزة للمراجعة فقط ولم يُدمج أي فرع.

الأصل المؤهل: PR203 /6965d6439c7e8b49668ecf62e43759bc5877db12، قالب عام جديد SHA b0ad3c1274e6d08ba3174632e3189e6522f48ff5207bfd5074a8eff2fc14b734 وOID eaa2021c1f614a2da1c5c9c484555758e3b21a02. الفرق الأصلي مساران فقط: القالب وHANDOFF. مراجعة685df وBASE_CONTEXT afedad تؤهلان عقد القالب فقط؛ لا قبول صورة أو تشغيل.

التوصية: تطبيق يدوي للمسار الواحد عبر index metadata وcommit عادي له parent واحد هو HEAD الفرع الهدف، مع Origin trailers وHF الهدف في نفس commit. لا ندّعي تنفيذ git cherry-pick، ولا نستخدم ort أو merge-tree أو دمج source203/main كاملًا. تلك الشجرة تختلف116/111/117/15 مسارًا عن199/200/201/202، وتحتاج نطاقًا مختلفًا.

كل6 مدخلات عقد القالب في الفروع مؤهلة: 199/200/202 تطابق سياقafedad؛ 201 يطابق سياقIR685df. اختلاف Dockerfile/supervisor_image كاملًا محفوظ؛ لم نقل إنه unchanged. إثبات الشجرة المشتقة من metadata موجود لكل فرع دون إنشاء Git objects أو index/ref. projections تستثني HF الجديد ولا تمثل commits فعلية.

الخطوات الفعلية تنتظر main before-target claim ورسالة ROOT release: تثبيت ببايتات fresh فقط، atomic replace دون فتح/فحص القديم، metadata index updates لمساري القالب وHF فقط، complete-tree inverse، commit-tree وupdate-ref CAS، ثم push عادي pack.window=0 --no-thin وremote verification. لا source203 HF overwrite ولا force/reset/rebase ولا قراءة/stat/blob007735.

الفحوص المتأثرة محددة في PLAN.json: original parser/direct router semantic check، image context input identity، affected architecture/pre-gate، وNative201 public input preparation. جميع التنفيذات ما زالت UNRUN؛ لا new runner/gate expansion أو native/.3/Root/SSH. المصدر القديم والرفض والمراجعات السابقة تبقى محفوظة، والإقلاع وPAPER وdefaults والمرحلة6 OPEN.
