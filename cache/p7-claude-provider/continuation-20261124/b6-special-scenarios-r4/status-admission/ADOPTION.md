# R4 STATUS/admission — CACHE فقط

ثلاثة مسارات مقترحة: module جديد `tests/unit/deploy/brain_special_status.py`، إصلاح محدود في `src/trader_harness/supervisor/account_control.py`، وregression DATA جديد. المصدر المنتج أساسه **P6 f6f239c02184088cefeafcc9753ea1f789212484**؛ قبل الملف67554c6a وبعدهb18adc27. لا نسخ لملف4c القديم فوق STATUS v2. كل AST الأصلي محفوظ عدا طريقتي `_report` و`_current_report`، مع حفظ `check_current` وكامل codecs/cleanup v2.

S11 الأصلي يخرج1 مع JSON صريح loggedIn=false. شرط wait_status==0 القديم يمنع قراءته؛ هذا سبب ساكن محدد، لا ادعاء runtime RED. التغيير يسمح بعد **natural WIFEXITED وoutput_stop=None** فقط بالحفاظ على denial معروف NOT_SIGNED_IN أو AUTH_METHOD_REFUSED بعد exit غير صفري. signed-in success بعد exit فاشل يبقى CLI_ERROR/UNKNOWN؛ signal/stop لا يصيران account observation. الاختبارات المجهزة تثبت القاعدتين عبر v1/v2؛ لم تُشغّل.

Module STATUS ينفذ AccountStatusClient.check الأصلي مع UID1131 إلى AttestServer/HelperStatusExecution/HelperClient.start_status الأصلية عند UID1120؛ لا استعمال legacy call.run STATUS الذي يرفضه `_request` عمدًا. Fixture bindings/HELLO/code identity هي DATA معلنة لا Core/HUMAN account/sign-in/vendor/SF1 authority. المالك يجهز launcher/profile/tree hash فعليًا في namespace الحالة الأصلية ويستعمل pipeline والـIMAGE helper الأصليين.

`special_fixture` يقرأ فقط S11/S16/S25 ويقارن reason بالـMATRIX المستقل. `make_status_case` يأخذ fixture وprofiles وHOME فعلية وClock/domain حقيقيين؛ request/session/context IDs هنا synthetic DATA فقط. `status_backend` يرجع HelperStatusExecution الأصلي مع ports DATA؛ `NoLegacyStatusCall` و`NoStatusAttestation` يفشلان أي وصول إلى answer/attestation. `status_runner` يعيد AccountStatusReportV1 الحقيقي ويحفظ clock bracket مباشرة حول check.

S16 يشغّل BrainRunner مع AttestCallClient/_WorkPort أصليين وrequest.model_id من fixture المرفوض. لا Root bind_call للموديل قبل الوصول إلى BrainRunner. النتيجة AdmissionRefusal MODEL_REJECTED/model_scope، ويُحفظ `client_execute_started` من `_used` الحقيقي (يجب False). لا observation أو IMAGE exit مصطنع. Root عند المجمّع ما زال مسؤولًا عن عدم traffic/launch والـUID/process absence الفعلية.

فحوص التطوير AST3/Ruff+format6/Mypy strict طبيعي3 GREEN. الرقعة تطبق3/3 بايتًا فوق before f6f، مع reverse-check فقط. لا استيراد/اختبار منتج على Windows، ولا runtime/native/SSH/provider/sign-in/sync/tracked writes أو حذف. مجلدا proof/build محفوظان. الحزمة ليست source adoption/review/qualification أو قبول26/Phase7؛ دمج finite-case وRoot/Gate يقع حصريًا عند المالك الأب.
